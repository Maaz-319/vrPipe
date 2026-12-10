from typing import Literal

from cvss import CVSS3

from app.agent.schemas.domain import CvssAssessment, CvssMetric
from app.agent.schemas.enums import Severity
from app.agent.schemas.llm import CvssOut

MetricName = Literal["AV", "AC", "PR", "UI", "S", "C", "I", "A"]

METRICS: tuple[tuple[MetricName, str], ...] = (
    ("AV", "attack_vector"),
    ("AC", "attack_complexity"),
    ("PR", "privileges_required"),
    ("UI", "user_interaction"),
    ("S", "scope"),
    ("C", "confidentiality"),
    ("I", "integrity"),
    ("A", "availability"),
)

RATINGS: dict[str, Severity] = {
    "none": "none",
    "low": "low",
    "medium": "medium",
    "high": "high",
    "critical": "critical",
}


def build_vector(answer: CvssOut) -> str:
    """Build the CVSS 3.1 vector string from the model's metric choices."""
    values = "".join(f"/{name}:{getattr(answer, field)}" for name, field in METRICS)
    return f"CVSS:3.1{values}"


def rating_from(severity: str) -> Severity:
    """Map the `cvss` library's severity word to the domain rating."""
    return RATINGS[severity.lower()]


def assess(answer: CvssOut, *, claimed_severity: str | None) -> CvssAssessment:
    """Score the model's choices with the `cvss` library, keeping one reason per metric."""
    scored = CVSS3(build_vector(answer))
    return CvssAssessment(
        vector=scored.clean_vector(),
        base_score=float(scored.base_score or 0.0),
        rating=rating_from(scored.severities()[0]),
        metrics=[
            CvssMetric(
                metric=name,
                value=getattr(answer, field),
                why=getattr(answer, f"{field}_why"),
            )
            for name, field in METRICS
        ],
        claimed_severity=claimed_severity,
    )
