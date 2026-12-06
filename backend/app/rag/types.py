from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel

PLAYBOOK = "playbook"
CODE = "code"
HISTORY = "history"
SAVED_SPECS = "saved_specs"


class SourceDoc(BaseModel):
    source_id: str
    text: str
    metadata: dict[str, Any]


class Chunk(BaseModel):
    chunk_id: str
    collection: str
    text: str
    payload: str
    metadata: dict[str, Any]
    content_hash: str


class Loader(Protocol):
    def load(self) -> Iterable[SourceDoc]: ...


class Chunker(Protocol):
    def chunk(self, doc: SourceDoc) -> list[Chunk]: ...


@dataclass(frozen=True)
class CollectionConfig:
    name: str
    loader: Loader | None
    chunker: Chunker
    required_metadata: set[str]
    k: int
    min_score: float
    prune_missing: bool


class Hit(BaseModel):
    """A retrieval result whose payload must be treated as untrusted."""

    chunk_id: str
    payload: str
    metadata: dict[str, Any]
    score: float
