from langchain_core.runnables import RunnableConfig

from app.agent.stages import emit_event
from app.agent.state import VrState
from app.agent.verdict import decide
from app.rag.history import update_history
from app.rag.runtime import store_from


class MissingReportId(KeyError):
    """The decide_verdict node ran without a report ID in the state."""


async def decide_verdict(state: VrState, config: RunnableConfig) -> VrState:
    """Turn the state into a verdict with the pure rules in agent/verdict.py, and record it on the report's history row."""
    report_id = state.get("report_id")
    if report_id is None:
        raise MissingReportId("report_id")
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
    await update_history(store_from(config), report_id, {"verdict": result.value})
    return {"verdict": result}
