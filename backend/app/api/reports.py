from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Path, Query, UploadFile, status
from sse_starlette import EventSourceResponse, ServerSentEvent

from app import fixtures
from app.agent.schemas.enums import Severity, Status, Verdict
from app.api.problems import PROBLEM_RESPONSES, ProblemError
from app.schemas.reports import (
    AttemptDetailResponse,
    DecisionRequest,
    PrStatusResponse,
    ReportCreatedResponse,
    ReportDetailResponse,
    ReportListResponse,
    ReportStatsResponse,
    ReportStatusResponse,
)

router = APIRouter(prefix="/reports", tags=["reports"], responses=PROBLEM_RESPONSES)

ReportId = Annotated[str, Path(pattern=r"^VR-\d{4,}$")]
SortKey = Literal["created_at", "-created_at", "updated_at", "-updated_at"]
HEARTBEAT_SECONDS = 15


def _detail_or_404(report_id: str) -> ReportDetailResponse:
    detail = fixtures.REPORT_DETAILS.get(report_id)
    if detail is None:
        raise ProblemError(
            "report_not_found", f"Report {report_id} not found", report_id=report_id
        )
    return detail


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    operation_id="createReport",
)
async def create_report(file: UploadFile) -> ReportCreatedResponse:
    return ReportCreatedResponse(
        id="VR-0005", status="processing", created_at=datetime.now(UTC)
    )


@router.get("", operation_id="listReports")
async def list_reports(
    status: Status | None = None,
    verdict: Verdict | None = None,
    severity: Severity | None = None,
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    sort: SortKey = "-created_at",
) -> ReportListResponse:
    items = [
        item
        for item in fixtures.LIST_ITEMS
        if (status is None or item.status == status)
        and (verdict is None or item.verdict == verdict)
        and (severity is None or item.severity == severity)
        and (q is None or q.lower() in (item.title or "").lower())
    ]
    field = sort.lstrip("-")
    items.sort(key=lambda item: getattr(item, field), reverse=sort.startswith("-"))
    return ReportListResponse(
        items=items[offset : offset + limit],
        total=len(items),
        limit=limit,
        offset=offset,
    )


@router.get("/stats", operation_id="getReportStats")
async def report_stats() -> ReportStatsResponse:
    return fixtures.report_stats()


@router.get("/{report_id}", operation_id="getReport")
async def get_report(report_id: ReportId) -> ReportDetailResponse:
    return _detail_or_404(report_id)


@router.get("/{report_id}/attempts/{attempt_no}", operation_id="getAttempt")
async def get_attempt(
    report_id: ReportId, attempt_no: Annotated[int, Path(ge=1)]
) -> AttemptDetailResponse:
    _detail_or_404(report_id)
    attempt = fixtures.ATTEMPT_DETAILS.get((report_id, attempt_no))
    if attempt is None:
        raise ProblemError(
            "report_not_found",
            f"Attempt {attempt_no} of report {report_id} not found",
            report_id=report_id,
        )
    return attempt


@router.get(
    "/{report_id}/events",
    operation_id="streamReportEvents",
    response_class=EventSourceResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_events(
    report_id: ReportId,
    after: Annotated[int | None, Query(ge=0)] = None,
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> EventSourceResponse:
    _detail_or_404(report_id)
    start = max(after or 0, last_event_id or 0)
    events = [event for event in fixtures.report_events(report_id) if event.id > start]

    async def frames() -> AsyncIterator[ServerSentEvent]:
        for event in events:
            yield ServerSentEvent(
                id=str(event.id),
                event=event.kind,
                data=event.model_dump_json(by_alias=True),
            )

    return EventSourceResponse(frames(), ping=HEARTBEAT_SECONDS)


@router.post(
    "/{report_id}/decision",
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="decideReport",
)
async def decide_report(
    report_id: ReportId, body: DecisionRequest
) -> ReportStatusResponse:
    _detail_or_404(report_id)
    if body.action == "reject" and not body.reason:
        raise ProblemError(
            "reason_required", "A reason is required to reject", report_id=report_id
        )
    return ReportStatusResponse(
        id=report_id, status="processing" if body.action == "approve" else "rejected"
    )


@router.post(
    "/{report_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="retryReport",
)
async def retry_report(report_id: ReportId) -> ReportStatusResponse:
    _detail_or_404(report_id)
    return ReportStatusResponse(id=report_id, status="processing")


@router.get("/{report_id}/pr-status", operation_id="getPrStatus")
async def get_pr_status(report_id: ReportId) -> PrStatusResponse:
    _detail_or_404(report_id)
    return fixtures.pr_status()
