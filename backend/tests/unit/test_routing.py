from datetime import UTC, datetime

import pytest

from app.agent import routing
from app.agent.schemas.domain import (
    CoveredMatch,
    DuplicateMatch,
    HumanDecision,
    ReproOutcome,
    Routing,
    Screening,
    VerdictResult,
)
from app.agent.state import VrState


def _screening(decision: str) -> Screening:
    return Screening.model_validate(
        {
            "decision": decision,
            "out_of_scope_reason": None,
            "needs_info_reason": None,
            "reason": "",
            "mappings": [],
            "decided_by": "rule",
        }
    )


def _dup(confirmed: bool) -> DuplicateMatch:
    return DuplicateMatch(
        report_id="VR-0001",
        score=0.9,
        match_kind="exact",
        confirmed=confirmed,
        reason="",
    )


def _covered(covered: bool) -> CoveredMatch:
    return CoveredMatch(
        spec_id="VR-0001", report_id="VR-0001", run_ref="run-1", covered=covered
    )


def _repro(outcome: str) -> ReproOutcome:
    return ReproOutcome.model_validate(
        {
            "outcome": outcome,
            "final_attempt_no": None,
            "fixed_in_candidate": None,
            "attempts_used": 1,
            "last_error": None,
        }
    )


def _verdict(value: str) -> VerdictResult:
    return VerdictResult.model_validate(
        {
            "value": value,
            "confidence": "high",
            "rule_id": "V8.1",
            "reason": "",
            "evidence_refs": [],
        }
    )


def _decision(action: str) -> HumanDecision:
    return HumanDecision.model_validate(
        {"action": action, "reason": "r", "decided_at": datetime.now(UTC)}
    )


@pytest.mark.parametrize(
    ("decision", "expected"),
    [
        ("testable", "dup_check"),
        ("out_of_scope", "decide_verdict"),
        ("needs_info", "decide_verdict"),
        ("invalid_endpoint", "decide_verdict"),
    ],
)
def test_route_after_screening(decision: str, expected: str) -> None:
    state: VrState = {"screening": _screening(decision)}
    assert routing.route_after_screening(state) == expected


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ({}, "reproduction"),
        ({"duplicates": [], "covered_by": []}, "reproduction"),
        (
            {"duplicates": [_dup(False)], "covered_by": [_covered(False)]},
            "reproduction",
        ),
        ({"duplicates": [_dup(False), _dup(True)]}, "decide_verdict"),
        ({"covered_by": [_covered(True)]}, "decide_verdict"),
    ],
)
def test_route_after_dup_check(state: VrState, expected: str) -> None:
    assert routing.route_after_dup_check(state) == expected


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        ("red", "triage_fanout"),
        ("not_vulnerable", "decide_verdict"),
        ("inconclusive", "decide_verdict"),
    ],
)
def test_route_after_reproduction(outcome: str, expected: str) -> None:
    state: VrState = {"repro": _repro(outcome)}
    assert routing.route_after_reproduction(state) == expected


@pytest.mark.parametrize(
    ("verdict", "review_all", "expected"),
    [
        ("confirmed_fix_verified", False, "human_review"),
        ("confirmed_not_fixed", False, "human_review"),
        ("not_reproduced", False, "auto_close"),
        ("duplicate", False, "auto_close"),
        ("inconclusive", True, "human_review"),
        ("confirmed_fix_verified", True, "human_review"),
    ],
)
def test_route_after_review_routing(
    verdict: str, review_all: bool, expected: str
) -> None:
    target = "human" if expected == "human_review" else "auto_close"
    state: VrState = {
        "verdict": _verdict(verdict),
        "routing": Routing(target=target, review_all=review_all),
    }
    assert routing.route_after_review_routing(state) == expected


@pytest.mark.parametrize(
    ("action", "verdict", "expected"),
    [
        ("approve", "confirmed_fix_verified", "integrate"),
        ("approve", "confirmed_not_fixed", "integrate"),
        ("approve", "not_reproduced", "close_approved"),
        ("reject", "confirmed_fix_verified", "rejected"),
        ("reject", "needs_info", "rejected"),
    ],
)
def test_route_after_human_review(action: str, verdict: str, expected: str) -> None:
    state: VrState = {"decision": _decision(action), "verdict": _verdict(verdict)}
    assert routing.route_after_human_review(state) == expected
