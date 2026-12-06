import asyncio
from abc import abstractmethod
from array import array
from collections.abc import Iterable
from math import hypot, isfinite
from threading import Lock

from fastembed import TextEmbedding
from langchain_core.embeddings import Embeddings
from numpy import ndarray

from app.config import settings

EMBEDDING_DIMENSIONS = 384


class NamedEmbeddings(Embeddings):
    @property
    @abstractmethod
    def model_name(self) -> str: ...


def cosine_vector(vector: list[float]) -> list[float]:
    """Normalize a finite, nonzero vector using the precision used by pgvector."""
    if len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError(f"Expected {EMBEDDING_DIMENSIONS} embedding dimensions")
    try:
        stored = array("f", vector)
    except (OverflowError, TypeError) as error:
        raise ValueError("Expected finite single-precision embedding values") from error
    norm = hypot(*stored)
    if not isfinite(norm) or norm == 0:
        raise ValueError("Expected a finite, nonzero embedding vector")
    return [component / norm for component in stored]


class FastEmbedEmbeddings(NamedEmbeddings):
    """Embed text on the CPU with the configured model."""

    def __init__(self, model_name: str | None = None) -> None:
        self._model_name = (
            settings.EMBEDDING_MODEL if model_name is None else model_name
        )
        self._model: TextEmbedding | None = None
        self._model_lock = Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_model(self) -> TextEmbedding:
        with self._model_lock:
            if self._model is None:
                dimensions = TextEmbedding.get_embedding_size(self.model_name)
                if dimensions != EMBEDDING_DIMENSIONS:
                    raise ValueError(
                        f"Embedding model {self.model_name!r} has {dimensions} dimensions, "
                        f"expected {EMBEDDING_DIMENSIONS}"
                    )
                self._model = TextEmbedding(
                    model_name=self.model_name,
                    cache_dir=settings.FASTEMBED_CACHE_DIR,
                )
            return self._model

    @staticmethod
    def _vectors(embeddings: Iterable[ndarray]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for embedding in embeddings:
            if embedding.shape != (EMBEDDING_DIMENSIONS,):
                raise ValueError(
                    f"Expected an embedding of shape ({EMBEDDING_DIMENSIONS},)"
                )
            vectors.append(embedding.tolist())
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._vectors(self._get_model().embed(texts))

    def embed_query(self, text: str) -> list[float]:
        [vector] = self._vectors(self._get_model().query_embed(text))
        return vector

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_documents, texts)

    async def aembed_query(self, text: str) -> list[float]:
        return await asyncio.to_thread(self.embed_query, text)
