import { Badge } from "@/components/ui/badge";
import type { Confidence, Verdict } from "@/lib/api/client";
import { CONFIDENCE_LABELS, VERDICT_LABELS } from "@/lib/format";
import { TONE_CHIP, TONE_FILL, VERDICT_TONE } from "@/lib/signal";
import { cn } from "@/lib/utils";

const CONFIDENCE_LEVEL: Record<Confidence, number> = { low: 1, medium: 2, high: 3 };
const TICK_HEIGHTS = ["h-1.5", "h-2", "h-2.5"];

export function VerdictSquare({ verdict, className }: { verdict: Verdict; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn("inline-block size-2 shrink-0 rounded-[2px]", TONE_FILL[VERDICT_TONE[verdict]], className)}
    />
  );
}

export function VerdictBadge({ verdict }: { verdict: Verdict | null }) {
  if (!verdict) return <span className="text-muted-foreground">–</span>;
  return (
    <Badge variant="outline" className={cn("border-transparent", TONE_CHIP[VERDICT_TONE[verdict]])}>
      <VerdictSquare verdict={verdict} className="size-1.5" />
      {VERDICT_LABELS[verdict]}
    </Badge>
  );
}

export function ConfidenceTicks({ confidence, className }: { confidence: Confidence; className?: string }) {
  const filled = CONFIDENCE_LEVEL[confidence];
  return (
    <span
      role="img"
      aria-label={CONFIDENCE_LABELS[confidence]}
      title={CONFIDENCE_LABELS[confidence]}
      className={cn("inline-flex items-end gap-0.5", className)}
    >
      {TICK_HEIGHTS.map((height, index) => (
        <span
          key={height}
          className={cn("w-[3px] rounded-[1px]", height, index < filled ? "bg-readout" : "bg-graticule-strong")}
        />
      ))}
    </span>
  );
}
