from app.agent.schemas.domain import CvssAssessment
from app.agent.state import VrState


async def triage_fanout(state: VrState) -> VrState:
    """Fan-out point for cvss and code_locate. Writes nothing."""
    return {}


async def cvss(state: VrState) -> VrState:
    """Stub: canned CVSS assessment."""
    return {
        "cvss": CvssAssessment(
            vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N",
            base_score=0.0,
            rating="none",
            metrics=[],
            claimed_severity=None,
        )
    }


async def code_locate(state: VrState) -> VrState:
    """Stub: no code locations."""
    return {"code_locations": []}
