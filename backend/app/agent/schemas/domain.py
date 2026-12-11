from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel

from app.agent.schemas.enums import (
    AttemptOutcome,
    CodeRole,
    Confidence,
    DecisionAction,
    EvidenceKind,
    HttpMethod,
    MatchKind,
    NeedsInfoReason,
    OutOfScopeReason,
    RunTarget,
    Severity,
    Status,
    Verdict,
)
from app.agent.schemas.llm import ClaimCheckOut, ClaimOut, ReportFactsOut
from app.agent.schemas.runner import CalibrateResult, RunResult, ValidateResult


class ReportFacts(ReportFactsOut):
    facts_text: str | None = None
    model: str


class EndpointMapping(BaseModel):
    claimed_method: HttpMethod | None
    claimed_path: str
    operation_id: str | None
    method_matches: bool


class Screening(BaseModel):
    decision: Literal["testable", "out_of_scope", "needs_info", "invalid_endpoint"]
    out_of_scope_reason: OutOfScopeReason | Literal["multiple_vulnerabilities"] | None
    needs_info_reason: NeedsInfoReason | Literal["no_endpoint"] | None
    reason: str
    mappings: list[EndpointMapping]
    decided_by: Literal["rule", "llm"]


class DuplicateMatch(BaseModel):
    report_id: str
    score: float
    match_kind: MatchKind
    confirmed: bool
    reason: str


class RelatedReport(BaseModel):
    report_id: str
    score: float
    match_kind: MatchKind
    verdict: Verdict | None
    status: Status


class CoveredMatch(BaseModel):
    spec_id: str
    report_id: str
    run_ref: str
    covered: bool

    @classmethod
    def from_recorded_run(
        cls,
        *,
        spec_id: str,
        report_id: str,
        run_ref: str,
        target: RunTarget,
        result: RunResult,
    ) -> Self:
        """Classify a trusted, already-recorded result for a previously matched spec."""
        covered = (
            bool(run_ref.strip())
            and target == "vulnerable"
            and result.status == "failed"
            and result.failed_step_is_oracle is True
            and any(
                step.index == result.failed_step
                and step.is_oracle
                and step.status == "failed"
                for step in result.steps
            )
        )
        return cls(
            spec_id=spec_id, report_id=report_id, run_ref=run_ref, covered=covered
        )


class ClaimCheck(ClaimCheckOut):
    passed: bool
    model: str


class AttemptPrechecks(BaseModel):
    validation: ValidateResult
    oracle_matches_operation: bool | None
    passed: bool


class SpecAttempt(BaseModel):
    attempt_no: int
    yaml: str
    prechecks: AttemptPrechecks
    claim_check: ClaimCheck | None
    calibrate: CalibrateResult | None
    outcome: AttemptOutcome
    error: str | None
    created_at: datetime


class ReproOutcome(BaseModel):
    outcome: Literal["red", "not_vulnerable", "inconclusive"]
    final_attempt_no: int | None
    fixed_in_candidate: bool | None
    attempts_used: int
    last_error: str | None


class CvssMetric(BaseModel):
    metric: Literal["AV", "AC", "PR", "UI", "S", "C", "I", "A"]
    value: str
    why: str


class CvssAssessment(BaseModel):
    vector: str
    base_score: float
    rating: Severity
    metrics: list[CvssMetric]
    claimed_severity: str | None


class CodeLocation(BaseModel):
    file: str
    function: str
    start_line: int | None
    end_line: int | None
    role: CodeRole
    why: str
    rank: int


class VerdictResult(BaseModel):
    value: Verdict
    confidence: Confidence
    rule_id: str
    reason: str
    evidence_refs: list[str]


class Claim(ClaimOut):
    unsupported: bool = False


class Summary(BaseModel):
    headline: str
    what_was_reported: list[Claim]
    what_was_tested: list[Claim]
    how_it_was_reproduced: list[Claim]
    baseline_vs_candidate: list[Claim]
    duplicates_and_related: list[Claim]
    severity: list[Claim]
    responsible_code: list[Claim]
    recommended_next_action: str
    model: str


class EvidenceItem(BaseModel):
    ref: str
    kind: EvidenceKind
    label: str
    ui_anchor: str


class Routing(BaseModel):
    target: Literal["human", "auto_close"]
    review_all: bool


class HumanDecision(BaseModel):
    action: DecisionAction
    reason: str | None
    decided_at: datetime


class PrInfo(BaseModel):
    url: str
    number: int
    branch: str
