"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import {
  CodeLocationsCard,
  CvssCard,
  RelatedCard,
  SummaryCard,
} from "@/components/report/analysis-cards";
import { AttemptsList } from "@/components/report/attempts-list";
import { AuditTrailCard } from "@/components/report/audit-trail";
import { EvidenceProvider } from "@/components/report/evidence";
import { LiveProgress } from "@/components/report/live-progress";
import { DecisionCard, PrCard, ReviewActions } from "@/components/report/review-actions";
import {
  FactsCard,
  OriginalReportCard,
  ScreeningCard,
  VerdictCard,
} from "@/components/report/report-cards";
import { StatusBadge } from "@/components/report/status-badge";
import { VerdictBadge } from "@/components/report/verdict-badge";
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api/client";
import { formatDate, STAGE_LABELS } from "@/lib/format";
import { ApiError, unwrap } from "@/lib/problem";
import { useReportEvents } from "@/lib/sse";

export function ReportDetailView() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const [streamKey, setStreamKey] = useState(0);
  const [openAttempt, setOpenAttempt] = useState<number | null>(null);
  const stream = useReportEvents(id, streamKey);

  const refresh = () => {
    setStreamKey((key) => key + 1);
    void queryClient.invalidateQueries({ queryKey: ["report", id] });
  };

  const report = useQuery({
    queryKey: ["report", id],
    queryFn: async () =>
      unwrap(await api().GET("/api/reports/{report_id}", { params: { path: { report_id: id } } })),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 3,
  });

  const retry = useMutation({
    mutationFn: async () =>
      unwrap(
        await api().POST("/api/reports/{report_id}/retry", { params: { path: { report_id: id } } }),
      ),
    onSuccess: () => {
      toast.success("Retrying from the last checkpoint");
      refresh();
    },
    onError: (error) => toast.error(error.message),
  });

  if (report.isPending) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (report.error) {
    const missing = report.error instanceof ApiError && report.error.status === 404;
    return (
      <Alert variant={missing ? "default" : "destructive"}>
        <AlertTitle>{missing ? `Report ${id} not found` : "Couldn't load this report"}</AlertTitle>
        <AlertDescription>
          {missing ? <Link href="/">Back to the dashboard</Link> : report.error.message}
        </AlertDescription>
      </Alert>
    );
  }

  const data = report.data;
  const running = data.status === "uploaded" || data.status === "processing";

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <p className="font-mono text-sm text-muted-foreground">{data.id}</p>
        <h1 className="text-2xl font-semibold">{data.title ?? data.filename}</h1>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <StatusBadge status={data.status} />
          {running && data.stage && (
            <span className="text-muted-foreground">{STAGE_LABELS[data.stage]}</span>
          )}
          <VerdictBadge verdict={data.verdict} />
          <span className="text-muted-foreground">Uploaded {formatDate(data.created_at)}</span>
        </div>
      </header>

      {data.status === "failed" && (
        <Alert variant="destructive">
          <AlertTitle>
            Failed{data.error ? ` in ${data.error.node}` : ""}
          </AlertTitle>
          <AlertDescription>{data.error?.message ?? "The run stopped with a system error."}</AlertDescription>
          {data.error?.retryable !== false && (
            <AlertAction>
              <Button size="sm" disabled={retry.isPending} onClick={() => retry.mutate()}>
                {retry.isPending ? "Retrying…" : "Retry"}
              </Button>
            </AlertAction>
          )}
        </Alert>
      )}

      {data.status === "awaiting_review" && (
        <ReviewActions reportId={id} verdict={data.verdict} onDecided={refresh} />
      )}
      {data.decision && <DecisionCard decision={data.decision} />}
      {data.pr && <PrCard reportId={id} pr={data.pr} />}

      <LiveProgress key={streamKey} reportId={id} running={running} stream={stream} />
      <EvidenceProvider index={data.evidence_index} onOpenAttempt={setOpenAttempt}>
        <SummaryCard summary={data.summary} />
        <VerdictCard verdict={data.verdict_detail} />
        <AttemptsList
          reportId={id}
          attempts={data.attempts}
          open={openAttempt}
          onOpenChange={setOpenAttempt}
        />
        <div className="grid gap-6 lg:grid-cols-2">
          <CvssCard cvss={data.cvss} />
          <CodeLocationsCard locations={data.code_locations} />
        </div>
        <RelatedCard
          duplicates={data.duplicates}
          related={data.related}
          coveredBy={data.covered_by}
        />
        <div className="grid gap-6 lg:grid-cols-2">
          <FactsCard facts={data.facts} />
          <ScreeningCard screening={data.screening} />
        </div>
      </EvidenceProvider>
      <OriginalReportCard filename={data.filename} markdown={data.original_md} />
      <AuditTrailCard events={stream.events} />
    </section>
  );
}
