from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import repo
from app.db.models import Report
from app.schemas.reports import ReportCreatedResponse, ReportStatusResponse
from app.services import reports
from app.services.errors import ServiceError
from app.services.jobs import JobRunner


async def create_report(
    session: AsyncSession, jobs: JobRunner, filename: str, report_md: str
) -> ReportCreatedResponse:
    """Store an uploaded report with the next `VR-0001` ID and start its job."""
    report_id = await repo.next_report_id(session)
    report = await repo.create_report(
        session,
        Report(
            id=report_id,
            filename=filename,
            original_md=report_md,
            source="app",
            status="uploaded",
        ),
    )
    await session.commit()
    await jobs.submit(report_id)
    await session.refresh(report)
    if report.created_at is None:
        raise ValueError(f"report {report_id} has no created_at")
    return ReportCreatedResponse(
        id=report_id, status=report.status, created_at=report.created_at
    )


async def retry_report(
    session: AsyncSession, jobs: JobRunner, report_id: str
) -> ReportStatusResponse:
    """Resume a failed report from its last checkpoint (technical_plan §11). Only `failed` reports can be retried."""
    report = await reports.get_report_or_404(session, report_id)
    if report.status != "failed":
        raise ServiceError(
            "not_failed",
            f"Report {report_id} is {report.status}, not failed",
            report_id=report_id,
        )
    await reports.set_status(
        session, jobs.events, report_id, "processing", clear_error=True
    )
    jobs.resume(report_id)
    return ReportStatusResponse(id=report_id, status="processing")
