"use client";

import { useQueryClient } from "@tanstack/react-query";
import { CheckIcon } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { EventRow } from "@/components/report/event-row";
import { BorderBeam } from "@/components/ui/border-beam";
import type { ReportEvent, Stage } from "@/lib/api/client";
import { formatDuration, STAGE_LABELS } from "@/lib/format";
import type { ReportStream } from "@/lib/sse";
import { cn } from "@/lib/utils";

type NodeState = "done" | "running" | "stopped" | "skipped" | "waiting";
type StageNode = { stage: Stage; state: NodeState; durationMs: number | null; startedAt: string | null };

const PIPELINE: Stage[] = [
  "intake",
  "screening",
  "dup_check",
  "reproduction",
  "triage",
  "verdict",
  "summary",
  "routing",
];
const AFTER_REVIEW: Stage[] = ["review", "integrate"];

const REFRESH_KINDS = new Set<ReportEvent["kind"]>([
  "stage_finished",
  "attempt_recorded",
  "verdict",
  "status_changed",
  "human_action",
  "pr_opened",
  "error",
]);

const STICK_TO_BOTTOM_PX = 24;

function stageNodes(events: ReportEvent[], running: boolean): StageNode[] {
  const started = new Map<Stage, string>();
  const finished = new Map<Stage, number | null>();
  for (const event of events) {
    if (event.kind === "stage_started") {
      started.set(event.payload.stage, event.ts);
      finished.delete(event.payload.stage);
    } else if (event.kind === "stage_finished") {
      finished.set(event.payload.stage, event.payload.duration_ms ?? null);
    }
  }
  const stages = [...PIPELINE, ...AFTER_REVIEW.filter((stage) => started.has(stage))];
  const lastReached = stages.findLastIndex((stage) => started.has(stage));
  return stages.map((stage, index) => {
    const startedAt = started.get(stage) ?? null;
    if (finished.has(stage)) {
      return { stage, state: "done", durationMs: finished.get(stage) ?? null, startedAt };
    }
    if (startedAt) return { stage, state: running ? "running" : "stopped", durationMs: null, startedAt };
    return { stage, state: index < lastReached ? "skipped" : "waiting", durationMs: null, startedAt: null };
  });
}

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

function NodeMark({ state, compact }: { state: NodeState; compact: boolean }) {
  const size = compact ? "size-3" : "size-4";
  if (state === "done") {
    return (
      <span className={cn("flex items-center justify-center rounded-full bg-pass text-bench", size)}>
        <CheckIcon className={compact ? "size-2" : "size-2.5"} strokeWidth={3} />
      </span>
    );
  }
  return (
    <span
      className={cn(
        "rounded-full border-2",
        size,
        state === "running" && "animate-signal-pulse border-hold bg-hold/30",
        state === "stopped" && "border-fault bg-fault/30",
        state === "skipped" && "border-dashed border-graticule",
        state === "waiting" && "border-graticule",
      )}
    />
  );
}

