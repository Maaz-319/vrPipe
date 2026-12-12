import type { Confidence, Schemas, Severity, Stage, Status, Verdict } from "@/lib/api/client";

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

export type Signal = "fault" | "pass" | "hold" | "caution" | "scale";

export const STATUS_SIGNAL: Record<Status, Signal> = {
  uploaded: "hold",
  processing: "hold",
  awaiting_review: "caution",
  approved_pr_opened: "pass",
  approved_closed: "pass",
  rejected: "fault",
  auto_closed: "scale",
  failed: "fault",
};

export const VERDICT_SIGNAL: Record<Verdict, Signal> = {
  confirmed_fix_verified: "fault",
  confirmed_not_fixed: "fault",
  not_reproduced: "scale",
  duplicate: "hold",
  already_covered: "hold",
  needs_info: "scale",
  out_of_scope: "scale",
  inconclusive: "caution",
};

export const SEVERITY_SIGNAL: Record<Severity, Signal> = {
  none: "scale",
  low: "scale",
  medium: "caution",
  high: "fault",
  critical: "fault",
};

export const SIGNAL_TEXT: Record<Signal, string> = {
  fault: "text-fault",
  pass: "text-pass",
  hold: "text-hold",
  caution: "text-caution",
  scale: "text-scale",
};

export const SIGNAL_BG: Record<Signal, string> = {
  fault: "bg-fault",
  pass: "bg-pass",
  hold: "bg-hold",
  caution: "bg-caution",
  scale: "bg-scale",
};

export const SIGNAL_BORDER: Record<Signal, string> = {
  fault: "border-fault",
  pass: "border-pass",
  hold: "border-hold",
  caution: "border-caution",
  scale: "border-scale",
};

export function isRunningStatus(status: Status): boolean {
  return status === "uploaded" || status === "processing";
}

export function isConfirmed(verdict: Verdict | null | undefined): boolean {
  return verdict === "confirmed_fix_verified" || verdict === "confirmed_not_fixed";
}

export type AttemptOutcome = Schemas["AttemptSummaryDto"]["outcome"];

export const OUTCOME_LABELS: Record<AttemptOutcome, string> = {
  precheck_failed: "Precheck failed",
  claim_check_failed: "Claim check failed",
  spec_error: "Spec error",
  setup_failed: "Setup failed",
  not_vulnerable: "Not vulnerable",
  red_not_fixed: "Vulnerable, not fixed",
  red_fix_verified: "Vulnerable, fix verified",
  unstable: "Unstable",
};

export const OUTCOME_SIGNAL: Record<AttemptOutcome, Signal> = {
  precheck_failed: "caution",
  claim_check_failed: "caution",
  spec_error: "caution",
  setup_failed: "caution",
  not_vulnerable: "pass",
  red_not_fixed: "fault",
  red_fix_verified: "fault",
  unstable: "caution",
};

const dateFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });

export function formatDate(iso: string): string {
  return dateFormat.format(new Date(iso));
}

export function formatTime(iso: string): string {
  return timeFormat.format(new Date(iso));
}

const relativeFormat = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });

const RELATIVE_UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 365 * 24 * 3600],
  ["month", 30 * 24 * 3600],
  ["day", 24 * 3600],
  ["hour", 3600],
  ["minute", 60],
];

export function formatRelative(iso: string, now: number = Date.now()): string {
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
  for (const [unit, size] of RELATIVE_UNITS) {
    if (Math.abs(seconds) >= size) return relativeFormat.format(Math.round(seconds / size), unit);
  }
  return "just now";
}

export function formatDuration(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function humanize(value: string): string {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function isLabelKey<K extends string>(labels: Record<K, string>, value: string): value is K {
  return Object.hasOwn(labels, value);
}
