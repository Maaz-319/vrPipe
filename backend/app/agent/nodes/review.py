from langgraph.types import interrupt

from app.agent.nodes.verdict import MissingReportId
from app.agent.schemas.domain import HumanDecision
from app.agent.stages import emit_event
from app.agent.state import VrState


async def human_review(state: VrState) -> VrState:
    """Pause for a maintainer, then record their decision from the resume value (technical_plan §6.10)."""
    report_id = state.get("report_id")
    if report_id is None:
        raise MissingReportId("report_id")
    answer = interrupt({"report_id": report_id})
    decision = HumanDecision.model_validate(answer)
    emit_event(
        "human_action",
        "human_review",
        {"action": decision.action, "reason": decision.reason},
    )
    return {"decision": decision}
