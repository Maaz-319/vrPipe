import asyncio
from collections import Counter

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
from app.config import settings
from app.db import repo
from app.db.models import Report
from app.rag.stores import PostgresVectorStore
from app.rag.types import HISTORY
from app.runner_client import FakeRunner
from app.schemas.events import ReportEvent
from app.services.events import EventBus
from app.services.jobs import JobRunner
from app.services.settings import REVIEW_ALL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures(
        "offline_reproduction", "offline_intake_screening", "offline_summary"
    ),
]

STAGE_KINDS = ("stage_started", "stage_finished")


class SlowGraph:
    """intake → screening (waits on a gate) → auto_close, counting how often each node runs."""

    def __init__(self, saver: AsyncPostgresSaver) -> None:
        self.calls = {"intake": 0, "screening": 0}
        self.entered = asyncio.Event()
        self.gate = asyncio.Event()
        graph = StateGraph(VrState)
        graph.add_node("intake", with_stage_events("intake", self.intake))
        graph.add_node("screening", with_stage_events("screening", self.screening))
        graph.add_node("auto_close", with_stage_events("auto_close", auto_close))
        graph.add_edge(START, "intake")
        graph.add_edge("intake", "screening")
        graph.add_edge("screening", "auto_close")
        graph.add_edge("auto_close", END)
        self.compiled: CompiledStateGraph = graph.compile(checkpointer=saver)

    async def intake(self, state: VrState) -> VrState:
        self.calls["intake"] += 1
        return {}

    async def screening(self, state: VrState) -> VrState:
        self.calls["screening"] += 1
        self.entered.set()
        await self.gate.wait()
        return {}


async def _new_report(
    session_maker: async_sessionmaker[AsyncSession], report_id: str
) -> None:
    async with session_maker() as session:
        await repo.create_report(
            session,
            Report(id=report_id, original_md="# r", source="app", status="uploaded"),
        )
        await session.commit()


async def _events(
    session_maker: async_sessionmaker[AsyncSession], report_id: str
) -> list[tuple[str, str | None, dict]]:
    async with session_maker() as session:
        rows = await repo.list_audit_events(session, report_id)
    return [(row.kind, row.node, row.payload or {}) for row in rows]


async def _status(
    session_maker: async_sessionmaker[AsyncSession], report_id: str
) -> str:
    async with session_maker() as session:
        report = await repo.get_report(session, report_id)
    assert report is not None
    return report.status


async def _collect(events: EventBus, report_id: str) -> list[ReportEvent]:
    return [event async for event in events.stream(report_id)]


async def test_stub_graph_writes_stage_and_status_events(
    session_maker: async_sessionmaker[AsyncSession],
    saver: AsyncPostgresSaver,
    rag_store: PostgresVectorStore,
) -> None:
    await _new_report(session_maker, "VR-7001")
    runner = JobRunner(
        build_graph(saver),
        EventBus(session_maker),
        session_maker,
        FakeRunner(),
        rag_store,
    )
    await runner.submit("VR-7001")
    await runner.tasks["VR-7001"]

    events = await _events(session_maker, "VR-7001")
    statuses = [p for kind, _, p in events if kind == "status_changed"]
    assert statuses == [
        {"from": "uploaded", "to": "processing", "terminal": False},
        {"from": "processing", "to": "auto_closed", "terminal": True},
    ]
    stage_events = [(kind, node) for kind, node, _ in events if kind in STAGE_KINDS]
    assert stage_events[:2] == [
        ("stage_started", "intake"),
        ("stage_finished", "intake"),
    ]
    started = [node for kind, node in stage_events if kind == "stage_started"]
    finished = [node for kind, node in stage_events if kind == "stage_finished"]
    assert Counter(started) == Counter(finished)
    assert "auto_close" in started
    [history] = await rag_store.get_by_filter(HISTORY, {"report_id": "VR-7001"})
    assert history.metadata["status"] == "auto_closed"
    assert history.metadata["verdict"] is not None
    async with session_maker() as session:
        report = await repo.get_report(session, "VR-7001")
    assert report is not None
    assert report.verdict == "inconclusive"
    assert report.stage == "done"


async def _set_review_all(
    session_maker: async_sessionmaker[AsyncSession], value: bool
) -> None:
    async with session_maker() as session:
        await repo.set_setting(session, REVIEW_ALL, value)
        await session.commit()


