import { Suspense } from "react";

import { Dashboard } from "@/components/dashboard/dashboard";

export default function DashboardPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Loading…</p>}>
      <Dashboard />
    </Suspense>
  );
}
