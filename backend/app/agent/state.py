import operator
from typing import Annotated, TypedDict

from app.agent.schemas.domain import (
    CodeLocation,
    CoveredMatch,
    CvssAssessment,
    DuplicateMatch,
    EvidenceItem,
    HumanDecision,
    PrInfo,
    RelatedReport,
    ReportFacts,
    ReproOutcome,
    Routing,
    Screening,
    SpecAttempt,
    Summary,
    VerdictResult,
)
from app.agent.schemas.enums import ReportSource


class VrState(TypedDict, total=False):
    report_id: str
    source: ReportSource
    report_md: str
    rag_enabled: bool
    dup_check_explain: bool
    facts: ReportFacts
    screening: Screening
    duplicates: list[DuplicateMatch]
    related: list[RelatedReport]
    covered_by: list[CoveredMatch]
    attempts: Annotated[list[SpecAttempt], operator.add]
    repro: ReproOutcome
    cvss: CvssAssessment
    code_locations: list[CodeLocation]
    verdict: VerdictResult
    summary: Summary
    evidence_index: dict[str, EvidenceItem]
    routing: Routing
    decision: HumanDecision
    pr: PrInfo
