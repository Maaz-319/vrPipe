from collections import Counter
from dataclasses import dataclass
from html import escape

from langchain_core.runnables import RunnableConfig

from app.agent.events import emit, emit_llm_call
from app.agent.llm import structured
from app.agent.prompt_loader import load_prompt
from app.agent.sandbox import MissingRunnerError, runner_from
from app.agent.schemas.domain import CoveredMatch, DuplicateMatch, RelatedReport
from app.agent.schemas.enums import CONFIRMED_VERDICTS, MatchKind
from app.agent.schemas.llm import CandidateJudgementOut, DuplicateJudgementOut
from app.agent.state import VrState
from app.config import settings
from app.rag.facts_text import format_facts_text
from app.rag.history import history_doc
from app.rag.pipeline import ChunkIngestPipeline
from app.rag.retriever import Retriever
from app.rag.runtime import RagStore, store_from
from app.rag.types import (
    HISTORY,
    SAVED_SPECS,
    CollectionConfig,
    Hit,
    SourceDoc,
)
from app.runner_client import Runner

MAX_COVERED_RUNS = 3
COVERED_RUN_TOOL = "covered_run"


class MissingDupCheckInput(KeyError):
    """The dup_check node ran before the state it reads was written."""


async def dup_check(state: VrState, config: RunnableConfig) -> VrState:
    """Compare the report with history and saved specs before indexing it."""
    store = store_from(config)
    return await run_dup_check(
        state,
        store,
        store.collections[HISTORY],
        store.collections[SAVED_SPECS],
        runner_from(config),
    )


async def run_dup_check(
    state: VrState,
    store: RagStore,
    history: CollectionConfig,
    saved_specs: CollectionConfig | None = None,
    runner: Runner | None = None,
) -> VrState:
    """Fill `facts_text` and upsert the report into history after retrieval, judgement and coverage runs."""
    report_id = state.get("report_id")
    source = state.get("source")
    facts = state.get("facts")
    screening = state.get("screening")
    if report_id is None:
        raise MissingDupCheckInput("report_id")
    if source is None:
        raise MissingDupCheckInput("source")
    if facts is None:
        raise MissingDupCheckInput("facts")
    if screening is None:
        raise MissingDupCheckInput("screening")
    facts_text = format_facts_text(facts, screening.mappings)
    doc = history_doc(report_id, source, facts_text, facts, screening.mappings)
    rag_enabled = state.get("rag_enabled", settings.RAG_ENABLED)
    explain = state.get("dup_check_explain", False)
    history_candidates = await find_history_candidates(
        store,
        history,
        doc,
        rag_enabled=rag_enabled,
        explain=explain,
    )
    spec_candidates = (
        await find_saved_spec_candidates(
            store,
            saved_specs,
            doc,
            rag_enabled=rag_enabled,
            explain=explain,
        )
        if saved_specs is not None
        else []
    )
    confirmable: dict[str, HistoryCandidate] = {}
    related = []
    for candidate in history_candidates:
        hit = candidate.hit
        verdict = hit.metadata["verdict"]
        if verdict in CONFIRMED_VERDICTS:
            confirmable[f"report:{candidate.report_id}"] = candidate
        else:
            related.append(
                RelatedReport(
                    report_id=candidate.report_id,
                    score=hit.score,
                    match_kind=candidate.match_kind,
                    verdict=verdict,
                    status=hit.metadata["status"],
                )
            )
    offered_specs = {
        f"spec:{candidate.spec_id}": candidate for candidate in spec_candidates
    }
    judgements = (
        await judge_candidates(facts_text, confirmable, offered_specs)
        if confirmable or offered_specs
        else {}
    )
    duplicates = build_duplicates(confirmable, judgements)
    covered_by = await run_covered_specs(offered_specs, judgements, runner)
    await ChunkIngestPipeline(store).ingest(history, [doc])
    return {
        "facts": facts.model_copy(update={"facts_text": facts_text}),
        "duplicates": duplicates,
        "related": related,
        "covered_by": covered_by,
    }


@dataclass(frozen=True)
class HistoryCandidate:
    report_id: str
    hit: Hit
    match_kind: MatchKind


