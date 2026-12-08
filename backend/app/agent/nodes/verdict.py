from langgraph.config import get_stream_writer

from app.agent.state import VrState
from app.agent.verdict import decide


async def decide_verdict(state: VrState) -> VrState:
    """Turn the state into a verdict with the pure rules in agent/verdict.py."""
    result = decide(state)
    get_stream_writer()(
        {
            "kind": "verdict",
            "node": "decide_verdict",
            "payload": {
                "value": result.value,
                "confidence": result.confidence,
                "rule_id": result.rule_id,
            },
        }
    )
    return {"verdict": result}
