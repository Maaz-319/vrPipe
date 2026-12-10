from typing import Literal

from langchain_core.runnables import RunnableConfig

from app.agent.schemas.domain import VerdictResult
from app.agent.schemas.enums import CONFIRMED_VERDICTS
from app.agent.state import VrState

EVAL_MODE_KEY = "eval_mode"


class MissingStateError(KeyError):
    """A routing function or the verdict rules ran before the node that writes their input."""


def route_after_screening(state: VrState) -> Literal["dup_check", "decide_verdict"]:
    """Untestable reports skip straight to the verdict."""
    screening = state.get("screening")
    if screening is None:
        raise MissingStateError("screening")
    if screening.decision != "testable":
        return "decide_verdict"
    return "dup_check"


def route_after_dup_check(state: VrState) -> Literal["reproduction", "decide_verdict"]:
    """A covered match or a confirmed duplicate skips reproduction."""
    covered = any(match.covered for match in state.get("covered_by", []))
    duplicate = any(match.confirmed for match in state.get("duplicates", []))
    if covered or duplicate:
        return "decide_verdict"
    return "reproduction"


def route_after_reproduction(
    state: VrState,
) -> Literal["triage_fanout", "decide_verdict"]:
    """Only a RED baseline goes on to CVSS and code locate."""
    repro = state.get("repro")
    if repro is None:
        raise MissingStateError("repro")
    if repro.outcome == "red":
        return "triage_fanout"
    return "decide_verdict"


def review_target(
    verdict: VerdictResult, review_all: bool
) -> Literal["human", "auto_close"]:
    """Confirmed verdicts, or every verdict when review_all is on, go to a human."""
    if verdict.value in CONFIRMED_VERDICTS or review_all:
        return "human"
    return "auto_close"


def route_after_review_routing(
    state: VrState, config: RunnableConfig
) -> Literal["human_review", "auto_close", "__end__"]:
    """Eval runs stop here. Otherwise confirmed verdicts, or every verdict when review_all is on, go to a human."""
    if config.get("configurable", {}).get(EVAL_MODE_KEY):
        return "__end__"
    verdict = state.get("verdict")
    routing = state.get("routing")
    if verdict is None or routing is None:
        raise MissingStateError("verdict" if verdict is None else "routing")
    if review_target(verdict, routing.review_all) == "human":
        return "human_review"
    return "auto_close"


def route_after_human_review(
    state: VrState,
) -> Literal["integrate", "close_approved", "rejected"]:
    """Approve on a Confirmed verdict opens a PR; other approvals just close."""
    decision = state.get("decision")
    verdict = state.get("verdict")
    if decision is None or verdict is None:
        raise MissingStateError("decision" if decision is None else "verdict")
    if decision.action == "reject":
        return "rejected"
    if verdict.value in CONFIRMED_VERDICTS:
        return "integrate"
    return "close_approved"
