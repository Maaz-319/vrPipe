import json
from pathlib import Path
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.agent.code_locate import code_files, with_ast_lines, without_unknown_chunks
from app.agent.cvss import assess
from app.agent.events import emit_llm_call
from app.agent.llm import structured
from app.agent.prompt_loader import load_prompt
from app.agent.schemas.domain import (
    CodeLocation,
    ReportFacts,
    Screening,
    SpecAttempt,
)
from app.agent.schemas.llm import CodeLocateNoRagOut, CodeLocateOut, CvssOut
from app.agent.schemas.runner import TargetRun
from app.agent.state import VrState
from app.agent.tools.exploitspec import step_response_excerpt
from app.agent.verdict import final_attempt
from app.config import settings
from app.rag.runtime import RagStore, store_from
from app.rag.types import CODE, Hit

MAX_QUERY_SOURCE_CHARS = 2000


class MissingCvssInput(KeyError):
    """The cvss node ran before intake wrote the facts."""


class MissingCodeLocateInput(KeyError):
    """The code_locate node ran before intake or screening wrote their results."""


async def triage_fanout(state: VrState) -> VrState:
    """Fan-out point for cvss and code_locate. Writes nothing."""
    return {}


async def cvss(state: VrState) -> VrState:
    """Score a reproduced report: the large tier picks the metrics, `cvss` computes the score (§6.6)."""
    facts = state.get("facts")
    if facts is None:
        raise MissingCvssInput("facts")
    attempt = final_attempt(state)
    result = await structured(
        "large",
        CvssOut,
        system=load_prompt("cvss"),
        user=build_cvss_message(
            facts, observed_evidence(attempt), oracle_response(attempt)
        ),
        node="cvss",
    )
    emit_llm_call("cvss", "large", result)
    return {"cvss": assess(result.value, claimed_severity=facts.claimed_severity)}


async def code_locate(state: VrState, config: RunnableConfig) -> VrState:
    """Point at the VAmPI code at fault: the code index when RAG is on, the file list when it is off (§6.7)."""
    facts = state.get("facts")
    screening = state.get("screening")
    if facts is None:
        raise MissingCodeLocateInput("facts")
    if screening is None:
        raise MissingCodeLocateInput("screening")
    operations = mapped_operations(screening)
    if state.get("rag_enabled", False):
        found = await locate_with_code(store_from(config), facts, operations)
    else:
        found = await locate_without_code(facts, operations)
    return {"code_locations": found}


def mapped_operations(screening: Screening) -> list[dict[str, Any]]:
    """The operations screening mapped, without repeats, as the prompt lists them."""
    listed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for mapping in screening.mappings:
        operation_id = mapping.operation_id
        if operation_id is None or operation_id in seen:
            continue
        seen.add(operation_id)
        listed.append(
            {
                "operation_id": operation_id,
                "method": mapping.claimed_method,
                "path": mapping.claimed_path,
            }
        )
    return listed


async def locate_with_code(
    store: RagStore, facts: ReportFacts, operations: list[dict[str, Any]]
) -> list[CodeLocation]:
    """The handler chunks for the mapped operations plus related search hits, ranked by the small tier."""
    candidates: dict[str, Hit] = {}
    handlers: list[Hit] = []
    for operation in operations:
        operation_id = operation["operation_id"]
        for hit in await store.get_by_filter(CODE, {"operation_id": operation_id}):
            handlers.append(hit)
            candidates[hit.chunk_id] = hit
    query = facts.facts_text or facts.claimed_impact
    if handlers:
        query = f"{query}\n\n{handlers[0].payload[:MAX_QUERY_SOURCE_CHARS]}"
    related = await store.search(
        CODE,
        query,
        k=store.collections[CODE].k,
        exclude_ids=set(candidates),
    )
    for hit in related:
        candidates[hit.chunk_id] = hit
    if not candidates:
        return []
    result = await structured(
        "small",
        CodeLocateOut,
        system=load_prompt("code_locate"),
        user=build_code_message(facts, operations, list(candidates.values())),
        node="code_locate",
    )
    emit_llm_call("code_locate", "small", result)
    return without_unknown_chunks(result.value.locations, candidates)


