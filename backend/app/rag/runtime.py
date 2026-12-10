from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from langchain_core.runnables import RunnableConfig
from sqlalchemy.ext.asyncio import AsyncEngine

from app.agent.openapi_index import OPENAPI_FILE, handler_location, load_operations
from app.config import settings
from app.rag.collections import collection_configs
from app.rag.embeddings import FastEmbedEmbeddings
from app.rag.loaders import FileLoader
from app.rag.pipeline import ChunkWriter
from app.rag.retriever import Retriever
from app.rag.stores import PostgresVectorStore
from app.rag.types import CollectionConfig, SourceDoc

SPEC_YAML_KEY = "spec_yaml"
STORE_CONFIG_KEY = "rag_store"


class RagStore(Retriever, ChunkWriter, Protocol):
    """What graph nodes and tools need from the vector store: search, upsert and its collection configs."""

    @property
    def collections(self) -> Mapping[str, CollectionConfig]: ...


class MissingStoreError(KeyError):
    """The graph ran without a RAG store in `config["configurable"]`."""


def store_from(config: RunnableConfig) -> RagStore:
    """The vector store a node or tool must use for retrieval and history upserts."""
    store = config.get("configurable", {}).get(STORE_CONFIG_KEY)
    if store is None:
        raise MissingStoreError(STORE_CONFIG_KEY)
    return store


def saved_spec_yaml(doc: SourceDoc) -> str:
    """Payload of a saved spec: the YAML that callers put in `metadata["spec_yaml"]`."""
    return doc.metadata[SPEC_YAML_KEY]


def code_operation_ids(vampi_dir: Path) -> dict[tuple[str, str], str]:
    """Map VAmPI handler `(file, qualname)` pairs to their OpenAPI operation IDs."""
    return {
        handler_location(operation.operation_id): operation.operation_id
        for operation in load_operations(vampi_dir / OPENAPI_FILE)
    }


def rag_collections(
    operation_ids: Mapping[tuple[str, str], str] | None = None,
) -> dict[str, CollectionConfig]:
    """Configs for all four collections. Pass `operation_ids` when indexing code."""
    return collection_configs(
        settings.EMBEDDING_MODEL,
        playbook_loader=FileLoader(Path(settings.KNOWLEDGE_DIR) / "playbook", "*.md"),
        code_loader=FileLoader(Path(settings.VAMPI_DIR), "**/*.py"),
        saved_spec_payload=saved_spec_yaml,
        operation_ids=operation_ids or {},
    )


def build_store(
    engine: AsyncEngine, collections: Mapping[str, CollectionConfig]
) -> PostgresVectorStore:
    """Build the app's vector store with the configured FastEmbed model."""
    return PostgresVectorStore(
        engine, collections, FastEmbedEmbeddings(), settings.EMBEDDING_MODEL
    )
