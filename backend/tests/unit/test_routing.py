from datetime import UTC, datetime
from typing import Literal
from unittest.mock import patch

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END

from app.agent import routing
from app.agent.graph import build_graph
from app.agent.nodes import routing as routing_node
from app.agent.sandbox import RUNNER_CONFIG_KEY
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
from app.rag.runtime import STORE_CONFIG_KEY
from app.runner_client import FakeRunner
from tests.conftest import RecordingStore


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
    assert routing.route_after_review_routing(state, {}) == expected


def test_route_after_review_routing_ends_in_eval_mode() -> None:
    state: VrState = {
        "verdict": _verdict("confirmed_fix_verified"),
        "routing": Routing(target="human", review_all=True),
    }
    config: RunnableConfig = {"configurable": {routing.EVAL_MODE_KEY: True}}
    assert routing.route_after_review_routing(state, config) == END


@pytest.mark.parametrize(
    ("verdict", "review_all", "target"),
    [
        ("confirmed_fix_verified", False, "human"),
        ("confirmed_not_fixed", False, "human"),
        ("not_reproduced", False, "auto_close"),
        ("not_reproduced", True, "human"),
    ],
)
async def test_review_routing_reads_review_all_and_emits_routing(
    verdict: str, review_all: bool, target: Literal["human", "auto_close"]
) -> None:
    config: RunnableConfig = {"configurable": {}}
    with (
        patch.object(
            routing_node, "read_review_all", autospec=True, return_value=review_all
        ) as read,
        patch.object(routing_node, "emit_event", autospec=True) as emitted,
    ):
        update = await routing_node.review_routing(
            {"verdict": _verdict(verdict)}, config
        )
    read.assert_awaited_once_with(config)
    assert update == {"routing": Routing(target=target, review_all=review_all)}
    emitted.assert_called_once_with(
        "routing", "review_routing", {"target": target, "review_all": review_all}
    )


async def test_review_routing_needs_verdict() -> None:
    with pytest.raises(routing.MissingStateError):
        await routing_node.review_routing({}, {"configurable": {}})


@pytest.mark.usefixtures(
    "offline_reproduction",
    "offline_intake_screening",
    "offline_summary",
    "offline_review_all",
)
@pytest.mark.parametrize(
    ("eval_mode", "last_node"), [(True, "review_routing"), (False, "auto_close")]
)
async def test_graph_stops_after_review_routing_only_in_eval_mode(
    eval_mode: bool, last_node: str, rag_store: RecordingStore
) -> None:
    graph = build_graph(InMemorySaver())
    config: RunnableConfig = {
        "configurable": {
            "thread_id": "VR-0001",
            RUNNER_CONFIG_KEY: FakeRunner(),
            STORE_CONFIG_KEY: rag_store,
            routing.EVAL_MODE_KEY: eval_mode,
        }
    }
    nodes = [
        node
        async for chunk in graph.astream(
            {"report_id": "VR-0001", "source": "app", "report_md": "# report"},
            config,
            stream_mode="updates",
        )
        for node in chunk
    ]
    state = await graph.aget_state(config)
    assert nodes[-1] == last_node
    assert state.next == ()
    assert not state.interrupts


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
