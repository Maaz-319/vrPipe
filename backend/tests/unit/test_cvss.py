from datetime import UTC, datetime
from typing import Any, Literal
from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage

from app.agent.cvss import assess, build_vector, rating_from
from app.agent.nodes import triage
from app.agent.schemas.domain import (
    AttemptPrechecks,
    ReportFacts,
    ReproOutcome,
    SpecAttempt,
)
from app.agent.schemas.llm import CvssOut
from app.agent.schemas.runner import (
    CalibrateResult,
    Exchange,
    Prechecks,
    StepResult,
    TargetRun,
    ValidateResult,
)
from app.agent.state import VrState
from tests.conftest import ToolCallingFake

StepStatus = Literal["passed", "failed", "error", "skipped"]

BOLA: dict[str, Any] = {
    "attack_vector": "N",
    "attack_complexity": "L",
    "privileges_required": "L",
    "user_interaction": "N",
    "scope": "U",
    "confidentiality": "H",
    "integrity": "N",
    "availability": "N",
}
FULL: dict[str, Any] = {
    "attack_vector": "N",
    "attack_complexity": "L",
    "privileges_required": "N",
    "user_interaction": "N",
    "scope": "U",
    "confidentiality": "H",
    "integrity": "H",
    "availability": "H",
}
NONE: dict[str, Any] = {
    "attack_vector": "P",
    "attack_complexity": "H",
    "privileges_required": "H",
    "user_interaction": "R",
    "scope": "U",
    "confidentiality": "N",
    "integrity": "N",
    "availability": "N",
}


def _out(values: dict[str, Any]) -> CvssOut:
    return CvssOut.model_validate(
        {**values, **{f"{field}_why": f"why {field}" for field in values}}
    )


def _facts(**overrides: Any) -> ReportFacts:
    data: dict[str, Any] = {
        "title": "BOLA on another user's book",
        "vuln_class": "bola",
        "endpoints": [],
        "required_role": "authenticated_user",
        "preconditions": [],
        "steps": [],
        "claimed_impact": "Read another user's book",
        "expected_secure_behavior": "Only the owner can read it",
        "claimed_severity": "Critical (CVSS 9.8)",
        "claimed_cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "version_referenced": None,
        "distinct_vulnerabilities": 1,
        "model": "fake-large",
    }
    return ReportFacts(**{**data, **overrides})


def _step(index: int, status: StepStatus, assertions: list[str]) -> StepResult:
    return StepResult(
        index=index,
        name="oracle: attacker cannot read the victim's book",
        is_oracle=True,
        status=status,
        failed_assertions=assertions,
        duration_ms=10,
    )


def _exchange(seq: int) -> Exchange:
    return Exchange(
        seq=seq,
        target="vulnerable",
        method="GET",
        path="/books/v1/secret",
        status=200,
        request_headers={},
        request_body=None,
        response_body='{"title": "secret"}',
        ms=12,
    )


def _calibrate() -> CalibrateResult:
    baseline = TargetRun(
        target="vulnerable",
        run_no=1,
        status="failed",
        failed_step=1,
        failed_step_is_oracle=True,
        steps=[
            StepResult(
                index=0,
                name="log in as attacker",
                is_oracle=False,
                status="passed",
                failed_assertions=[],
                duration_ms=5,
            ),
            _step(1, "failed", ["status: expected 404, actual 200"]),
        ],
        exchange_seqs=[2, 3, 4, 5],
    )
    secure = TargetRun(
        target="secure",
        run_no=2,
        status="passed",
        failed_step=None,
        failed_step_is_oracle=None,
        steps=[_step(1, "passed", [])],
        exchange_seqs=[6],
    )
    return CalibrateResult(
        exit_code=0,
        stopped_at=None,
        runs=[baseline, secure],
        exchanges=[_exchange(seq) for seq in range(1, 7)],
        raw={},
        command=["exploitspec", "calibrate"],
        exploitspec_version="ExploitSpec v0.2.0",
        duration_ms=900,
    )


def _attempt(no: int) -> SpecAttempt:
    return SpecAttempt(
        attempt_no=no,
        yaml="version: '1'",
        prechecks=_prechecks(),
        claim_check=None,
        calibrate=_calibrate(),
        outcome="red_fix_verified",
        error=None,
        created_at=datetime.now(UTC),
    )


