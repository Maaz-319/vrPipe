from collections.abc import AsyncIterator
from datetime import datetime

import httpx
import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.graph import build_graph
from app.agent.nodes.routing import auto_close
from app.agent.stages import with_stage_events
from app.agent.state import VrState
from app.api.deps import get_events, get_graph, get_jobs
from app.config import settings
from app.db import repo
from app.db.models import Report
from app.db.session import get_session
from app.main import create_app
from app.rag.stores import PostgresVectorStore
from app.runner_client import FakeRunner
from app.services.events import EventBus
from app.services.jobs import JobRunner

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures(
        "offline_reproduction", "offline_intake_screening", "offline_summary"
    ),
]

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REPORT_MD = b"# BOLA on /books\n\nAny user can read any book.\n"


class FlakyGraph:
    """intake fails on its first run only, then auto_close."""

    def __init__(self, saver: AsyncPostgresSaver) -> None:
        self.failed_once = False
        graph = StateGraph(VrState)
        graph.add_node("intake", with_stage_events("intake", self.intake))
        graph.add_node("auto_close", with_stage_events("auto_close", auto_close))
        graph.add_edge(START, "intake")
        graph.add_edge("intake", "auto_close")
        graph.add_edge("auto_close", END)
        self.compiled: CompiledStateGraph = graph.compile(checkpointer=saver)

    async def intake(self, state: VrState) -> VrState:
        if not self.failed_once:
            self.failed_once = True
            raise RuntimeError("flaky")
        return {}


def _client(
    session_maker: async_sessionmaker[AsyncSession], jobs: JobRunner
) -> httpx.AsyncClient:
    app = create_app()

    async def session() -> AsyncIterator[AsyncSession]:
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_jobs] = lambda: jobs
    app.dependency_overrides[get_events] = lambda: jobs.events
    app.dependency_overrides[get_graph] = lambda: jobs.graph
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api"
    )


@pytest.fixture(autouse=True)
def api_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "API_TOKEN", TOKEN)


@pytest.fixture
def jobs(
    session_maker: async_sessionmaker[AsyncSession],
    saver: AsyncPostgresSaver,
    rag_store: PostgresVectorStore,
) -> JobRunner:
    return JobRunner(
        build_graph(saver),
        EventBus(session_maker),
        session_maker,
        FakeRunner(),
        rag_store,
    )


@pytest.fixture
async def client(
    session_maker: async_sessionmaker[AsyncSession], jobs: JobRunner
) -> AsyncIterator[httpx.AsyncClient]:
    async with _client(session_maker, jobs) as client:
        yield client


async def _settle(jobs: JobRunner, report_id: str) -> None:
    task = jobs.tasks.get(report_id)
    if task is not None:
        await task


async def _upload(
    client: httpx.AsyncClient,
    data: bytes = REPORT_MD,
    filename: str = "report.md",
    content_type: str = "text/markdown",
) -> httpx.Response:
    return await client.post(
        "/reports", headers=AUTH, files={"file": (filename, data, content_type)}
    )


