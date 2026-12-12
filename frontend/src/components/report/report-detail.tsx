"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { toast } from "sonner";

import {
  CodeSection,
  MatchesSection,
  SeveritySection,
  SummarySection,
} from "@/components/report/analysis-cards";
import type { InspectorTab } from "@/components/report/attempt-detail";
import { ReproductionPanel } from "@/components/report/attempts-list";
import { AuditTrailCard } from "@/components/report/audit-trail";
import { EvidenceProvider } from "@/components/report/evidence";
import { LiveProgress } from "@/components/report/live-progress";
import { ReportAndFactsSection } from "@/components/report/report-cards";
import { ReportHeader } from "@/components/report/report-header";
import { DecisionCard, PrCard, ReviewActions } from "@/components/report/review-actions";
import { ReportSection, SECTION_IDS, SECTION_ORDER, type SectionKey } from "@/components/report/section";
import { SectionRail } from "@/components/report/section-rail";
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api, type ReportDetail } from "@/lib/api/client";
import { isSpecRef } from "@/lib/evidence";
import { isRunningStatus } from "@/lib/format";
import { ApiError, unwrap } from "@/lib/problem";
import { useReportEvents } from "@/lib/sse";

function availableSections(report: ReportDetail): SectionKey[] {
  const present: Record<SectionKey, boolean> = {
    summary: report.summary !== null,
    reproduction: report.attempts.length > 0 || report.repro !== null,
    severity: report.cvss !== null,
    code: report.code_locations.length > 0,
    matches:
      report.duplicates.length > 0 || report.related.length > 0 || report.covered_by.length > 0,
    report: true,
    audit: true,
  };
  return SECTION_ORDER.filter((key) => present[key]);
}

function DetailSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <Skeleton className="h-4 w-48" />
      <Skeleton className="h-12 w-2/3" />
      <Skeleton className="h-4 w-full max-w-2xl" />
      <Skeleton className="mt-6 h-20 w-full" />
    </div>
  );
}

export function ReportDetailView() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const [streamKey, setStreamKey] = useState(0);
  const [openAttempt, setOpenAttempt] = useState<number | null>(null);
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("result");
  const stream = useReportEvents(id, streamKey);

  const openAttemptSection = (attemptNo: number) => {
    setOpenAttempt(attemptNo);
    setInspectorTab("result");
    document
      .getElementById(SECTION_IDS.reproduction)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const openFromEvidence = useCallback((attemptNo: number, ref: string) => {
    setOpenAttempt(attemptNo);
    setInspectorTab(isSpecRef(ref) ? "spec" : "result");
  }, []);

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

  if (report.isPending) return <DetailSkeleton />;

  if (report.error) {
    const missing = report.error instanceof ApiError && report.error.status === 404;
    return (
      <Alert variant={missing ? "default" : "destructive"}>
        <AlertTitle>{missing ? `Report ${id} doesn't exist` : "Couldn't load this report"}</AlertTitle>
        <AlertDescription>
          {missing ? <Link href="/">Back to the dashboard</Link> : report.error.message}
        </AlertDescription>
        {!missing && (
          <AlertAction>
            <Button size="sm" variant="outline" onClick={() => void report.refetch()}>
              Try again
            </Button>
          </AlertAction>
        )}
      </Alert>
    );
  }

  const data = report.data;
  const running = isRunningStatus(data.status);
  const sections = availableSections(data);

  return (
    <EvidenceProvider index={data.evidence_index} onOpenAttempt={openFromEvidence}>
      <article className="flex flex-col">
        <ReportHeader report={data} events={stream.events} />

        {data.status === "failed" && (
          <Alert variant="destructive" className="mb-6">
            <AlertTitle>Failed{data.error ? ` at ${data.error.node}` : ""}</AlertTitle>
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

        <div className="mb-6 flex flex-col gap-4">
          {data.status === "awaiting_review" && (
            <ReviewActions reportId={id} verdict={data.verdict} onDecided={refresh} />
          )}
          {data.decision && <DecisionCard decision={data.decision} />}
          {data.pr && <PrCard reportId={id} pr={data.pr} />}
        </div>

        <div className="mb-10">
          <LiveProgress
            key={streamKey}
            reportId={id}
            running={running}
            stream={stream}
            onAttempt={openAttemptSection}
          />
        </div>

        <div className="grid gap-8 lg:grid-cols-[200px_minmax(0,1fr)] lg:gap-12">
          <SectionRail sections={sections} />
          <div className="min-w-0">
            {data.summary && <SummarySection summary={data.summary} />}
            {sections.includes("reproduction") && (
              <ReportSection section="reproduction" title="Reproduction">
                <ReproductionPanel
                  reportId={id}
                  attempts={data.attempts}
                  repro={data.repro}
                  selected={openAttempt}
                  onSelect={setOpenAttempt}
                  tab={inspectorTab}
                  onTabChange={setInspectorTab}
                />
              </ReportSection>
            )}
            {data.cvss && (
              <SeveritySection cvss={data.cvss} claimedVector={data.facts?.claimed_cvss_vector ?? null} />
            )}
            {data.code_locations.length > 0 && <CodeSection locations={data.code_locations} />}
            {sections.includes("matches") && (
              <MatchesSection
                duplicates={data.duplicates}
                related={data.related}
                coveredBy={data.covered_by}
              />
            )}
            <ReportAndFactsSection report={data} />
            <ReportSection section="audit" title="Audit trail">
              <AuditTrailCard events={stream.events} onAttempt={openAttemptSection} />
            </ReportSection>
          </div>
        </div>
      </article>
    </EvidenceProvider>
  );
}
