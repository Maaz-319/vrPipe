from datetime import UTC, datetime

from app.agent.schemas.domain import (
    AttemptPrechecks,
    HumanDecision,
    Routing,
    SpecAttempt,
    VerdictResult,
)
from app.agent.schemas.runner import ValidateResult
from app.services.reports import attempt_columns, columns_from_update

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
