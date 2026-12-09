from datetime import UTC, datetime
from typing import Literal

import pytest

from app.agent.schemas.domain import (
    AttemptPrechecks,
    ClaimCheck,
    CoveredMatch,
    DuplicateMatch,
    EndpointMapping,
    ReproOutcome,
    Screening,
    SpecAttempt,
)
from app.agent.schemas.runner import (
    CalibrateResult,
    Prechecks,
    RunStatus,
    RunTarget,
    StepResult,
    TargetRun,
    ValidateResult,
)
from app.agent.state import VrState
from app.agent.verdict import decide

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def _screening(
    decision: str = "testable",
    *,
    out_of_scope_reason: str | None = None,
    needs_info_reason: str | None = None,
    decided_by: str = "rule",
    mapped: bool = True,
) -> Screening:
    return Screening.model_validate(
        {
            "decision": decision,
            "out_of_scope_reason": out_of_scope_reason,
            "needs_info_reason": needs_info_reason,
            "reason": "because",
            "mappings": [
                EndpointMapping(
                    claimed_method="GET",
                    claimed_path="/users/v1/{username}",
                    operation_id="api_views.users.get_user" if mapped else None,
                    method_matches=mapped,
                )
            ],
            "decided_by": decided_by,
        }
    )


def _step(
    name: str,
    status: RunStatus,
    *,
    oracle: bool = True,
    assertions: list[str] | None = None,
) -> StepResult:
    return StepResult(
        index=1,
        name=name,
        is_oracle=oracle,
        status=status,
        failed_assertions=assertions or [],
        duration_ms=5,
    )


def _run(
    target: RunTarget,
    status: RunStatus,
    step: StepResult | None = None,
    *,
    failed_step: int | None = None,
) -> TargetRun:
    steps = [step] if step else [_step("setup: log in", "passed", oracle=False)]
    return TargetRun(
        target=target,
        run_no=1,
        status=status,
        failed_step=failed_step,
        failed_step_is_oracle=step.is_oracle
        if step and failed_step is not None
        else None,
        steps=steps,
        exchange_seqs=[],
    )


def _calibrate(runs: list[TargetRun]) -> CalibrateResult:
    return CalibrateResult(
        exit_code=0,
        stopped_at=None,
        runs=runs,
        exchanges=[],
        raw={},
        command=["exploitspec", "calibrate"],
        exploitspec_version="0.2.0",
        duration_ms=100,
    )


def _attempt(
    calibrate: CalibrateResult | None,
    *,
    claim_passed: bool = True,
    attempt_no: int = 1,
) -> SpecAttempt:
    return SpecAttempt(
        attempt_no=attempt_no,
        yaml="version: 1",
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
        claim_check=ClaimCheck(
            targets_claimed_endpoint=True,
            oracle_matches_claimed_impact=True,
            setup_creates_needed_actors=True,
            trivially_passing_risk=False,
            reason="looks right",
            passed=claim_passed,
            model="fake-large",
        ),
        calibrate=calibrate,
        outcome="red_fix_verified",
        error=None,
        created_at=NOW,
    )


def _repro(
    outcome: Literal["red", "not_vulnerable", "inconclusive"],
    *,
    fixed: bool | None = None,
    attempt_no: int | None = 1,
) -> ReproOutcome:
    return ReproOutcome(
        outcome=outcome,
        final_attempt_no=attempt_no,
        fixed_in_candidate=fixed,
        attempts_used=1,
        last_error=None,
    )


def _state(
    screening: Screening,
    *,
    repro: ReproOutcome | None = None,
    attempts: list[SpecAttempt] | None = None,
    covered: list[CoveredMatch] | None = None,
    duplicates: list[DuplicateMatch] | None = None,
) -> VrState:
    state: VrState = {"screening": screening}
    if repro is not None:
        state["repro"] = repro
    if attempts is not None:
        state["attempts"] = attempts
    if covered is not None:
        state["covered_by"] = covered
    if duplicates is not None:
        state["duplicates"] = duplicates
    return state


RED_FIX_VERIFIED = _calibrate(
    [
        _run(
            "vulnerable",
            "failed",
            _step(
                "oracle: attacker cannot read victim",
                "failed",
                assertions=["status: expected 404, got 200"],
            ),
            failed_step=0,
        ),
        _run("secure", "passed"),
        _run("secure", "passed"),
        _run("secure", "passed"),
    ]
)