async def test_upload_runs_and_shows_in_list_and_detail(
    client: httpx.AsyncClient,
    jobs: JobRunner,
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    async with session_maker() as session:
        await repo.create_report(
            session,
            Report(
                id="VR-9500", original_md="# s", source="seed", status="auto_closed"
            ),
        )
        await session.commit()

    created = await _upload(client)
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "processing"
    assert body["id"].startswith("VR-")
    report_id = body["id"]
    await _settle(jobs, report_id)

    listed = (await client.get("/reports", headers=AUTH)).json()
    assert [item["id"] for item in listed["items"]] == [report_id]
    assert listed["items"][0]["status"] == "auto_closed"

    stats = (await client.get("/reports/stats", headers=AUTH)).json()
    assert stats["total"] == 1
    assert stats["auto_closed"] == 1
    assert stats["by_verdict"] == {"inconclusive": 1}

    detail = (await client.get(f"/reports/{report_id}", headers=AUTH)).json()
    assert detail["filename"] == "report.md"
    assert detail["original_md"] == REPORT_MD.decode()
    assert detail["verdict_detail"]["value"] == "inconclusive"
    assert detail["repro"]["outcome"] == "inconclusive"
    assert detail["routing"] == {"target": "auto_close", "review_all": False}
    assert detail["error"] is None


async def test_events_replay_history_and_close_on_terminal_status(
    client: httpx.AsyncClient,
    jobs: JobRunner,
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    report_id = (await _upload(client)).json()["id"]
    await _settle(jobs, report_id)

    response = await client.get(f"/reports/{report_id}/events", headers=AUTH)
    ids = [
        int(line.removeprefix("id:").strip())
        for line in response.text.splitlines()
        if line.startswith("id:")
    ]
    async with session_maker() as session:
        stored = await repo.list_audit_events(session, report_id)
    assert ids == [row.id for row in stored]

    after = await client.get(
        f"/reports/{report_id}/events",
        headers={**AUTH, "Last-Event-ID": str(ids[-2])},
    )
    assert after.text.count("id:") == 1


@pytest.mark.parametrize(
    ("filename", "content_type", "data", "status", "code"),
    [
        ("r.txt", "text/plain", REPORT_MD, 415, "unsupported_file_type"),
        ("r.md", "text/markdown", b"a" * (100 * 1024 + 1), 413, "file_too_large"),
        ("r.md", "text/markdown", b"\xff\xfe", 422, "invalid_encoding"),
        ("r.md", "text/markdown", b"  \n", 422, "empty_file"),
    ],
)
async def test_upload_errors(
    client: httpx.AsyncClient,
    filename: str,
    content_type: str,
    data: bytes,
    status: int,
    code: str,
) -> None:
    response = await _upload(client, data, filename, content_type)
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == code


async def test_common_errors(client: httpx.AsyncClient, jobs: JobRunner) -> None:
    assert (await client.get("/reports")).json()["code"] == "unauthorized"
    missing = await client.get("/reports/VR-99999", headers=AUTH)
    assert (missing.status_code, missing.json()["code"]) == (404, "report_not_found")
    no_attempt = await client.get("/reports/VR-99999/attempts/1", headers=AUTH)
    assert no_attempt.json()["code"] == "report_not_found"

    report_id = (await _upload(client)).json()["id"]
    await _settle(jobs, report_id)
    retry = await client.post(f"/reports/{report_id}/retry", headers=AUTH)
    assert (retry.status_code, retry.json()["code"]) == (409, "not_failed")


async def test_failed_report_retries_from_checkpoint(
    session_maker: async_sessionmaker[AsyncSession], saver: AsyncPostgresSaver
) -> None:
    flaky = FlakyGraph(saver)
    jobs = JobRunner(
        flaky.compiled, EventBus(session_maker), session_maker, FakeRunner()
    )
    async with _client(session_maker, jobs) as client:
        report_id = (await _upload(client)).json()["id"]
        await _settle(jobs, report_id)

        failed = (await client.get(f"/reports/{report_id}", headers=AUTH)).json()
        assert failed["status"] == "failed"
        assert failed["error"] == {
            "node": "intake",
            "message": "RuntimeError: flaky",
            "retryable": True,
        }

        retry = await client.post(f"/reports/{report_id}/retry", headers=AUTH)
        assert retry.status_code == 202
        assert retry.json() == {"id": report_id, "status": "processing"}
        await _settle(jobs, report_id)

        done = (await client.get(f"/reports/{report_id}", headers=AUTH)).json()
        assert done["status"] == "auto_closed"
        assert done["error"] is None
    async with session_maker() as session:
        report = await repo.get_report(session, report_id)
    assert report is not None
    assert report.error is None


async def test_settings_round_trip(client: httpx.AsyncClient) -> None:
    before = (await client.get("/settings", headers=AUTH)).json()
    assert before["review_all"] is False
    try:
        updated = await client.put("/settings", headers=AUTH, json={"review_all": True})
        assert updated.json()["review_all"] is True
        after = (await client.get("/settings", headers=AUTH)).json()
        assert after["review_all"] is True
        assert datetime.fromisoformat(after["updated_at"]) > datetime.fromisoformat(
            before["updated_at"]
        )
    finally:
        await client.put("/settings", headers=AUTH, json={"review_all": False})