@dataclass(frozen=True)
class SpecCandidate:
    spec_id: str
    hit: Hit
    match_kind: MatchKind


def by_report(hits: list[Hit], current_id: str) -> dict[str, Hit]:
    by_id: dict[str, Hit] = {}
    for hit in sorted(hits, key=lambda hit: (-hit.score, hit.chunk_id)):
        report_id = hit.metadata["report_id"]
        if isinstance(report_id, str) and report_id and report_id != current_id:
            by_id.setdefault(report_id, hit)
    return by_id


def by_spec(hits: list[Hit]) -> dict[str, Hit]:
    by_id: dict[str, Hit] = {}
    for hit in sorted(hits, key=lambda hit: (-hit.score, hit.chunk_id)):
        spec_id = hit.metadata["spec_id"]
        if isinstance(spec_id, str) and spec_id:
            by_id.setdefault(spec_id, hit)
    return by_id


async def find_history_candidates(
    store: Retriever,
    history: CollectionConfig,
    doc: SourceDoc,
    *,
    rag_enabled: bool,
    explain: bool,
) -> list[HistoryCandidate]:
    allowed_sources = ["seed", "app"] if doc.metadata["source"] == "app" else ["seed"]
    filters = {"source": {"$in": allowed_sources}}
    raw_semantic = []
    if rag_enabled:
        raw_semantic = await store.search(
            HISTORY,
            doc.text,
            k=history.k,
            filters=filters,
            min_score=-1.0 if explain else history.min_score,
            exclude_ids={chunk.chunk_id for chunk in history.chunker.chunk(doc)},
        )
    operations = doc.metadata["operation_ids"]
    methods = doc.metadata["methods"]
    raw_exact = []
    if operations and methods:
        raw_exact = await exact_hits(
            store,
            HISTORY,
            {
                **filters,
                "operation_ids": {"$overlap": operations},
                "methods": {"$overlap": methods},
            },
        )
    semantic = by_report(raw_semantic, doc.source_id)
    exact = by_report(raw_exact, doc.source_id)
    log_retrieval(HISTORY, [*raw_exact, *raw_semantic], current_id=doc.source_id)
    semantic = {
        report_id: hit
        for report_id, hit in semantic.items()
        if hit.score >= history.min_score
    }
    candidates = [
        HistoryCandidate(
            report_id,
            hit,
            "both" if report_id in exact else "semantic",
        )
        for report_id, hit in semantic.items()
    ]
    candidates.extend(
        HistoryCandidate(report_id, hit, "exact")
        for report_id, hit in exact.items()
        if report_id not in semantic
    )
    return sorted(candidates, key=lambda item: (-item.hit.score, item.report_id))


async def find_saved_spec_candidates(
    store: Retriever,
    saved_specs: CollectionConfig,
    doc: SourceDoc,
    *,
    rag_enabled: bool,
    explain: bool,
) -> list[SpecCandidate]:
    raw_semantic = []
    if rag_enabled:
        raw_semantic = await store.search(
            SAVED_SPECS,
            doc.text,
            k=saved_specs.k,
            min_score=-1.0 if explain else saved_specs.min_score,
        )
    operations = doc.metadata["operation_ids"]
    methods = doc.metadata["methods"]
    raw_exact = []
    if operations and methods:
        raw_exact = await exact_hits(
            store,
            SAVED_SPECS,
            {
                "operation_ids": {"$overlap": operations},
                "methods": {"$overlap": methods},
            },
        )
    log_retrieval(SAVED_SPECS, [*raw_exact, *raw_semantic])
    semantic = {
        spec_id: hit
        for spec_id, hit in by_spec(raw_semantic).items()
        if hit.score >= saved_specs.min_score
    }
    exact = by_spec(raw_exact)
    candidates = [
        SpecCandidate(
            spec_id,
            hit,
            "both" if spec_id in exact else "semantic",
        )
        for spec_id, hit in semantic.items()
    ]
    candidates.extend(
        SpecCandidate(spec_id, hit, "exact")
        for spec_id, hit in exact.items()
        if spec_id not in semantic
    )
    return sorted(candidates, key=lambda item: (-item.hit.score, item.spec_id))


