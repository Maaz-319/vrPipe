from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.schemas.domain import SpecAttempt
from app.agent.schemas.enums import Stage, Status
from app.db import repo
from app.services.events import EventBus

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
) -> None:
    """The only way to change a report's status: updates the row and emits `status_changed`."""
    report = await repo.get_report(session, report_id)
    if report is None:
        raise ValueError(f"report {report_id} not found")
    previous = report.status
    values: dict[str, Any] = {"status": to}
    if error is not None:
        values["error"] = error
    await repo.update_report(session, report_id, values)
    await events.record(
        session, report_id, "status_changed", node, {"from": previous, "to": to}
    )
