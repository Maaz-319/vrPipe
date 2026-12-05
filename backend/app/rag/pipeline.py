from collections.abc import Iterable
from typing import Protocol, TypedDict

from app.rag.types import CollectionConfig, SourceDoc


class IngestStats(TypedDict):
    added: int
    updated: int
    unchanged: int
    deleted: int


class IngestPipeline(Protocol):
    async def ingest(
        self, cfg: CollectionConfig, docs: Iterable[SourceDoc] | None = None
    ) -> IngestStats: ...
