import asyncio
from collections.abc import Iterable
from pathlib import Path

import httpx
import pytest
from langchain_postgres import PGEngine, PGVectorStore
from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Column, MetaData, Table
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.schema import AddConstraint

from app.agent.nodes.dup_check import run_dup_check
from app.agent.schemas.domain import Screening
from app.agent.state import VrState
from app.agent.tools.playbook import find_playbook_sections
from app.main import create_app
from app.rag.chunkers import MarkdownSectionChunker, WholeDocChunker
from app.rag.embeddings import EMBEDDING_DIMENSIONS
from app.rag.history import update_history
from app.rag.loaders import FileLoader
from app.rag.pipeline import ChunkIngestPipeline
from app.rag.retriever import FixedDataRetriever
from app.rag.stores import PostgresVectorStore
from app.rag.types import HISTORY, PLAYBOOK, CollectionConfig, SourceDoc
from app.runner_client import RunnerClient
from tests.integration.conftest import SyntheticEmbeddings
from tests.unit.test_rag_history import FACTS, HISTORY_CONFIG, MAPPINGS

pytestmark = pytest.mark.integration


class NoteLoader:
    def __init__(self, documents: Iterable[SourceDoc]) -> None:
        self.documents = documents

    def load(self) -> Iterable[SourceDoc]:
        return self.documents


def _config(model: str, loader: NoteLoader | None = None) -> CollectionConfig:
    return CollectionConfig(
        name="notes",
        loader=loader,
        chunker=WholeDocChunker("notes", model, lambda doc: doc.metadata["display"]),
        required_metadata={"category", "methods", "operation_ids"},
        k=5,
        min_score=0.3,
        prune_missing=True,
    )


def _note(identifier: str, subject: str, category: str) -> SourceDoc:
    return SourceDoc(
        source_id=identifier,
        text=subject,
        metadata={
            "category": category,
            "methods": ["READ"],
            "operation_ids": [identifier],
            "display": subject,
        },
    )


