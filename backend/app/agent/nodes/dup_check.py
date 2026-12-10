from langchain_core.runnables import RunnableConfig

from app.agent.state import VrState
from app.rag.facts_text import format_facts_text
from app.rag.history import history_doc
from app.rag.pipeline import ChunkIngestPipeline, ChunkWriter
from app.rag.runtime import store_from
from app.rag.types import HISTORY, CollectionConfig


class MissingDupCheckInput(KeyError):
    """The dup_check node ran before the state it reads was written."""


async def dup_check(state: VrState, config: RunnableConfig) -> VrState:
    """Stub until P2: no duplicates, related reports or covering specs. Upserts the report into history."""
    store = store_from(config)
    return await run_dup_check(state, store, store.collections[HISTORY])


async def run_dup_check(
    state: VrState, writer: ChunkWriter, history: CollectionConfig
) -> VrState:
    """Fill `facts_text` and upsert the report into history after the (empty) search, so it never matches itself."""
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
    await ChunkIngestPipeline(writer).ingest(history, [doc])
    return {
        "facts": facts.model_copy(update={"facts_text": facts_text}),
        "duplicates": [],
        "related": [],
        "covered_by": [],
    }
