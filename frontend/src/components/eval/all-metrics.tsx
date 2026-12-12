"use client";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import {
  experimentLabel,
  formatValue,
  METRIC_GROUPS,
  metricKind,
  metricLabel,
  type ExperimentResult,
} from "./metrics";

export function AllMetrics({ experiments }: { experiments: ExperimentResult[] }) {
  const present = new Set(experiments.flatMap((experiment) => Object.keys(experiment.metrics)));
  const allKeys = [...present];
  const groups = METRIC_GROUPS.map((group) => ({
    title: group.title,
    keys: group.keys(allKeys).filter((key) => present.has(key)),
  })).filter((group) => group.keys.length > 0);
  const grouped = new Set(groups.flatMap((group) => group.keys));
  const other = allKeys.filter((key) => !grouped.has(key)).sort();
  if (other.length > 0) groups.push({ title: "Other", keys: other });

  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <table className="w-full min-w-[44rem] border-collapse text-sm">
        <thead className="sticky top-0 bg-chassis">
          <tr className="border-b border-border">
            <th scope="col" className="px-4 py-2.5 text-left font-normal text-muted-foreground">
              Metric
            </th>
            {experiments.map((experiment) => (
              <th key={experiment.key} scope="col" className="px-4 py-2.5 text-right font-medium">
                {experimentLabel(experiment.key)}
              </th>
            ))}
          </tr>
        </thead>
        {groups.map((group) => (
          <tbody key={group.title}>
            <tr>
              <th
                colSpan={experiments.length + 1}
                scope="colgroup"
                className="border-t border-border bg-bench/60 px-4 pt-4 pb-1.5 text-left text-xs font-medium text-muted-foreground"
              >
                {group.title}
              </th>
            </tr>
            {group.keys.map((key) => (
              <tr key={key} className="border-t border-border/50 hover:bg-chassis/60">
                <th scope="row" className="px-4 py-2 text-left font-normal">
                  <Tooltip>
                    <TooltipTrigger className="cursor-help text-left">{metricLabel(key)}</TooltipTrigger>
                    <TooltipContent>
                      <span className="font-mono">{key}</span>
                    </TooltipContent>
                  </Tooltip>
                </th>
                {experiments.map((experiment) => {
                  const stat = experiment.metrics[key];
                  const kind = metricKind(key);
                  return (
                    <td key={experiment.key} className="tabular px-4 py-2 text-right">
                      {stat ? (
                        <>
                          <span>{formatValue(stat.mean, kind)}</span>
                          {stat.min !== stat.max && (
                            <span className="text-xs text-muted-foreground">
                              {" "}
                              ({formatValue(stat.min, kind)}–{formatValue(stat.max, kind)})
                            </span>
                          )}
                          <span className="text-xs text-muted-foreground"> · {stat.n}</span>
                        </>
                      ) : (
                        <span className="text-muted-foreground">–</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  );
}
