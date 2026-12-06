from collections.abc import Iterable
from typing import Protocol, TypedDict

from app.rag.types import Chunk, CollectionConfig, SourceDoc


class IngestStats(TypedDict):
    added: int
    updated: int
    unchanged: int
    deleted: int


def requires_embedding(
    chunk: Chunk,
    *,
    stored_hash: str | None,
    stored_model: str | None,
    embedding_model: str,
) -> bool:
    return stored_hash != chunk.content_hash or stored_model != embedding_model


class IngestPipeline(Protocol):
    async def ingest(
        self, cfg: CollectionConfig, docs: Iterable[SourceDoc] | None = None
    ) -> IngestStats: ...


class ChunkWriter(Protocol):
    async def apply_chunks(
        self, collection: str, chunks: list[Chunk], *, prune: bool
    ) -> IngestStats: ...


class ChunkIngestPipeline:
    def __init__(self, writer: ChunkWriter) -> None:
        self._writer = writer

    async def ingest(
        self, cfg: CollectionConfig, docs: Iterable[SourceDoc] | None = None
    ) -> IngestStats:
        prune = docs is None and cfg.prune_missing
        if docs is None:
            if cfg.loader is None:
                raise ValueError(f"Collection {cfg.name!r} requires explicit documents")
            docs = cfg.loader.load()

        chunks: dict[str, Chunk] = {}
        for doc in docs:
            for chunk in cfg.chunker.chunk(doc):
                missing = cfg.required_metadata - chunk.metadata.keys()
                if missing:
                    raise ValueError(
                        f"{chunk.chunk_id}: missing metadata {sorted(missing)}"
                    )
                if chunk.collection != cfg.name or chunk.chunk_id in chunks:
                    raise ValueError(
                        f"{chunk.chunk_id}: wrong collection or duplicate chunk ID"
                    )
                chunks[chunk.chunk_id] = chunk
        return await self._writer.apply_chunks(
            cfg.name, list(chunks.values()), prune=prune
        )
