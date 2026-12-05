from app.agent.state import VrState


async def dup_check(state: VrState) -> VrState:
    """Stub: no duplicates, related reports or covering specs."""
    return {"duplicates": [], "related": [], "covered_by": []}
