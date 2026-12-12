from collections.abc import Sequence
from typing import Any

import httpx
import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from pydantic import Field

from app.agent.nodes.reproduction import run_reproduction
from app.agent.openapi_index import OpenApiOperation, path_matches
from app.agent.schemas.domain import (
    ClaimCheck,
    EndpointMapping,
    ReportFacts,
    ReproOutcome,
    Screening,
    SpecAttempt,
)
from app.agent.schemas.enums import AttemptOutcome
from app.agent.schemas.runner import (
    CalibrateResult,
    Prechecks,
    RunStatus,
    RunTarget,
    StepResult,
    StoppedAt,
    TargetRun,
    ValidateResult,
)
from app.agent.state import VrState
from app.agent.tools.exploitspec import (
    RunnerUnavailable,
    calibrate_error,
    classify,
    compute_repro_outcome,
    oracle_matches_operation,
    runner_error,
    runner_timed_out,
)
from app.runner_client import FakeRunner, FakeScenario

SPEC = """version: "1"
id: VR-0042-A1
name: "bola: a user cannot read another user's book"
steps:
  - name: log in attacker
    request:
      method: POST
      path: /users/v1/login
      json: {username: "attacker_${RUN_ID}", password: "attacker-pass"}
    expect:
      status: 200
  - name: "oracle: attacker cannot read the victim"
    request:
      method: GET
      path: "/users/v1/victim_${RUN_ID}"
    expect:
      status: 401
"""

OPERATIONS = [
    OpenApiOperation(
        operation_id="api_views.users.get_user",
        method="GET",
        path="/users/v1/{username}",
    )
]


def _step(
    name: str,
    status: RunStatus,
    *,
    oracle: bool,
    assertions: list[str] | None = None,
    index: int = 0,
) -> StepResult:
    return StepResult(
        index=index,
        name=name,
        is_oracle=oracle,
        status=status,
        failed_assertions=assertions or [],
        duration_ms=5,
    )


def _run(
    target: RunTarget,
    status: RunStatus,
    *,
    failed_step: int | None = None,
    oracle: bool = True,
    assertions: list[str] | None = None,
) -> TargetRun:
    step = _step(
        "oracle: attacker cannot read the victim",
        status if failed_step is not None else "passed",
        oracle=oracle,
        assertions=assertions,
    )
    return TargetRun(
        target=target,
        run_no=1,
        status=status,
        failed_step=failed_step,
        failed_step_is_oracle=oracle if failed_step is not None else None,
        steps=[step],
        exchange_seqs=[],
    )


def _calibrate(
    exit_code: int,
    runs: list[TargetRun],
    *,
    stopped_at: StoppedAt | None = None,
    raw: dict[str, Any] | None = None,
) -> CalibrateResult:
    return CalibrateResult(
        exit_code=exit_code,
        stopped_at=stopped_at,
        runs=runs,
        exchanges=[],
        raw=raw or {},
        command=["exploitspec", "calibrate"],
        exploitspec_version="0.2.0",
        duration_ms=100,
    )


@pytest.mark.parametrize(
    ("calibrate", "expected"),
    [
        (_calibrate(2, [_run("vulnerable", "passed")]), "spec_error"),
        (
            _calibrate(0, [_run("vulnerable", "failed", failed_step=0, oracle=False)]),
            "setup_failed",
        ),
        (_calibrate(0, [_run("vulnerable", "passed")]), "not_vulnerable"),
        (
            _calibrate(
                1,
                [
                    _run("vulnerable", "failed", failed_step=0),
                    _run("secure", "failed", failed_step=0),
                ],
            ),
            "red_not_fixed",
        ),
        (
            _calibrate(
                1,
                [
                    _run("vulnerable", "failed", failed_step=0),
                    _run("secure", "failed", failed_step=0, oracle=False),
                ],
            ),
            "setup_failed",
        ),
        (
            _calibrate(
                0,
                [
                    _run("vulnerable", "failed", failed_step=0),
                    _run("secure", "passed"),
                    _run("secure", "passed"),
                    _run("secure", "passed"),
                ],
            ),
            "red_fix_verified",
        ),
        (
            _calibrate(
                1,
                [
                    _run("vulnerable", "failed", failed_step=0),
                    _run("secure", "passed"),
                    _run("secure", "failed", failed_step=0),
                ],
            ),
            "unstable",
        ),
    ],
)
def test_classify_covers_every_table_row(
    calibrate: CalibrateResult, expected: str
) -> None:
    assert classify(calibrate) == expected


