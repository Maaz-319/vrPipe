from app.agent.schemas.domain import ReproOutcome
from app.agent.state import VrState


async def reproduction(state: VrState) -> VrState:
    """Stub: not vulnerable on baseline, with no attempts."""
    return {
        "repro": ReproOutcome(
            outcome="not_vulnerable",
            final_attempt_no=None,
            fixed_in_candidate=None,
            attempts_used=0,
            last_error=None,
        )
    }