@pytest.mark.parametrize(
    ("state", "value", "rule_id", "confidence"),
    [
        (
            _state(_screening("out_of_scope", out_of_scope_reason="not_http_api")),
            "out_of_scope",
            "V8.1",
            "high",
        ),
        (
            _state(
                _screening(
                    "out_of_scope",
                    out_of_scope_reason="unsupported_class",
                    decided_by="llm",
                )
            ),
            "out_of_scope",
            "V8.1",
            "medium",
        ),
        (
            _state(_screening("needs_info", needs_info_reason="no_endpoint")),
            "needs_info",
            "V8.2",
            "high",
        ),
        (
            _state(
                _screening(
                    "needs_info", needs_info_reason="no_behavior", decided_by="llm"
                )
            ),
            "needs_info",
            "V8.2",
            "medium",
        ),
        (
            _state(_screening("invalid_endpoint")),
            "not_reproduced",
            "V8.3",
            "high",
        ),
        (
            _state(
                _screening(
                    "out_of_scope",
                    out_of_scope_reason="intended_behavior",
                    decided_by="llm",
                )
            ),
            "not_reproduced",
            "V8.3",
            "medium",
        ),
        (
            _state(
                _screening(),
                covered=[
                    CoveredMatch(
                        spec_id="VR-0001",
                        report_id="VR-0001",
                        run_ref="run-1",
                        covered=True,
                    )
                ],
            ),
            "already_covered",
            "V8.4",
            "high",
        ),
        (
            _state(
                _screening(),
                duplicates=[
                    DuplicateMatch(
                        report_id="VR-0002",
                        score=0.99,
                        match_kind="exact",
                        confirmed=True,
                        reason="same",
                    )
                ],
            ),
            "duplicate",
            "V8.5",
            "high",
        ),
        (
            _state(
                _screening(),
                duplicates=[
                    DuplicateMatch(
                        report_id="VR-0002",
                        score=0.81,
                        match_kind="semantic",
                        confirmed=True,
                        reason="same",
                    )
                ],
            ),
            "duplicate",
            "V8.5",
            "medium",
        ),
        (
            _state(
                _screening(),
                repro=_repro("red", fixed=True),
                attempts=[_attempt(RED_FIX_VERIFIED)],
            ),
            "confirmed_fix_verified",
            "V8.6",
            "high",
        ),
        (
            _state(
                _screening(mapped=False),
                repro=_repro("red", fixed=True),
                attempts=[_attempt(RED_FIX_VERIFIED)],
            ),
            "confirmed_fix_verified",
            "V8.6",
            "medium",
        ),
        (
            _state(
                _screening(),
                repro=_repro("red", fixed=False),
                attempts=[
                    _attempt(
                        _calibrate(
                            [
                                _run(
                                    "vulnerable",
                                    "failed",
                                    _step(
                                        "oracle: attacker cannot read victim",
                                        "failed",
                                        assertions=["status: expected 404, got 200"],
                                    ),
                                    failed_step=0,
                                ),
                                _run(
                                    "secure",
                                    "failed",
                                    _step(
                                        "oracle: attacker cannot read victim",
                                        "failed",
                                        assertions=["status: expected 404, got 200"],
                                    ),
                                    failed_step=0,
                                ),
                            ]
                        )
                    )
                ],
            ),
            "confirmed_not_fixed",
            "V8.7",
            "high",
        ),
        (
            _state(
                _screening(),
                repro=_repro("red", fixed=False),
                attempts=[
                    _attempt(
                        _calibrate(
                            [
                                _run(
                                    "vulnerable",
                                    "failed",
                                    _step(
                                        "oracle: attacker cannot read victim",
                                        "failed",
                                        assertions=["status: expected 404, got 200"],
                                    ),
                                    failed_step=0,
                                ),
                                _run(
                                    "secure",
                                    "failed",
                                    _step(
                                        "oracle: attacker cannot read victim",
                                        "failed",
                                        assertions=["body: expected error, got secret"],
                                    ),
                                    failed_step=0,
                                ),
                            ]
                        )
                    )
                ],
            ),
            "confirmed_not_fixed",
            "V8.7",
            "medium",
        ),
        (
            _state(
                _screening(),
                repro=_repro("red", fixed=False),
                attempts=[
                    _attempt(
                        _calibrate(
                            [
                                _run(
                                    "vulnerable",
                                    "failed",
                                    _step(
                                        "oracle: attacker cannot read victim",
                                        "failed",
                                        assertions=["status: expected 404, got 200"],
                                    ),
                                    failed_step=0,
                                ),
                                _run(
                                    "secure",
                                    "failed",
                                    _step(
                                        "oracle: attacker cannot read victim",
                                        "failed",
                                        assertions=["status: expected 404, got 500"],
                                    ),
                                    failed_step=0,
                                ),
                            ]
                        )
                    )
                ],
            ),
            "confirmed_not_fixed",
            "V8.7",
            "high",
        ),
        (
            _state(
                _screening(),
                repro=_repro("not_vulnerable"),
                attempts=[_attempt(_calibrate([_run("vulnerable", "passed")]))],
            ),
            "not_reproduced",
            "V8.8",
            "high",
        ),
        (
            _state(
                _screening(mapped=False),
                repro=_repro("not_vulnerable"),
                attempts=[_attempt(_calibrate([_run("vulnerable", "passed")]))],
            ),
            "not_reproduced",
            "V8.8",
            "medium",
        ),
        (
            _state(
                _screening(),
                repro=_repro("inconclusive", attempt_no=None),
                attempts=[],
            ),
            "inconclusive",
            "V8.9",
            "low",
        ),
    ],
)
def test_precedence_and_confidence(
    state: VrState, value: str, rule_id: str, confidence: str
) -> None:
    result = decide(state)

    assert result.value == value
    assert result.rule_id == rule_id
    assert result.confidence == confidence
    assert result.reason
    if value != "inconclusive":
        assert result.evidence_refs


COVERED = CoveredMatch(
    spec_id="VR-0001", report_id="VR-0001", run_ref="run-1", covered=True
)
DUPLICATE = DuplicateMatch(
    report_id="VR-0002", score=0.99, match_kind="exact", confirmed=True, reason="same"
)


@pytest.mark.parametrize(
    ("state", "rule_id"),
    [
        (
            _state(
                _screening("out_of_scope", out_of_scope_reason="not_http_api"),
                covered=[COVERED],
                duplicates=[DUPLICATE],
            ),
            "V8.1",
        ),
        (_state(_screening(), covered=[COVERED], duplicates=[DUPLICATE]), "V8.4"),
        (
            _state(
                _screening(),
                duplicates=[DUPLICATE],
                repro=_repro("red", fixed=True),
                attempts=[_attempt(RED_FIX_VERIFIED)],
            ),
            "V8.5",
        ),
    ],
)
def test_earlier_row_wins_when_several_match(state: VrState, rule_id: str) -> None:
    assert decide(state).rule_id == rule_id
