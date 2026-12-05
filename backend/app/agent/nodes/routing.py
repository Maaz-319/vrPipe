from app.agent.schemas.domain import Routing
from app.agent.state import VrState


async def review_routing(state: VrState) -> VrState:
    """Stub: auto close with review_all off."""
    return {"routing": Routing(target="auto_close", review_all=False)}


async def auto_close(state: VrState) -> VrState:
    """Stub closer."""
    return {}


async def close_approved(state: VrState) -> VrState:
    """Stub closer."""
    return {}


async def rejected(state: VrState) -> VrState:
    """Stub closer."""
    return {}
