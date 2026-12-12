"use client";

import { useState } from "react";

import { EVENT_GROUP, EventRow, type EventGroup } from "@/components/report/event-row";
import { runDurationMs } from "@/components/report/report-header";
import type { ReportEvent } from "@/lib/api/client";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";

const GROUPS: { key: EventGroup; label: string }[] = [
  { key: "stages", label: "Stages" },
  { key: "tools", label: "Tools" },
  { key: "models", label: "Model calls" },
  { key: "retrieval", label: "Retrieval" },
  { key: "attempts", label: "Attempts" },
  { key: "flags", label: "Flags" },
  { key: "decisions", label: "Decisions" },
];

function totals(events: ReportEvent[]) {
  let modelCalls = 0;
  let tokensIn = 0;
  let tokensOut = 0;
  let toolCalls = 0;
  for (const event of events) {
    if (event.kind === "llm_call") {
      modelCalls += 1;
      tokensIn += event.payload.tokens_in;
      tokensOut += event.payload.tokens_out;
    } else if (event.kind === "tool_call") {
      toolCalls += 1;
    }
  }
  return { modelCalls, tokensIn, tokensOut, toolCalls, wallMs: runDurationMs(events) };
}

function Total({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col">
      <span className="tabular text-xl font-semibold">{value}</span>
      <span className="text-xs text-muted-foreground">{label}</span>
    </div>
  );
}

/** Every stored event for the report, oldest first, replayed from the event stream. */
export function AuditTrailCard({
  events,
  onAttempt,
}: {
  events: ReportEvent[];
  onAttempt?: (attemptNo: number) => void;
}) {
  const [hidden, setHidden] = useState<Set<EventGroup>>(new Set());
  if (events.length === 0) return <p className="text-sm text-muted-foreground">No events yet.</p>;

  const sum = totals(events);
  const counts = new Map<EventGroup, number>();
  for (const event of events) counts.set(EVENT_GROUP[event.kind], (counts.get(EVENT_GROUP[event.kind]) ?? 0) + 1);
  const shown = events.filter((event) => !hidden.has(EVENT_GROUP[event.kind]));

  const toggle = (group: EventGroup) =>
    setHidden((current) => {
      const next = new Set(current);
      if (next.has(group)) next.delete(group);
      else next.add(group);
      return next;
    });

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <Total label="Model calls" value={sum.modelCalls.toLocaleString()} />
        <Total label="Tokens in" value={sum.tokensIn.toLocaleString()} />
        <Total label="Tokens out" value={sum.tokensOut.toLocaleString()} />
        <Total label="Tool calls" value={sum.toolCalls.toLocaleString()} />
        <Total label="Wall time" value={sum.wallMs !== null ? formatDuration(sum.wallMs) : "–"} />
      </div>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter events">
        {GROUPS.filter(({ key }) => counts.has(key)).map(({ key, label }) => {
          const on = !hidden.has(key);
          return (
            <button
              key={key}
              type="button"
              aria-pressed={on}
              onClick={() => toggle(key)}
              className={cn(
                "inline-flex h-7 items-center gap-1.5 rounded-full border px-3 text-xs transition-colors duration-100",
                on ? "border-hold/50 text-foreground" : "border-border text-muted-foreground line-through",
              )}
            >
              {label}
              <span className="tabular text-muted-foreground">{counts.get(key)}</span>
            </button>
          );
        })}
      </div>
      <ol className="max-h-[36rem] overflow-y-auto rounded-md border border-border px-3 py-2">
        {shown.map((event) => (
          <EventRow key={event.id} event={event} onAttempt={onAttempt} />
        ))}
      </ol>
    </div>
  );
}
