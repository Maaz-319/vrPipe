import json
from typing import Any

from app.agent.cvss import assess
from app.agent.events import emit_llm_call
from app.agent.llm import structured
from app.agent.prompt_loader import load_prompt
from app.agent.schemas.domain import ReportFacts, ReproOutcome, SpecAttempt
from app.agent.schemas.llm import CvssOut
from app.agent.state import VrState

EXCERPT_CHARS = 400
MAX_EXCHANGES = 3


class MissingCvssInput(KeyError):
    """The cvss node ran before intake wrote the facts."""


async def triage_fanout(state: VrState) -> VrState:
    """Fan-out point for cvss and code_locate. Writes nothing."""
    return {}


async def cvss(state: VrState) -> VrState:
    """Score a reproduced report: the large tier picks the metrics, `cvss` computes the score (§6.6)."""
    facts = state.get("facts")
    if facts is None:
        raise MissingCvssInput("facts")
    evidence = observed_evidence(
        final_attempt(state.get("attempts") or [], state.get("repro"))
    )
    result = await structured(
        "large",
        CvssOut,
        system=load_prompt("cvss"),
        user=build_cvss_message(facts, evidence),
        node="cvss",
    )
    emit_llm_call("cvss", "large", result)
    return {"cvss": assess(result.value, claimed_severity=facts.claimed_severity)}


async def code_locate(state: VrState) -> VrState:
    """Stub: no code locations."""
    return {"code_locations": []}


def final_attempt(
    attempts: list[SpecAttempt], repro: ReproOutcome | None
) -> SpecAttempt | None:
    """The attempt the outcome points at, if it is still in state."""
    if repro is None or repro.final_attempt_no is None:
        return None
    return next(
        (
            attempt
            for attempt in attempts
            if attempt.attempt_no == repro.final_attempt_no
        ),
        None,
    )


def observed_evidence(attempt: SpecAttempt | None) -> dict[str, Any]:
    """What the run showed on the vulnerable target: the failed oracle step and the last responses."""
    if attempt is None or attempt.calibrate is None:
        return {}
    baseline = next(
        (run for run in attempt.calibrate.runs if run.target == "vulnerable"), None
    )
    if baseline is None:
        return {}
    failed = next(
        (step for step in baseline.steps if step.index == baseline.failed_step), None
    )
    seqs = set(baseline.exchange_seqs)
    exchanges = [
        exchange for exchange in attempt.calibrate.exchanges if exchange.seq in seqs
    ][-MAX_EXCHANGES:]
    return {
        "baseline_status": baseline.status,
        "failed_step": None
        if failed is None
        else {
            "name": failed.name,
            "is_oracle": failed.is_oracle,
            "failed_assertions": failed.failed_assertions,
        },
        "exchanges": [
            {
                "method": exchange.method,
                "path": exchange.path,
                "status": exchange.status,
                "response_excerpt": (exchange.response_body or "")[:EXCERPT_CHARS],
            }
            for exchange in exchanges
        ],
    }


def build_cvss_message(facts: ReportFacts, evidence: dict[str, Any]) -> str:
    """The human message: the facts without the claimed severity, plus the observed evidence."""
    scored = facts.model_dump(mode="json")
    scored.pop("claimed_severity", None)
    scored.pop("claimed_cvss_vector", None)
    return (
        f"<report_facts>{json.dumps(scored)}</report_facts>\n"
        f"<observed_evidence>{json.dumps(evidence)}</observed_evidence>"
    )
