from typing import Literal

from pydantic import BaseModel, Field

from app.agent.schemas.enums import (
    CodeRole,
    Confidence,
    HttpMethod,
    NeedsInfoReason,
    OutOfScopeReason,
    RequiredRole,
    ScreeningDecision,
    Severity,
    Verdict,
    VulnClass,
)


class EndpointClaimOut(BaseModel):
    method: HttpMethod | None = Field(description="HTTP method if stated, else null")
    path: str = Field(
        description="Path exactly as written, e.g. /users/v1/{username}/email"
    )


class ReportFactsOut(BaseModel):
    title: str = Field(max_length=120, description="Short title for the reported issue")
    vuln_class: VulnClass = Field(
        description="Vulnerability class that best fits the report, other if none fits"
    )
    endpoints: list[EndpointClaimOut] = Field(
        max_length=5, description="Endpoints the report says are affected"
    )
    required_role: RequiredRole = Field(
        description="Least privilege the attacker needs, unknown if not stated"
    )
    preconditions: list[str] = Field(
        max_length=8, description="What must exist before the attack, e.g. two users"
    )
    steps: list[str] = Field(
        max_length=15,
        description="Reproduction steps in order, as the reporter describes them",
    )
    claimed_impact: str = Field(description="What the reporter says an attacker can do")
    expected_secure_behavior: str = Field(
        description="What a secure API would do instead"
    )
    claimed_severity: str | None = Field(
        description="Severity text as the reporter wrote it"
    )
    claimed_cvss_vector: str | None = Field(
        description="CVSS vector as the reporter wrote it, else null"
    )
    version_referenced: str | None = Field(
        description="App version or commit the report mentions, else null"
    )
    distinct_vulnerabilities: int = Field(
        ge=0, description="How many separate vulnerabilities the report describes"
    )


class ScreeningOut(BaseModel):
    decision: ScreeningDecision = Field(
        description="Whether the report can be tested against the API"
    )
    out_of_scope_reason: OutOfScopeReason | None = Field(
        description="Why it is out of scope, only if decision is out_of_scope"
    )
    needs_info_reason: NeedsInfoReason | None = Field(
        description="What is missing, only if decision is needs_info"
    )
    reason: str = Field(description="One or two sentences for the maintainer")


class CandidateJudgementOut(BaseModel):
    candidate_ref: str = Field(
        description="Exactly one of the given refs, e.g. report:VR-0007 or spec:VR-0003"
    )
    same_vulnerability: bool = Field(
        description="Same endpoint, same method, same weakness and impact"
    )
    reason: str = Field(
        description="One sentence on why it is or is not the same vulnerability"
    )


class DuplicateJudgementOut(BaseModel):
    judgements: list[CandidateJudgementOut] = Field(
        description="One judgement per given candidate"
    )


class ClaimCheckOut(BaseModel):
    targets_claimed_endpoint: bool = Field(
        description="The spec's oracle steps call the endpoint the report claims"
    )
    oracle_matches_claimed_impact: bool = Field(
        description="Oracle assertions would fail if the claimed impact happened"
    )
    setup_creates_needed_actors: bool = Field(
        description="Setup steps create every user or object the attack needs"
    )
    trivially_passing_risk: bool = Field(
        description="True if the oracle could pass regardless of the vulnerability"
    )
    reason: str = Field(description="One or two sentences explaining the answers")