async def test_review_all_flip_routes_the_next_report_to_review(
    session_maker: async_sessionmaker[AsyncSession],
    saver: AsyncPostgresSaver,
    rag_store: PostgresVectorStore,
) -> None:
    runner = JobRunner(
        build_graph(saver),
        EventBus(session_maker),
        session_maker,
        FakeRunner(),
        rag_store,
    )
    await _new_report(session_maker, "VR-7010")
    await runner.submit("VR-7010")
    await runner.tasks["VR-7010"]
    assert await _status(session_maker, "VR-7010") == "auto_closed"

    await _set_review_all(session_maker, True)
    try:
        await _new_report(session_maker, "VR-7011")
        await runner.submit("VR-7011")
        await runner.tasks["VR-7011"]
    finally:
        await _set_review_all(session_maker, False)

    async with session_maker() as session:
        report = await repo.get_report(session, "VR-7011")
    assert report is not None
    assert report.status == "awaiting_review"
    assert report.review_all_at_routing is True
    routing_events = [
        payload
        for kind, _, payload in await _events(session_maker, "VR-7011")
        if kind == "routing"
    ]
    assert routing_events == [{"target": "human", "review_all": True}]


async def test_late_subscriber_gets_history_then_live_events(
    session_maker: async_sessionmaker[AsyncSession], saver: AsyncPostgresSaver
) -> None:
    await _new_report(session_maker, "VR-7002")
    slow = SlowGraph(saver)
    bus = EventBus(session_maker)
    runner = JobRunner(slow.compiled, bus, session_maker, FakeRunner())
    await runner.submit("VR-7002")
    await slow.entered.wait()

    consumer = asyncio.create_task(_collect(bus, "VR-7002"))
    await asyncio.sleep(0.2)
    slow.gate.set()
    await runner.tasks["VR-7002"]
    streamed = await asyncio.wait_for(consumer, timeout=5)

    async with session_maker() as session:
        stored = await repo.list_audit_events(session, "VR-7002")
    assert [event.id for event in streamed] == [row.id for row in stored]
    assert streamed[-1].kind == "status_changed"


async def test_cancelled_run_resumes_from_checkpoint(
    session_maker: async_sessionmaker[AsyncSession], saver: AsyncPostgresSaver
) -> None:
    await _new_report(session_maker, "VR-7003")
    slow = SlowGraph(saver)
    bus = EventBus(session_maker)
    first = JobRunner(slow.compiled, bus, session_maker, FakeRunner())
    await first.submit("VR-7003")
    await slow.entered.wait()
    await first.shutdown()
    assert await _status(session_maker, "VR-7003") == "processing"

    slow.gate.set()
    second = JobRunner(slow.compiled, bus, session_maker, FakeRunner())
    await second.recover()
    await second.tasks["VR-7003"]

    assert slow.calls == {"intake": 1, "screening": 2}
    assert await _status(session_maker, "VR-7003") == "auto_closed"


async def test_report_timeout_fails_with_error_event(
    session_maker: async_sessionmaker[AsyncSession],
    saver: AsyncPostgresSaver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "REPORT_TIMEOUT_SECONDS", 0.2)
    await _new_report(session_maker, "VR-7004")
    slow = SlowGraph(saver)
    runner = JobRunner(
        slow.compiled, EventBus(session_maker), session_maker, FakeRunner()
    )
    await runner.submit("VR-7004")
    await runner.tasks["VR-7004"]

    events = await _events(session_maker, "VR-7004")
    assert events[-2] == (
        "error",
        "screening",
        {"node": "screening", "message": "timeout", "retryable": True},
    )
    assert events[-1][2] == {"from": "processing", "to": "failed", "terminal": True}
    async with session_maker() as session:
        report = await repo.get_report(session, "VR-7004")
    assert report is not None
    assert report.error == "timeout"


async def test_llm_call_events_fill_the_usage_columns(
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    await _new_report(session_maker, "VR-7004")
    bus = EventBus(session_maker)
    payload = {
        "tier": "small",
        "model": "m-1",
        "tokens_in": 120,
        "tokens_out": 30,
        "latency_ms": 5,
        "langsmith_run_url": None,
    }
    async with session_maker() as session:
        await bus.record(session, "VR-7004", "llm_call", "intake", payload)
        await bus.record(
            session,
            "VR-7004",
            "routing",
            "review_routing",
            {"target": "auto_close", "review_all": False},
        )
        rows = await repo.list_audit_events(session, "VR-7004")

    assert [(row.model, row.tokens_in, row.tokens_out) for row in rows] == [
        ("m-1", 120, 30),
        (None, None, None),
    ]
