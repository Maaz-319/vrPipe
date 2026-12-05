from app.agent.schemas.domain import ReportFacts
from app.agent.state import VrState


async def intake(state: VrState) -> VrState:
    """Stub: canned facts. Replaced by the real intake node in P1."""
    return {
        "facts": ReportFacts(
            title="Stub report",
            vuln_class="other",
            endpoints=[],
            required_role="unknown",
            preconditions=[],
            steps=[],
            claimed_impact="",
            expected_secure_behavior="",
            claimed_severity=None,
            claimed_cvss_vector=None,
            version_referenced=None,
            distinct_vulnerabilities=1,
            model="stub",
        )
    }
