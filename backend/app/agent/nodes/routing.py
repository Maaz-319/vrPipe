from app.agent.schemas.domain import Routing
from app.agent.stages import emit_status
from app.agent.state import VrState


async def review_routing(state: VrState) -> VrState:
    """Stub: auto close with review_all off."""
    return {"routing": Routing(target="auto_close", review_all=False)}


async def auto_close(state: VrState) -> VrState:
    """Stub closer."""
    emit_status("auto_close", "auto_closed")
    return {}


async def close_approved(state: VrState) -> VrState:
    """Stub closer."""
    emit_status("close_approved", "approved_closed")
    return {}


async def rejected(state: VrState) -> VrState:
    """Stub closer."""
    emit_status("rejected", "rejected")
    return {}
