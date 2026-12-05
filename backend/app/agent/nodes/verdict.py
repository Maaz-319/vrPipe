from app.agent.schemas.domain import VerdictResult
from app.agent.state import VrState


async def decide_verdict(state: VrState) -> VrState:
    """Stub: always not_reproduced. Replaced by agent/verdict.py rules in P1."""
    return {
        "verdict": VerdictResult(
            value="not_reproduced",
            confidence="high",
            rule_id="V8.8",
            reason="stub",
            evidence_refs=[],
        )
    }
