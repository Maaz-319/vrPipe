"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { parseSort, ReportFilters, type FilterKey } from "@/components/dashboard/report-filters";
import { ReportsTable } from "@/components/dashboard/reports-table";
import { FlowStrip } from "@/components/dashboard/flow-strip";
import { fetchStats, STATS_KEY } from "@/components/shell/queries";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api, type ReportListItem } from "@/lib/api/client";
import { isLabelKey, SEVERITY_LABELS, STATUS_LABELS, VERDICT_LABELS } from "@/lib/format";
import { unwrap } from "@/lib/problem";

const PAGE_SIZE = 20;
const LIVE_POLL_MS = 5_000;
const IDLE_POLL_MS = 30_000;

function isRunning(items: ReportListItem[] | undefined): boolean {
  return items?.some((item) => item.status === "uploaded" || item.status === "processing") ?? false;
}

export function Dashboard() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  const status = params.get("status");
  const verdict = params.get("verdict");
  const severity = params.get("severity");
  const q = params.get("q");
  const sort = parseSort(params.get("sort"));
  const page = Math.max(1, Number(params.get("page")) || 1);

  const query = {
    status: status && isLabelKey(STATUS_LABELS, status) ? status : undefined,
    verdict: verdict && isLabelKey(VERDICT_LABELS, verdict) ? verdict : undefined,
    severity: severity && isLabelKey(SEVERITY_LABELS, severity) ? severity : undefined,
    q: q ?? undefined,
    sort,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  } as const;

  const stats = useQuery({
    queryKey: STATS_KEY,
    queryFn: fetchStats,
    refetchInterval: (current) => ((current.state.data?.processing ?? 0) > 0 ? LIVE_POLL_MS : IDLE_POLL_MS),
  });

  const reports = useQuery({
    queryKey: ["reports", query],
    queryFn: async () => unwrap(await api().GET("/api/reports", { params: { query } })),
    refetchInterval: (current) =>
      isRunning(current.state.data?.items) || (stats.data?.processing ?? 0) > 0 ? LIVE_POLL_MS : IDLE_POLL_MS,
  });

  const setParam = (key: FilterKey | "page", value: string | null) => {
    const next = new URLSearchParams(params);
    if (value === null) next.delete(key);
    else next.set(key, value);
    if (key !== "page") next.delete("page");
    const search = next.toString();
    router.replace(search ? `${pathname}?${search}` : pathname, { scroll: false });
  };

  const total = reports.data?.total ?? 0;
  const lastPage = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const filtered = Boolean(status || verdict || severity || q);

  return (
    <section className="flex flex-col gap-8">
      <div className="flex items-center justify-between">
        <h1 className="text-[1.9375rem] leading-tight font-semibold tracking-tight">Reports</h1>
        <Button nativeButton={false} render={<Link href="/upload" />}>Upload report</Button>
      </div>

      {stats.error ? (
        <Alert variant="destructive">
          <AlertTitle>Couldn&apos;t load stats</AlertTitle>
          <AlertDescription>{stats.error.message}</AlertDescription>
        </Alert>
      ) : (
        <FlowStrip
          stats={stats.data}
          activeStatus={query.status ?? null}
          onSelect={(next) => setParam("status", next)}
        />
      )}

      <ReportFilters values={{ status, verdict, severity, q, sort: params.get("sort") }} onChange={setParam} />

      {reports.error ? (
        <Alert variant="destructive">
          <AlertTitle>Couldn&apos;t load reports</AlertTitle>
          <AlertDescription>{reports.error.message}</AlertDescription>
        </Alert>
      ) : reports.data && reports.data.items.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed p-10 text-center">
          <p className="text-muted-foreground">
            {filtered ? "No reports match these filters." : "No reports yet."}
          </p>
          {!filtered && <Button nativeButton={false} render={<Link href="/upload" />}>Upload a report</Button>}
        </div>
      ) : (
        <>
          <ReportsTable items={reports.data?.items} />
          <div className="flex items-center justify-between gap-3 text-sm">
            <span className="tabular text-muted-foreground">
              {(page - 1) * PAGE_SIZE + 1}-{Math.min(page * PAGE_SIZE, total)} of {total}
            </span>
            <span className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setParam("page", String(page - 1))}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= lastPage}
              onClick={() => setParam("page", String(page + 1))}
            >
              Next
            </Button>
            </span>
          </div>
        </>
      )}
    </section>
  );
}
