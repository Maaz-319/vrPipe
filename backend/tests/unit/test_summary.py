from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage

from app.agent.nodes import summary
from app.agent.schemas.domain import (
    AttemptPrechecks,
    ClaimCheck,
    CodeLocation,
    CoveredMatch,
    CvssAssessment,
    CvssMetric,
    DuplicateMatch,
    RelatedReport,
    ReportFacts,
    Screening,
    SpecAttempt,
    VerdictResult,
)
from app.agent.schemas.llm import ClaimOut, EndpointClaimOut, SummaryOut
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


def _facts() -> ReportFacts:
    return ReportFacts(
        title="BOLA on the email endpoint",
        vuln_class="bola",
        endpoints=[EndpointClaimOut(method="GET", path="/users/v1/{username}/email")],
        required_role="authenticated_user",
        preconditions=["two users"],
        steps=["log in", "read the email"],
        claimed_impact="read another user's email",
        expected_secure_behavior="403 for other users",
        claimed_severity="high",
        claimed_cvss_vector=None,
        version_referenced=None,
        distinct_vulnerabilities=1,
        model="m",
    )


def _screening() -> Screening:
    return Screening(
        decision="testable",
        out_of_scope_reason=None,
        needs_info_reason=None,
        reason="testable",
        mappings=[],
        decided_by="llm",
    )


def _verdict() -> VerdictResult:
    return VerdictResult(
        value="confirmed_not_fixed",
        confidence="high",
        rule_id="R1",
        reason="RED on baseline",
        evidence_refs=["attempt:1"],
    )


def _attempt() -> SpecAttempt:
    return SpecAttempt(
        attempt_no=1,
        yaml="id: VR-1\n",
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
            reason="matches",
            passed=True,
            model="m",
        ),
        calibrate=CalibrateResult(
            exit_code=0,
            stopped_at="RED",
            runs=[
                TargetRun(
                    target="vulnerable",
                    run_no=1,
                    status="failed",
                    failed_step=0,
                    failed_step_is_oracle=True,
                    steps=[
                        StepResult(
                            index=0,
                            name="oracle",
                            is_oracle=True,
                            status="failed",
                            failed_assertions=["status != 200"],
                            duration_ms=3,
                        )
                    ],
                    exchange_seqs=[7],
                ),
                TargetRun(
                    target="secure",
                    run_no=1,
                    status="passed",
                    failed_step=None,
                    failed_step_is_oracle=None,
                    steps=[
                        StepResult(
                            index=0,
                            name="oracle",
                            is_oracle=True,
                            status="passed",
                            failed_assertions=[],
                            duration_ms=2,
                        )
                    ],
                    exchange_seqs=[8],
                ),
            ],
            exchanges=[
                Exchange(
                    seq=7,
                    target="vulnerable",
                    method="GET",
                    path="/users/v1/x/email",
                    status=200,
                    request_headers={},
                    request_body=None,
                    response_body="secret",
                    ms=4,
                ),
                Exchange(
                    seq=8,
                    target="secure",
                    method="GET",
                    path="/users/v1/x/email",
                    status=403,
                    request_headers={},
                    request_body=None,
                    response_body="denied",
                    ms=4,
                ),
            ],
            raw={},
            command=["exploitspec"],
            exploitspec_version="0.2.0",
            duration_ms=10,
        ),
        outcome="red_not_fixed",
        error=None,
        created_at=datetime.now(UTC),
    )


def _state() -> VrState:
    return {
        "report_id": "VR-1",
        "report_md": "# Report\nRead another user's email.",
        "facts": _facts(),
        "screening": _screening(),
        "attempts": [_attempt()],
        "cvss": CvssAssessment(
            vector="CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N",
            base_score=7.5,
            rating="high",
            metrics=[CvssMetric(metric="AV", value="N", why="over HTTP")],
            claimed_severity="high",
        ),
        "code_locations": [
            CodeLocation(
                file="models/user_model.py",
                function="json",
                start_line=1,
                end_line=2,
                role="handler",
                why="no owner check",
                rank=1,
            )
        ],
        "duplicates": [
            DuplicateMatch(
                report_id="VR-0007",
                score=0.95,
                match_kind="exact",
                confirmed=True,
                reason="same endpoint",
            )
        ],
        "related": [
            RelatedReport(
                report_id="VR-0008",
                score=0.7,
                match_kind="semantic",
                verdict="confirmed_not_fixed",
                status="approved_pr_opened",
            )
        ],
        "covered_by": [
            CoveredMatch(
                spec_id="VR-0003",
                report_id="VR-0003",
                run_ref="run:1",
                covered=True,
            )
        ],
        "verdict": _verdict(),
    }


