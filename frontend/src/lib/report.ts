import type { ReportDetail, ReportEvent, Stage, Status, Verdict } from "@/lib/api/client";

/** The pipeline stages in order, as the stage track draws them. `review` and `integrate` follow when they run. */
export const PIPELINE_STAGES: Stage[] = [
  "intake",
  "screening",
  "dup_check",
  "reproduction",
  "triage",
  "verdict",
  "summary",
  "routing",
];

export const FOLLOW_UP_STAGES: Stage[] = ["review", "integrate"];

export const TERMINAL_STATUSES: ReadonlySet<Status> = new Set([
  "approved_pr_opened",
  "approved_closed",
  "rejected",
  "auto_closed",
  "failed",
]);

export const LIVE_EVENT_WINDOW_MS = 10_000;

export function isRunning(status: Status): boolean {
  return status === "uploaded" || status === "processing";
}

export function isConfirmed(verdict: Verdict | null | undefined): boolean {
  return verdict === "confirmed_fix_verified" || verdict === "confirmed_not_fixed";
}

/** An event that happened within the last few seconds, i.e. arrived live rather than in the stream's replay. */
export function isLiveEvent(event: ReportEvent, now: number): boolean {
  return now - Date.parse(event.ts) < LIVE_EVENT_WINDOW_MS;
}

export type StageRun = {
  id: number;
  stage: Stage;
  startedAt: string;
  finishedAt: string | null;
  durationMs: number | null;
};

export function stageRuns(events: ReportEvent[]): StageRun[] {
  const runs: StageRun[] = [];
  for (const event of events) {
    if (event.kind === "stage_started") {
      runs.push({
        id: event.id,
        stage: event.payload.stage,
        startedAt: event.ts,
        finishedAt: null,
        durationMs: null,
      });
    } else if (event.kind === "stage_finished") {
      const open = runs.findLast((run) => run.stage === event.payload.stage && run.finishedAt === null);
      if (open) {
        open.finishedAt = event.ts;
        open.durationMs = event.payload.duration_ms ?? Date.parse(event.ts) - Date.parse(open.startedAt);
      }
    }
  }
  return runs;
}

/** From the first `stage_started` to the terminal `status_changed`; null until both exist. */
export function runDurationMs(events: ReportEvent[]): number | null {
  const first = events.find((event) => event.kind === "stage_started");
  const end = events.findLast((event) => event.kind === "status_changed" && event.payload.terminal);
  if (!first || !end) return null;
  return Date.parse(end.ts) - Date.parse(first.ts);
}

export type EventTotals = {
  llmCalls: number;
  tokensIn: number;
  tokensOut: number;
  toolCalls: number;
  wallMs: number | null;
};

export function eventTotals(events: ReportEvent[]): EventTotals {
  const totals: EventTotals = { llmCalls: 0, tokensIn: 0, tokensOut: 0, toolCalls: 0, wallMs: null };
  for (const event of events) {
    if (event.kind === "llm_call") {
      totals.llmCalls += 1;
      totals.tokensIn += event.payload.tokens_in;
      totals.tokensOut += event.payload.tokens_out;
    } else if (event.kind === "tool_call") {
      totals.toolCalls += 1;
    }
  }
  if (events.length > 1) {
    totals.wallMs = Date.parse(events[events.length - 1].ts) - Date.parse(events[0].ts);
  }
  return totals;
}

export type SectionKey = "summary" | "reproduction" | "severity" | "code" | "matches" | "report" | "audit";

export const SECTION_LABELS: Record<SectionKey, string> = {
  summary: "Summary",
  reproduction: "Reproduction",
  severity: "Severity",
  code: "Code",
  matches: "Matches",
  report: "Report",
  audit: "Audit trail",
};

export function sectionId(key: SectionKey): string {
  return `section-${key}`;
}

/** Sections in rail order, listing only those with data (frontend_plan §5.2.3). */
export function availableSections(report: ReportDetail): SectionKey[] {
  const keys: SectionKey[] = [];
  if (report.summary) keys.push("summary");
  if (report.attempts.length > 0 || report.repro) keys.push("reproduction");
  if (report.cvss) keys.push("severity");
  if (report.code_locations.length > 0) keys.push("code");
  const matched =
    report.duplicates.length > 0 || report.related.length > 0 || report.covered_by.length > 0;
  const checked = report.screening?.decision === "testable" && report.verdict !== null;
  if (matched || checked) keys.push("matches");
  keys.push("report", "audit");
  return keys;
}
