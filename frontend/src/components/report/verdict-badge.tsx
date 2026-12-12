import type { Confidence, Verdict } from "@/lib/api/client";
import { CONFIDENCE_LABELS, SIGNAL_BG, VERDICT_LABELS, VERDICT_SIGNAL } from "@/lib/format";
import { cn } from "@/lib/utils";

const CONFIDENCE_TICKS: Record<Confidence, number> = { low: 1, medium: 2, high: 3 };

export function ConfidenceTicks({ confidence }: { confidence: Confidence }) {
  const filled = CONFIDENCE_TICKS[confidence];
  return (
    <span
      role="img"
      aria-label={CONFIDENCE_LABELS[confidence]}
      title={CONFIDENCE_LABELS[confidence]}
      className="inline-flex items-end gap-0.5"
    >
      {[1, 2, 3].map((tick) => (
        <span
          key={tick}
          className={cn(
            "w-[3px] rounded-full",
            tick === 1 ? "h-1.5" : tick === 2 ? "h-2" : "h-2.5",
            tick <= filled ? "bg-readout" : "bg-graticule",
          )}
        />
      ))}
    </span>
  );
}

export function VerdictMark({ verdict, className }: { verdict: Verdict; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "relative inline-block size-2.5 shrink-0 rounded-[2px]",
        SIGNAL_BG[VERDICT_SIGNAL[verdict]],
        className,
      )}
    >
      {verdict === "confirmed_not_fixed" && (
        <span className="absolute -right-0.5 -bottom-0.5 size-1.5 rounded-full bg-caution ring-2 ring-background" />
      )}
    </span>
  );
}

export function VerdictBadge({
  verdict,
  confidence,
  duplicateOf,
  className,
}: {
  verdict: Verdict | null;
  confidence?: Confidence | null;
  duplicateOf?: string | null;
  className?: string;
}) {
  if (!verdict) return <span className="text-muted-foreground">–</span>;
  return (
    <span className={cn("inline-flex items-center gap-2 text-sm whitespace-nowrap", className)}>
      <VerdictMark verdict={verdict} />
      <span>
        {VERDICT_LABELS[verdict]}
        {verdict === "duplicate" && duplicateOf && (
          <span className="text-muted-foreground">
            {" "}of <span className="font-mono text-xs">{duplicateOf}</span>
          </span>
        )}
      </span>
      {confidence && <ConfidenceTicks confidence={confidence} />}
    </span>
  );
}