def _prechecks() -> AttemptPrechecks:
    return AttemptPrechecks(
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
    )


@pytest.mark.parametrize(
    ("values", "vector", "score", "rating"),
    [
        (BOLA, "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N", 6.5, "medium"),
        (FULL, "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", 9.8, "critical"),
        (NONE, "CVSS:3.1/AV:P/AC:H/PR:H/UI:R/S:U/C:N/I:N/A:N", 0.0, "none"),
    ],
)
def test_library_scores_known_vectors(
    values: dict[str, str], vector: str, score: float, rating: str
) -> None:
    answer = _out(values)

    assessment = assess(answer, claimed_severity="High")

    assert build_vector(answer) == vector
    assert assessment.vector == vector
    assert assessment.base_score == score
    assert assessment.rating == rating
    assert assessment.claimed_severity == "High"


def test_assessment_keeps_one_reason_per_metric_in_vector_order() -> None:
    assessment = assess(_out(BOLA), claimed_severity=None)

    assert [metric.metric for metric in assessment.metrics] == [
        "AV",
        "AC",
        "PR",
        "UI",
        "S",
        "C",
        "I",
        "A",
    ]
    assert [metric.value for metric in assessment.metrics] == [
        "N",
        "L",
        "L",
        "N",
        "U",
        "H",
        "N",
        "N",
    ]
    assert assessment.metrics[0].why == "why attack_vector"


@pytest.mark.parametrize(
    ("word", "rating"),
    [
        ("None", "none"),
        ("Low", "low"),
        ("Medium", "medium"),
        ("High", "high"),
        ("Critical", "critical"),
    ],
)
def test_rating_maps_the_library_words(word: str, rating: str) -> None:
    assert rating_from(word) == rating


async def test_node_scores_from_observed_evidence() -> None:
    model = ToolCallingFake(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "CvssOut",
                            "args": {
                                **BOLA,
                                **{f"{field}_why": f"why {field}" for field in BOLA},
                            },
                            "id": "c1",
                        }
                    ],
                    response_metadata={"model_name": "fake-large"},
                )
            ]
        )
    )
    state: VrState = {
        "facts": _facts(),
        "attempts": [_attempt(1), _attempt(2)],
        "repro": ReproOutcome(
            outcome="red",
            final_attempt_no=2,
            fixed_in_candidate=True,
            attempts_used=2,
            last_error=None,
        ),
    }

    with (
        patch("app.agent.llm.get_model", autospec=True, return_value=model),
        patch.object(triage, "emit_llm_call", autospec=True) as emitted,
    ):
        update = await triage.cvss(state)

    assessment = update.get("cvss")
    assert assessment is not None
    assert assessment.vector == "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N"
    assert assessment.base_score == 6.5
    assert assessment.rating == "medium"
    assert assessment.claimed_severity == "Critical (CVSS 9.8)"
    emitted.assert_called_once()
    user = model.seen[0][1].content
    assert isinstance(user, str)
    assert "<report_facts>" in user
    assert "<observed_evidence>" in user
    assert "status: expected 404, actual 200" in user
    assert "Critical" not in user
    assert "9.8" not in user


async def test_node_needs_facts() -> None:
    with pytest.raises(triage.MissingCvssInput):
        await triage.cvss({})


def test_evidence_takes_the_failed_oracle_step_and_last_baseline_exchanges() -> None:
    evidence = triage.observed_evidence(_attempt(1))

    assert evidence["baseline_status"] == "failed"
    assert evidence["failed_step"] == {
        "name": "oracle: attacker cannot read the victim's book",
        "is_oracle": True,
        "failed_assertions": ["status: expected 404, actual 200"],
    }
    assert [item["response_excerpt"] for item in evidence["exchanges"]] == [
        '{"title": "secret"}',
        '{"title": "secret"}',
        '{"title": "secret"}',
    ]


def test_evidence_is_empty_without_a_calibrated_attempt() -> None:
    assert triage.observed_evidence(None) == {}


def test_final_attempt_follows_the_outcome() -> None:
    attempts = [_attempt(1), _attempt(2)]
    repro = ReproOutcome(
        outcome="red",
        final_attempt_no=1,
        fixed_in_candidate=True,
        attempts_used=2,
        last_error=None,
    )

    assert triage.final_attempt(attempts, repro) is attempts[0]
    assert triage.final_attempt(attempts, None) is None