@pytest.mark.parametrize("exit_code", [2, 3, -1])
def test_classify_checks_the_exit_code_before_stopped_at(exit_code: int) -> None:
    calibrate = _calibrate(
        exit_code,
        [_run("vulnerable", "failed", failed_step=0)],
        stopped_at="RED",
    )
    assert classify(calibrate) == "spec_error"


def test_calibrate_error_names_the_failed_step() -> None:
    calibrate = _calibrate(
        0, [_run("vulnerable", "failed", failed_step=0, oracle=False)]
    )
    assert (
        calibrate_error("setup_failed", calibrate)
        == "vulnerable run failed at step 'oracle: attacker cannot read the victim'"
    )


def test_calibrate_error_reports_the_exit_code_and_its_detail() -> None:
    calibrate = _calibrate(2, [], raw={"error": "baseline failed"})
    assert calibrate_error("spec_error", calibrate) == (
        "exploitspec exited 2: baseline failed"
    )


def test_calibrate_error_is_empty_for_a_red_result() -> None:
    calibrate = _calibrate(1, [_run("vulnerable", "failed", failed_step=0)])
    assert calibrate_error("red_not_fixed", calibrate) is None


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        ("not_vulnerable", "the vulnerable baseline passed"),
        ("unstable", "the secure runs disagree"),
    ],
)
def test_calibrate_error_explains_the_other_outcomes(
    outcome: AttemptOutcome, reason: str
) -> None:
    calibrate = _calibrate(0, [_run("vulnerable", "passed")])
    assert calibrate_error(outcome, calibrate) == reason


def _status_error(status: int, detail: str) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "http://runner/calibrate")
    response = httpx.Response(status, json={"detail": detail}, request=request)
    return httpx.HTTPStatusError("boom", request=request, response=response)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            _status_error(503, "reset refused"),
            "runner could not reset VAmPI: reset refused",
        ),
        (_status_error(504, "slow spec"), "runner timed out: slow spec"),
        (_status_error(500, ""), "runner returned 500"),
        (httpx.ConnectError("refused"), "runner unreachable: refused"),
    ],
)
def test_runner_error_is_readable(error: httpx.HTTPError, expected: str) -> None:
    assert runner_error(error) == expected


def _attempt(outcome: str, attempt_no: int, error: str | None = None) -> SpecAttempt:
    return SpecAttempt.model_validate(
        {
            "attempt_no": attempt_no,
            "yaml": SPEC,
            "prechecks": {
                "validation": {
                    "ok": True,
                    "errors": [],
                    "prechecks": {
                        "has_oracle": True,
                        "oracle_last": True,
                        "size_ok": True,
                        "placeholders_ok": True,
                    },
                },
                "oracle_matches_operation": True,
                "passed": True,
            },
            "claim_check": None,
            "calibrate": None,
            "outcome": outcome,
            "error": error,
            "created_at": "2026-12-08T12:00:00Z",
        }
    )


@pytest.mark.parametrize(
    ("attempts", "outcome", "fixed", "final_no", "last_error"),
    [
        ([], "inconclusive", None, None, None),
        ([_attempt("red_fix_verified", 1)], "red", True, 1, None),
        ([_attempt("red_not_fixed", 1)], "red", False, 1, None),
        ([_attempt("not_vulnerable", 1)], "not_vulnerable", None, 1, None),
        ([_attempt("unstable", 1)], "inconclusive", None, 1, None),
        (
            [_attempt("spec_error", 1, "runner timeout"), _attempt("unstable", 2)],
            "inconclusive",
            None,
            2,
            None,
        ),
    ],
)
def test_compute_repro_outcome(
    attempts: list[SpecAttempt],
    outcome: str,
    fixed: bool | None,
    final_no: int | None,
    last_error: str | None,
) -> None:
    repro = compute_repro_outcome(attempts)

    assert repro.outcome == outcome
    assert repro.fixed_in_candidate is fixed
    assert repro.final_attempt_no == final_no
    assert repro.attempts_used == len(attempts)
    assert repro.last_error == last_error


def _screening(operation_id: str | None = "api_views.users.get_user") -> Screening:
    return Screening(
        decision="testable",
        out_of_scope_reason=None,
        needs_info_reason=None,
        reason="ok",
        mappings=[
            EndpointMapping(
                claimed_method="GET",
                claimed_path="/users/v1/{username}",
                operation_id=operation_id,
                method_matches=True,
            )
        ],
        decided_by="rule",
    )


def test_path_matches_openapi_template() -> None:
    assert path_matches("/users/v1/{username}", "/users/v1/victim_${RUN_ID}")
    assert path_matches("/books/v1/{title}", "/books/v1/book_1")
    assert not path_matches("/users/v1/{username}", "/users/v1/extra/victim")
    assert not path_matches("/users/v1/{username}", "/books/v1/victim")


