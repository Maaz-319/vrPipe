from app.agent.schemas.domain import Screening
from app.agent.state import VrState


async def screening(state: VrState) -> VrState:
    """Stub: always testable. Replaced by the real screening node in P1."""
    return {
        "screening": Screening(
            decision="testable",
            out_of_scope_reason=None,
            needs_info_reason=None,
            reason="stub",
            mappings=[],
            decided_by="rule",
        )
    }
