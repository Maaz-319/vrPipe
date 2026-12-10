from langchain_core.runnables import RunnableConfig

from app.agent.routing import MissingStateError, review_target
from app.agent.saved_specs import save_approved_spec
from app.agent.schemas.domain import Routing
from app.agent.stages import emit_event, emit_status
from app.agent.state import VrState
from app.db import repo
from app.db.runtime import session_maker_from
from app.services.settings import REVIEW_ALL


async def read_review_all(config: RunnableConfig) -> bool:
    """The `review_all` setting as stored right now, so a flip applies to the next report without a restart."""
    async with session_maker_from(config)() as session:
        value = await repo.get_setting(session, REVIEW_ALL)
    if not isinstance(value, bool):
        raise TypeError(f"app_settings {REVIEW_ALL!r} is missing or not a bool")
    return value


async def review_routing(state: VrState, config: RunnableConfig) -> VrState:
    """Send the report to a human or to auto close, and record the `review_all` value in effect (technical_plan §6.10)."""
    verdict = state.get("verdict")
    if verdict is None:
        raise MissingStateError("verdict")
    review_all = await read_review_all(config)
    routing = Routing(target=review_target(verdict, review_all), review_all=review_all)
    emit_event("routing", "review_routing", routing.model_dump())
    return {"routing": routing}


async def auto_close(state: VrState) -> VrState:
    """Close a report that needs no review."""
    emit_status("auto_close", "auto_closed")
    return {}


async def close_approved(state: VrState, config: RunnableConfig) -> VrState:
    """Close a report the maintainer approved without a PR. A Confirmed report's spec is still saved (technical_plan §15.7)."""
    await save_approved_spec(state, config)
    emit_status("close_approved", "approved_closed")
    return {}


async def rejected(state: VrState) -> VrState:
    """Close a report the maintainer rejected."""
    emit_status("rejected", "rejected")
    return {}
