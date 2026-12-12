import json
from typing import Any

from app.agent.cvss import assess
from app.agent.events import emit_llm_call
from app.agent.llm import structured
from app.agent.prompt_loader import load_prompt
from app.agent.schemas.domain import ReportFacts, SpecAttempt
from app.agent.schemas.llm import CvssOut
from app.agent.schemas.runner import TargetRun
from app.agent.state import VrState
from app.agent.tools.exploitspec import step_response_excerpt
from app.agent.verdict import final_attempt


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
    attempt = final_attempt(state)
    result = await structured(
        "large",
        CvssOut,
        system=load_prompt("cvss"),
        user=build_cvss_message(
            facts, observed_evidence(attempt), oracle_response(attempt)
        ),
        node="cvss",
    )
    emit_llm_call("cvss", "large", result)
    return {"cvss": assess(result.value, claimed_severity=facts.claimed_severity)}


async def code_locate(state: VrState) -> VrState:
    """Stub: no code locations."""
    return {"code_locations": []}


def baseline_run(attempt: SpecAttempt | None) -> TargetRun | None:
    """The run on the vulnerable target, if the attempt was calibrated."""
    if attempt is None or attempt.calibrate is None:
        return None
    return next(
        (run for run in attempt.calibrate.runs if run.target == "vulnerable"), None
    )


def observed_evidence(attempt: SpecAttempt | None) -> dict[str, Any]:
    """What the run showed on the vulnerable target: the failed oracle step and its request."""
    baseline = baseline_run(attempt)
    if attempt is None or attempt.calibrate is None or baseline is None:
        return {}
    failed = next(
        (step for step in baseline.steps if step.index == baseline.failed_step), None
    )
    seq = (
        baseline.exchange_seqs[baseline.failed_step]
        if baseline.failed_step is not None
        and baseline.failed_step < len(baseline.exchange_seqs)
        else None
    )
    exchange = next(
        (item for item in attempt.calibrate.exchanges if item.seq == seq), None
    )
    return {
        "baseline_status": baseline.status,
        "failed_step": None
        if failed is None
        else {
            "name": failed.name,
            "is_oracle": failed.is_oracle,
            "failed_assertions": failed.failed_assertions,
        },
        "oracle_request": None
        if exchange is None
        else {
            "method": exchange.method,
            "path": exchange.path,
            "status": exchange.status,
        },
    }


def oracle_response(attempt: SpecAttempt | None) -> str | None:
    """The oracle step's response body on the vulnerable target, wrapped as untrusted."""
    baseline = baseline_run(attempt)
    if attempt is None or attempt.calibrate is None or baseline is None:
        return None
    if baseline.failed_step is None:
        return None
    return step_response_excerpt(attempt.calibrate, baseline, baseline.failed_step)


def build_cvss_message(
    facts: ReportFacts, evidence: dict[str, Any], response: str | None
) -> str:
    """The human message: the facts without the claimed severity, the observed evidence and the oracle response."""
    scored = facts.model_dump(mode="json")
    scored.pop("claimed_severity", None)
    scored.pop("claimed_cvss_vector", None)
    return (
        f"<report_facts>{json.dumps(scored)}</report_facts>\n"
        f"<observed_evidence>{json.dumps(evidence)}</observed_evidence>"
        + ("" if response is None else f"\n{response}")
    )
