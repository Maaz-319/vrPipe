from datetime import UTC, datetime

from app.schemas.reports import PrStatusResponse


def pr_status() -> PrStatusResponse:
    return PrStatusResponse(
        pr_url="https://github.com/Maaz-319/VAmPI/pull/1",
        state="open",
        checks="pending",
        checks_url=None,
        fetched_at=datetime.now(UTC),
    )
