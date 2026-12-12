import re
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from math import isfinite
from typing import Any

from langchain_postgres import Column as VectorColumn
from langchain_postgres import PGEngine, PGVectorStore
from sqlalchemy import JSON, Column, Integer, MetaData, Table, Text, false, or_, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.rag.embeddings import EMBEDDING_DIMENSIONS, NamedEmbeddings, cosine_vector
from app.rag.filters import (
    ARRAY_FIELDS,
    LINE_FIELDS,
    MetadataFilter,
    json_values_equal,
    parse_filters,
    validate_column_value,
)
from app.rag.pipeline import IngestStats, requires_embedding
from app.rag.types import Chunk, CollectionConfig, Hit, embedding_content_hash

INTERNAL_FIELDS = ("payload", "content_hash", "embedding_model")
RESERVED_FIELDS = {
    *INTERNAL_FIELDS,
    "langchain_id",
    "content",
    "embedding",
    "langchain_metadata",
}
IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]{0,62}")


def _column_type(field: str) -> tuple[str, Any]:
    if field in ARRAY_FIELDS:
        return "TEXT[]", ARRAY(Text)
    if field in LINE_FIELDS:
        return "INTEGER", Integer
    return "TEXT", Text


def _library_filters(conditions: list[MetadataFilter]) -> list[dict]:
    filters: list[dict] = []
    for condition in conditions:
        field, operator, value = condition.field, condition.operator, condition.value
        if operator == "$eq":
            filters.append(
                {field: {"$exists": False}} if value is None else {field: value}
            )
        else:
            values = [item for item in value if item is not None]
            if None not in value:
                filters.append({field: {"$in": values}})
            elif values:
                filters.append(
                    {"$or": [{field: {"$in": values}}, {field: {"$exists": False}}]}
                )
            else:
                filters.append({field: {"$exists": False}})
    return filters


def _hit(chunk_id: str, metadata: dict[str, Any], score: float = 1.0) -> Hit:
    return Hit(
        chunk_id=chunk_id,
        payload=metadata["payload"],
        metadata={
            key: value for key, value in metadata.items() if key not in INTERNAL_FIELDS
        },
        score=score,
    )


def _empty_membership(conditions: list[MetadataFilter]) -> bool:
    return any(
        condition.operator == "$in" and not condition.value for condition in conditions
    )


