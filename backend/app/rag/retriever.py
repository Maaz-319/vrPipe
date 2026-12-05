from collections.abc import Set as AbstractSet
from typing import Protocol

from app.rag.types import Hit


class Retriever(Protocol):
    async def search(
        self,
        collection: str,
        query: str,
        *,
        k: int | None = None,
        filters: dict | None = None,
        min_score: float | None = None,
        exclude_ids: AbstractSet[str] = frozenset(),
    ) -> list[Hit]: ...

    async def get_by_filter(self, collection: str, filters: dict) -> list[Hit]: ...
