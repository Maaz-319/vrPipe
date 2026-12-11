import type {
  AttemptOutcome,
  CodeLocation,
  Confidence,
  CvssMetric,
  MatchKind,
  PrStatus,
  ReportFacts,
  Repro,
  RunTarget,
  Screening,
  Severity,
  Stage,
  Status,
  StepResult,
  Verdict,
} from "@/lib/api/client";

export const STATUS_LABELS: Record<Status, string> = {
  uploaded: "Uploaded",
  processing: "Processing",
  awaiting_review: "Awaiting review",
  approved_pr_opened: "Approved, PR opened",
  approved_closed: "Approved, closed",
  rejected: "Rejected",
  auto_closed: "Auto-closed",
  failed: "Failed",
};

export const VERDICT_LABELS: Record<Verdict, string> = {
  confirmed_fix_verified: "Confirmed, fix verified",
  confirmed_not_fixed: "Confirmed, not fixed",
  not_reproduced: "Not reproduced",
  duplicate: "Duplicate",
  already_covered: "Already covered",
  needs_info: "Needs more info",
  out_of_scope: "Out of scope",
  inconclusive: "Inconclusive",
};

export const SEVERITY_LABELS: Record<Severity, string> = {
  none: "None",
  low: "Low",
  medium: "Medium",
  high: "High",
  critical: "Critical",
};

export const CONFIDENCE_LABELS: Record<Confidence, string> = {
  low: "Low confidence",
  medium: "Medium confidence",
  high: "High confidence",
};

export const STAGE_LABELS: Record<Stage, string> = {
  intake: "Intake",
  screening: "Screening",
  dup_check: "Duplicate check",
  reproduction: "Reproduction",
  triage: "Triage",
  verdict: "Verdict",
  summary: "Summary",
  routing: "Routing",
  review: "Review",
  integrate: "Integration",
  done: "Done",
};

export const OUTCOME_LABELS: Record<AttemptOutcome, string> = {
  precheck_failed: "Precheck failed",
  claim_check_failed: "Claim check failed",
  spec_error: "Spec error",
  setup_failed: "Setup failed",
  not_vulnerable: "Not vulnerable",
  red_not_fixed: "Reproduced, not fixed",
  red_fix_verified: "Reproduced, fix verified",
  unstable: "Unstable",
};

export const REPRO_OUTCOME_LABELS: Record<Repro["outcome"], string> = {
  red: "Reproduced",
  not_vulnerable: "Not vulnerable",
  inconclusive: "Inconclusive",
};

export const RUN_TARGET_LABELS: Record<RunTarget, string> = {
  vulnerable: "Vulnerable",
  secure: "Secure",
};

export const STEP_STATUS_LABELS: Record<StepResult["status"], string> = {
  passed: "Passed",
  failed: "Failed",
  error: "Error",
  skipped: "Skipped",
};

export const CODE_ROLE_LABELS: Record<CodeLocation["role"], string> = {
  handler: "Handler",
  model: "Model",
  helper: "Helper",
  config: "Config",
};

export const MATCH_KIND_LABELS: Record<MatchKind, string> = {
  exact: "Exact",
  semantic: "Semantic",
  both: "Exact and semantic",
};

export const VULN_CLASS_LABELS: Record<ReportFacts["vuln_class"], string> = {
  bola: "Broken object level authorization",
  broken_auth: "Broken authentication",
  mass_assignment: "Mass assignment",
  excessive_data_exposure: "Excessive data exposure",
  sqli: "SQL injection",
  user_enumeration: "User enumeration",
  unauthorized_password_change: "Unauthorized password change",
  other: "Other",
};

export const REQUIRED_ROLE_LABELS: Record<ReportFacts["required_role"], string> = {
  anonymous: "Anonymous",
  authenticated_user: "Logged-in user",
  admin: "Admin",
  unknown: "Unknown",
};

export const SCREENING_DECISION_LABELS: Record<Screening["decision"], string> = {
  testable: "Testable",
  out_of_scope: "Out of scope",
  needs_info: "Needs more info",
  invalid_endpoint: "Endpoint not in VAmPI",
};

export const OUT_OF_SCOPE_REASON_LABELS: Record<NonNullable<Screening["out_of_scope_reason"]>, string> = {
  not_http_api: "Not an HTTP API issue",
  other_application: "About another application",
  unsupported_class: "Unsupported vulnerability class",
  infra_or_config: "Infrastructure or configuration",
  intended_behavior: "Intended behavior",
  multiple_vulnerabilities: "Several vulnerabilities in one report",
};

export const NEEDS_INFO_REASON_LABELS: Record<NonNullable<Screening["needs_info_reason"]>, string> = {
  no_behavior: "No behavior described",
  no_reproduction_steps: "No reproduction steps",
  ambiguous_endpoint: "Ambiguous endpoint",
  no_endpoint: "No endpoint given",
};

export const DECIDED_BY_LABELS: Record<Screening["decided_by"], string> = {
  rule: "Rule",
  llm: "Model",
};

export const CVSS_METRIC_LABELS: Record<CvssMetric["metric"], string> = {
  AV: "Attack vector",
  AC: "Attack complexity",
  PR: "Privileges required",
  UI: "User interaction",
  S: "Scope",
  C: "Confidentiality",
  I: "Integrity",
  A: "Availability",
};

export const CVSS_VALUE_LABELS: Record<CvssMetric["metric"], Record<string, string>> = {
  AV: { N: "Network", A: "Adjacent", L: "Local", P: "Physical" },
  AC: { L: "Low", H: "High" },
  PR: { N: "None", L: "Low", H: "High" },
  UI: { N: "None", R: "Required" },
  S: { U: "Unchanged", C: "Changed" },
  C: { H: "High", L: "Low", N: "None" },
  I: { H: "High", L: "Low", N: "None" },
  A: { H: "High", L: "Low", N: "None" },
};

export const PR_STATE_LABELS: Record<PrStatus["state"], string> = {
  open: "Open",
  closed: "Closed",
  merged: "Merged",
};

export const PR_CHECKS_LABELS: Record<PrStatus["checks"], string> = {
  pending: "Checks running",
  success: "Checks passed",
  failure: "Checks failed",
  none: "No checks",
};

const dateFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });

const countFormat = new Intl.NumberFormat(undefined);

const compactFormat = new Intl.NumberFormat(undefined, {
  notation: "compact",
  maximumFractionDigits: 1,
});

export function formatDate(iso: string): string {
  return dateFormat.format(new Date(iso));
}

export function formatTime(iso: string): string {
  return timeFormat.format(new Date(iso));
}

export function formatDuration(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

/** Wall-clock length like `4m 12s`, `12s` or `1h 3m`. */
export function formatElapsed(ms: number): string {
  const seconds = Math.max(0, Math.round(ms / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ${seconds % 60}s`;
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

/** Relative time against `now` (ms since epoch): `just now`, `5m ago`, `3h ago`, `2d ago`, then the date. */
export function formatRelative(iso: string, now: number): string {
  const diff = Math.max(0, now - Date.parse(iso));
  const minutes = Math.floor(diff / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return formatDate(iso);
}

export function formatPercent(ratio: number, digits = 0): string {
  return `${(ratio * 100).toFixed(digits)}%`;
}

export function formatScore(score: number): string {
  return score.toFixed(1);
}

export function formatCount(value: number): string {
  return countFormat.format(value);
}

export function formatCompact(value: number): string {
  return compactFormat.format(value);
}

export function isLabelKey<K extends string>(labels: Record<K, string>, value: string): value is K {
  return Object.hasOwn(labels, value);
}
