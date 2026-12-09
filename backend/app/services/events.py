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
from app.schemas.events import ReportEvent, StatusChangedEvent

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
        row = await repo.add_audit_event(
            session,
            AuditEvent(
                report_id=report_id,
                kind=kind,
                node=node,
                payload=draft.payload.model_dump(mode="json", by_alias=True),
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
            last_id = after
            for row in rows:
                event = to_envelope(row)
                last_id = event.id
                yield event
                if is_terminal(event):
                    return
            if report is not None and report.status in TERMINAL_STATUSES:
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
