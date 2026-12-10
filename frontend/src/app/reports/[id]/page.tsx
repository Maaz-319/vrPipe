import { Suspense } from "react";

import { ReportDetailView } from "@/components/report/report-detail";

export default function ReportPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Loading…</p>}>
      <ReportDetailView />
    </Suspense>
  );
}
