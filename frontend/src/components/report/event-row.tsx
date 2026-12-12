"use client";

import { ExternalLinkIcon } from "lucide-react";
import { motion } from "motion/react";

import { VerdictMark } from "@/components/report/verdict-badge";
import type { ReportEvent } from "@/lib/api/client";
import {
  formatDuration,
  formatTime,
  OUTCOME_LABELS,
  OUTCOME_SIGNAL,
  SIGNAL_BG,
  SIGNAL_BORDER,
  SIGNAL_TEXT,
  STAGE_LABELS,
  STATUS_LABELS,
  VERDICT_LABELS,
} from "@/lib/format";
import { cn } from "@/lib/utils";

export type EventGroup = "stages" | "tools" | "models" | "retrieval" | "attempts" | "flags" | "decisions";

export const EVENT_GROUP: Record<ReportEvent["kind"], EventGroup> = {
  stage_started: "stages",
  stage_finished: "stages",
  status_changed: "stages",
  routing: "stages",
  tool_call: "tools",
  tool_result: "tools",
  llm_call: "models",
  retrieval: "retrieval",
  attempt_recorded: "attempts",
  injection_flag: "flags",
  error: "flags",
  verdict: "decisions",
  human_action: "decisions",
  pr_opened: "decisions",
};

function Body({ event, onAttempt }: { event: ReportEvent; onAttempt?: (attemptNo: number) => void }) {
  switch (event.kind) {
    case "stage_started":
      return <span className="font-medium">{STAGE_LABELS[event.payload.stage]} started</span>;
    case "stage_finished":
      return (
        <span className="text-muted-foreground">
          {STAGE_LABELS[event.payload.stage]} finished
          {event.payload.duration_ms != null && (
            <span className="tabular"> · {formatDuration(event.payload.duration_ms)}</span>
          )}
        </span>
      );
    case "tool_call":
      return (
        <details className="min-w-0">
          <summary className="cursor-pointer truncate">
            <span className="font-mono text-hold">{event.payload.tool}</span>
            <span className="font-mono text-muted-foreground"> {event.payload.args_preview}</span>
          </summary>
          <pre className="mt-1 font-mono text-xs break-all whitespace-pre-wrap text-muted-foreground">
            {event.payload.args_preview}
          </pre>
        </details>
      );
    case "tool_result":
      return (
        <span className="flex min-w-0 items-center gap-2 pl-4">
          <span className={cn("size-1.5 shrink-0 rounded-full", event.payload.ok ? "bg-pass" : "bg-fault")} />
          <span className="truncate text-muted-foreground" title={event.payload.summary}>
            {event.payload.summary}
          </span>
        </span>
      );
    case "llm_call":
      return (
        <span className="flex flex-wrap items-center gap-x-2 text-muted-foreground">
          <span>{event.payload.tier} model</span>
          <span className="font-mono text-xs">{event.payload.model}</span>
          <span className="tabular">
            {event.payload.tokens_in.toLocaleString()} in / {event.payload.tokens_out.toLocaleString()} out
          </span>
          <span className="tabular">{formatDuration(event.payload.latency_ms)}</span>
          {event.payload.langsmith_run_url && (
            <a
              href={event.payload.langsmith_run_url}
              target="_blank"
              rel="noreferrer"
              aria-label="Open the LangSmith trace"
              className="text-hold"
            >
              <ExternalLinkIcon className="size-3.5" />
            </a>
          )}
        </span>
      );
    case "retrieval": {
      const top = event.payload.scores.length > 0 ? Math.max(...event.payload.scores) : null;
      return (
        <span className="text-muted-foreground">
          Retrieved {event.payload.chunk_ids.length} chunks from{" "}
          <span className="font-mono text-xs text-foreground">{event.payload.collection}</span>
          {top !== null && <span className="tabular"> · top score {top.toFixed(2)}</span>}
        </span>
      );
    }
    case "attempt_recorded": {
      const signal = OUTCOME_SIGNAL[event.payload.outcome];
      return (
        <button
          type="button"
          onClick={() => onAttempt?.(event.payload.attempt_no)}
          className={cn(
            "inline-flex h-6 items-center gap-2 rounded-full border px-2.5 text-xs transition-colors duration-100 hover:bg-accent",
            SIGNAL_BORDER[signal],
          )}
        >
          <span className="font-mono">A{event.payload.attempt_no}</span>
          <span className={SIGNAL_TEXT[signal]}>{OUTCOME_LABELS[event.payload.outcome]}</span>
        </button>
      );
    }
    case "injection_flag":
      return (
        <span className="text-caution">
          Possible prompt injection in the report
          <span className="text-muted-foreground">
            {" "}
            · <span className="font-mono text-xs">{event.payload.pattern}</span> in {event.payload.location}
          </span>
        </span>
      );
    case "verdict":
      return (
        <span className="inline-flex items-center gap-2 font-medium">
          <VerdictMark verdict={event.payload.value} />
          {VERDICT_LABELS[event.payload.value]}
          <span className="font-mono text-xs font-normal text-muted-foreground">{event.payload.rule_id}</span>
        </span>
      );
    case "routing":
      return <span>{event.payload.target === "human" ? "Sent to review" : "Closed automatically"}</span>;
    case "status_changed":
      return (
        <span className="text-muted-foreground">
          {event.payload.from ? STATUS_LABELS[event.payload.from] : "New"} → {STATUS_LABELS[event.payload.to]}
        </span>
      );
    case "human_action":
      return (
        <span>
          {event.payload.action === "approve" ? "You approved" : "You rejected"}
          {event.payload.reason && <span className="text-muted-foreground">: {event.payload.reason}</span>}
        </span>
      );
    case "pr_opened":
      return (
        <a href={event.payload.url} target="_blank" rel="noreferrer" className="text-hold hover:underline">
          PR #{event.payload.number} opened
        </a>
      );
    case "error":
      return (
        <span className="text-fault">
          <span className="font-mono text-xs">{event.payload.node}</span> {event.payload.message}
        </span>
      );
  }
}

function dotSignal(event: ReportEvent): string {
  switch (event.kind) {
    case "error":
      return SIGNAL_BG.fault;
    case "injection_flag":
      return SIGNAL_BG.caution;
    case "verdict":
    case "human_action":
    case "pr_opened":
      return "bg-readout";
    case "stage_started":
      return SIGNAL_BG.hold;
    default:
      return "bg-graticule";
  }
}

export function EventRow({
  event,
  onAttempt,
  showTime = true,
  animate = false,
}: {
  event: ReportEvent;
  onAttempt?: (attemptNo: number) => void;
  showTime?: boolean;
  animate?: boolean;
}) {
  const divider = event.kind === "stage_started";
  return (
    <motion.li
      initial={animate ? { opacity: 0, y: 6 } : false}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18, ease: "easeOut" }}
      className={cn(
        "grid grid-cols-[auto_minmax(0,1fr)] items-baseline gap-x-3 py-1 text-[0.8125rem]",
        showTime && "sm:grid-cols-[5.5rem_auto_minmax(0,1fr)]",
        divider && "mt-2 border-t border-border pt-2",
      )}
    >
      {showTime && (
        <span className="tabular hidden text-xs text-muted-foreground sm:inline">{formatTime(event.ts)}</span>
      )}
      <span aria-hidden className={cn("size-1.5 translate-y-[-1px] self-center rounded-full", dotSignal(event))} />
      <Body event={event} onAttempt={onAttempt} />
    </motion.li>
  );
}
