"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ReportEvent, Stage } from "@/lib/api/client";
import {
  formatDuration,
  formatTime,
  STAGE_LABELS,
  STATUS_LABELS,
  VERDICT_LABELS,
} from "@/lib/format";
import type { ReportStream } from "@/lib/sse";

type StageRun = { id: number; stage: Stage; finished: boolean; durationMs: number | null };

const REFRESH_KINDS = new Set<ReportEvent["kind"]>([
  "stage_finished",
  "attempt_recorded",
  "verdict",
  "status_changed",
  "error",
]);

function stageRuns(events: ReportEvent[]): StageRun[] {
  const runs: StageRun[] = [];
  for (const event of events) {
    if (event.kind === "stage_started") {
      runs.push({ id: event.id, stage: event.payload.stage, finished: false, durationMs: null });
    } else if (event.kind === "stage_finished") {
      const open = runs.findLast((run) => run.stage === event.payload.stage && !run.finished);
      if (open) {
        open.finished = true;
        open.durationMs = event.payload.duration_ms ?? null;
      }
    }
  }
  return runs;
}

function describe(event: ReportEvent): string | null {
  switch (event.kind) {
    case "tool_call":
      return `${event.payload.tool}(${event.payload.args_preview})`;
    case "tool_result":
      return `${event.payload.tool} ${event.payload.ok ? "ok" : "failed"}: ${event.payload.summary}`;
    case "attempt_recorded":
      return `Attempt ${event.payload.attempt_no}: ${event.payload.outcome}`;
    case "verdict":
      return `${VERDICT_LABELS[event.payload.value]} (${event.payload.confidence} confidence)`;
    case "status_changed":
      return `${event.payload.from ? STATUS_LABELS[event.payload.from] : "New"} → ${STATUS_LABELS[event.payload.to]}`;
    case "error":
      return `${event.payload.node}: ${event.payload.message}`;
    default:
      return null;
  }
}

export function LiveProgress({
  reportId,
  running,
  stream,
}: {
  reportId: string;
  running: boolean;
  stream: ReportStream;
}) {
  const queryClient = useQueryClient();
  const { events, status, error } = stream;
  const [showFeed, setShowFeed] = useState(true);
  const seen = useRef(0);

  useEffect(() => {
    const fresh = events.slice(seen.current);
    seen.current = events.length;
    if (fresh.some((event) => REFRESH_KINDS.has(event.kind))) {
      void queryClient.invalidateQueries({ queryKey: ["report", reportId] });
    }
  }, [events, queryClient, reportId]);

  const runs = stageRuns(events);
  const current = running ? runs.findLast((run) => !run.finished) : undefined;
  const feed = events.flatMap((event) => {
    const text = describe(event);
    return text ? [{ event, text }] : [];
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Progress
          {current && (
            <span className="ml-2 font-normal text-muted-foreground">
              now in {STAGE_LABELS[current.stage]}
            </span>
          )}
        </CardTitle>
        <CardAction>
          <Badge variant={status === "error" ? "destructive" : "outline"}>
            {status === "open" ? "Live" : status === "closed" ? "Finished" : status}
          </Badge>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {error && <p className="text-sm text-destructive">{error}</p>}
        {runs.length === 0 ? (
          <p className="text-sm text-muted-foreground">No stages have started yet.</p>
        ) : (
          <ol className="flex flex-wrap items-center gap-2">
            {runs.map((run) => (
              <li key={run.id}>
                <Badge
                  variant={run.finished ? "secondary" : run === current ? "default" : "destructive"}
                >
                  {STAGE_LABELS[run.stage]}
                  {run.durationMs !== null && ` · ${formatDuration(run.durationMs)}`}
                  {!run.finished && run !== current && " · stopped"}
                </Badge>
              </li>
            ))}
          </ol>
        )}
        <div className="flex flex-col gap-2">
          <Button
            variant="ghost"
            size="sm"
            className="w-fit"
            onClick={() => setShowFeed((shown) => !shown)}
          >
            {showFeed ? "Hide" : "Show"} activity ({feed.length})
          </Button>
          {showFeed && (
            <ol className="flex max-h-80 flex-col gap-1 overflow-y-auto font-mono text-xs">
              {feed.map(({ event, text }) => (
                <li key={event.id} className="flex gap-3">
                  <span className="shrink-0 text-muted-foreground">{formatTime(event.ts)}</span>
                  <span className="shrink-0 w-28 text-muted-foreground">{event.kind}</span>
                  <span className="break-all">{text}</span>
                </li>
              ))}
            </ol>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
