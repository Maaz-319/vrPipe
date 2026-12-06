from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from math import isfinite
from typing import Protocol

from app.rag.filters import parse_filters, validate_column_value
from app.rag.types import CollectionConfig, Hit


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


class FixedDataRetriever:
    """Use fixed similarities and untrusted payloads without a database or embedder."""

    def __init__(
        self,
        collections: Mapping[str, CollectionConfig],
        hits: Mapping[str, Sequence[Hit]],
    ) -> None:
        self._collections = dict(collections)
        self._hits = {
            collection: [hit.model_copy(deep=True) for hit in entries]
            for collection, entries in hits.items()
        }
        for collection, entries in self._hits.items():
            fields = self._collections[collection].required_metadata
            for hit in entries:
                if not isfinite(hit.score):
                    raise ValueError(f"{hit.chunk_id}: non-finite similarity score")
                for field in fields:
                    if field not in hit.metadata:
                        raise ValueError(
                            f"{hit.chunk_id}: missing metadata field {field!r}"
                        )
                    validate_column_value(field, hit.metadata[field])

    async def search(
        self,
        collection: str,
        query: str,
        *,
        k: int | None = None,
        filters: dict | None = None,
        min_score: float | None = None,
        exclude_ids: AbstractSet[str] = frozenset(),
    ) -> list[Hit]:
        config = self._collections[collection]
        limit = config.k if k is None else k
        if limit < 0:
            raise ValueError("k must be nonnegative")
        threshold = config.min_score if min_score is None else min_score
        if not isfinite(threshold):
            raise ValueError("min_score must be finite")
        matches = self._matching(collection, filters or {})
        ranked = sorted(matches, key=lambda hit: (-hit.score, hit.chunk_id))
        return [
            hit.model_copy(deep=True)
            for hit in ranked
            if hit.score >= threshold and hit.chunk_id not in exclude_ids
        ][:limit]

    async def get_by_filter(self, collection: str, filters: dict) -> list[Hit]:
        return [
            hit.model_copy(update={"score": 1.0}, deep=True)
            for hit in self._matching(collection, filters, allow_overlap=True)
        ]

    def _matching(
        self, collection: str, filters: dict, *, allow_overlap: bool = False
    ) -> list[Hit]:
        conditions = parse_filters(
            filters,
            self._collections[collection].required_metadata,
            allow_overlap=allow_overlap,
        )
        return [
            hit
            for hit in sorted(
                self._hits.get(collection, []), key=lambda hit: hit.chunk_id
            )
            if all(condition.matches(hit.metadata) for condition in conditions)
        ]
