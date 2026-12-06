from threading import get_ident
from unittest.mock import patch

import pytest
from numpy import full, zeros

from app.config import settings
from app.rag.embeddings import EMBEDDING_DIMENSIONS, FastEmbedEmbeddings


async def test_embeddings_use_configured_model_and_offload_inference() -> None:
    caller = get_ident()

    def document_vectors(texts: list[str]):
        assert get_ident() != caller
        return (full(EMBEDDING_DIMENSIONS, offset) for offset, _ in enumerate(texts))

    def query_vectors(text: str):
        assert get_ident() != caller
        assert text == "sample question"
        yield full(EMBEDDING_DIMENSIONS, 2.0)

    with patch("app.rag.embeddings.TextEmbedding", autospec=True) as model:
        model.get_embedding_size.return_value = EMBEDDING_DIMENSIONS
        model.return_value.embed.side_effect = document_vectors
        model.return_value.query_embed.side_effect = query_vectors
        embeddings = FastEmbedEmbeddings()

        assert await embeddings.aembed_documents([]) == []
        model.assert_not_called()
        assert await embeddings.aembed_documents(["sample one", "sample two"]) == [
            [0.0] * EMBEDDING_DIMENSIONS,
            [1.0] * EMBEDDING_DIMENSIONS,
        ]
        assert (
            await embeddings.aembed_query("sample question")
            == [2.0] * EMBEDDING_DIMENSIONS
        )

        model.get_embedding_size.assert_called_once_with(settings.EMBEDDING_MODEL)
        model.assert_called_once_with(
            model_name=settings.EMBEDDING_MODEL, cache_dir=settings.FASTEMBED_CACHE_DIR
        )


def test_embeddings_reject_a_model_with_the_wrong_dimension() -> None:
    with patch("app.rag.embeddings.TextEmbedding", autospec=True) as model:
        model.get_embedding_size.return_value = 768

        with pytest.raises(ValueError, match="768 dimensions, expected 384"):
            FastEmbedEmbeddings("synthetic-model").embed_query("sample question")

        model.assert_not_called()


def test_embeddings_reject_an_unexpected_vector_shape() -> None:
    with patch("app.rag.embeddings.TextEmbedding", autospec=True) as model:
        model.get_embedding_size.return_value = EMBEDDING_DIMENSIONS
        model.return_value.embed.return_value = iter([zeros((1, EMBEDDING_DIMENSIONS))])

        with pytest.raises(ValueError, match="Expected an embedding of shape"):
            FastEmbedEmbeddings("synthetic-model").embed_documents(["sample document"])
