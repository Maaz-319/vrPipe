from typing import Any
from unittest.mock import patch

from evaluators.judge import (
    MAX_EVIDENCE_CHARS,
    JudgeCounts,
    build_judge_message,
    evidence_text,
    judge_claims,
    judge_counts,
    judge_summary,
)
from evaluators.metrics import Item, judge_rate
from labels import Label
from langchain_core.messages import AIMessage
from records import Outputs, RunEnv, RunRecord

from app.agent.nodes.summary import build_evidence_index
from app.agent.schemas.domain import Claim, Summary
from app.agent.state import VrState
from tests.conftest import ToolCallingFake
from tests.unit.test_summary import _state

ENV = RunEnv(models={"small": "s"}, exploitspec="0.2.0", vampi_commit="v", git_sha="g")


def _summary() -> Summary:
    return Summary(
        headline="BOLA confirmed",
        what_was_reported=[
            Claim(
                text="Any user can read another user's email",
                evidence_refs=["facts:claimed_impact"],
            )
        ],
        what_was_tested=[],
        how_it_was_reproduced=[
            Claim(
                text="The oracle failed on baseline",
                evidence_refs=["attempt:1/baseline/run:1/step:0"],
            ),
            Claim(
                text="Secure VAmPI returned 403", evidence_refs=["attempt:1/exchange:8"]
            ),
        ],
        baseline_vs_candidate=[],
        duplicates_and_related=[],
        severity=[Claim(text="Rated high", evidence_refs=[], unsupported=True)],
        responsible_code=[],
        recommended_next_action="Approve",
        model="m",
    )


def _judged_state() -> VrState:
    return {**_state(), "summary": _summary()}


def _judge_answer(answers: list[dict[str, str]]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": "JudgeOut", "args": {"answers": answers}, "id": "j1"}],
        response_metadata={"model_name": "fake-judge"},
        usage_metadata={"input_tokens": 50, "output_tokens": 5, "total_tokens": 55},
    )


def test_every_evidence_ref_the_summary_may_cite_resolves() -> None:
    state = _state()

    missing = [
        ref for ref in build_evidence_index(state) if evidence_text(state, ref) is None
    ]

    assert missing == []


def test_evidence_text_reads_real_content() -> None:
    state = _state()

    assert evidence_text(state, "attempt:1/spec") == "id: VR-1\n"
    assert "denied" in (evidence_text(state, "attempt:1/exchange:8") or "")
    assert "request_headers" not in (evidence_text(state, "attempt:1/exchange:8") or "")
    assert "status != 200" in (
        evidence_text(state, "attempt:1/baseline/run:1/step:0") or ""
    )
    assert "no owner check" in (
        evidence_text(state, "code:models/user_model.py#json") or ""
    )


def test_evidence_text_is_none_for_unknown_refs() -> None:
    state = _state()

    assert evidence_text(state, "attempt:9/spec") is None
    assert evidence_text(state, "attempt:1/exchange:99") is None
    assert evidence_text(state, "dup:VR-9999") is None
    assert evidence_text(state, "nonsense") is None


def test_evidence_text_is_cut_when_long() -> None:
    state = _state()
    state.get("attempts", [])[0].yaml = "x" * (MAX_EVIDENCE_CHARS * 2)

    text = evidence_text(state, "attempt:1/spec") or ""

    assert len(text) < MAX_EVIDENCE_CHARS + 10
    assert text.endswith("[cut]")


def test_judge_claims_follow_section_order_with_stable_ids() -> None:
    claims = judge_claims(_summary())

    assert [claim["id"] for claim in claims] == ["c1", "c2", "c3", "c4"]
    assert [claim["section"] for claim in claims] == [
        "what_was_reported",
        "how_it_was_reproduced",
        "how_it_was_reproduced",
        "severity",
    ]


def test_judge_message_wraps_evidence_as_untrusted_and_marks_missing() -> None:
    state = _judged_state()
    claims = judge_claims(_summary())
    claims[0]["refs"].append("dup:VR-9999")

    message = build_judge_message(claims, state)

    assert "<untrusted_evidence>" in message
    assert "(missing)" in message
    assert "denied" in message


async def test_judge_summary_maps_answers_and_leaves_unanswered_claims_null() -> None:
    model = ToolCallingFake(
        messages=iter(
            [
                _judge_answer(
                    [
                        {
                            "claim_id": "c1",
                            "answer": "supported",
                            "reason": "impact is stated",
                        },
                        {
                            "claim_id": "c2",
                            "answer": "partly",
                            "reason": "only one run",
                        },
                        {
                            "claim_id": "c4",
                            "answer": "unsupported",
                            "reason": "no evidence",
                        },
                    ]
                )
            ]
        )
    )

    with patch("app.agent.llm.get_model", autospec=True, return_value=model):
        judge = await judge_summary(_judged_state())

    assert judge is not None
    assert judge["model"] == "fake-judge"
    assert [claim["answer"] for claim in judge["claims"]] == [
        "supported",
        "partly",
        None,
        "unsupported",
    ]
    assert judge_counts(judge) == JudgeCounts(
        supported=1, partly=1, unsupported=1, judged=3
    )


async def test_judge_summary_skips_reports_without_a_summary() -> None:
    assert await judge_summary(_state()) is None


def _item(judge: dict[str, Any] | None) -> Item:
    label = Label.model_validate(
        {
            "id": "E-001",
            "split": "test",
            "file": "reports/E-001.md",
            "category": "real",
            "expected_verdict": "confirmed_not_fixed",
            "vuln_class": "bola",
            "operation_ids": [],
            "methods": [],
            "duplicate_of": None,
            "covered_by": None,
            "code_locations": [],
            "severity_band": None,
            "vampi_vuln_ref": None,
            "canary": None,
            "labeled_by": "MA",
            "reviewed_by": "SA",
        }
    )
    record = RunRecord(
        report_id="E-001",
        experiment="full_rag_on",
        run=1,
        eval_version="v",
        status="ok",
        outputs=Outputs(verdict="confirmed_not_fixed"),
        env=ENV,
        judge=judge,
        ran_by="MA",
        finished_at="2026-12-13T00:00:00Z",
    )
    return Item(label, record)


def _judge(*answers: str | None) -> dict[str, Any]:
    return {
        "model": "j",
        "claims": [{"id": f"c{n}", "answer": a} for n, a in enumerate(answers)],
    }


def test_judge_rates_pool_claims_over_reports() -> None:
    items = [
        _item(_judge("supported", "supported", "unsupported")),
        _item(_judge("partly", None)),
    ]

    supported = judge_rate("supported")(items)
    unsupported = judge_rate("unsupported")(items)

    assert supported is not None and unsupported is not None
    assert (supported.value, supported.n) == (0.5, 2)
    assert unsupported.value == 0.25


def test_judge_rates_are_absent_without_judge_answers() -> None:
    items = [_item(None), _item({"model": "j", "error": "no valid JudgeOut"})]

    assert judge_rate("supported")(items) is None
    assert judge_counts({"model": "j", "error": "x"}) is None
