from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field

from app.agent.schemas.domain import (
    ClaimCheck,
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
    Summary,
    VerdictResult,
)
from app.agent.schemas.enums import (
    TERMINAL_STATUSES,
    AttemptOutcome,
    Confidence,
    DecisionAction,
    Severity,
    Stage,
    Status,
    StoppedAt,
    Verdict,
)
from app.agent.schemas.runner import Exchange, TargetRun, ValidateResult


class ReportFactsDto(ReportFacts):
    pass


class ScreeningDto(Screening):
    pass


class DuplicateDto(DuplicateMatch):
    pass


class RelatedDto(RelatedReport):
    pass


class CoveredDto(CoveredMatch):
    pass


class ReproDto(ReproOutcome):
    pass


class CvssDto(CvssAssessment):
    pass


class CodeLocationDto(CodeLocation):
    pass


class VerdictDto(VerdictResult):
    pass


class SummaryDto(Summary):
    pass


class EvidenceItemDto(EvidenceItem):
    pass


class RoutingDto(Routing):
    pass


class DecisionDto(HumanDecision):
    pass


class PrDto(PrInfo):
    pass


class ClaimCheckDto(ClaimCheck):
    pass


class ValidateDto(ValidateResult):
    pass


class ExchangeDto(Exchange):
    pass


class CalibrateDto(BaseModel):
    exit_code: int
    stopped_at: StoppedAt | None
    runs: list[TargetRun]
    exchanges: list[ExchangeDto]
    command: list[str]
    exploitspec_version: str
    duration_ms: int


class AttemptSummaryDto(BaseModel):
    attempt_no: int
    outcome: AttemptOutcome
    claim_check_passed: bool | None
    stopped_at: StoppedAt | None
    created_at: datetime


class ErrorDto(BaseModel):
    node: str
    message: str
    retryable: bool


class ReportCreatedResponse(BaseModel):
    id: str
    status: Status
    created_at: datetime


class ReportListItem(BaseModel):
    id: str
    title: str | None
    status: Status
    stage: Stage | None
    verdict: Verdict | None
    confidence: Confidence | None
    severity: Severity | None
    cvss_score: float | None
    duplicate_of: str | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL_STATUSES


class ReportListResponse(BaseModel):
    items: list[ReportListItem]
    total: int
    limit: int
    offset: int


class ReportStatsResponse(BaseModel):
    total: int
    processing: int
    awaiting_review: int
    auto_closed: int
    approved: int
    rejected: int
    failed: int
    by_verdict: dict[Verdict, int]


class ReportDetailResponse(ReportListItem):
    filename: str
    original_md: str
    facts: ReportFactsDto | None
    screening: ScreeningDto | None
    duplicates: list[DuplicateDto]
    related: list[RelatedDto]
    covered_by: list[CoveredDto]
    attempts: list[AttemptSummaryDto]
    repro: ReproDto | None
    cvss: CvssDto | None
    code_locations: list[CodeLocationDto]
    verdict_detail: VerdictDto | None
    summary: SummaryDto | None
    evidence_index: dict[str, EvidenceItemDto]
    routing: RoutingDto | None
    decision: DecisionDto | None
    pr: PrDto | None
    error: ErrorDto | None


class AttemptDetailResponse(BaseModel):
    attempt_no: int
    yaml: str
    outcome: AttemptOutcome
    claim_check: ClaimCheckDto | None
    validation: ValidateDto | None
    calibrate: CalibrateDto | None
    exchanges: list[ExchangeDto]


class DecisionRequest(BaseModel):
    action: DecisionAction
    reason: str | None = Field(default=None, min_length=1, max_length=2000)


class ReportStatusResponse(BaseModel):
    id: str
    status: Status


class PrStatusResponse(BaseModel):
    pr_url: str
    state: Literal["open", "closed", "merged"]
    checks: Literal["pending", "success", "failure", "none"]
    checks_url: str | None
    fetched_at: datetime
