from datetime import UTC, datetime

from app.agent.schemas.domain import (
    AttemptPrechecks,
    ClaimCheck,
    HumanDecision,
    Routing,
    SpecAttempt,
    VerdictResult,
)
from app.agent.schemas.runner import ValidateResult
from app.db.models import Report, SpecAttemptRow
from app.runner_client import FakeRunner
from app.services.reports import (
    attempt_columns,
    attempt_response,
    attempt_summary,
    columns_from_update,
    duplicate_of,
    list_item,
)

DECIDED_AT = datetime(2026, 12, 5, tzinfo=UTC)


def test_columns_from_update_maps_models_to_report_columns() -> None:
    columns = columns_from_update(
        {
            "verdict": VerdictResult(
                value="not_reproduced",
                confidence="high",
                rule_id="V8.8",
                reason="r",
                evidence_refs=[],
            ),
            "routing": Routing(target="auto_close", review_all=True),
            "decision": HumanDecision(
                action="reject", reason="no", decided_at=DECIDED_AT
            ),
            "duplicates": [],
            "repro": object(),
        }
    )
    assert columns == {
        "duplicates": [],
        "verdict": "not_reproduced",
        "confidence": "high",
        "verdict_rule_id": "V8.8",
        "review_all_at_routing": True,
        "decision": "reject",
        "decision_reason": "no",
        "decided_at": DECIDED_AT,
    }


def test_attempt_without_calibrate_has_no_run_columns() -> None:
    attempt = SpecAttempt(
        attempt_no=1,
        yaml="id: x",
        prechecks=AttemptPrechecks(
            validation=ValidateResult.model_validate(
                {
                    "ok": False,
                    "errors": ["bad yaml"],
                    "prechecks": {
                        "has_oracle": False,
                        "oracle_last": False,
                        "size_ok": True,
                        "placeholders_ok": True,
                    },
                }
            ),
            oracle_matches_operation=None,
            passed=False,
        ),
        claim_check=None,
        calibrate=None,
        outcome="precheck_failed",
        error=None,
        created_at=DECIDED_AT,
    )
    columns = attempt_columns("VR-0001", attempt)
    assert columns["outcome"] == "precheck_failed"
    assert columns["calibrate_result"] is None
    assert columns["exit_code"] is None
    assert columns["prechecks"]["passed"] is False


def _validation() -> ValidateResult:
    return ValidateResult.model_validate(
        {
            "ok": True,
            "errors": [],
            "prechecks": {
                "has_oracle": True,
                "oracle_last": True,
                "size_ok": True,
                "placeholders_ok": True,
            },
        }
    )


async def test_calibrated_attempt_round_trips_to_the_api() -> None:
    calibrate = await FakeRunner("accepted").calibrate("id: x", 2)
    attempt = SpecAttempt(
        attempt_no=2,
        yaml="id: x",
        prechecks=AttemptPrechecks(
            validation=_validation(), oracle_matches_operation=True, passed=True
        ),
        claim_check=ClaimCheck(
            targets_claimed_endpoint=True,
            oracle_matches_claimed_impact=True,
            setup_creates_needed_actors=True,
            trivially_passing_risk=False,
            reason="ok",
            passed=True,
            model="m",
        ),
        calibrate=calibrate,
        outcome="red_fix_verified",
        error=None,
        created_at=DECIDED_AT,
    )
    row = SpecAttemptRow(**attempt_columns("VR-0001", attempt))

    summary = attempt_summary(row)
    assert summary.claim_check_passed is True
    assert summary.stopped_at is None

    detail = attempt_response(row)
    assert detail.validation is not None
    assert detail.validation.model_dump() == _validation().model_dump()
    assert detail.calibrate is not None
    assert detail.calibrate.model_dump(exclude={"exchanges"}) == calibrate.model_dump(
        exclude={"exchanges", "raw"}
    )
    assert detail.calibrate.exchanges == detail.exchanges
    assert [e.seq for e in detail.exchanges] == [e.seq for e in calibrate.exchanges]
    assert detail.claim_check is not None and detail.claim_check.passed is True


def test_duplicate_of_is_the_first_confirmed_match() -> None:
    assert duplicate_of(None) is None
    assert duplicate_of([{"report_id": "VR-0001", "confirmed": False}]) is None
    assert (
        duplicate_of(
            [
                {"report_id": "VR-0001", "confirmed": False},
                {"report_id": "VR-0002", "confirmed": True},
                {"report_id": "VR-0003", "confirmed": True},
            ]
        )
        == "VR-0002"
    )


def test_list_item_maps_report_row() -> None:
    row = Report(
        id="VR-0007",
        title="BOLA",
        original_md="# BOLA",
        source="app",
        status="awaiting_review",
        stage="routing",
        verdict="confirmed_not_fixed",
        confidence="high",
        severity="high",
        cvss_score=8.1,
        duplicates=[{"report_id": "VR-0002", "confirmed": True}],
        created_at=DECIDED_AT,
        updated_at=DECIDED_AT,
    )
    item = list_item(row)
    assert item.duplicate_of == "VR-0002"
    assert (item.status, item.stage, item.verdict) == (
        "awaiting_review",
        "routing",
        "confirmed_not_fixed",
    )
    assert item.cvss_score == 8.1