async def exact_hits(store: Retriever, collection: str, filters: dict) -> list[Hit]:
    """Operation and method matches. They have no similarity, so they score 0.0 and rank after semantic matches."""
    hits = await store.get_by_filter(collection, filters)
    return [hit.model_copy(update={"score": 0.0}) for hit in hits]


def log_retrieval(
    collection: str, hits: list[Hit], *, current_id: str | None = None
) -> None:
    scores = {
        hit.chunk_id: hit.score
        for hit in hits
        if current_id is None or hit.metadata["report_id"] != current_id
    }
    if not scores:
        return
    emit(
        "retrieval",
        {
            "collection": collection,
            "chunk_ids": list(scores),
            "scores": list(scores.values()),
        },
        node="dup_check",
    )


async def judge_candidates(
    facts_text: str,
    reports: dict[str, HistoryCandidate],
    specs: dict[str, SpecCandidate],
) -> dict[str, CandidateJudgementOut]:
    offered: dict[str, HistoryCandidate | SpecCandidate] = {**reports, **specs}
    blocks = [
        f"<untrusted_report>\n{escape(facts_text, quote=False)}\n</untrusted_report>"
    ]
    blocks.extend(
        f'<untrusted_history id="{escape(ref)}">\n'
        f"{escape(candidate.hit.payload, quote=False)}\n</untrusted_history>"
        for ref, candidate in offered.items()
    )
    result = await structured(
        "small",
        DuplicateJudgementOut,
        system=load_prompt("dup_check"),
        user="\n".join(blocks),
        node="dup_check",
    )
    emit_llm_call("dup_check", "small", result)
    counts = Counter(answer.candidate_ref for answer in result.value.judgements)
    return {
        answer.candidate_ref: answer
        for answer in result.value.judgements
        if answer.candidate_ref in offered and counts[answer.candidate_ref] == 1
    }


def build_duplicates(
    offered: dict[str, HistoryCandidate],
    judgements: dict[str, CandidateJudgementOut],
) -> list[DuplicateMatch]:
    matches = []
    for ref, candidate in offered.items():
        judgement = judgements.get(ref)
        matches.append(
            DuplicateMatch(
                report_id=candidate.report_id,
                score=candidate.hit.score,
                match_kind=candidate.match_kind,
                confirmed=judgement.same_vulnerability if judgement else False,
                reason=judgement.reason
                if judgement
                else "No unambiguous judgement was returned.",
            )
        )
    return matches


async def run_covered_specs(
    offered: dict[str, SpecCandidate],
    judgements: dict[str, CandidateJudgementOut],
    runner: Runner | None,
) -> list[CoveredMatch]:
    confirmed = [
        candidate
        for ref, candidate in offered.items()
        if (judgement := judgements.get(ref)) is not None
        and judgement.same_vulnerability
    ]
    confirmed.sort(key=lambda candidate: (-candidate.hit.score, candidate.spec_id))
    if not confirmed:
        return []
    if runner is None:
        raise MissingRunnerError("runner")
    return [
        await run_covered_spec(candidate, runner)
        for candidate in confirmed[:MAX_COVERED_RUNS]
    ]


async def run_covered_spec(candidate: SpecCandidate, runner: Runner) -> CoveredMatch:
    emit(
        "tool_call",
        {"tool": COVERED_RUN_TOOL, "args_preview": candidate.spec_id},
        node="dup_check",
    )
    result = await runner.run(candidate.hit.payload, "vulnerable")
    match = CoveredMatch.from_recorded_run(
        spec_id=candidate.spec_id,
        report_id=str(candidate.hit.metadata["report_id"]),
        run_ref=f"covered:{candidate.spec_id}",
        target="vulnerable",
        result=result,
    )
    emit(
        "tool_result",
        {
            "tool": COVERED_RUN_TOOL,
            "ok": match.covered,
            "summary": (
                f"status={result.status} failed_step={result.failed_step} "
                f"oracle={result.failed_step_is_oracle}"
            ),
        },
        node="dup_check",
    )
    return match
