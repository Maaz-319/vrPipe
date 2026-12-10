"use client";

import { useParams } from "next/navigation";

import { Badge } from "@/components/ui/badge";
import { useReportEvents } from "@/lib/sse";

export function ReportEventsLog() {
  const { id } = useParams<{ id: string }>();
  const { events, status, error } = useReportEvents(id);

  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-semibold">{id}</h1>
        <Badge variant={status === "error" ? "destructive" : "outline"}>{status}</Badge>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {events.length === 0 && status !== "error" && (
        <p className="text-sm text-muted-foreground">No events yet.</p>
      )}
      <ol className="flex flex-col gap-2">
        {events.map((event) => (
          <li key={event.id}>
            <pre className="overflow-x-auto rounded-md bg-muted p-3 text-xs">
              {JSON.stringify(event, null, 2)}
            </pre>
          </li>
        ))}
      </ol>
    </section>
  );
}
