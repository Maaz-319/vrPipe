from datetime import UTC, datetime
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.schemas.enums import (
    ReportSort,
    ReportSource,
    Severity,
    Status,
    Verdict,
)
from app.db.models import AppSetting, AuditEvent, Report, SavedSpec, SpecAttemptRow

REPORT_ID_SEQ = "report_id_seq"
_STATUS_COUNTS = TypeAdapter(dict[Status, int])
_VERDICT_COUNTS = TypeAdapter(dict[Verdict, int])


async def create_report(session: AsyncSession, report: Report) -> Report:
    session.add(report)
    await session.flush()
    return report


async def next_report_id(session: AsyncSession) -> str:
    """The next `VR-0001` style ID from the `report_id_seq` sequence."""
    result = await session.exec(select(func.nextval(REPORT_ID_SEQ)))
    return f"VR-{result.one():04d}"


async def get_report(
    session: AsyncSession, report_id: str, *, lock: bool = False
) -> Report | None:
    """Load a report. `lock` takes a row lock (`FOR UPDATE`) held until the session commits."""
    return await session.get(Report, report_id, with_for_update=lock)


async def list_reports(
    session: AsyncSession,
    *,
    source: ReportSource | None = None,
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
    if source is not None:
        filters.append(col(Report.source) == source)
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


async def count_reports(
    session: AsyncSession, source: ReportSource
) -> tuple[dict[Status, int], dict[Verdict, int]]:
    """Report counts of one source, by status and by verdict (reports without a verdict are left out)."""
    by_status = await session.exec(
        select(Report.status, func.count())
        .where(Report.source == source)
        .group_by(col(Report.status))
    )
    by_verdict = await session.exec(
        select(Report.verdict, func.count())
        .where(Report.source == source, col(Report.verdict).is_not(None))
        .group_by(col(Report.verdict))
    )
    return (
        _STATUS_COUNTS.validate_python(dict(by_status.all())),
        _VERDICT_COUNTS.validate_python(dict(by_verdict.all())),
    )


async def list_report_ids_by_status(
    session: AsyncSession, status: Status, *, exclude_source: ReportSource | None = None
) -> list[str]:
    query = select(Report.id).where(Report.status == status)
    if exclude_source is not None:
        query = query.where(Report.source != exclude_source)
    rows = await session.exec(query.order_by(col(Report.created_at)))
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


async def latest_audit_event(
    session: AsyncSession, report_id: str, kind: str
) -> AuditEvent | None:
    rows = await session.exec(
        select(AuditEvent)
        .where(AuditEvent.report_id == report_id, AuditEvent.kind == kind)
        .order_by(col(AuditEvent.id).desc())
        .limit(1)
    )
    return rows.first()


async def create_saved_spec(session: AsyncSession, spec: SavedSpec) -> SavedSpec:
    session.add(spec)
    await session.flush()
    return spec


async def upsert_saved_spec(session: AsyncSession, spec: SavedSpec) -> SavedSpec:
    """Insert the spec, or overwrite every column of the row with the same id."""
    merged = await session.merge(spec)
    await session.flush()
    return merged


async def get_saved_spec(session: AsyncSession, spec_id: str) -> SavedSpec | None:
    return await session.get(SavedSpec, spec_id)


async def list_saved_specs(session: AsyncSession) -> list[SavedSpec]:
    rows = await session.exec(select(SavedSpec).order_by(col(SavedSpec.id)))
    return list(rows.all())


async def get_setting(session: AsyncSession, key: str) -> Any:
    """The JSON value of a setting, or None if the key is missing."""
    setting = await session.get(AppSetting, key)
    return None if setting is None else setting.value


async def get_setting_row(session: AsyncSession, key: str) -> AppSetting | None:
    return await session.get(AppSetting, key, populate_existing=True)


async def set_setting(session: AsyncSession, key: str, value: Any) -> None:
    """Insert or overwrite a setting and bump its `updated_at`."""
    stmt = insert(AppSetting).values(key=key, value=value)
    await session.exec(
        stmt.on_conflict_do_update(
            index_elements=["key"], set_={"value": value, "updated_at": func.now()}
        )
    )
    await session.flush()