async def test_postgres_roundtrip_reuses_vectors_and_prunes_full_loads(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    garden = _note("a", "garden checklist", "outdoors")
    books = _note("b", "book catalogue", "indoors")
    loader = NoteLoader([garden, books])
    cfg = _config("synthetic", loader)
    embedder = SyntheticEmbeddings()
    store = PostgresVectorStore(
        engine, {cfg.name: cfg}, embedder, "synthetic", schema=schema
    )
    await store.initialize()
    await store.initialize()
    pipeline = ChunkIngestPipeline(store)

    assert await pipeline.ingest(cfg) == {
        "added": 2,
        "updated": 0,
        "unchanged": 0,
        "deleted": 0,
    }
    assert await pipeline.ingest(cfg) == {
        "added": 0,
        "updated": 0,
        "unchanged": 2,
        "deleted": 0,
    }
    revised = garden.model_copy(
        update={
            "metadata": garden.metadata
            | {"category": "greenhouse", "display": "New display"}
        }
    )
    assert await pipeline.ingest(cfg, [revised]) == {
        "added": 0,
        "updated": 1,
        "unchanged": 0,
        "deleted": 0,
    }
    assert embedder.embedded_documents == [garden.text, books.text]

    [exact] = await store.get_by_filter(
        "notes", {"category": "greenhouse", "methods": {"$overlap": ["READ"]}}
    )
    assert exact.payload == "New display"
    assert exact.score == 1.0
    reader = await PGVectorStore.create(
        PGEngine.from_engine(engine),
        embedder,
        "rag_notes",
        schema_name=schema,
        metadata_columns=["category", "methods", "operation_ids", "payload"],
    )
    [stored] = await reader.aget_by_ids([exact.chunk_id])
    assert stored.page_content == garden.text
    assert stored.metadata["payload"] == "New display"
    [semantic] = await store.search(
        "notes",
        "garden",
        filters={
            "category": {"$in": ["greenhouse", "indoors"]},
        },
    )
    assert semantic.chunk_id == exact.chunk_id
    assert await store.search("notes", "garden", exclude_ids={exact.chunk_id}) == []

    replacement = revised.model_copy(update={"text": "revised garden checklist"})
    loader.documents = [replacement]
    assert await pipeline.ingest(cfg) == {
        "added": 0,
        "updated": 1,
        "unchanged": 0,
        "deleted": 1,
    }
    assert embedder.embedded_documents == [garden.text, books.text, replacement.text]
    assert [hit.chunk_id for hit in await store.get_by_filter("notes", {})] == [
        exact.chunk_id
    ]


async def test_clear_deletes_every_row_and_returns_the_count(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    cfg = _config("synthetic")
    store = PostgresVectorStore(
        engine, {cfg.name: cfg}, SyntheticEmbeddings(), "synthetic", schema=schema
    )
    await store.initialize()
    await ChunkIngestPipeline(store).ingest(
        cfg,
        [
            _note("a", "garden checklist", "outdoors"),
            _note("b", "book list", "indoors"),
        ],
    )

    assert await store.clear("notes") == 2
    assert await store.get_by_filter("notes", {}) == []
    assert await store.clear("notes") == 0


async def test_postgres_ingestion_is_rerunnable_and_reports_model_changes(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    note = _note("a", "garden checklist", "outdoors")
    first = _config("model-one")
    embedder = SyntheticEmbeddings("model-one")
    store = PostgresVectorStore(
        engine, {first.name: first}, embedder, "model-one", schema=schema
    )
    await store.initialize()
    pipeline = ChunkIngestPipeline(store)

    await asyncio.gather(pipeline.ingest(first, [note]), pipeline.ingest(first, [note]))
    [stored] = await store.get_by_filter("notes", {})
    assert stored.payload == note.text
    embedded_before_retry = list(embedder.embedded_documents)
    assert (await pipeline.ingest(first, [note]))["unchanged"] == 1
    assert embedder.embedded_documents == embedded_before_retry

    second = _config("model-two")
    new_store = PostgresVectorStore(
        engine,
        {second.name: second},
        SyntheticEmbeddings("model-two"),
        "model-two",
        schema=schema,
    )
    await new_store.initialize()
    assert await new_store.mismatched_collections() == ["notes"]
    assert await new_store.search("notes", "garden") == []
    app = create_app(rag_model_check=new_store.mismatched_collections)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200))
        ) as service_http,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://backend"
        ) as client,
    ):
        app.state.http = service_http
        app.state.runner = RunnerClient(service_http, "http://runner")
        assert (await client.get("/api/health")).json()["rag"] == "stale"
        assert (await ChunkIngestPipeline(new_store).ingest(second, [note]))[
            "updated"
        ] == 1
        assert (await client.get("/api/health")).json()["rag"] == "ok"
    assert await new_store.mismatched_collections() == []


