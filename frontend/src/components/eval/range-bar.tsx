import type { MetricStat } from "./metrics";

export function RangeBar({ stat, max, className }: { stat: MetricStat; max: number; className?: string }) {
  const scale = (value: number) => `${Math.min(100, Math.max(0, (value / (max || 1)) * 100))}%`;
  const width = Math.max(0, ((stat.max - stat.min) / (max || 1)) * 100);
  return (
    <span
      aria-hidden
      className={`relative block h-1.5 w-full rounded-full bg-graticule/60 ${className ?? ""}`}
    >
      <span
        className="absolute inset-y-0 rounded-full bg-scale/70"
        style={{ left: scale(stat.min), width: `${Math.max(width, 1.5)}%` }}
      />
      <span
        className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-bench bg-readout"
        style={{ left: scale(stat.mean) }}
      />
    </span>
  );
}
