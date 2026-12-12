from typing import Literal

from app.agent.schemas.runner import RunStatus, RunTarget, StoppedAt

__all__ = ["RunStatus", "RunTarget", "StoppedAt"]

VulnClass = Literal[
    "bola",
    "broken_auth",
    "mass_assignment",
    "excessive_data_exposure",
    "sqli",
    "user_enumeration",
    "unauthorized_password_change",
    "other",
]
Verdict = Literal[
    "confirmed_fix_verified",
    "confirmed_not_fixed",
    "not_reproduced",
    "duplicate",
    "already_covered",
    "needs_info",
    "out_of_scope",
    "inconclusive",
]
Confidence = Literal["low", "medium", "high"]
Status = Literal[
    "uploaded",
    "processing",
    "awaiting_review",
    "approved_pr_opened",
    "approved_closed",
    "rejected",
    "auto_closed",
    "failed",
]
Stage = Literal[
    "intake",
    "screening",
    "dup_check",
    "reproduction",
    "triage",
    "verdict",
    "summary",
    "routing",
    "review",
    "integrate",
    "done",
]
TERMINAL_STATUSES: frozenset[Status] = frozenset(
    {"approved_pr_opened", "approved_closed", "rejected", "auto_closed", "failed"}
)
HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
Tier = Literal["small", "large", "judge"]
ReportSource = Literal["app", "seed", "eval"]
DecisionAction = Literal["approve", "reject"]
ReportSort = Literal["created_at", "-created_at", "updated_at", "-updated_at"]
CONFIRMED_VERDICTS = {"confirmed_fix_verified", "confirmed_not_fixed"}

AttemptOutcome = Literal[
    "precheck_failed",
    "claim_check_failed",
    "spec_error",
    "setup_failed",
    "not_vulnerable",
    "red_not_fixed",
    "red_fix_verified",
    "unstable",
]
MatchKind = Literal["exact", "semantic", "both"]
Severity = Literal["none", "low", "medium", "high", "critical"]
CvssMetricName = Literal["AV", "AC", "PR", "UI", "S", "C", "I", "A"]
EvidenceKind = Literal[
    "facts",
    "screening",
    "attempt",
    "spec",
    "step",
    "exchange",
    "claim_check",
    "dup",
    "related",
    "covered",
    "cvss",
    "code",
    "verdict",
]
RequiredRole = Literal["anonymous", "authenticated_user", "admin", "unknown"]
ScreeningDecision = Literal["testable", "out_of_scope", "needs_info"]
OutOfScopeReason = Literal[
    "not_http_api",
    "other_application",
    "unsupported_class",
    "infra_or_config",
    "intended_behavior",
]
NeedsInfoReason = Literal["no_behavior", "no_reproduction_steps", "ambiguous_endpoint"]
CodeRole = Literal["handler", "model", "helper", "config"]