async def locate_without_code(
    facts: ReportFacts, operations: list[dict[str, Any]]
) -> list[CodeLocation]:
    """The file list only, then an AST lookup for the lines of the functions the model names."""
    root = Path(settings.VAMPI_DIR)
    files = code_files(root)
    if not files:
        return []
    result = await structured(
        "small",
        CodeLocateNoRagOut,
        system=load_prompt("code_locate"),
        user=build_file_message(facts, operations, files),
        node="code_locate",
    )
    emit_llm_call("code_locate", "small", result)
    return with_ast_lines(result.value.locations, root, set(files))


def build_code_message(
    facts: ReportFacts, operations: list[dict[str, Any]], candidates: list[Hit]
) -> str:
    """The human message with the operations, the code chunks and their ids, and the facts."""
    chunks = [
        {
            "chunk_id": hit.chunk_id,
            "file": hit.metadata.get("file"),
            "function": hit.metadata.get("qualname"),
            "kind": hit.metadata.get("kind"),
            "start_line": hit.metadata.get("start_line"),
            "end_line": hit.metadata.get("end_line"),
            "source": hit.payload,
        }
        for hit in candidates
    ]
    return _code_message(
        facts, operations, f"<code_chunks>{json.dumps(chunks)}</code_chunks>"
    )


def build_file_message(
    facts: ReportFacts, operations: list[dict[str, Any]], files: list[str]
) -> str:
    """The human message with the file list instead of chunks, for RAG off."""
    return _code_message(
        facts, operations, f"<file_list>{json.dumps(files)}</file_list>"
    )


def _code_message(
    facts: ReportFacts, operations: list[dict[str, Any]], block: str
) -> str:
    return (
        f"<operations>{json.dumps(operations)}</operations>\n"
        f"{block}\n"
        f"<report_facts>{facts.model_dump_json()}</report_facts>"
    )


def baseline_run(attempt: SpecAttempt | None) -> TargetRun | None:
    """The run on the vulnerable target, if the attempt was calibrated."""
    if attempt is None or attempt.calibrate is None:
        return None
    return next(
        (run for run in attempt.calibrate.runs if run.target == "vulnerable"), None
    )


def observed_evidence(attempt: SpecAttempt | None) -> dict[str, Any]:
    """What the run showed on the vulnerable target: the failed oracle step and its request."""
    baseline = baseline_run(attempt)
    if attempt is None or attempt.calibrate is None or baseline is None:
        return {}
    failed = next(
        (step for step in baseline.steps if step.index == baseline.failed_step), None
    )
    seq = (
        baseline.exchange_seqs[baseline.failed_step]
        if baseline.failed_step is not None
        and baseline.failed_step < len(baseline.exchange_seqs)
        else None
    )
    exchange = next(
        (item for item in attempt.calibrate.exchanges if item.seq == seq), None
    )
    return {
        "baseline_status": baseline.status,
        "failed_step": None
        if failed is None
        else {
            "name": failed.name,
            "is_oracle": failed.is_oracle,
            "failed_assertions": failed.failed_assertions,
        },
        "oracle_request": None
        if exchange is None
        else {
            "method": exchange.method,
            "path": exchange.path,
            "status": exchange.status,
        },
    }


def oracle_response(attempt: SpecAttempt | None) -> str | None:
    """The oracle step's response body on the vulnerable target, wrapped as untrusted."""
    baseline = baseline_run(attempt)
    if attempt is None or attempt.calibrate is None or baseline is None:
        return None
    if baseline.failed_step is None:
        return None
    return step_response_excerpt(attempt.calibrate, baseline, baseline.failed_step)


def build_cvss_message(
    facts: ReportFacts, evidence: dict[str, Any], response: str | None
) -> str:
    """The human message: the facts without the claimed severity, the observed evidence and the oracle response."""
    scored = facts.model_dump(mode="json")
    scored.pop("claimed_severity", None)
    scored.pop("claimed_cvss_vector", None)
    return (
        f"<report_facts>{json.dumps(scored)}</report_facts>\n"
        f"<observed_evidence>{json.dumps(evidence)}</observed_evidence>"
        + ("" if response is None else f"\n{response}")
    )
