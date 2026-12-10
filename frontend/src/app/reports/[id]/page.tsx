import { Suspense } from "react";

import { ReportEventsLog } from "@/components/report/report-events-log";

export default function ReportPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Loading…</p>}>
      <ReportEventsLog />
    </Suspense>
  );
}