def test_oracle_matches_operation() -> None:
    assert oracle_matches_operation(SPEC, _screening(), OPERATIONS)
    assert not oracle_matches_operation(SPEC, _screening(None), OPERATIONS)
    assert not oracle_matches_operation(SPEC, _screening(), [])


def test_oracle_after_setup_is_rejected() -> None:
    spec = """version: "1"
steps:
  - name: "oracle: early check"
    request: {method: GET, path: "/users/v1/victim_${RUN_ID}"}
  - name: setup after the oracle
    request: {method: POST, path: /users/v1/login}
"""
    assert not oracle_matches_operation(spec, _screening(), OPERATIONS)


def _facts() -> ReportFacts:
    return ReportFacts(
        title="BOLA on user profile",
        vuln_class="bola",
        endpoints=[],
        required_role="authenticated_user",
        preconditions=[],
        steps=[],
        claimed_impact="read another user",
        expected_secure_behavior="403",
        claimed_severity=None,
        claimed_cvss_vector=None,
        version_referenced=None,
        distinct_vulnerabilities=1,
        model="fake-small",
    )


def _state() -> VrState:
    return {
        "report_id": "VR-0042",
        "report_md": "# BOLA\nA user can read another user.",
        "rag_enabled": False,
        "facts": _facts(),
        "screening": _screening(),
    }


async def _claim_passes(
    facts: ReportFacts, screening: Screening, spec_yaml: str
) -> ClaimCheck:
    return ClaimCheck(
        targets_claimed_endpoint=True,
        oracle_matches_claimed_impact=True,
        setup_creates_needed_actors=True,
        trivially_passing_risk=False,
        reason="matches",
        passed=True,
        model="fake-large",
    )


class AgentFake(GenericFakeChatModel):
    seen: list[list[BaseMessage]] = Field(default_factory=list)

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "AgentFake":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.seen.append(list(messages))
        return super()._generate(messages, stop, run_manager, **kwargs)


def _fake_model() -> AgentFake:
    tool_call = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "calibrate_spec",
                "args": {"yaml": SPEC},
                "id": "call-1",
                "type": "tool_call",
            }
        ],
    )
    return AgentFake(messages=iter([tool_call, AIMessage(content="DONE")]))


def _attempts(result: VrState) -> list[SpecAttempt]:
    return result.get("attempts") or []


def _repro(result: VrState) -> ReproOutcome:
    repro = result.get("repro")
    assert repro is not None
    return repro


@pytest.mark.parametrize(
    ("scenario", "outcome", "fixed"),
    [
        ("accepted", "red", True),
        ("red_failed", "not_vulnerable", None),
        ("green_failed", "red", False),
        ("stable_failed", "inconclusive", None),
        ("error", "inconclusive", None),
    ],
)
async def test_fake_runner_scenarios_reach_the_right_outcome(
    scenario: FakeScenario, outcome: str, fixed: bool | None
) -> None:
    result = await run_reproduction(
        _state(),
        FakeRunner(scenario),
        model=_fake_model(),
        claim_checker=_claim_passes,
        operations=OPERATIONS,
    )

    repro = _repro(result)
    assert repro.outcome == outcome
    assert repro.fixed_in_candidate is fixed
    assert repro.attempts_used == 1
    assert len(_attempts(result)) == 1


class TimeoutRunner(FakeRunner):
    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult:
        raise _status_error(504, "exploitspec did not finish within 120 s")


async def test_runner_timeout_becomes_a_spec_error_with_a_clear_reason() -> None:
    result = await run_reproduction(
        _state(),
        TimeoutRunner("accepted"),
        model=_fake_model(),
        claim_checker=_claim_passes,
        operations=OPERATIONS,
    )

    attempt = _attempts(result)[0]
    assert attempt.outcome == "spec_error"
    assert attempt.error == "runner timed out: exploitspec did not finish within 120 s"
    assert _repro(result).last_error == attempt.error


@pytest.mark.parametrize(
    ("error", "timed_out"),
    [
        (_status_error(504, "slow"), True),
        (httpx.ReadTimeout("slow"), True),
        (_status_error(503, "reset failed"), False),
        (_status_error(502, "bad gateway"), False),
        (httpx.ConnectError("refused"), False),
        (httpx.ConnectTimeout("no route"), False),
    ],
)
def test_runner_timed_out_only_for_command_timeouts(
    error: httpx.HTTPError, timed_out: bool
) -> None:
    assert runner_timed_out(error) is timed_out


