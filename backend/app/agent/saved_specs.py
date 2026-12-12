from dataclasses import dataclass

import yaml
from langchain_core.runnables import RunnableConfig

from app.agent.routing import MissingStateError
from app.agent.schemas.enums import CONFIRMED_VERDICTS
from app.agent.state import VrState
from app.db import repo
from app.db.models import SavedSpec
from app.db.runtime import session_maker_from
from app.rag.facts_text import format_facts_text
from app.rag.history import operation_metadata
from app.rag.pipeline import ChunkIngestPipeline
from app.rag.runtime import store_from
from app.rag.saved_specs import saved_spec_doc
from app.rag.types import SAVED_SPECS, SourceDoc


@dataclass(frozen=True)
class ApprovedSpec:
    row: SavedSpec
    doc: SourceDoc


def with_spec_id(spec_yaml: str, spec_id: str) -> tuple[str, str]:
    """Set the spec's `id` and return the new YAML with the spec's `name`."""
    spec = yaml.safe_load(spec_yaml)
    if not isinstance(spec, dict) or not isinstance(spec.get("name"), str):
        raise TypeError("the final attempt's spec is not a mapping with a name")
    spec["id"] = spec_id
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), spec["name"]


def approved_spec(state: VrState) -> ApprovedSpec | None:
    """The spec to save after an approval: the final attempt of a Confirmed report, under the report's ID (technical_plan §15.7)."""
    verdict = state.get("verdict")
    if verdict is None:
        raise MissingStateError("verdict")
    if verdict.value not in CONFIRMED_VERDICTS:
        return None
    report_id = state.get("report_id")
    facts = state.get("facts")
    screening = state.get("screening")
    repro = state.get("repro")
    decision = state.get("decision")
    if report_id is None:
        raise MissingStateError("report_id")
    if facts is None:
        raise MissingStateError("facts")
    if screening is None:
        raise MissingStateError("screening")
    if repro is None:
        raise MissingStateError("repro")
    if decision is None:
        raise MissingStateError("decision")
    attempt = next(
        (
            a
            for a in state.get("attempts", [])
            if a.attempt_no == repro.final_attempt_no
        ),
        None,
    )
    if attempt is None:
        raise MissingStateError(f"attempt {repro.final_attempt_no}")
    spec_yaml, spec_name = with_spec_id(attempt.yaml, report_id)
    operations = operation_metadata(facts, screening.mappings)
    facts_text = facts.facts_text or format_facts_text(facts, screening.mappings)
    row = SavedSpec(
        id=report_id,
        report_id=report_id,
        vuln_class=operations["vuln_class"],
        operation_ids=operations["operation_ids"],
        methods=operations["methods"],
        yaml=spec_yaml,
        approved_at=decision.decided_at,
    )
    doc = saved_spec_doc(
        report_id, report_id, facts_text, spec_name, spec_yaml, operations
    )
    return ApprovedSpec(row, doc)


async def save_approved_spec(state: VrState, config: RunnableConfig) -> None:
    """Save and index a Confirmed report's spec after an approval. Does nothing for other verdicts. Safe to re-run."""
    spec = approved_spec(state)
    if spec is None:
        return
    store = store_from(config)
    async with session_maker_from(config)() as session:
        await repo.upsert_saved_spec(session, spec.row)
        await session.commit()
    await ChunkIngestPipeline(store).ingest(store.collections[SAVED_SPECS], [spec.doc])