class PostgresVectorStore:
    """Use PGVectorStore for persistence and retrieval with two SQLAlchemy extensions."""

    def __init__(
        self,
        engine: AsyncEngine,
        collections: Mapping[str, CollectionConfig],
        embeddings: NamedEmbeddings,
        embedding_model: str,
        *,
        schema: str | None = None,
    ) -> None:
        self._engine = engine
        self._pg_engine = PGEngine.from_engine(engine)
        self._collections = dict(collections)
        self._embeddings = embeddings
        self._model = embedding_model
        self._schema = schema or "public"
        self._stores: dict[str, PGVectorStore] = {}
        self._tables: dict[str, Table] = {}
        self._require_model_identity()
        if not IDENTIFIER.fullmatch(self._schema):
            raise ValueError(f"Invalid RAG schema {self._schema!r}")

        metadata = MetaData(schema=self._schema)
        reserved_words = engine.dialect.identifier_preparer.reserved_words
        for name, config in self._collections.items():
            table_name = f"rag_{name}"
            if name != config.name or not IDENTIFIER.fullmatch(table_name):
                raise ValueError(f"Invalid collection key {name!r} for {config.name!r}")
            for field in config.required_metadata:
                if (
                    not IDENTIFIER.fullmatch(field)
                    or field in RESERVED_FIELDS
                    or field in reserved_words
                ):
                    raise ValueError(f"Unsupported metadata column {field!r}")
            self._tables[name] = Table(
                table_name,
                metadata,
                Column("langchain_id", Text, primary_key=True),
                Column("langchain_metadata", JSON),
                *(Column(field, Text, nullable=False) for field in INTERNAL_FIELDS),
                *(
                    Column(field, _column_type(field)[1])
                    for field in sorted(config.required_metadata)
                ),
            )

    @property
    def collections(self) -> Mapping[str, CollectionConfig]:
        return self._collections

    def _require_model_identity(self) -> None:
        if self._embeddings.model_name != self._model:
            raise ValueError(
                f"Embedder declares {self._embeddings.model_name!r}, expected {self._model!r}"
            )

    async def initialize(self) -> None:
        """Create and open one PGVectorStore table per configured collection."""
        for name, config in self._collections.items():
            table_name = self._tables[name].name
            fields = sorted(config.required_metadata)
            try:
                await self._pg_engine.ainit_vectorstore_table(
                    table_name,
                    EMBEDDING_DIMENSIONS,
                    schema_name=self._schema,
                    id_column=VectorColumn("langchain_id", "TEXT", nullable=False),
                    metadata_columns=[
                        *(
                            VectorColumn(field, "TEXT", nullable=False)
                            for field in INTERNAL_FIELDS
                        ),
                        *(
                            VectorColumn(field, _column_type(field)[0])
                            for field in fields
                        ),
                    ],
                )
            except ProgrammingError as error:
                if getattr(error.orig, "sqlstate", None) != "42P07":
                    raise
            self._stores[name] = await PGVectorStore.create(
                self._pg_engine,
                self._embeddings,
                table_name,
                schema_name=self._schema,
                metadata_columns=[*INTERNAL_FIELDS, *fields],
            )

    async def mismatched_collections(self) -> list[str]:
        if self._embeddings.model_name != self._model:
            return list(self._collections)
        stale: list[str] = []
        for name in self._collections:
            mismatch = await self._stores[name].aget(
                where={"embedding_model": {"$ne": self._model}}, limit=1, include=[]
            )
            if mismatch["ids"]:
                stale.append(name)
        return stale

    async def apply_chunks(
        self, collection: str, chunks: list[Chunk], *, prune: bool
    ) -> IngestStats:
        """Apply a rerunnable batch. Upserts and pruning commit separately."""
        self._require_model_identity()
        fields = self._collections[collection].required_metadata
        store = self._stores[collection]
        incoming = {chunk.chunk_id: chunk for chunk in chunks}
        if len(incoming) != len(chunks):
            raise ValueError("Duplicate chunk IDs")
        for chunk in chunks:
            self._validate_chunk(collection, chunk, fields)
        changes: IngestStats = {"added": 0, "updated": 0, "unchanged": 0, "deleted": 0}
        if not incoming and not prune:
            return changes

        current = await store.aget(
            ids=None if prune else list(incoming),
            include=["metadatas"],
        )
        existing = dict(zip(current["ids"], current["metadatas"], strict=True))
        to_embed: list[Chunk] = []
        metadata_updates: list[Chunk] = []
        for chunk in chunks:
            old = existing.get(chunk.chunk_id, {})
            if requires_embedding(
                chunk,
                stored_hash=old.get("content_hash"),
                stored_model=old.get("embedding_model"),
                embedding_model=self._model,
            ):
                to_embed.append(chunk)
                changes["updated" if old else "added"] += 1
            elif not json_values_equal(self._stored_metadata(chunk), old):
                metadata_updates.append(chunk)
                changes["updated"] += 1
            else:
                changes["unchanged"] += 1

        if to_embed:
            texts = [chunk.text for chunk in to_embed]
            vectors = [
                cosine_vector(vector)
                for vector in await self._embeddings.aembed_documents(texts)
            ]
            if len(vectors) != len(texts):
                raise ValueError("Expected one embedding per chunk")
            self._require_model_identity()
            await store.aadd_embeddings(
                texts,
                vectors,
                metadatas=[self._stored_metadata(chunk) for chunk in to_embed],
                ids=[chunk.chunk_id for chunk in to_embed],
            )
        if metadata_updates:
            await self._update_metadata(collection, fields, metadata_updates)
        if prune:
            missing = sorted(existing.keys() - incoming.keys())
            if missing:
                await store.adelete(ids=missing)
                changes["deleted"] = len(missing)
        return changes

    def _validate_chunk(self, collection: str, chunk: Chunk, fields: set[str]) -> None:
        if chunk.collection != collection:
            raise ValueError(f"{chunk.chunk_id}: wrong collection")
        if chunk.content_hash != embedding_content_hash(chunk.text, self._model):
            raise ValueError(
                f"{chunk.chunk_id}: content hash does not match the configured model and text"
            )
        if chunk.metadata.keys() & RESERVED_FIELDS:
            raise ValueError(f"{chunk.chunk_id}: reserved metadata field")
        for field in fields:
            if field not in chunk.metadata:
                raise ValueError(f"{chunk.chunk_id}: missing metadata field {field!r}")
            validate_column_value(field, chunk.metadata[field])

    def _stored_metadata(self, chunk: Chunk) -> dict[str, Any]:
        return chunk.metadata | {
            "payload": chunk.payload,
            "content_hash": chunk.content_hash,
            "embedding_model": self._model,
        }

    async def _update_metadata(
        self, collection: str, fields: set[str], chunks: list[Chunk]
    ) -> None:
        table = self._tables[collection]
        async with self._engine.begin() as connection:
            for chunk in chunks:
                result = await connection.execute(
                    table.update()
                    .where(
                        table.c.langchain_id == chunk.chunk_id,
                        table.c.content_hash == chunk.content_hash,
                        table.c.embedding_model == self._model,
                    )
                    .values(
                        payload=chunk.payload,
                        langchain_metadata={
                            key: value
                            for key, value in chunk.metadata.items()
                            if key not in fields
                        },
                        **{field: chunk.metadata[field] for field in fields},
                    )
                )
                if result.rowcount != 1:
                    raise ValueError(
                        f"{chunk.chunk_id}: content changed during metadata update; retry ingestion"
                    )

    async def load_embedder(self) -> None:
        """Load the embedding model now, so a failed download stops before any delete."""
        await self._embeddings.aembed_query("load")

    async def clear(self, collection: str) -> int:
        """Delete every row of a collection and return how many were removed."""
        store = self._stores[collection]
        current = await store.aget(include=[])
        if current["ids"]:
            await store.adelete(ids=current["ids"])
        return len(current["ids"])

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
        threshold = config.min_score if min_score is None else min_score
        if limit < 0:
            raise ValueError("k must be nonnegative")
        if not isfinite(threshold):
            raise ValueError("min_score must be finite")
        conditions = parse_filters(filters or {}, config.required_metadata)
        if not limit or _empty_membership(conditions):
            return []
        library_filters = [
            {"embedding_model": self._model},
            *_library_filters(conditions),
        ]
        if exclude_ids:
            library_filters.append({"langchain_id": {"$nin": sorted(exclude_ids)}})

        self._require_model_identity()
        vector = cosine_vector(await self._embeddings.aembed_query(query))
        self._require_model_identity()
        results = await self._stores[
            collection
        ].asimilarity_search_with_score_by_vector(
            vector,
            k=limit,
            filter={"$and": library_filters},
        )
        hits: list[Hit] = []
        for document, distance in results:
            score = 1.0 - distance
            if not isfinite(score):
                raise ValueError(f"{document.id}: non-finite cosine score")
            if score >= threshold and document.id is not None:
                hits.append(_hit(document.id, document.metadata, score))
        return sorted(hits, key=lambda hit: (-hit.score, hit.chunk_id))

    async def get_by_filter(self, collection: str, filters: dict) -> list[Hit]:
        conditions = parse_filters(
            filters, self._collections[collection].required_metadata, allow_overlap=True
        )
        if _empty_membership(conditions):
            return []
        if any(condition.operator == "$overlap" for condition in conditions):
            return await self._get_by_overlap(collection, conditions)
        library_filters = _library_filters(conditions)
        result = await self._stores[collection].aget(
            where={"$and": library_filters} if library_filters else None,
            include=["metadatas"],
        )
        return sorted(
            (
                _hit(chunk_id, metadata)
                for chunk_id, metadata in zip(
                    result["ids"], result["metadatas"], strict=True
                )
            ),
            key=lambda hit: hit.chunk_id,
        )

    async def _get_by_overlap(
        self, collection: str, conditions: list[MetadataFilter]
    ) -> list[Hit]:
        table = self._tables[collection]
        fields = sorted(self._collections[collection].required_metadata)
        predicates = []
        for condition in conditions:
            column = table.c[condition.field]
            if condition.operator == "$overlap":
                predicates.append(column.overlap(condition.value))
            else:
                values = (
                    condition.value
                    if condition.operator == "$in"
                    else [condition.value]
                )
                predicates.append(
                    or_(
                        false(),
                        *(
                            column.is_(None) if value is None else column == value
                            for value in values
                        ),
                    )
                )
        statement = (
            select(
                table.c.langchain_id,
                table.c.payload,
                table.c.langchain_metadata,
                *(table.c[field] for field in fields),
            )
            .where(*predicates)
            .order_by(table.c.langchain_id)
        )
        async with self._engine.connect() as connection:
            rows = (await connection.execute(statement)).mappings()
            return [
                _hit(
                    row["langchain_id"],
                    (row["langchain_metadata"] or {})
                    | {
                        "payload": row["payload"],
                        **{field: row[field] for field in fields},
                    },
                )
                for row in rows
            ]
