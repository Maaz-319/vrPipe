"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { StatusBadge } from "@/components/report/status-badge";
import { VerdictBadge } from "@/components/report/verdict-badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ReportListItem, Status } from "@/lib/api/client";
import {
  formatDate,
  formatRelative,
  SEVERITY_LABELS,
  SEVERITY_SIGNAL,
  SIGNAL_TEXT,
} from "@/lib/format";
import { cn } from "@/lib/utils";

const SKELETON_ROWS = 6;

function useChangedRows(items: ReportListItem[] | undefined): Set<string> {
  const previous = useRef(new Map<string, Status>());
  const [changed, setChanged] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!items) return;
    const next = new Set<string>();
    for (const item of items) {
      const before = previous.current.get(item.id);
      if (before !== undefined && before !== item.status) next.add(item.id);
      previous.current.set(item.id, item.status);
    }
    if (next.size === 0) return;
    const show = setTimeout(() => setChanged(next), 0);
    const clear = setTimeout(() => setChanged(new Set()), 700);
    return () => {
      clearTimeout(show);
      clearTimeout(clear);
    };
  }, [items]);

  return changed;
}

function Severity({ report }: { report: ReportListItem }) {
  if (!report.severity) return <span className="text-muted-foreground">–</span>;
  const tone = SIGNAL_TEXT[SEVERITY_SIGNAL[report.severity]];
  return (
    <span className="inline-flex items-baseline gap-1.5" title={SEVERITY_LABELS[report.severity]}>
      <span className={cn("tabular font-medium", tone)}>
        {report.cvss_score !== null ? report.cvss_score.toFixed(1) : SEVERITY_LABELS[report.severity]}
      </span>
      {report.cvss_score !== null && (
        <span className="text-xs text-muted-foreground">{SEVERITY_LABELS[report.severity].toLowerCase()}</span>
      )}
    </span>
  );
}

function When({ report }: { report: ReportListItem }) {
  return (
    <span
      className="whitespace-nowrap text-muted-foreground"
      title={`Created ${formatDate(report.created_at)} · updated ${formatDate(report.updated_at)}`}
    >
      {formatRelative(report.created_at)}
    </span>
  );
}

export function ReportsTable({ items }: { items: ReportListItem[] | undefined }) {
  const router = useRouter();
  const [cursor, setCursor] = useState(-1);
  const changed = useChangedRows(items);
  const rows = items ?? [];
  const active = cursor >= rows.length ? -1 : cursor;
  const open = (report: ReportListItem) => router.push(`/reports/${encodeURIComponent(report.id)}`);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (rows.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setCursor(Math.min(rows.length - 1, active + 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setCursor(Math.max(0, active - 1));
    } else if (event.key === "Enter" && active >= 0) {
      event.preventDefault();
      open(rows[active]);
    }
  };

  if (!items) {
    return (
      <div className="flex flex-col gap-2">
        {Array.from({ length: SKELETON_ROWS }, (_, row) => (
          <Skeleton key={row} className="h-11 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div
      tabIndex={0}
      role="grid"
      aria-label="Reports. Use the arrow keys to move and Enter to open."
      aria-activedescendant={active >= 0 ? `report-row-${rows[active].id}` : undefined}
      onKeyDown={onKeyDown}
      onBlur={() => setCursor(-1)}
      className="rounded-lg border border-border focus-visible:outline-2"
    >
      <div
        role="row"
        className="hidden grid-cols-[6.5rem_minmax(0,1fr)_12rem_15rem_6.5rem_6rem] gap-4 border-b border-border px-4 py-2.5 text-xs text-muted-foreground md:grid"
      >
        <span role="columnheader">ID</span>
        <span role="columnheader">Title</span>
        <span role="columnheader">Status</span>
        <span role="columnheader">Verdict</span>
        <span role="columnheader" className="text-right">
          Severity
        </span>
        <span role="columnheader" className="text-right">
          Created
        </span>
      </div>
      {rows.map((report, index) => (
        <div
          key={report.id}
          id={`report-row-${report.id}`}
          role="row"
          aria-selected={index === active}
          onClick={() => open(report)}
          onMouseEnter={() => setCursor(index)}
          className={cn(
            "grid cursor-pointer grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1 border-b border-border/60 px-4 py-3 text-sm transition-colors duration-100 last:border-0 md:grid-cols-[6.5rem_minmax(0,1fr)_12rem_15rem_6.5rem_6rem] md:items-center md:py-2.5",
            index === active && "bg-chassis-raised/70",
            changed.has(report.id) && "animate-row-tint",
          )}
        >
          <span role="gridcell" className="font-mono text-[0.8125rem] md:order-none">
            {report.id}
          </span>
          <span role="gridcell" className="order-3 col-span-2 truncate md:order-none md:col-span-1" title={report.title ?? undefined}>
            {report.title ?? <span className="text-muted-foreground">Untitled</span>}
          </span>
          <span role="gridcell" className="order-2 justify-self-end md:order-none md:justify-self-start">
            <StatusBadge status={report.status} stage={report.stage} />
          </span>
          <span role="gridcell" className="order-4 min-w-0 truncate md:order-none">
            <VerdictBadge verdict={report.verdict} confidence={report.confidence} duplicateOf={report.duplicate_of} />
          </span>
          <span role="gridcell" className="order-5 justify-self-end md:order-none">
            <Severity report={report} />
          </span>
          <span role="gridcell" className="hidden text-right md:block">
            <When report={report} />
          </span>
        </div>
      ))}
    </div>
  );
}
