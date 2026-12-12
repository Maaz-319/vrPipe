from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.schemas.domain import SpecAttempt
from app.agent.schemas.enums import ReportSort, Severity, Stage, Status, Verdict
from app.db import repo
from app.db.models import Report, SpecAttemptRow
from app.schemas.reports import (
    AttemptDetailResponse,
    AttemptSummaryDto,
    CalibrateDto,
    ClaimCheckDto,
    CodeLocationDto,
    CoveredDto,
    CvssDto,
    DecisionDto,
    DuplicateDto,
    ErrorDto,
    EvidenceItemDto,
    ExchangeDto,
    PrDto,
    PrStatusResponse,
    RelatedDto,
    ReportDetailResponse,
    ReportFactsDto,
    ReportListItem,
    ReportListResponse,
    ReportStatsResponse,
    ReproDto,
    RoutingDto,
    ScreeningDto,
    SummaryDto,
    ValidateDto,
    VerdictDto,
)
from app.services.errors import ServiceError
from app.services.events import EventBus
from app.services.github import GitHubError, GitHubService, PullRequestNotFound

DASHBOARD_SOURCE = "app"

_JSON_COLUMNS = (
    "facts",
    "screening",
    "summary",
    "duplicates",
    "related",
    "covered_by",
    "code_locations",
)


def _dump(value: Any) -> Any:
    if isinstance(value, list):
        return [item.model_dump(mode="json") for item in value]
    return value.model_dump(mode="json")


def columns_from_update(update: dict[str, Any]) -> dict[str, Any]:
    """Map one node's state update to `reports` columns. State keys without a column are skipped."""
    columns = {key: _dump(update[key]) for key in _JSON_COLUMNS if key in update}
    if "facts" in update:
        columns["title"] = update["facts"].title
    if "verdict" in update:
        verdict = update["verdict"]
        columns |= {
            "verdict": verdict.value,
            "confidence": verdict.confidence,
            "verdict_rule_id": verdict.rule_id,
        }
    if "cvss" in update:
        cvss = update["cvss"]
        columns |= {
            "cvss_vector": cvss.vector,
            "cvss_score": cvss.base_score,
            "severity": cvss.rating,
        }
    if "routing" in update:
        columns["review_all_at_routing"] = update["routing"].review_all
    if "decision" in update:
        decision = update["decision"]
        columns |= {
            "decision": decision.action,
            "decision_reason": decision.reason,
            "decided_at": decision.decided_at,
        }
    if "pr" in update:
        columns |= {"pr_url": update["pr"].url, "pr_number": update["pr"].number}
    return columns


def attempt_columns(report_id: str, attempt: SpecAttempt) -> dict[str, Any]:
    """Map a `SpecAttempt` to a `spec_attempts` row. exit_code, duration_ms and exchanges come from calibrate."""
    calibrate = attempt.calibrate
    return {
        "report_id": report_id,
        "attempt_no": attempt.attempt_no,
        "yaml": attempt.yaml,
        "prechecks": attempt.prechecks.model_dump(mode="json"),
        "claim_check": attempt.claim_check.model_dump(mode="json")
        if attempt.claim_check
        else None,
        "calibrate_result": calibrate.model_dump(mode="json", exclude={"exchanges"})
        if calibrate
        else None,
        "exchanges": [e.model_dump(mode="json") for e in calibrate.exchanges]
        if calibrate
        else None,
        "outcome": attempt.outcome,
        "exit_code": calibrate.exit_code if calibrate else None,
        "duration_ms": calibrate.duration_ms if calibrate else None,
        "created_at": attempt.created_at,
    }


async def apply_node_update(
    session: AsyncSession, report_id: str, update: dict[str, Any]
) -> None:
    """Copy a node's state update into the read model. The caller commits."""
    columns = columns_from_update(update)
    if columns:
        await repo.update_report(session, report_id, columns)
    for attempt in update.get("attempts", []):
        await repo.upsert_spec_attempt(session, attempt_columns(report_id, attempt))


async def set_stage(session: AsyncSession, report_id: str, stage: Stage) -> None:
    await repo.update_report(session, report_id, {"stage": stage})
    await session.commit()


async def set_status(
    session: AsyncSession,
    events: EventBus,
    report_id: str,
    to: Status,
    *,
    node: str | None = None,
    error: str | None = None,
    clear_error: bool = False,
) -> None:
    """The only way to change a report's status: updates the row and emits `status_changed`."""
    report = await repo.get_report(session, report_id)
    if report is None:
        raise ValueError(f"report {report_id} not found")
    previous = report.status
    values: dict[str, Any] = {"status": to}
    if error is not None:
        values["error"] = error
    elif clear_error:
        values["error"] = None
    await repo.update_report(session, report_id, values)
    await events.record(
        session, report_id, "status_changed", node, {"from": previous, "to": to}
    )


def _not_found(report_id: str) -> ServiceError:
    return ServiceError(
        "report_not_found", f"Report {report_id} not found", report_id=report_id
    )


async def get_report_or_404(
    session: AsyncSession, report_id: str, *, lock: bool = False
) -> Report:
    report = await repo.get_report(session, report_id, lock=lock)
    if report is None:
        raise _not_found(report_id)
    return report


async def pr_status(
    session: AsyncSession, github: GitHubService, report_id: str
) -> PrStatusResponse:
    report = await get_report_or_404(session, report_id)
    message = f"Report {report_id} has no GitHub pull request"
    if report.pr_number is None:
        raise ServiceError("not_found", message, report_id=report_id)
    try:
        return await github.status(report_id, report.pr_number)
    except PullRequestNotFound:
        raise ServiceError("not_found", message, report_id=report_id) from None
    except GitHubError as error:
        raise ServiceError(
            "github_unavailable", str(error), report_id=report_id
        ) from None


