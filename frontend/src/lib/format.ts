import type { Confidence, Severity, Stage, Status, Verdict } from "@/lib/api/client";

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

export function formatDuration(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function isLabelKey<K extends string>(labels: Record<K, string>, value: string): value is K {
  return Object.hasOwn(labels, value);
}
