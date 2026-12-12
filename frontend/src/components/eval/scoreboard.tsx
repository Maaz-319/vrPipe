"use client";

import { NumberTicker } from "@/components/ui/number-ticker";
import { cn } from "@/lib/utils";

import {
  experimentLabel,
  formatValue,
  HEADLINE_METRICS,
  LOWER_IS_BETTER,
  metricKind,
  metricLabel,
  type ExperimentResult,
  type MetricStat,
} from "./metrics";
import { RangeBar } from "./range-bar";

function bestKey(key: string, experiments: ExperimentResult[]): string | null {
  const scored = experiments.filter((experiment) => experiment.metrics[key]);
  if (scored.length < 2) return null;
  const lower = LOWER_IS_BETTER.has(key);
  const best = scored.reduce((winner, experiment) => {
    const value = experiment.metrics[key].mean;
    const current = winner.metrics[key].mean;
    return (lower ? value < current : value > current) ? experiment : winner;
  });
  const ties = scored.filter((experiment) => experiment.metrics[key].mean === best.metrics[key].mean);
  return ties.length === 1 ? best.key : null;
}

function Value({ metric, stat }: { metric: string; stat: MetricStat }) {
  const kind = metricKind(metric);
  if (kind === "rate") {
    return (
      <span className="tabular text-[2.4375rem] leading-none font-semibold tracking-tight">
        <NumberTicker value={stat.mean * 100} decimalPlaces={0} className="text-foreground dark:text-foreground" />
        <span className="text-2xl text-muted-foreground">%</span>
      </span>
    );
  }
  return (
    <span className="tabular text-[2.4375rem] leading-none font-semibold tracking-tight">
      {formatValue(stat.mean, kind)}
    </span>
  );
}

export function Scoreboard({ experiments }: { experiments: ExperimentResult[] }) {
  return (
    <div className="graticule overflow-x-auto rounded-lg border border-border">
      <table className="w-full min-w-[40rem] border-collapse">
        <thead>
          <tr className="border-b border-border">
            <th scope="col" className="w-48 px-5 py-4 text-left text-sm font-normal text-muted-foreground">
              Metric
            </th>
            {experiments.map((experiment) => (
              <th key={experiment.key} scope="col" className="px-5 py-4 text-left">
                <span className="block text-base font-semibold">{experimentLabel(experiment.key)}</span>
                <span className="font-mono text-xs font-normal text-muted-foreground">{experiment.key}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {HEADLINE_METRICS.map((metric) => {
            const best = bestKey(metric, experiments);
            return (
              <tr key={metric} className="border-b border-border last:border-0">
                <th scope="row" className="px-5 py-5 text-left align-top text-sm font-normal">
                  {metricLabel(metric)}
                  {LOWER_IS_BETTER.has(metric) && (
                    <span className="block text-xs text-muted-foreground">lower is better</span>
                  )}
                </th>
                {experiments.map((experiment) => {
                  const stat = experiment.metrics[metric];
                  const subset = experiment.key === "llm_only" ? experiment.subset_no_history[metric] : undefined;
                  return (
                    <td key={experiment.key} className="px-5 py-5 align-top">
                      {stat ? (
                        <div className="flex max-w-56 flex-col gap-2.5">
                          <span
                            className={cn(
                              "w-fit border-b-2 pb-1",
                              best === experiment.key ? "border-pass" : "border-transparent",
                            )}
                          >
                            <Value metric={metric} stat={stat} />
                          </span>
                          <RangeBar stat={stat} max={metricKind(metric) === "rate" ? 1 : Math.max(stat.max, 1)} />
                          <span className="text-xs text-muted-foreground">
                            {formatValue(stat.min, metricKind(metric))} to {formatValue(stat.max, metricKind(metric))} · n {stat.n}
                          </span>
                          {subset && (
                            <span className="text-xs text-muted-foreground">
                              {formatValue(subset.mean, metricKind(metric))} on reports that don&apos;t need history
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-2xl text-muted-foreground">–</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