async def test_metadata_type_updates_and_filters_match_the_fake(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    cfg = _config("synthetic")
    configs = {cfg.name: cfg}
    embedder = SyntheticEmbeddings()
    store = PostgresVectorStore(engine, configs, embedder, "synthetic", schema=schema)
    await store.initialize()
    pipeline = ChunkIngestPipeline(store)
    note = _note("a", "garden checklist", "outdoors")
    original = note.model_copy(
        update={
            "metadata": note.metadata
            | {
                "display_flag": True,
            }
        }
    )
    second_note = _note("b", "book catalogue", "indoors")
    await pipeline.ingest(cfg, [original, second_note])
    fake = FixedDataRetriever(
        configs, {"notes": await store.get_by_filter("notes", {})}
    )
    for filters in (
        {"category": 1},
        {"category": {"$in": [1]}},
    ):
        for retriever in (store, fake):
            with pytest.raises(ValueError, match="Expected a string"):
                await retriever.get_by_filter("notes", filters)
    overlap = {"operation_ids": {"$overlap": ["b"]}, "methods": {"$overlap": ["READ"]}}
    assert await store.get_by_filter("notes", overlap) == await fake.get_by_filter(
        "notes", overlap
    )
    [other] = await store.get_by_filter("notes", overlap)
    assert other.payload == second_note.text
    [exact] = await store.get_by_filter("notes", {"category": "outdoors"})
    assert exact.metadata["display_flag"] is True
    revised = original.model_copy(
        update={"metadata": original.metadata | {"display_flag": 1}}
    )
    assert (await pipeline.ingest(cfg, [revised]))["updated"] == 1
    [updated] = await store.get_by_filter("notes", {"category": "outdoors"})
    assert type(updated.metadata["display_flag"]) is int
    assert embedder.embedded_documents == [note.text, second_note.text]


async def test_store_rejects_mislabeled_embedder_and_chunk_hash(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    cfg = _config("synthetic")
    configs = {cfg.name: cfg}
    with pytest.raises(ValueError, match="Embedder declares"):
        PostgresVectorStore(
            engine, configs, SyntheticEmbeddings("other"), "synthetic", schema=schema
        )
    embedder = SyntheticEmbeddings()
    store = PostgresVectorStore(engine, configs, embedder, "synthetic", schema=schema)
    await store.initialize()
    with pytest.raises(ValueError, match="content hash does not match"):
        await ChunkIngestPipeline(store).ingest(
            _config("other"), [_note("a", "garden map", "outdoors")]
        )
    assert embedder.embedded_documents == []
    assert await store.get_by_filter("notes", {}) == []


async def test_retry_after_a_partial_batch_skips_the_committed_row(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    first = _note("a", "garden map", "outdoors")
    second = _note("b", "book list", "invalid")
    loader = NoteLoader([first, second])
    cfg = _config("synthetic", loader)
    embedder = SyntheticEmbeddings()
    store = PostgresVectorStore(
        engine, {cfg.name: cfg}, embedder, "synthetic", schema=schema
    )
    await store.initialize()
    check = CheckConstraint("category <> 'invalid'", name="valid_note_category")
    Table("rag_notes", MetaData(), check, schema=schema)
    async with engine.begin() as connection:
        await connection.execute(AddConstraint(check))

    pipeline = ChunkIngestPipeline(store)
    with pytest.raises(IntegrityError):
        await pipeline.ingest(cfg)
    [committed] = await store.get_by_filter("notes", {})
    assert committed.payload == first.text

    loader.documents = [first, _note("b", second.text, "indoors")]
    assert await pipeline.ingest(cfg) == {
        "added": 1,
        "updated": 0,
        "unchanged": 1,
        "deleted": 0,
    }
    assert embedder.embedded_documents == [first.text, second.text, second.text]


async def test_invalid_vectors_are_rejected_and_legacy_nan_scores_fail(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    cfg = _config("synthetic")
    store = PostgresVectorStore(
        engine, {cfg.name: cfg}, SyntheticEmbeddings(), "synthetic", schema=schema
    )
    await store.initialize()
    pipeline = ChunkIngestPipeline(store)
    good = _note("a", "garden checklist", "outdoors")
    with pytest.raises(ValueError, match="finite, nonzero"):
        await pipeline.ingest(cfg, [good, _note("b", "zero", "outdoors")])
    assert await store.get_by_filter("notes", {}) == []
    await pipeline.ingest(cfg, [good])
    with pytest.raises(ValueError, match="finite, nonzero"):
        await store.search("notes", "zero")
    table = Table(
        "rag_notes",
        MetaData(),
        Column("embedding", Vector(EMBEDDING_DIMENSIONS)),
        schema=schema,
    )
    async with engine.begin() as connection:
        await connection.execute(
            table.update().values(embedding=[0.0] * EMBEDDING_DIMENSIONS)
        )
    with pytest.raises(ValueError, match="non-finite cosine score"):
        await store.search("notes", "garden")


async def test_search_filters_model_changes_during_query_embedding(
    database: tuple[AsyncEngine, str],
) -> None:
    class PausedQuery(SyntheticEmbeddings):
        async def aembed_query(self, text: str) -> list[float]:
            started.set()
            await resume.wait()
            return self.embed_query(text)

    engine, schema = database
    started = asyncio.Event()
    resume = asyncio.Event()
    original = _config("original")
    store = PostgresVectorStore(
        engine,
        {original.name: original},
        PausedQuery("original"),
        "original",
        schema=schema,
    )
    await store.initialize()
    notes = [
        _note("a", "garden checklist", "outdoors"),
        _note("b", "garden map", "outdoors"),
    ]
    await ChunkIngestPipeline(store).ingest(original, notes)
    search = asyncio.create_task(store.search("notes", "garden"))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        updated = _config("updated")
        next_store = PostgresVectorStore(
            engine,
            {updated.name: updated},
            SyntheticEmbeddings("updated"),
            "updated",
            schema=schema,
        )
        await next_store.initialize()
        await ChunkIngestPipeline(next_store).ingest(updated, notes[1:])
    finally:
        resume.set()
    hits = await search
    assert [hit.payload for hit in hits] == [notes[0].text]
    assert await store.mismatched_collections() == ["notes"]


async def test_playbook_class_filter_returns_all_bola_sections(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    playbook_dir = Path(__file__).resolve().parents[3] / "knowledge" / "playbook"
    cfg = CollectionConfig(
        name=PLAYBOOK,
        loader=FileLoader(playbook_dir, "*.md"),
        chunker=MarkdownSectionChunker("synthetic", level=2),
        required_metadata={"vuln_class", "section"},
        k=4,
        min_score=0.30,
        prune_missing=True,
    )
    store = PostgresVectorStore(
        engine, {PLAYBOOK: cfg}, SyntheticEmbeddings(), "synthetic", schema=schema
    )
    await store.initialize()
    await ChunkIngestPipeline(store).ingest(cfg)
    hits = await find_playbook_sections(store, "read another user's data", "bola")
    assert [hit.metadata["section"] for hit in hits] == [
        "description",
        "attack_pattern",
        "oracle_pattern",
        "example_spec",
    ]
    assert {hit.metadata["vuln_class"] for hit in hits} == {"bola"}


async def test_dup_check_keeps_one_history_row_per_report(
    database: tuple[AsyncEngine, str],
) -> None:
    engine, schema = database
    embedder = SyntheticEmbeddings()
    store = PostgresVectorStore(
        engine,
        {HISTORY: HISTORY_CONFIG},
        embedder,
        "synthetic",
        schema=schema,
    )
    await store.initialize()
    screening = Screening(
        decision="testable",
        out_of_scope_reason=None,
        needs_info_reason=None,
        reason="Clear report",
        mappings=MAPPINGS,
        decided_by="rule",
    )
    state: VrState = {
        "report_id": "VR-0042",
        "source": "app",
        "facts": FACTS,
        "screening": screening,
    }
    await run_dup_check(state, store, HISTORY_CONFIG)
    await run_dup_check(state, store, HISTORY_CONFIG)

    [hit] = await store.get_by_filter(HISTORY, {"report_id": "VR-0042"})
    assert hit.chunk_id == "history:VR-0042:document"
    assert hit.metadata == {
        "report_id": "VR-0042",
        "source": "app",
        "vuln_class": "bola",
        "operation_ids": ["getItem"],
        "methods": ["GET", "DELETE"],
        "verdict": None,
        "status": "processing",
    }

    embedded = len(embedder.embedded_documents)
    assert await update_history(store, "VR-0042", {"verdict": "confirmed_fix_verified"})
    assert await update_history(store, "VR-0042", {"status": "awaiting_review"})
    assert not await update_history(store, "VR-9999", {"status": "auto_closed"})
    [updated] = await store.get_by_filter(HISTORY, {"report_id": "VR-0042"})
    assert updated.metadata == hit.metadata | {
        "verdict": "confirmed_fix_verified",
        "status": "awaiting_review",
    }
    assert updated.payload == hit.payload
    assert len(embedder.embedded_documents) == embedded
