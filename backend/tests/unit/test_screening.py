from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage

from app.agent.nodes import screening
from app.agent.openapi_index import OpenApiOperation
from app.agent.schemas.domain import ReportFacts
from app.agent.schemas.llm import EndpointClaimOut, ScreeningOut
from tests.conftest import ToolCallingFake

OPERATIONS = [
    OpenApiOperation("books.get", "GET", "/books/v1/{book_title}"),
    OpenApiOperation("users.list", "GET", "/users/v1"),
]


def _facts(endpoints: list[EndpointClaimOut], distinct: int = 1) -> ReportFacts:
    return ReportFacts(
        title="t",
        vuln_class="bola",
        endpoints=endpoints,
        required_role="unknown",
        preconditions=[],
        steps=[],
        claimed_impact="",
        expected_secure_behavior="",
        claimed_severity=None,
        claimed_cvss_vector=None,
        version_referenced=None,
        distinct_vulnerabilities=distinct,
        model="m",
    )


def _answer(args: dict[str, object]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": "ScreeningOut", "args": args, "id": "c1"}],
        response_metadata={"model_name": "fake-small"},
    )


GET_BOOK = EndpointClaimOut(method="GET", path="/books/v1/{book_title}")
DELETE_BOOK = EndpointClaimOut(method="DELETE", path="/books/v1/{book_title}")


@pytest.mark.parametrize(
    ("facts", "decision", "out_of_scope", "needs_info"),
    [
        (_facts([], distinct=2), "out_of_scope", "multiple_vulnerabilities", None),
        (_facts([]), "needs_info", None, "no_endpoint"),
        (_facts([DELETE_BOOK]), "invalid_endpoint", None, None),
    ],
)
async def test_rules_decide_without_llm(
    facts: ReportFacts, decision: str, out_of_scope: str | None, needs_info: str | None
) -> None:
    with patch.object(screening, "structured", autospec=True) as structured:
        result = await screening.run_screening(facts, OPERATIONS)

    structured.assert_not_called()
    assert result.decision == decision
    assert result.out_of_scope_reason == out_of_scope
    assert result.needs_info_reason == needs_info
    assert result.decided_by == "rule"


def test_invalid_endpoint_keeps_mappings() -> None:
    facts = _facts([DELETE_BOOK])
    matches = [screening.map_claim("DELETE", DELETE_BOOK.path, OPERATIONS)]

    result = screening.screen_by_rules(facts, matches)

    assert result is not None
    assert [m.operation_id for m in result.mappings] == ["books.get"]
    assert [m.method_matches for m in result.mappings] == [False]


def test_no_rule_fires_when_one_claim_maps() -> None:
    claims = [DELETE_BOOK, GET_BOOK]
    matches = [screening.map_claim(c.method, c.path, OPERATIONS) for c in claims]

    assert screening.screen_by_rules(_facts(claims), matches) is None


async def test_llm_decides_when_no_rule_fires() -> None:
    model = ToolCallingFake(
        messages=iter(
            [
                _answer(
                    {
                        "decision": "testable",
                        "out_of_scope_reason": "infra_or_config",
                        "needs_info_reason": "no_behavior",
                        "reason": "Clear BOLA claim.",
                    }
                )
            ]
        )
    )
    with (
        patch("app.agent.llm.get_model", autospec=True, return_value=model),
        patch.object(screening, "emit_llm_call", autospec=True) as emitted,
    ):
        result = await screening.run_screening(_facts([GET_BOOK]), OPERATIONS)

    assert result.decision == "testable"
    assert result.out_of_scope_reason is None
    assert result.needs_info_reason is None
    assert result.decided_by == "llm"
    assert [m.operation_id for m in result.mappings] == ["books.get"]
    emitted.assert_called_once()
    user = model.seen[0][1].content
    assert isinstance(user, str)
    assert "<report_facts>" in user
    assert "books.get" in user


def test_llm_answer_keeps_its_own_reason() -> None:
    answer = ScreeningOut(
        decision="out_of_scope",
        out_of_scope_reason="unsupported_class",
        needs_info_reason="no_behavior",
        reason="ReDoS.",
    )

    result = screening.from_llm(answer, [])

    assert result.out_of_scope_reason == "unsupported_class"
    assert result.needs_info_reason is None


async def test_screening_node_needs_facts() -> None:
    with pytest.raises(screening.MissingScreeningInput):
        await screening.screening({})
