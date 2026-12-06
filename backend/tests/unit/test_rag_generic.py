from unittest.mock import create_autospec

import pytest

from app.rag.chunkers import WholeDocChunker
from app.rag.embeddings import EMBEDDING_DIMENSIONS, cosine_vector
from app.rag.pipeline import ChunkIngestPipeline, ChunkWriter, requires_embedding
from app.rag.retriever import FixedDataRetriever
from app.rag.types import CollectionConfig, Hit, SourceDoc
from app.services.health import rag_models_match


def _config() -> CollectionConfig:
    return CollectionConfig(
        "notes",
        None,
        WholeDocChunker("notes", "synthetic"),
        {"category", "methods"},
        1,
        0.5,
        False,
    )


async def test_fixed_retriever_filters_ranks_and_excludes() -> None:
    entries = [
        Hit(
            chunk_id="a",
            payload="One",
            metadata={"category": "garden", "methods": ["soil"]},
            score=0.9,
        ),
        Hit(
            chunk_id="b",
            payload="Two",
            metadata={"category": "garden", "methods": ["tools"]},
            score=0.9,
        ),
        Hit(
            chunk_id="c",
            payload="Three",
            metadata={"category": "garden", "methods": []},
            score=0.4,
        ),
    ]
    retriever = FixedDataRetriever({"notes": _config()}, {"notes": entries})

    assert [hit.chunk_id for hit in await retriever.search("notes", "topic")] == ["a"]
    filtered = await retriever.search(
        "notes",
        "topic",
        k=3,
        filters={"category": {"$in": ["garden"]}},
        exclude_ids={"a"},
    )
    assert [hit.chunk_id for hit in filtered] == ["b"]
    [exact] = await retriever.get_by_filter(
        "notes", {"methods": {"$overlap": ["soil"]}}
    )
    assert exact.score == 1.0
    exact.metadata["methods"].append("extra")
    assert (
        await retriever.get_by_filter("notes", {"methods": {"$overlap": ["extra"]}})
        == []
    )
    with pytest.raises(ValueError, match="Unknown metadata field"):
        await retriever.get_by_filter("notes", {"unregistered": True})


async def test_ingestion_rejects_missing_metadata_and_duplicate_chunks() -> None:
    writer = create_autospec(ChunkWriter, instance=True)
    pipeline = ChunkIngestPipeline(writer)
    doc = SourceDoc(
        source_id="one",
        text="Garden notes",
        metadata={"category": "garden", "methods": []},
    )

    with pytest.raises(ValueError, match="missing metadata"):
        await pipeline.ingest(_config(), [doc.model_copy(update={"metadata": {}})])
    with pytest.raises(ValueError, match="duplicate chunk ID"):
        await pipeline.ingest(_config(), [doc, doc])
    writer.apply_chunks.assert_not_awaited()


def test_matching_content_hash_and_model_skip_embedding_after_metadata_edit() -> None:
    model = "synthetic"
    chunker = WholeDocChunker("notes", model)
    original = SourceDoc(source_id="one", text="Garden notes", metadata={"flag": True})
    [stored] = chunker.chunk(original)
    [changed_metadata] = chunker.chunk(
        original.model_copy(update={"metadata": {"flag": 1}})
    )
    [changed_text] = chunker.chunk(
        original.model_copy(update={"text": "Updated garden notes"})
    )
    assert not requires_embedding(
        changed_metadata,
        stored_hash=stored.content_hash,
        stored_model=model,
        embedding_model=model,
    )
    assert requires_embedding(
        changed_text,
        stored_hash=stored.content_hash,
        stored_model=model,
        embedding_model=model,
    )
    assert requires_embedding(
        stored,
        stored_hash=stored.content_hash,
        stored_model="other-model",
        embedding_model=model,
    )
    assert requires_embedding(
        stored, stored_hash=None, stored_model=None, embedding_model=model
    )


@pytest.mark.parametrize("value", [0.0, float("nan"), float("inf"), 1e100, 1e-100])
def test_cosine_vectors_reject_values_unsafe_at_storage_precision(value: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        cosine_vector([value] * EMBEDDING_DIMENSIONS)


def test_fixed_retriever_rejects_a_non_finite_score() -> None:
    hit = Hit(
        chunk_id="a",
        payload="Synthetic",
        metadata={"category": "garden", "methods": []},
        score=float("nan"),
    )
    with pytest.raises(ValueError, match="non-finite similarity score"):
        FixedDataRetriever({"notes": _config()}, {"notes": [hit]})


async def test_rag_model_check_logs_the_mismatched_collection(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def check() -> list[str]:
        return ["notes"]

    assert not await rag_models_match(check, log_mismatch=True)
    assert (
        "Stored embeddings use a different model in collections: notes" in caplog.text
    )
