from datetime import UTC, datetime

import pytest

from app.agent.schemas.enums import Status
from app.schemas.reports import ReportListItem


def _item(status: Status) -> ReportListItem:
    now = datetime(2026, 12, 10, tzinfo=UTC)
    return ReportListItem(
        id="VR-0001",
        title=None,
        status=status,
        stage=None,
        verdict=None,
        confidence=None,
        severity=None,
        cvss_score=None,
        duplicate_of=None,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.parametrize(
    ("status", "terminal"),
    [("processing", False), ("awaiting_review", False), ("failed", True)],
)
def test_terminal_flag_follows_terminal_statuses(
    status: Status, terminal: bool
) -> None:
    item = _item(status)
    assert item.terminal is terminal
    assert item.model_dump()["terminal"] is terminal
