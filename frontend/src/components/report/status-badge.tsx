import type { Stage, Status } from "@/lib/api/client";
import {
  isRunningStatus,
  SIGNAL_BG,
  SIGNAL_BORDER,
  STAGE_LABELS,
  STATUS_LABELS,
  STATUS_SIGNAL,
} from "@/lib/format";
import { cn } from "@/lib/utils";

function statusText(status: Status, stage: Stage | null | undefined): string {
  if (isRunningStatus(status) && stage) return STAGE_LABELS[stage];
  if (status === "failed" && stage) return `Failed at ${STAGE_LABELS[stage].toLowerCase()}`;
  return STATUS_LABELS[status];
}

export function StatusDot({ status, className }: { status: Status; className?: string }) {
  const signal = STATUS_SIGNAL[status];
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block size-2 shrink-0 rounded-full",
        status === "rejected" ? cn("border-2 bg-transparent", SIGNAL_BORDER[signal]) : SIGNAL_BG[signal],
        isRunningStatus(status) && "animate-signal-pulse",
        className,
      )}
    />
  );
}

export function StatusBadge({
  status,
  stage,
  className,
}: {
  status: Status;
  stage?: Stage | null;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2 text-sm whitespace-nowrap", className)}>
      <StatusDot status={status} />
      <span>{statusText(status, stage)}</span>
    </span>
  );
}