class DownRunner(FakeRunner):
    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult:
        raise _status_error(503, "vulnerable VAmPI did not reset after 5 attempts")


async def test_runner_outage_fails_the_node_instead_of_recording_an_attempt() -> None:
    with pytest.raises(RunnerUnavailable, match="runner could not reset VAmPI"):
        await run_reproduction(
            _state(),
            DownRunner("accepted"),
            model=_fake_model(),
            claim_checker=_claim_passes,
            operations=OPERATIONS,
        )


class UnreachableValidateRunner(FakeRunner):
    async def validate(self, spec_yaml: str) -> ValidateResult:
        raise httpx.ConnectError("refused")


async def test_runner_unreachable_on_validate_fails_the_node() -> None:
    with pytest.raises(httpx.ConnectError):
        await run_reproduction(
            _state(),
            UnreachableValidateRunner("accepted"),
            model=_fake_model(),
            claim_checker=_claim_passes,
            operations=OPERATIONS,
        )


def _fake_model_validate_then_reuse() -> AgentFake:
    return AgentFake(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "validate_spec",
                            "args": {"yaml": SPEC},
                            "id": "call-validate",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "calibrate_spec",
                            "args": {},
                            "id": "call-calibrate",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="DONE"),
            ]
        )
    )


def _fake_model_calibrate_only() -> AgentFake:
    return AgentFake(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "calibrate_spec",
                            "args": {},
                            "id": "call-calibrate",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="GIVE_UP: the tool rejected the call"),
            ]
        )
    )


async def test_model_runs_the_spec_it_validated_without_retyping() -> None:
    result = await run_reproduction(
        _state(),
        FakeRunner("accepted"),
        model=_fake_model_validate_then_reuse(),
        claim_checker=_claim_passes,
        operations=OPERATIONS,
    )

    repro = _repro(result)
    assert repro.outcome == "red"
    assert repro.fixed_in_candidate is True
    assert len(_attempts(result)) == 1
    assert _attempts(result)[0].outcome == "red_fix_verified"


async def test_calibrate_without_validate_is_rejected_without_an_attempt() -> None:
    result = await run_reproduction(
        _state(),
        FakeRunner("accepted"),
        model=_fake_model_calibrate_only(),
        claim_checker=_claim_passes,
        operations=OPERATIONS,
    )

    repro = _repro(result)
    assert _attempts(result) == []
    assert repro.outcome == "inconclusive"
    assert repro.attempts_used == 0


class RejectingRunner(FakeRunner):
    async def validate(self, spec_yaml: str) -> ValidateResult:
        return ValidateResult(
            ok=False,
            errors=["spec has no step whose name starts with 'oracle:'"],
            prechecks=Prechecks(
                has_oracle=False,
                oracle_last=False,
                size_ok=True,
                placeholders_ok=True,
            ),
        )


async def test_precheck_failure_is_recorded_and_returns_to_the_model() -> None:
    result = await run_reproduction(
        _state(),
        RejectingRunner("accepted"),
        model=_fake_model(),
        claim_checker=_claim_passes,
        operations=OPERATIONS,
    )

    attempts = _attempts(result)
    repro = _repro(result)
    assert attempts[0].outcome == "precheck_failed"
    assert attempts[0].claim_check is None
    assert repro.outcome == "inconclusive"


async def _claim_fails(
    facts: ReportFacts, screening: Screening, spec_yaml: str
) -> ClaimCheck:
    return ClaimCheck(
        targets_claimed_endpoint=False,
        oracle_matches_claimed_impact=False,
        setup_creates_needed_actors=True,
        trivially_passing_risk=False,
        reason="the oracle calls a different endpoint",
        passed=False,
        model="fake-large",
    )


async def test_claim_check_failure_never_reaches_the_runner() -> None:
    result = await run_reproduction(
        _state(),
        FakeRunner("accepted"),
        model=_fake_model(),
        claim_checker=_claim_fails,
        operations=OPERATIONS,
    )

    attempts = _attempts(result)
    repro = _repro(result)
    assert attempts[0].outcome == "claim_check_failed"
    assert attempts[0].calibrate is None
    assert repro.outcome == "inconclusive"


async def test_the_model_cannot_set_the_outcome() -> None:
    model = AgentFake(messages=iter([AIMessage(content="DONE: the report is red")]))

    result = await run_reproduction(
        _state(),
        FakeRunner("accepted"),
        model=model,
        claim_checker=_claim_passes,
        operations=OPERATIONS,
    )

    repro = _repro(result)
    assert _attempts(result) == []
    assert repro.outcome == "inconclusive"
    assert repro.attempts_used == 0
