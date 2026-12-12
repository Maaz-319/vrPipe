from app.agent.routing import MissingStateError
from app.agent.schemas.domain import Screening, SpecAttempt, VerdictResult
from app.agent.schemas.enums import Confidence
from app.agent.schemas.runner import StepResult, TargetRun
from app.agent.state import VrState


def decide(state: VrState) -> VerdictResult:
    """Apply the PRD §8 precedence and confidence rules to the report state.

    Screening wins first, then covered and duplicate matches, then the
    reproduction outcome. Every branch returns the rule id that fired so
    tests and evals can see which row was used.
    """
    screening = state.get("screening")
    if screening is None:
        raise MissingStateError("screening")

    from_screening = _from_screening(screening)
    if from_screening is not None:
        return from_screening

    covered = next(
        (match for match in state.get("covered_by", []) if match.covered), None
    )
    if covered is not None:
        return VerdictResult(
            value="already_covered",
            confidence="high",
            rule_id="V8.4",
            reason=(
                f"Saved spec {covered.spec_id} already covers this report and its "
                "oracle fails on vulnerable VAmPI."
            ),
            evidence_refs=[f"covered:{covered.spec_id}"],
        )

    duplicate = next(
        (match for match in state.get("duplicates", []) if match.confirmed), None
    )
    if duplicate is not None:
        confidence: Confidence = (
            "high" if duplicate.match_kind in {"exact", "both"} else "medium"
        )
        return VerdictResult(
            value="duplicate",
            confidence=confidence,
            rule_id="V8.5",
            reason=(
                f"Matches earlier report {duplicate.report_id} on the same endpoint "
                "and weakness."
            ),
            evidence_refs=[f"dup:{duplicate.report_id}"],
        )

    repro = state.get("repro")
    if repro is None:
        raise MissingStateError("repro")

    if repro.outcome == "red":
        attempt = final_attempt(state)
        if repro.fixed_in_candidate:
            return _fix_verified(state, screening, attempt)
        return _not_fixed(attempt)

    if repro.outcome == "not_vulnerable":
        return _not_reproduced(screening, final_attempt(state))

    return VerdictResult(
        value="inconclusive",
        confidence="low",
        rule_id="V8.9",
        reason="No attempt produced a clear reproduction result within the limits.",
        evidence_refs=_attempt_refs(state),
    )


def _from_screening(screening: Screening) -> VerdictResult | None:
    if screening.decision == "out_of_scope":
        if screening.out_of_scope_reason == "intended_behavior":
            return VerdictResult(
                value="not_reproduced",
                confidence="medium",
                rule_id="V8.3",
                reason="Screening found the reported behavior is intended.",
                evidence_refs=["screening"],
            )
        confidence: Confidence = "high" if screening.decided_by == "rule" else "medium"
        return VerdictResult(
            value="out_of_scope",
            confidence=confidence,
            rule_id="V8.1",
            reason=f"Screening marked the report out of scope: {screening.reason}",
            evidence_refs=["screening"],
        )
    if screening.decision == "needs_info":
        confidence = "high" if screening.decided_by == "rule" else "medium"
        return VerdictResult(
            value="needs_info",
            confidence=confidence,
            rule_id="V8.2",
            reason=f"Screening needs more information: {screening.reason}",
            evidence_refs=["screening"],
        )
    if screening.decision == "invalid_endpoint":
        return VerdictResult(
            value="not_reproduced",
            confidence="high",
            rule_id="V8.3",
            reason="None of the claimed endpoints exist in the API.",
            evidence_refs=["screening"],
        )
    return None


def _fix_verified(
    state: VrState, screening: Screening, attempt: SpecAttempt | None
) -> VerdictResult:
    claim_passed = bool(attempt and attempt.claim_check and attempt.claim_check.passed)
    confidence: Confidence = (
        "high" if claim_passed and _all_endpoints_mapped(screening) else "medium"
    )
    oracle = _oracle_step(attempt, "vulnerable")
    secure = _secure_passes(attempt)
    reason = (
        f"Spec failed at oracle step '{oracle}' on vulnerable VAmPI and passed "
        f"{secure[0]}/{secure[1]} runs on secure VAmPI."
        if oracle and secure[1]
        else "The spec failed on vulnerable VAmPI and passed on secure VAmPI."
    )
    return VerdictResult(
        value="confirmed_fix_verified",
        confidence=confidence,
        rule_id="V8.6",
        reason=reason,
        evidence_refs=_attempt_refs(state),
    )


