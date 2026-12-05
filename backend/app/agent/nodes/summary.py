from app.agent.schemas.domain import Summary
from app.agent.state import VrState


async def summary(state: VrState) -> VrState:
    """Stub: empty summary and evidence index."""
    return {
        "summary": Summary(
            headline="stub",
            what_was_reported=[],
            what_was_tested=[],
            how_it_was_reproduced=[],
            baseline_vs_candidate=[],
            duplicates_and_related=[],
            severity=[],
            responsible_code=[],
            recommended_next_action="stub",
            model="stub",
        ),
        "evidence_index": {},
    }