def duplicate_of(duplicates: list[dict[str, Any]] | None) -> str | None:
    """The report ID of the first confirmed duplicate match, if any."""
    return next(
        (match["report_id"] for match in duplicates or [] if match.get("confirmed")),
        None,
    )


def list_item(report: Report) -> ReportListItem:
    """Map a `reports` row to the list DTO."""
    return ReportListItem.model_validate(
        {
            **report.model_dump(include=set(ReportListItem.model_fields)),
            "duplicate_of": duplicate_of(report.duplicates),
        }
    )


async def list_reports(
    session: AsyncSession,
    *,
    status: Status | None,
    verdict: Verdict | None,
    severity: Severity | None,
    q: str | None,
    limit: int,
    offset: int,
    sort: ReportSort,
) -> ReportListResponse:
    """Dashboard list: only uploaded (`app`) reports, never seed or eval ones."""
    rows, total = await repo.list_reports(
        session,
        source=DASHBOARD_SOURCE,
        status=status,
        verdict=verdict,
        severity=severity,
        q=q,
        limit=limit,
        offset=offset,
        sort=sort,
    )
    return ReportListResponse(
        items=[list_item(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


async def report_stats(session: AsyncSession) -> ReportStatsResponse:
    by_status, by_verdict = await repo.count_reports(session, DASHBOARD_SOURCE)
    return ReportStatsResponse(
        total=sum(by_status.values()),
        processing=by_status.get("processing", 0),
        awaiting_review=by_status.get("awaiting_review", 0),
        auto_closed=by_status.get("auto_closed", 0),
        approved=by_status.get("approved_pr_opened", 0)
        + by_status.get("approved_closed", 0),
        rejected=by_status.get("rejected", 0),
        failed=by_status.get("failed", 0),
        by_verdict=by_verdict,
    )


def _dto[T: BaseModel](cls: type[T], value: BaseModel | None) -> T | None:
    return None if value is None else cls.model_validate(value.model_dump())


def _dtos[T: BaseModel](cls: type[T], values: list[Any] | None) -> list[T]:
    return [cls.model_validate(value.model_dump()) for value in values or []]


def attempt_summary(row: SpecAttemptRow) -> AttemptSummaryDto:
    if row.created_at is None:
        raise ValueError(f"attempt {row.attempt_no} has no created_at")
    return AttemptSummaryDto(
        attempt_no=row.attempt_no,
        outcome=row.outcome,
        claim_check_passed=row.claim_check["passed"] if row.claim_check else None,
        stopped_at=row.calibrate_result["stopped_at"] if row.calibrate_result else None,
        created_at=row.created_at,
    )


async def report_detail(
    session: AsyncSession, graph: CompiledStateGraph, report_id: str
) -> ReportDetailResponse:
    """The list fields come from the row, the domain fields from the graph checkpoint (empty before the first one)."""
    report = await get_report_or_404(session, report_id)
    config: RunnableConfig = {"configurable": {"thread_id": report_id}}
    state: dict[str, Any] = (await graph.aget_state(config)).values or {}
    attempts = await repo.list_spec_attempts(session, report_id)
    error = None
    if report.status == "failed":
        event = await repo.latest_audit_event(session, report_id, "error")
        if event is not None:
            error = ErrorDto.model_validate(event.payload)
    return ReportDetailResponse(
        **list_item(report).model_dump(),
        filename=report.filename or "",
        original_md=report.original_md,
        facts=_dto(ReportFactsDto, state.get("facts")),
        screening=_dto(ScreeningDto, state.get("screening")),
        duplicates=_dtos(DuplicateDto, state.get("duplicates")),
        related=_dtos(RelatedDto, state.get("related")),
        covered_by=_dtos(CoveredDto, state.get("covered_by")),
        attempts=[attempt_summary(row) for row in attempts],
        repro=_dto(ReproDto, state.get("repro")),
        cvss=_dto(CvssDto, state.get("cvss")),
        code_locations=_dtos(CodeLocationDto, state.get("code_locations")),
        verdict_detail=_dto(VerdictDto, state.get("verdict")),
        summary=_dto(SummaryDto, state.get("summary")),
        evidence_index={
            ref: EvidenceItemDto.model_validate(item.model_dump())
            for ref, item in (state.get("evidence_index") or {}).items()
        },
        routing=_dto(RoutingDto, state.get("routing")),
        decision=_dto(DecisionDto, state.get("decision")),
        pr=_dto(PrDto, state.get("pr")),
        error=error,
    )


def attempt_response(row: SpecAttemptRow) -> AttemptDetailResponse:
    """Map a `spec_attempts` row to the attempt DTO. `calibrate` is stored without `exchanges`, so they are added back."""
    exchanges = [ExchangeDto.model_validate(e) for e in row.exchanges or []]
    validation = (row.prechecks or {}).get("validation")
    return AttemptDetailResponse(
        attempt_no=row.attempt_no,
        yaml=row.yaml,
        outcome=row.outcome,
        claim_check=ClaimCheckDto.model_validate(row.claim_check)
        if row.claim_check
        else None,
        validation=ValidateDto.model_validate(validation) if validation else None,
        calibrate=CalibrateDto.model_validate(
            {**row.calibrate_result, "exchanges": exchanges}
        )
        if row.calibrate_result
        else None,
        exchanges=exchanges,
    )


async def attempt_detail(
    session: AsyncSession, report_id: str, attempt_no: int
) -> AttemptDetailResponse:
    await get_report_or_404(session, report_id)
    row = await repo.get_spec_attempt(session, report_id, attempt_no)
    if row is None:
        raise ServiceError(
            "report_not_found",
            f"Attempt {attempt_no} of report {report_id} not found",
            report_id=report_id,
        )
    return attempt_response(row)
