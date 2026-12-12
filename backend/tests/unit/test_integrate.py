from datetime import UTC, datetime

import pytest
import yaml

from app.agent.nodes.integrate import CI_BASE_URL, integrate_spec
from app.agent.schemas.domain import (
    AttemptPrechecks,
    CodeLocation,
    CvssAssessment,
    SpecAttempt,
    Summary,
    VerdictResult,
)
from app.agent.schemas.enums import Verdict
from app.agent.schemas.runner import (
    CalibrateResult,
    Prechecks,
    StepResult,
    TargetRun,
    ValidateResult,
)
from app.services.github import pr_body, pr_title

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)

SPEC = """version: "1"
id: VR-0042-A2
name: "bola: a user can read another user's item"
steps:
  - name: register
    request:
      method: POST
      path: /users/${RUN_ID}
      json:
        username: "victim_${RUN_ID}"
        tag: "${RUN_ID:-ci}"
"""


def _run(target: str, run_no: int, oracle: str) -> TargetRun:
    return TargetRun.model_validate(
        {
            "target": target,
            "run_no": run_no,
            "status": "failed" if oracle == "failed" else "passed",
            "failed_step": 1 if oracle == "failed" else None,
            "failed_step_is_oracle": True if oracle == "failed" else None,
            "steps": [
                StepResult(
                    index=0,
                    name="register",
                    is_oracle=False,
                    status="passed",
                    failed_assertions=[],
                    duration_ms=5,
                ),
                StepResult.model_validate(
                    {
                        "index": 1,
                        "name": "oracle: other user's item is hidden",
                        "is_oracle": True,
                        "status": oracle,
                        "failed_assertions": ["got secret-value"]
                        if oracle == "failed"
                        else [],
                        "duration_ms": 5,
                    }
                ),
            ],
            "exchange_seqs": [],
        }
    )


def _attempt(secure_oracle: str) -> SpecAttempt:
    runs = [_run("vulnerable", 1, "failed")] + [
        _run("secure", n, secure_oracle) for n in (1, 2, 3)
    ]
    return SpecAttempt(
        attempt_no=2,
        yaml=SPEC,
        prechecks=AttemptPrechecks(
            validation=ValidateResult(
                ok=True,
                errors=[],
                prechecks=Prechecks(
                    has_oracle=True,
                    oracle_last=True,
                    size_ok=True,
                    placeholders_ok=True,
                ),
            ),
            oracle_matches_operation=True,
            passed=True,
        ),
        claim_check=None,
        calibrate=CalibrateResult(
            exit_code=0,
            stopped_at=None,
            runs=runs,
            exchanges=[],
            raw={},
            command=[],
            exploitspec_version="0.2.0",
            duration_ms=10,
        ),
        outcome="red_fix_verified",
        error=None,
        created_at=NOW,
    )


def _verdict(value: Verdict) -> VerdictResult:
    return VerdictResult(
        value=value, confidence="high", rule_id="R1", reason="r", evidence_refs=[]
    )


SUMMARY = Summary(
    headline="Any user can read another user—s item",
    what_was_reported=[],
    what_was_tested=[],
    how_it_was_reproduced=[],
    baseline_vs_candidate=[],
    duplicates_and_related=[],
    severity=[],
    responsible_code=[],
    recommended_next_action="Approve",
    model="fake",
)
CVSS = CvssAssessment(
    vector="CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N",
    base_score=6.5,
    rating="medium",
    metrics=[],
    claimed_severity=None,
)
CODE = [
    CodeLocation(
        file="api_views/books.py",
        function="get_by_title",
        start_line=10,
        end_line=20,
        role="handler",
        why="w",
        rank=1,
    )
]


def test_integrate_spec_sets_id_target_and_ci_run_id() -> None:
    text, name = integrate_spec(SPEC, "VR-0042")
    spec = yaml.safe_load(text)
    assert name == "bola: a user can read another user's item"
    assert spec["id"] == "VR-0042"
    assert spec["target"] == {"base_url": CI_BASE_URL}
    request = spec["steps"][0]["request"]
    assert request["path"] == "/users/${RUN_ID:-ci}"
    assert request["json"] == {
        "username": "victim_${RUN_ID:-ci}",
        "tag": "${RUN_ID:-ci}",
    }


def test_integrate_spec_rejects_a_spec_that_is_not_a_mapping() -> None:
    with pytest.raises(TypeError):
        integrate_spec("- just a list\n", "VR-0042")


def test_pr_title_flags_only_a_not_fixed_report() -> None:
    name = "bola: read another user's item"
    assert pr_title("VR-0042", name, _verdict("confirmed_fix_verified")) == (
        "[VR-0042] bola: read another user's item"
    )
    assert pr_title("VR-0042", name, _verdict("confirmed_not_fixed")) == (
        "[VR-0042] [CI expected to fail] bola: read another user's item"
    )


def test_pr_body_for_a_fix_verified_report() -> None:
    body = pr_body(
        "VR-0042",
        _verdict("confirmed_fix_verified"),
        SUMMARY,
        CVSS,
        CODE,
        _attempt("passed"),
    )
    assert "Calibrate: RED on vulnerable, GREEN + STABLE 3/3 on secure" in body
    assert "- api_views/books.py::get_by_title (L10-20)" in body
    assert "Spec: security/exploits/VR-0042.exploit.yaml" in body
    assert (
        "- step 'oracle: other user's item is hidden' -> failed on vulnerable,"
        " passed on secure"
    ) in body
    assert "got secret-value" not in body
    assert "Approved by" not in body
    assert "—" not in body


def test_pr_body_for_a_not_fixed_report() -> None:
    body = pr_body(
        "VR-0042",
        _verdict("confirmed_not_fixed"),
        SUMMARY,
        None,
        [],
        _attempt("failed"),
    )
    assert "Calibrate: RED on vulnerable, also RED on secure (not fixed yet)" in body
    assert "Not scored" in body
    assert "- Not located" in body
