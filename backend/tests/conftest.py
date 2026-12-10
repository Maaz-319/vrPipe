from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from pathlib import Path

import pytest
from langchain_core.language_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.agent.nodes import reproduction
from app.rag.collections import collection_configs
from app.rag.loaders import FileLoader
from app.rag.pipeline import IngestStats
from app.rag.types import Chunk, CollectionConfig, Hit

SYNTHETIC_MODEL = "synthetic"


def synthetic_collections() -> dict[str, CollectionConfig]:
    """The four collection configs, embedded with the synthetic test model."""
    return collection_configs(
        SYNTHETIC_MODEL,
        playbook_loader=FileLoader(Path("unused"), "*.md"),
        code_loader=FileLoader(Path("unused"), "*.py"),
        saved_spec_payload=lambda doc: doc.text,
        operation_ids={},
    )


class RecordingStore:
    """A RAG store that finds nothing and records every upsert."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[Chunk], bool]] = []
        self._collections = synthetic_collections()

    @property
    def collections(self) -> Mapping[str, CollectionConfig]:
        return self._collections

    async def apply_chunks(
        self, collection: str, chunks: list[Chunk], *, prune: bool
    ) -> IngestStats:
        self.calls.append((collection, chunks, prune))
        return {"added": len(chunks), "updated": 0, "unchanged": 0, "deleted": 0}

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
        return []

    async def get_by_filter(self, collection: str, filters: dict) -> list[Hit]:
        return []


@pytest.fixture
def rag_store() -> RecordingStore:
    return RecordingStore()


@pytest.fixture
def offline_reproduction(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real reproduction node with a model that stops at once and no VAmPI operations, so the full graph runs without an LLM or the VAmPI files."""
    monkeypatch.setattr(
        reproduction,
        "get_model",
        lambda tier: GenericFakeChatModel(messages=iter([AIMessage(content="done")])),
    )
    monkeypatch.setattr(reproduction, "vampi_operations", list)
