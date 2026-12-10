from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from app.db.models import AuditEvent
from app.schemas.events import ReportEvent, StatusChangedEvent
from app.services.events import is_terminal, replay_ends_stream, to_envelope


def _row(kind: str, payload: dict[str, Any]) -> AuditEvent:
    return AuditEvent(
        id=7,
        report_id="VR-0001",
        ts=datetime(2026, 12, 5, tzinfo=UTC),
        kind=kind,
        node="auto_close",
        payload=payload,
    )


def test_status_changed_reads_from_alias_and_dumps_it_back() -> None:
    event = to_envelope(_row("status_changed", {"from": "processing", "to": "failed"}))
    assert isinstance(event, StatusChangedEvent)
    assert event.payload.from_ == "processing"
    assert '"from":"processing"' in event.model_dump_json(by_alias=True)
    assert is_terminal(event)


def test_awaiting_review_is_not_terminal() -> None:
    event = to_envelope(
        _row("status_changed", {"from": "processing", "to": "awaiting_review"})
    )
    assert not is_terminal(event)


@pytest.mark.parametrize(
    ("kind", "payload"),
    [
        ("stage_started", {"stage": "not_a_stage"}),
        ("made_up_kind", {}),
        ("error", {"node": "intake", "message": "boom"}),
    ],
)
def test_payload_must_match_its_kind(kind: str, payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        to_envelope(_row(kind, payload))


def _status(event_id: int, previous: str | None, to: str) -> ReportEvent:
    row = _row("status_changed", {"from": previous, "to": to})
    row.id = event_id
    return to_envelope(row)


def test_replay_ends_when_latest_status_is_terminal() -> None:
    replayed = [_status(1, None, "processing"), _status(2, "processing", "failed")]
    assert replay_ends_stream(replayed, "failed")


def test_replay_continues_after_a_retried_failure() -> None:
    replayed = [
        _status(1, None, "processing"),
        _status(2, "processing", "failed"),
        _status(3, "failed", "processing"),
    ]
    assert not replay_ends_stream(replayed, "processing")


@pytest.mark.parametrize(
    ("status", "ends"), [("auto_closed", True), ("processing", False)]
)
def test_replay_without_status_events_uses_report_status(
    status: str, ends: bool
) -> None:
    assert replay_ends_stream([], status) is ends
