from langchain_core.runnables import RunnableConfig

from app.agent.saved_specs import save_approved_spec
from app.agent.state import VrState


async def integrate(state: VrState, config: RunnableConfig) -> VrState:
    """Stub: opens no PR. Saves the approved spec."""
    await save_approved_spec(state, config)
    return {}
