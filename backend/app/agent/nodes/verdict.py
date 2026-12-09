from app.agent.stages import emit_event
from app.agent.state import VrState
from app.agent.verdict import decide


async def decide_verdict(state: VrState) -> VrState:
    """Turn the state into a verdict with the pure rules in agent/verdict.py."""
    result = decide(state)
    emit_event(
        "verdict",
        "decide_verdict",
        {
            "value": result.value,
            "confidence": result.confidence,
            "rule_id": result.rule_id,
        },
    )
    return {"verdict": result}