function StageTrack({ nodes, compact, now }: { nodes: StageNode[]; compact: boolean; now: number }) {
  return (
    <ol className="flex min-w-max items-start">
      {nodes.map((node, index) => {
        const elapsed =
          node.state === "running" && node.startedAt
            ? Math.max(0, now - new Date(node.startedAt).getTime())
            : null;
        const time = node.durationMs ?? elapsed;
        const next = nodes[index + 1];
        return (
          <li key={node.stage} className="flex items-start">
            <div className={cn("flex flex-col items-center gap-1.5", compact ? "w-20" : "w-24")}>
              <NodeMark state={node.state} compact={compact} />
              <span
                className={cn(
                  "text-center leading-tight",
                  compact ? "text-xs" : "text-[0.8125rem]",
                  node.state === "running" && "text-hold",
                  node.state === "stopped" && "text-fault",
                  (node.state === "waiting" || node.state === "skipped") && "text-muted-foreground",
                  node.state === "skipped" && "line-through decoration-graticule",
                )}
              >
                {STAGE_LABELS[node.stage]}
              </span>
              <span className="tabular h-4 text-xs text-muted-foreground">
                {time !== null ? formatDuration(time) : ""}
              </span>
            </div>
            {next && (
              <span
                aria-hidden
                className={cn(
                  "h-0.5 w-5 shrink-0 rounded-full",
                  compact ? "mt-[5px]" : "mt-[7px]",
                  node.state === "done" ? "bg-pass/60" : "bg-graticule",
                )}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}

function EventFeed({
  events,
  onAttempt,
}: {
  events: ReportEvent[];
  onAttempt: (attemptNo: number) => void;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const [pinned, setPinned] = useState(true);

  useLayoutEffect(() => {
    const element = scroller.current;
    if (element && pinned) element.scrollTop = element.scrollHeight;
  }, [events.length, pinned]);

  return (
    <div className="relative">
      <div
        ref={scroller}
        onScroll={(event) => {
          const element = event.currentTarget;
          setPinned(element.scrollHeight - element.scrollTop - element.clientHeight < STICK_TO_BOTTOM_PX);
        }}
        className="max-h-80 overflow-y-auto pr-2"
      >
        {events.length === 0 ? (
          <p className="py-2 text-sm text-muted-foreground">Waiting for the first event…</p>
        ) : (
          <ol>
            {events.map((event) => (
              <EventRow key={event.id} event={event} onAttempt={onAttempt} animate />
            ))}
          </ol>
        )}
      </div>
      {!pinned && (
        <button
          type="button"
          onClick={() => setPinned(true)}
          className="absolute right-3 bottom-2 h-7 rounded-full border border-hold/50 bg-chassis px-3 text-xs text-hold shadow-md"
        >
          Jump to latest
        </button>
      )}
    </div>
  );
}

export function LiveProgress({
  reportId,
  running,
  stream,
  onAttempt,
}: {
  reportId: string;
  running: boolean;
  stream: ReportStream;
  onAttempt: (attemptNo: number) => void;
}) {
  const queryClient = useQueryClient();
  const { events, status, error } = stream;
  const seen = useRef(0);

  useEffect(() => {
    const fresh = events.slice(seen.current);
    seen.current = events.length;
    if (fresh.some((event) => REFRESH_KINDS.has(event.kind))) {
      void queryClient.invalidateQueries({ queryKey: ["report", reportId] });
    }
  }, [events, queryClient, reportId]);

  const nodes = stageNodes(events, running);
  const current = nodes.find((node) => node.state === "running");
  const now = useNow(current !== undefined);
  const reached = nodes.some((node) => node.state !== "waiting");

  if (!running && !reached) return null;

  return (
    <motion.section
      layout
      transition={{ type: "spring", stiffness: 300, damping: 34 }}
      aria-label="Pipeline run"
      className={cn(
        "relative overflow-hidden rounded-md border border-border",
        running ? "graticule bg-chassis/60 p-5" : "bg-transparent px-3 py-2.5",
      )}
    >
      {running && <BorderBeam size={120} duration={5} colorFrom="var(--hold)" colorTo="transparent" />}
      <p className="sr-only" aria-live="polite">
        {current ? `Now in ${STAGE_LABELS[current.stage]}` : running ? "Starting" : "Run finished"}
      </p>
      <motion.div layout="position" className="flex items-center justify-between gap-4">
        {running && (
          <span className="flex items-center gap-2 text-sm">
            <span className="size-2 animate-signal-pulse rounded-full bg-hold" />
            {current ? `Running ${STAGE_LABELS[current.stage].toLowerCase()}` : "Starting"}
          </span>
        )}
        {(status === "connecting" || status === "error") && (
          <span className={cn("text-xs", status === "error" ? "text-fault" : "text-muted-foreground")}>
            {status === "error" ? (error ?? "Live updates stopped") : "Reconnecting…"}
          </span>
        )}
      </motion.div>
      <motion.div layout="position" className={cn("overflow-x-auto", running && "mt-4 pb-1")}>
        <StageTrack nodes={nodes} compact={!running} now={now} />
      </motion.div>
      {running && (
        <motion.div layout="position" className="mt-4 border-t border-border pt-3">
          <EventFeed events={events} onAttempt={onAttempt} />
        </motion.div>
      )}
    </motion.section>
  );
}
