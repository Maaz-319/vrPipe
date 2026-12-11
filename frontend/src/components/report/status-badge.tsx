import { Badge } from "@/components/ui/badge";
import type { Status } from "@/lib/api/client";
import { STATUS_LABELS } from "@/lib/format";
import { isRunning } from "@/lib/report";
import { STATUS_TONE, TONE_CHIP, TONE_FILL, TONE_TEXT } from "@/lib/signal";
import { cn } from "@/lib/utils";

export function StatusDot({ status, className }: { status: Status; className?: string }) {
  const tone = STATUS_TONE[status];
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block size-2 shrink-0 rounded-full",
        TONE_TEXT[tone],
        status === "rejected" ? "ring-[1.5px] ring-current ring-inset" : TONE_FILL[tone],
        isRunning(status) && "animate-pulse-dot",
        className,
      )}
    />
  );
}

export function StatusBadge({ status }: { status: Status }) {
  return (
    <Badge variant="outline" className={cn("border-transparent", TONE_CHIP[STATUS_TONE[status]])}>
      <StatusDot status={status} className="size-1.5" />
      {STATUS_LABELS[status]}
    </Badge>
  );
}
