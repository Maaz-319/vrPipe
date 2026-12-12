"use client";

import { motion, useReducedMotion } from "motion/react";
import { useEffect } from "react";

import { EvidenceLinks, useEvidenceTarget } from "@/components/report/evidence";
import { StatusBadge } from "@/components/report/status-badge";
import { ConfidenceTicks } from "@/components/report/verdict-badge";
import { useUpload } from "@/components/upload/upload-provider";
import type { ReportDetail, ReportEvent } from "@/lib/api/client";
import { evidenceRefs } from "@/lib/evidence";
import {
  formatDuration,
  isConfirmed,
  isRunningStatus,
  SIGNAL_TEXT,
  STAGE_LABELS,
  VERDICT_LABELS,
  VERDICT_SIGNAL,
} from "@/lib/format";
import { PALETTE } from "@/lib/palette";
import { cn } from "@/lib/utils";

function routingNote(report: ReportDetail): string | null {
  if (!report.routing) return null;
  if (report.routing.target === "auto_close") return "Closed automatically";
  if (isConfirmed(report.verdict_detail?.value ?? report.verdict)) return "Sent to you because it's Confirmed";
  if (report.routing.review_all) return "Sent to you because 'Send all reports to human review' was on";
  return "Sent to you for review";
}

export function runDurationMs(events: ReportEvent[]): number | null {
  const start = events.find((event) => event.kind === "stage_started");
  const end = events.findLast(
    (event) => event.kind === "status_changed" && !isRunningStatus(event.payload.to),
  );
  if (!start || !end) return null;
  const ms = new Date(end.ts).getTime() - new Date(start.ts).getTime();
  return ms >= 0 ? ms : null;
}

export function ReportHeader({
  report,
  events,
  reveal,
}: {
  report: ReportDetail;
  events: ReportEvent[];
  reveal: boolean;
}) {
  const reduce = useReducedMotion();
  const { handoff } = useUpload();
  useEffect(() => handoff(report.id), [handoff, report.id]);
  const verdictTarget = useEvidenceTarget(evidenceRefs.verdict());
  const detail = report.verdict_detail;
  const verdict = detail?.value ?? report.verdict;
  const title = report.title ?? report.facts?.title ?? null;
  const running = isRunningStatus(report.status);
  const duration = runDurationMs(events);
  const note = routingNote(report);

  return (
    <header className="flex flex-col gap-4 pb-6">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <span className="flex min-w-0 items-center gap-2 text-muted-foreground">
          <motion.span layoutId={`report-id-${report.id}`} className="font-mono text-foreground">
            {report.id}
          </motion.span>
          <span aria-hidden>·</span>
          <span className="truncate font-mono">{report.filename}</span>
        </span>
        <StatusBadge status={report.status} stage={report.stage} />
      </div>

      <div id={verdictTarget.id} className={cn("flex flex-col gap-3", verdictTarget.className)}>
        {verdict ? (
          <>
            {title && <p className="text-muted-foreground">{title}</p>}
            <motion.h1
              key={verdict}
              initial={
                reveal && !reduce
                  ? { scale: 0.96, opacity: 0, textShadow: `0 0 28px ${PALETTE[VERDICT_SIGNAL[verdict]]}` }
                  : false
              }
              animate={{ scale: 1, opacity: 1, textShadow: `0 0 0px ${PALETTE[VERDICT_SIGNAL[verdict]]}` }}
              transition={{ duration: 0.4, ease: "easeOut" }}
              className={cn(
                "origin-left",
                "text-[2.25rem] leading-[1.05] font-semibold tracking-tight [font-stretch:75%] sm:text-[3.0625rem]",
                SIGNAL_TEXT[VERDICT_SIGNAL[verdict]],
              )}
            >
              {VERDICT_LABELS[verdict]}
              {verdict === "duplicate" && report.duplicate_of && (
                <span className="text-muted-foreground"> of {report.duplicate_of}</span>
              )}
            </motion.h1>
          </>
        ) : (
          <>
            <h1 className="text-[1.5625rem] leading-tight font-semibold tracking-tight sm:text-[1.9375rem]">
              {title ?? "Untitled report"}
            </h1>
            {running && (
              <p className="text-muted-foreground">
                {report.stage ? `Now in ${STAGE_LABELS[report.stage].toLowerCase()}` : "Waiting to start"}
              </p>
            )}
          </>
        )}

        {detail && (
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
              <span className="inline-flex items-center gap-2">
                <ConfidenceTicks confidence={detail.confidence} />
                {detail.confidence} confidence
              </span>
              <span>
                rule <span className="font-mono">{detail.rule_id}</span>
              </span>
              {note && <span>{note}</span>}
              {duration !== null && <span className="tabular">ran {formatDuration(duration)}</span>}
            </div>
            <p className="max-w-[75ch] leading-relaxed">{detail.reason}</p>
            <EvidenceLinks refs={detail.evidence_refs} />
          </div>
        )}
      </div>
    </header>
  );
}
