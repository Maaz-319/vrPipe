from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.schemas.enums import ReportSort, Severity, Status, Verdict
from app.db.models import AppSetting, AuditEvent, Report, SavedSpec, SpecAttemptRow


async def create_report(session: AsyncSession, report: Report) -> Report:
    session.add(report)
    await session.flush()
    return report


async def get_report(session: AsyncSession, report_id: str) -> Report | None:
    return await session.get(Report, report_id)


async def list_reports(
    session: AsyncSession,
    *,
    status: Status | None = None,
    verdict: Verdict | None = None,
    severity: Severity | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
    sort: ReportSort = "-created_at",
) -> tuple[list[Report], int]:
    """Filter, sort and page reports. Returns the page and the filtered total."""
    filters = []
    if status is not None:
        filters.append(col(Report.status) == status)
    if verdict is not None:
        filters.append(col(Report.verdict) == verdict)
    if severity is not None:
        filters.append(col(Report.severity) == severity)
    if q:
        filters.append(col(Report.title).ilike(f"%{q}%"))
    order_col = col(getattr(Report, sort.removeprefix("-")))
    order = order_col.desc() if sort.startswith("-") else order_col.asc()
    total = await session.exec(select(func.count()).select_from(Report).where(*filters))
    rows = await session.exec(
        select(Report).where(*filters).order_by(order).limit(limit).offset(offset)
    )
    return list(rows.all()), total.one()


async def list_report_ids_by_status(session: AsyncSession, status: Status) -> list[str]:
    rows = await session.exec(
        select(Report.id)
        .where(Report.status == status)
        .order_by(col(Report.created_at))
    )
    return list(rows.all())


async def update_report(
    session: AsyncSession, report_id: str, values: dict[str, Any]
) -> Report | None:
    """Set the given columns and bump `updated_at`. Unknown column names raise ValueError."""
    report = await session.get(Report, report_id)
    if report is None:
        return None
    unknown = set(values) - set(Report.model_fields)
    if unknown:
        raise ValueError(f"unknown report columns: {sorted(unknown)}")
    for name, value in values.items():
        setattr(report, name, value)
    report.updated_at = datetime.now(UTC)
    await session.flush()
    return report


async def add_spec_attempt(
    session: AsyncSession, attempt: SpecAttemptRow
) -> SpecAttemptRow:
    session.add(attempt)
    await session.flush()
    return attempt


async def upsert_spec_attempt(session: AsyncSession, values: dict[str, Any]) -> None:
    """Insert an attempt, or overwrite it when (report_id, attempt_no) already exists (a node re-run on resume)."""
    stmt = insert(SpecAttemptRow).values(**values)
    updates = {k: v for k, v in values.items() if k not in ("report_id", "attempt_no")}
    await session.exec(
        stmt.on_conflict_do_update(
            constraint="uq_spec_attempts_report_attempt", set_=updates
        )
    )
    await session.flush()


async def get_spec_attempt(
    session: AsyncSession, report_id: str, attempt_no: int
) -> SpecAttemptRow | None:
    rows = await session.exec(
        select(SpecAttemptRow).where(
            SpecAttemptRow.report_id == report_id,
            SpecAttemptRow.attempt_no == attempt_no,
        )
    )
    return rows.first()


async def list_spec_attempts(
    session: AsyncSession, report_id: str
) -> list[SpecAttemptRow]:
    rows = await session.exec(
        select(SpecAttemptRow)
        .where(SpecAttemptRow.report_id == report_id)
        .order_by(col(SpecAttemptRow.attempt_no))
    )
    return list(rows.all())


async def add_audit_event(session: AsyncSession, event: AuditEvent) -> AuditEvent:
    session.add(event)
    await session.flush()
    return event


async def list_audit_events(
    session: AsyncSession, report_id: str, after_id: int = 0
) -> list[AuditEvent]:
    """Events of a report with `id > after_id`, oldest first (SSE replay)."""
    rows = await session.exec(
        select(AuditEvent)
        .where(AuditEvent.report_id == report_id, col(AuditEvent.id) > after_id)
        .order_by(col(AuditEvent.id))
    )
    return list(rows.all())


async def create_saved_spec(session: AsyncSession, spec: SavedSpec) -> SavedSpec:
    session.add(spec)
    await session.flush()
    return spec


async def get_saved_spec(session: AsyncSession, spec_id: str) -> SavedSpec | None:
    return await session.get(SavedSpec, spec_id)


async def list_saved_specs(session: AsyncSession) -> list[SavedSpec]:
    rows = await session.exec(select(SavedSpec).order_by(col(SavedSpec.id)))
    return list(rows.all())


async def get_setting(session: AsyncSession, key: str) -> Any:
    """The JSON value of a setting, or None if the key is missing."""
    setting = await session.get(AppSetting, key)
    return None if setting is None else setting.value


async def set_setting(session: AsyncSession, key: str, value: Any) -> None:
    stmt = insert(AppSetting).values(key=key, value=value)
    await session.exec(
        stmt.on_conflict_do_update(index_elements=["key"], set_={"value": value})
    )
    await session.flush()
