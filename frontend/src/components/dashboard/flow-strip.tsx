"use client";

import { useRef, type ReactNode, type RefObject } from "react";

import { AnimatedBeam } from "@/components/ui/animated-beam";
import { NumberTicker } from "@/components/ui/number-ticker";
import { Skeleton } from "@/components/ui/skeleton";
import type { Schemas, Status, Verdict } from "@/lib/api/client";
import { isLabelKey, SIGNAL_BG, VERDICT_LABELS, VERDICT_SIGNAL, type Signal } from "@/lib/format";
import { PALETTE } from "@/lib/palette";
import { cn } from "@/lib/utils";

type Stats = Schemas["ReportStatsResponse"];

function Node({
  nodeRef,
  label,
  note,
  value,
  signal,
  status,
  active,
  onSelect,
  className,
}: {
  nodeRef: RefObject<HTMLDivElement | null>;
  label: string;
  note?: ReactNode;
  value: number;
  signal: Signal;
  status?: Status | null;
  active?: boolean;
  onSelect?: (status: Status | null) => void;
  className?: string;
}) {
  const content = (
    <>
      <span className="flex items-center gap-2 text-sm text-muted-foreground">
        <span className={cn("size-2 rounded-full", SIGNAL_BG[signal], signal === "hold" && value > 0 && "animate-signal-pulse")} />
        {label}
      </span>
      <NumberTicker
        value={value}
        className="text-[2.4375rem] leading-none font-semibold tracking-tight text-foreground dark:text-foreground"
      />
      {note && <span className="text-xs leading-snug text-muted-foreground">{note}</span>}
    </>
  );
  const base = cn(
    "relative z-10 flex flex-col gap-2 rounded-lg border bg-bench/90 px-4 py-3 text-left backdrop-blur-sm",
    active ? "border-hold" : "border-border",
    className,
  );
  if (!onSelect || status === undefined) {
    return (
      <div ref={nodeRef} className={base}>
        {content}
      </div>
    );
  }
  return (
    <div ref={nodeRef} className={cn(base, "p-0")}>
      <button
        type="button"
        aria-pressed={active}
        onClick={() => onSelect(active ? null : status)}
        className="flex flex-col gap-2 rounded-lg px-4 py-3 text-left transition-colors duration-100 hover:bg-chassis-raised"
      >
        {content}
      </button>
    </div>
  );
}

function VerdictMixBar({ byVerdict }: { byVerdict: Stats["by_verdict"] }) {
  const entries = Object.entries(byVerdict).filter(
    (entry): entry is [Verdict, number] => isLabelKey(VERDICT_LABELS, entry[0]) && entry[1] > 0,
  );
  const total = entries.reduce((sum, [, count]) => sum + count, 0);
  if (total === 0) return null;
  return (
    <div className="relative z-10 flex flex-col gap-2">
      <span className="text-xs text-muted-foreground">Verdicts across all reports</span>
      <div className="flex h-2 overflow-hidden rounded-full bg-graticule">
        {entries.map(([verdict, count]) => (
          <span
            key={verdict}
            title={`${VERDICT_LABELS[verdict]}: ${count}`}
            className={cn("h-full border-r border-bench last:border-0", SIGNAL_BG[VERDICT_SIGNAL[verdict]])}
            style={{ width: `${(count / total) * 100}%` }}
          />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {entries.map(([verdict, count]) => (
          <li key={verdict} className="flex items-center gap-1.5">
            <span className={cn("size-2 rounded-[2px]", SIGNAL_BG[VERDICT_SIGNAL[verdict]])} />
            {VERDICT_LABELS[verdict]} <span className="tabular text-foreground">{count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function FlowStrip({
  stats,
  activeStatus,
  onSelect,
}: {
  stats: Stats | undefined;
  activeStatus: Status | null;
  onSelect: (status: Status | null) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const total = useRef<HTMLDivElement>(null);
  const processing = useRef<HTMLDivElement>(null);
  const awaiting = useRef<HTMLDivElement>(null);
  const autoClosed = useRef<HTMLDivElement>(null);
  const approved = useRef<HTMLDivElement>(null);
  const rejected = useRef<HTMLDivElement>(null);
  const failed = useRef<HTMLDivElement>(null);

  if (!stats) {
    return <Skeleton className="h-72 w-full rounded-lg" />;
  }

  const live = stats.processing > 0;
  const beam = (from: RefObject<HTMLDivElement | null>, to: RefObject<HTMLDivElement | null>, moving: boolean, curvature = 0) => (
    <AnimatedBeam
      containerRef={container}
      fromRef={from}
      toRef={to}
      curvature={curvature}
      pathColor={PALETTE.graticule}
      pathOpacity={1}
      pathWidth={1.5}
      duration={3}
      gradientStartColor={moving ? PALETTE.hold : "transparent"}
      gradientStopColor={moving ? PALETTE.hold : "transparent"}
      className="hidden md:block"
    />
  );

  return (
    <section aria-label="Where reports are" className="graticule relative overflow-hidden rounded-lg border border-border p-5 sm:p-6">
      <div ref={container} className="relative grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-x-10 md:gap-y-6">
        <Node
          nodeRef={total}
          label="All reports"
          value={stats.total}
          signal="scale"
          status={null}
          active={false}
          onSelect={() => onSelect(null)}
          className="md:row-span-2 md:self-center"
        />
        <Node
          nodeRef={processing}
          label="Processing"
          value={stats.processing}
          signal="hold"
          status="processing"
          active={activeStatus === "processing"}
          onSelect={onSelect}
        />
        <Node
          nodeRef={awaiting}
          label="Awaiting review"
          value={stats.awaiting_review}
          signal="caution"
          status="awaiting_review"
          active={activeStatus === "awaiting_review"}
          onSelect={onSelect}
        />
        <Node nodeRef={approved} label="Approved" value={stats.approved} signal="pass" />
        <Node
          nodeRef={failed}
          label="Failed"
          value={stats.failed}
          signal="fault"
          status="failed"
          active={activeStatus === "failed"}
          onSelect={onSelect}
          className="md:col-start-2"
        />
        <Node
          nodeRef={autoClosed}
          label="Auto-closed"
          note="Reports you didn't have to read"
          value={stats.auto_closed}
          signal="scale"
          status="auto_closed"
          active={activeStatus === "auto_closed"}
          onSelect={onSelect}
        />
        <Node
          nodeRef={rejected}
          label="Rejected"
          value={stats.rejected}
          signal="fault"
          status="rejected"
          active={activeStatus === "rejected"}
          onSelect={onSelect}
        />
        {beam(total, processing, live)}
        {beam(processing, awaiting, live)}
        {beam(processing, autoClosed, live, -20)}
        {beam(processing, failed, false)}
        {beam(awaiting, approved, false)}
        {beam(awaiting, rejected, false, -20)}
      </div>
      <div className="mt-6 border-t border-border pt-4">
        <VerdictMixBar byVerdict={stats.by_verdict} />
      </div>
    </section>
  );
}
