from collections.abc import Iterable
from typing import TypedDict

from app.agent.schemas.domain import EndpointMapping, ReportFacts
from app.agent.schemas.enums import ReportSource, Status, Verdict
from app.rag.pipeline import ChunkIngestPipeline
from app.rag.runtime import RagStore
from app.rag.types import HISTORY, SourceDoc


class HistoryChanges(TypedDict, total=False):
    verdict: Verdict | None
    status: Status


def history_doc(
    report_id: str,
    source: ReportSource,
    facts_text: str,
    facts: ReportFacts,
    mappings: Iterable[EndpointMapping],
    *,
    verdict: Verdict | None = None,
    status: Status = "processing",
) -> SourceDoc:
    """One `history` document per report (technical_plan §3.2). Only mapped operations with a matching method count."""
    mappings = list(mappings)
    operation_ids = [
        mapping.operation_id
        for mapping in mappings
        if mapping.operation_id is not None and mapping.method_matches
    ]
    methods = [
        mapping.claimed_method
        for mapping in mappings
        if mapping.claimed_method is not None
    ]
    return SourceDoc(
        source_id=report_id,
        text=facts_text,
        metadata={
            "report_id": report_id,
            "source": source,
            "vuln_class": facts.vuln_class,
            "operation_ids": list(dict.fromkeys(operation_ids)),
            "methods": list(dict.fromkeys(methods)),
            "verdict": verdict,
            "status": status,
        },
    )


async def update_history(
    store: RagStore, report_id: str, changes: HistoryChanges
) -> bool:
    """Change a report's history metadata without re-embedding. Returns False if the report has no history row."""
    hits = await store.get_by_filter(HISTORY, {"report_id": report_id})
    if not hits:
        return False
    [hit] = hits
    doc = SourceDoc(
        source_id=report_id,
        text=hit.payload,
        metadata={**hit.metadata, **changes},
    )
    await ChunkIngestPipeline(store).ingest(store.collections[HISTORY], [doc])
    return True