def test_build_evidence_index_lists_every_ref_family() -> None:
    index = summary.build_evidence_index(_state())

    assert {
        "facts:title",
        "facts:endpoints",
        "screening",
        "attempt:1",
        "attempt:1/spec",
        "claim_check:1",
        "attempt:1/baseline/run:1/step:0",
        "attempt:1/candidate/run:1/step:0",
        "attempt:1/exchange:7",
        "attempt:1/exchange:8",
        "dup:VR-0007",
        "related:VR-0008",
        "covered:VR-0003",
        "cvss:AV",
        "code:models/user_model.py#json",
        "verdict",
    } <= index.keys()
    assert index["attempt:1/baseline/run:1/step:0"].kind == "step"
    assert (
        index["attempt:1/baseline/run:1/step:0"].ui_anchor
        == "attempt-1-baseline-run-1-step-0"
    )
    assert index["code:models/user_model.py#json"].ui_anchor == (
        "code-models-user_model-py-json"
    )
    assert index["cvss:AV"].kind == "cvss"
    assert index["dup:VR-0007"].kind == "dup"
    assert index["verdict"].kind == "verdict"


def test_build_evidence_index_skips_null_facts_and_absent_sections() -> None:
    facts = _facts()
    index = summary.build_evidence_index(
        {"facts": facts, "screening": _screening(), "verdict": _verdict()}
    )

    assert "facts:claimed_cvss_vector" not in index
    assert "facts:version_referenced" not in index
    assert "attempt:1" not in index
    assert "cvss:AV" not in index
    assert "dup:VR-0007" not in index
    assert "verdict" in index


def test_check_claims_drops_invented_refs_and_flags_claims_left_empty() -> None:
    index = summary.build_evidence_index(_state())
    out = SummaryOut(
        headline="Confirmed BOLA",
        what_was_reported=[
            ClaimOut(text="valid", evidence_refs=["attempt:1"]),
            ClaimOut(text="invalid", evidence_refs=["attempt:99"]),
            ClaimOut(text="empty", evidence_refs=[]),
            ClaimOut(text="mixed", evidence_refs=["attempt:99", "screening"]),
        ],
        what_was_tested=[],
        how_it_was_reproduced=[],
        baseline_vs_candidate=[],
        duplicates_and_related=[],
        severity=[],
        responsible_code=[],
        recommended_next_action="Open the PR",
    )

    result = summary.check_claims(out, index, model="small")

    assert [claim.unsupported for claim in result.what_was_reported] == [
        False,
        True,
        True,
        False,
    ]
    assert result.what_was_reported[1].evidence_refs == []
    assert result.what_was_reported[3].evidence_refs == ["screening"]
    assert result.model == "small"


async def test_summary_node_returns_summary_and_index() -> None:
    answer = SummaryOut(
        headline="Confirmed BOLA on the email endpoint",
        what_was_reported=[
            ClaimOut(text="Read another user's email", evidence_refs=["attempt:1"])
        ],
        what_was_tested=[
            ClaimOut(text="GET the email endpoint", evidence_refs=["attempt:1/spec"])
        ],
        how_it_was_reproduced=[
            ClaimOut(
                text="RED on the baseline",
                evidence_refs=["attempt:1/baseline/run:1/step:0"],
            )
        ],
        baseline_vs_candidate=[
            ClaimOut(
                text="403 on the secure build",
                evidence_refs=["attempt:1/candidate/run:1/step:0"],
            )
        ],
        duplicates_and_related=[],
        severity=[ClaimOut(text="High", evidence_refs=["cvss:AV"])],
        responsible_code=[
            ClaimOut(
                text="No owner check",
                evidence_refs=["code:models/user_model.py#json"],
            )
        ],
        recommended_next_action="Open the PR",
    )
    model = ToolCallingFake(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "SummaryOut",
                            "args": answer.model_dump(),
                            "id": "c1",
                        }
                    ],
                    response_metadata={"model_name": "fake-small"},
                )
            ]
        )
    )
    with (
        patch("app.agent.llm.get_model", autospec=True, return_value=model),
        patch.object(summary, "emit_llm_call", autospec=True) as emitted,
    ):
        result = await summary.summary(_state())

    built = result.get("summary")
    index = result.get("evidence_index")
    assert built is not None
    assert index is not None
    assert built.headline == "Confirmed BOLA on the email endpoint"
    assert built.model == "fake-small"
    assert built.what_was_reported[0].unsupported is False
    assert "attempt:1/baseline/run:1/step:0" in index
    emitted.assert_called_once()
    user = model.seen[0][1].content
    assert isinstance(user, str)
    assert "<untrusted_report>" in user
    assert "<untrusted_response><attempts>" in user
    assert "<untrusted_history><duplicates>" in user
    assert '"target": "vulnerable"' not in user
    assert "<evidence>" in user


async def test_summary_node_needs_required_state() -> None:
    with pytest.raises(summary.MissingSummaryInput):
        await summary.summary({})