def _not_fixed(attempt: SpecAttempt | None) -> VerdictResult:
    baseline = _failed_step(attempt, "vulnerable")
    candidate = _failed_step(attempt, "secure")
    same_assertions = bool(
        baseline
        and candidate
        and baseline[0].failed_step_is_oracle
        and candidate[0].failed_step_is_oracle
        and baseline[0].failed_step == candidate[0].failed_step
        and baseline[1].failed_assertions
        and _without_actual(baseline[1]) == _without_actual(candidate[1])
    )
    confidence: Confidence = "high" if same_assertions else "medium"
    oracle = candidate[1].name if candidate else None
    reason = (
        f"Spec failed at oracle step '{oracle}' on both vulnerable and secure VAmPI."
        if oracle
        else "The spec failed on both vulnerable and secure VAmPI."
    )
    return VerdictResult(
        value="confirmed_not_fixed",
        confidence=confidence,
        rule_id="V8.7",
        reason=reason,
        evidence_refs=_attempt_refs_from_attempt(attempt),
    )


def _not_reproduced(screening: Screening, attempt: SpecAttempt | None) -> VerdictResult:
    claim_passed = bool(attempt and attempt.claim_check and attempt.claim_check.passed)
    baseline_passed = _baseline_passed(attempt)
    confidence: Confidence = (
        "high"
        if claim_passed and baseline_passed and _all_endpoints_mapped(screening)
        else "medium"
    )
    return VerdictResult(
        value="not_reproduced",
        confidence=confidence,
        rule_id="V8.8",
        reason=(
            "The spec passed on vulnerable VAmPI, so the reported behavior already "
            "holds."
        ),
        evidence_refs=_attempt_refs_from_attempt(attempt),
    )


def _all_endpoints_mapped(screening: Screening) -> bool:
    return bool(screening.mappings) and all(
        mapping.operation_id is not None for mapping in screening.mappings
    )


def attempt_by_no(
    attempts: list[SpecAttempt], attempt_no: int | None
) -> SpecAttempt | None:
    """The attempt with this number, or None when it is not in the list."""
    if attempt_no is None:
        return None
    return next((a for a in attempts if a.attempt_no == attempt_no), None)


def final_attempt(state: VrState) -> SpecAttempt | None:
    """The attempt the outcome points at, or the last attempt when that one is not in state."""
    attempts = state.get("attempts", [])
    if not attempts:
        return None
    repro = state.get("repro")
    match = attempt_by_no(attempts, repro.final_attempt_no if repro else None)
    return match if match is not None else attempts[-1]


def _run(attempt: SpecAttempt | None, target: str) -> TargetRun | None:
    if attempt is None or attempt.calibrate is None:
        return None
    return next((run for run in attempt.calibrate.runs if run.target == target), None)


def _failed_step(
    attempt: SpecAttempt | None, target: str
) -> tuple[TargetRun, StepResult] | None:
    run = _run(attempt, target)
    if run is None or run.status != "failed" or run.failed_step is None:
        return None
    if run.failed_step >= len(run.steps):
        return None
    return run, run.steps[run.failed_step]


def _without_actual(step: StepResult) -> list[str]:
    return [line.partition(", got ")[0] for line in step.failed_assertions]


def _oracle_step(attempt: SpecAttempt | None, target: str) -> str | None:
    failed = _failed_step(attempt, target)
    return failed[1].name if failed else None


def _secure_passes(attempt: SpecAttempt | None) -> tuple[int, int]:
    if attempt is None or attempt.calibrate is None:
        return 0, 0
    secure = [run for run in attempt.calibrate.runs if run.target == "secure"]
    return sum(run.status == "passed" for run in secure), len(secure)


def _baseline_passed(attempt: SpecAttempt | None) -> bool:
    run = _run(attempt, "vulnerable")
    return run is not None and run.status == "passed"


def _attempt_refs(state: VrState) -> list[str]:
    attempt = final_attempt(state)
    if attempt is None:
        return []
    return [f"attempt:{attempt.attempt_no}"]


def _attempt_refs_from_attempt(attempt: SpecAttempt | None) -> list[str]:
    return [f"attempt:{attempt.attempt_no}"] if attempt else []
