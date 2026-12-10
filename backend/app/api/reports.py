from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, UploadFile, status
from langgraph.graph.state import CompiledStateGraph
from sqlmodel.ext.asyncio.session import AsyncSession
from sse_starlette import EventSourceResponse, ServerSentEvent

from app import fixtures
from app.agent.schemas.enums import ReportSort, Severity, Status, Verdict
from app.api.deps import get_events, get_graph, get_jobs
from app.api.problems import PROBLEM_RESPONSES, ProblemError, problem_responses
from app.db.session import get_session
from app.schemas.events import ReportEventEnvelope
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
from app.services import reports, submissions
from app.services.events import EventBus
from app.services.jobs import JobRunner
from app.services.uploads import MAX_UPLOAD_BYTES, validate_upload

router = APIRouter(prefix="/reports", tags=["reports"], responses=PROBLEM_RESPONSES)

ReportId = Annotated[str, Path(pattern=r"^VR-\d{4,}$")]
Session = Annotated[AsyncSession, Depends(get_session)]
HEARTBEAT_SECONDS = 15


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    operation_id="createReport",
    responses=problem_responses(413, 415),
)
async def create_report(
    file: UploadFile,
    session: Session,
    jobs: Annotated[JobRunner, Depends(get_jobs)],
) -> ReportCreatedResponse:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    report_md = validate_upload(file.filename, file.content_type, data)
    return await submissions.create_report(
        session, jobs, file.filename or "", report_md
    )


@router.get("", operation_id="listReports")
async def list_reports(
    session: Session,
    status: Status | None = None,
    verdict: Verdict | None = None,
    severity: Severity | None = None,
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    sort: ReportSort = "-created_at",
) -> ReportListResponse:
    return await reports.list_reports(
        session,
        status=status,
        verdict=verdict,
        severity=severity,
        q=q,
        limit=limit,
        offset=offset,
        sort=sort,
    )


@router.get("/stats", operation_id="getReportStats")
async def report_stats(session: Session) -> ReportStatsResponse:
    return await reports.report_stats(session)


@router.get("/{report_id}", operation_id="getReport")
async def get_report(
    report_id: ReportId,
    session: Session,
    graph: Annotated[CompiledStateGraph, Depends(get_graph)],
) -> ReportDetailResponse:
    return await reports.report_detail(session, graph, report_id)


@router.get("/{report_id}/attempts/{attempt_no}", operation_id="getAttempt")
async def get_attempt(
    report_id: ReportId, attempt_no: Annotated[int, Path(ge=1)], session: Session
) -> AttemptDetailResponse:
    return await reports.attempt_detail(session, report_id, attempt_no)


@router.get(
    "/{report_id}/events",
    operation_id="streamReportEvents",
    response_class=EventSourceResponse,
    responses={
        200: {
            "model": ReportEventEnvelope,
            "content": {
                "text/event-stream": {
                    "schema": {"$ref": "#/components/schemas/ReportEventEnvelope"}
                }
            },
        }
    },
)
async def stream_events(
    report_id: ReportId,
    session: Session,
    events: Annotated[EventBus, Depends(get_events)],
    after: Annotated[int | None, Query(ge=0)] = None,
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> EventSourceResponse:
    await reports.get_report_or_404(session, report_id)
    start = max(after or 0, last_event_id or 0)

    async def frames() -> AsyncIterator[ServerSentEvent]:
        async for event in events.stream(report_id, start):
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
    report_id: ReportId, body: DecisionRequest, session: Session
) -> ReportStatusResponse:
    await reports.get_report_or_404(session, report_id)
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
    responses=problem_responses(409),
)
async def retry_report(
    report_id: ReportId,
    session: Session,
    jobs: Annotated[JobRunner, Depends(get_jobs)],
) -> ReportStatusResponse:
    return await submissions.retry_report(session, jobs, report_id)


@router.get("/{report_id}/pr-status", operation_id="getPrStatus")
async def get_pr_status(report_id: ReportId, session: Session) -> PrStatusResponse:
    await reports.get_report_or_404(session, report_id)
    return fixtures.pr_status()
