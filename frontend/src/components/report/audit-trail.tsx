"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ReportEvent } from "@/lib/api/client";
import { formatTime } from "@/lib/format";

const PAYLOAD_PREVIEW_CHARS = 400;

function payloadText(event: ReportEvent): string {
  const text = JSON.stringify(event.payload);
  return text.length > PAYLOAD_PREVIEW_CHARS ? `${text.slice(0, PAYLOAD_PREVIEW_CHARS)}…` : text;
}

/** Every stored event for the report, oldest first: stages, LLM calls, tools, retrievals, flags and maintainer actions. */
export function AuditTrailCard({ events }: { events: ReportEvent[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Audit trail ({events.length})</CardTitle>
      </CardHeader>
      <CardContent>
        {events.length === 0 ? (
          <p className="text-sm text-muted-foreground">No events yet.</p>
        ) : (
          <ol className="flex max-h-[32rem] flex-col gap-1 overflow-y-auto font-mono text-xs">
            {events.map((event) => (
              <li key={event.id} className="grid grid-cols-[6rem_9rem_7rem_1fr] gap-3">
                <span className="text-muted-foreground">{formatTime(event.ts)}</span>
                <span className={event.kind === "error" || event.kind === "injection_flag" ? "text-destructive" : ""}>
                  {event.kind}
                </span>
                <span className="truncate text-muted-foreground">{event.node ?? "–"}</span>
                <span className="break-all">{payloadText(event)}</span>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
