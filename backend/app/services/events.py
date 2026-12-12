import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.schemas.enums import TERMINAL_STATUSES
from app.db import repo
from app.db.models import AuditEvent
from app.schemas.events import LlmCallPayload, ReportEvent, StatusChangedEvent

_EVENT = TypeAdapter[ReportEvent](ReportEvent)


def to_envelope(row: AuditEvent) -> ReportEvent:
    """Build the §10.3 SSE envelope from an `audit_events` row. Raises if the payload doesn't match its kind."""
    return _EVENT.validate_python(
        {
            "id": row.id,
            "report_id": row.report_id,
            "ts": row.ts,
            "kind": row.kind,
            "node": row.node,
            "payload": row.payload,
        }
    )


def is_terminal(event: ReportEvent) -> bool:
    return (
        isinstance(event, StatusChangedEvent) and event.payload.to in TERMINAL_STATUSES
    )


def replay_ends_stream(replayed: list[ReportEvent], report_status: str | None) -> bool:
    """True when the stream should end after replay: the latest replayed status is terminal.

    A retried report has an older terminal `failed` event followed by `processing`, so only the
    last `status_changed` counts. With no status event in the replay, the report's status decides.
    """
    for event in reversed(replayed):
        if isinstance(event, StatusChangedEvent):
            return is_terminal(event)
    return report_status in TERMINAL_STATUSES


class EventBus:
    """Audit trail writer plus in-memory pub/sub: one queue per subscriber per report (architecture §3.3)."""

    def __init__(self, session_maker: async_sessionmaker[AsyncSession]) -> None:
        self.session_maker = session_maker
        self._queues: defaultdict[str, set[asyncio.Queue[ReportEvent]]] = defaultdict(
            set
        )

    def subscribe(self, report_id: str) -> asyncio.Queue[ReportEvent]:
        queue: asyncio.Queue[ReportEvent] = asyncio.Queue()
        self._queues[report_id].add(queue)
        return queue

    def unsubscribe(self, report_id: str, queue: asyncio.Queue[ReportEvent]) -> None:
        queues = self._queues.get(report_id)
        if queues is None:
            return
        queues.discard(queue)
        if not queues:
            del self._queues[report_id]

    def publish(self, event: ReportEvent) -> None:
        for queue in self._queues.get(event.report_id, ()):
            queue.put_nowait(event)

    async def record(
        self,
        session: AsyncSession,
        report_id: str,
        kind: str,
        node: str | None,
        payload: dict[str, Any],
    ) -> ReportEvent:
        """Validate the event, insert it, commit the session, then publish it."""
        draft = _EVENT.validate_python(
            {
                "id": 0,
                "report_id": report_id,
                "ts": datetime.now(UTC),
                "kind": kind,
                "node": node,
                "payload": payload,
            }
        )
        llm = draft.payload if isinstance(draft.payload, LlmCallPayload) else None
        row = await repo.add_audit_event(
            session,
            AuditEvent(
                report_id=report_id,
                kind=kind,
                node=node,
                payload=draft.payload.model_dump(mode="json", by_alias=True),
                model=llm.model if llm else None,
                tokens_in=llm.tokens_in if llm else None,
                tokens_out=llm.tokens_out if llm else None,
            ),
        )
        await session.commit()
        if row.ts is None:
            await session.refresh(row)
        event = to_envelope(row)
        self.publish(event)
        return event

    async def stream(
        self, report_id: str, after: int = 0
    ) -> AsyncIterator[ReportEvent]:
        """Replay events with `id > after`, then tail live ones. Ends after a terminal status."""
        queue = self.subscribe(report_id)
        try:
            async with self.session_maker() as session:
                report = await repo.get_report(session, report_id)
                rows = await repo.list_audit_events(session, report_id, after)
            replayed = [to_envelope(row) for row in rows]
            last_id = replayed[-1].id if replayed else after
            for event in replayed:
                yield event
            if replay_ends_stream(replayed, report.status if report else None):
                return
            while True:
                event = await queue.get()
                if event.id <= last_id:
                    continue
                last_id = event.id
                yield event
                if is_terminal(event):
                    return
        finally:
            self.unsubscribe(report_id, queue)
