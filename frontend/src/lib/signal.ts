import type { AttemptOutcome, Rating, Status, Verdict } from "@/lib/api/client";

/**
 * The five signal tones from frontend_plan §3.1. Each has one meaning and is never decoration:
 * fault = vulnerability present, pass = secure behavior, hold = matches known work / links / running,
 * caution = needs a human or unsure, scale = neutral.
 */
export type Tone = "fault" | "pass" | "hold" | "caution" | "scale";

export const VERDICT_TONE: Record<Verdict, Tone> = {
  confirmed_fix_verified: "fault",
  confirmed_not_fixed: "fault",
  not_reproduced: "scale",
  duplicate: "hold",
  already_covered: "hold",
  needs_info: "scale",
  out_of_scope: "scale",
  inconclusive: "caution",
};

export const STATUS_TONE: Record<Status, Tone> = {
  uploaded: "hold",
  processing: "hold",
  awaiting_review: "caution",
  approved_pr_opened: "pass",
  approved_closed: "pass",
  rejected: "fault",
  auto_closed: "scale",
  failed: "fault",
};

export const OUTCOME_TONE: Record<AttemptOutcome, Tone> = {
  red_not_fixed: "fault",
  red_fix_verified: "fault",
  not_vulnerable: "pass",
  unstable: "caution",
  setup_failed: "caution",
  spec_error: "caution",
  precheck_failed: "caution",
  claim_check_failed: "caution",
};

export const RATING_TONE: Record<Rating, Tone> = {
  none: "scale",
  low: "scale",
  medium: "caution",
  high: "fault",
  critical: "fault",
};

export const TONE_TEXT: Record<Tone, string> = {
  fault: "text-fault-ink",
  pass: "text-pass-ink",
  hold: "text-hold-ink",
  caution: "text-caution-ink",
  scale: "text-scale",
};

export const TONE_FILL: Record<Tone, string> = {
  fault: "bg-fault",
  pass: "bg-pass",
  hold: "bg-hold",
  caution: "bg-caution",
  scale: "bg-scale",
};

export const TONE_BORDER: Record<Tone, string> = {
  fault: "border-fault",
  pass: "border-pass",
  hold: "border-hold",
  caution: "border-caution",
  scale: "border-scale",
};

export const TONE_STROKE: Record<Tone, string> = {
  fault: "stroke-fault",
  pass: "stroke-pass",
  hold: "stroke-hold",
  caution: "stroke-caution",
  scale: "stroke-scale",
};

export const TONE_CHIP: Record<Tone, string> = {
  fault: "bg-fault/12 text-fault-ink ring-1 ring-inset ring-fault/25",
  pass: "bg-pass/12 text-pass-ink ring-1 ring-inset ring-pass/25",
  hold: "bg-hold/12 text-hold-ink ring-1 ring-inset ring-hold/30",
  caution: "bg-caution/12 text-caution-ink ring-1 ring-inset ring-caution/25",
  scale: "bg-muted text-scale ring-1 ring-inset ring-graticule",
};

export const TONE_VAR: Record<Tone, string> = {
  fault: "var(--fault)",
  pass: "var(--pass)",
  hold: "var(--hold)",
  caution: "var(--caution)",
  scale: "var(--muted-foreground)",
};