class CvssOut(BaseModel):
    attack_vector: Literal["N", "A", "L", "P"] = Field(
        description="CVSS 3.1 Attack Vector"
    )
    attack_vector_why: str = Field(
        description="Why this Attack Vector, based on the observed evidence"
    )
    attack_complexity: Literal["L", "H"] = Field(
        description="CVSS 3.1 Attack Complexity"
    )
    attack_complexity_why: str = Field(
        description="Why this Attack Complexity, based on the observed evidence"
    )
    privileges_required: Literal["N", "L", "H"] = Field(
        description="CVSS 3.1 Privileges Required"
    )
    privileges_required_why: str = Field(
        description="Why these Privileges Required, based on the observed evidence"
    )
    user_interaction: Literal["N", "R"] = Field(description="CVSS 3.1 User Interaction")
    user_interaction_why: str = Field(
        description="Why this User Interaction, based on the observed evidence"
    )
    scope: Literal["U", "C"] = Field(description="CVSS 3.1 Scope")
    scope_why: str = Field(description="Why this Scope, based on the observed evidence")
    confidentiality: Literal["N", "L", "H"] = Field(
        description="CVSS 3.1 Confidentiality impact"
    )
    confidentiality_why: str = Field(
        description="Why this Confidentiality impact, based on the observed evidence"
    )
    integrity: Literal["N", "L", "H"] = Field(description="CVSS 3.1 Integrity impact")
    integrity_why: str = Field(
        description="Why this Integrity impact, based on the observed evidence"
    )
    availability: Literal["N", "L", "H"] = Field(
        description="CVSS 3.1 Availability impact"
    )
    availability_why: str = Field(
        description="Why this Availability impact, based on the observed evidence"
    )


class CodeLocationOut(BaseModel):
    chunk_id: str = Field(description="Exactly one of the provided chunk ids")
    role: CodeRole = Field(description="What this code does in the vulnerability")
    why: str = Field(description="One or two sentences on why this code is at fault")


class CodeLocateOut(BaseModel):
    locations: list[CodeLocationOut] = Field(
        min_length=1, max_length=3, description="Most responsible first"
    )


class CodeLocationNoRagOut(BaseModel):
    file: str = Field(
        description="File path inside the VAmPI repo, e.g. models/user_model.py"
    )
    function: str = Field(description="Function or method name in that file")
    role: CodeRole = Field(description="What this code does in the vulnerability")
    why: str = Field(description="One or two sentences on why this code is at fault")


class CodeLocateNoRagOut(BaseModel):
    locations: list[CodeLocationNoRagOut] = Field(
        min_length=1, max_length=3, description="Most responsible first"
    )


class ClaimOut(BaseModel):
    text: str = Field(description="One factual statement")
    evidence_refs: list[str] = Field(
        description="Only refs from the provided evidence list"
    )


class SummaryOut(BaseModel):
    headline: str = Field(
        max_length=160, description="One line a maintainer can read at a glance"
    )
    what_was_reported: list[ClaimOut] = Field(description="What the reporter claims")
    what_was_tested: list[ClaimOut] = Field(
        description="Which endpoints and behavior the spec tested"
    )
    how_it_was_reproduced: list[ClaimOut] = Field(
        description="How the spec reproduced or failed to reproduce it"
    )
    baseline_vs_candidate: list[ClaimOut] = Field(
        description="Result on vulnerable VAmPI compared with secure VAmPI"
    )
    duplicates_and_related: list[ClaimOut] = Field(
        description="Duplicate, related or covering reports and specs"
    )
    severity: list[ClaimOut] = Field(
        description="CVSS result and how it compares with the claimed severity"
    )
    responsible_code: list[ClaimOut] = Field(description="Code locations at fault")
    recommended_next_action: str = Field(
        description="What the maintainer should do next"
    )


class BaselineOut(BaseModel):
    verdict: Verdict = Field(description="Verdict for the report")
    confidence: Confidence = Field(description="How sure you are of the verdict")
    vuln_class: VulnClass = Field(
        description="Vulnerability class that best fits the report, other if none fits"
    )
    operation_ids: list[str] = Field(
        max_length=5,
        description="operationIds from the OpenAPI spec the report is about",
    )
    methods: list[HttpMethod] = Field(
        max_length=5, description="HTTP methods of those operations"
    )
    severity: Severity = Field(
        description="Severity band if the claim is real, else none"
    )
    reason: str = Field(description="Two or three sentences explaining the verdict")
