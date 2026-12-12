"use client";

import { Bar, BarChart, CartesianGrid, ErrorBar, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

import { experimentLabel, metricLabel, type ExperimentResult } from "./metrics";

const SERIES_COLORS = ["var(--hold)", "var(--pass)", "var(--scale)"];

export function GroupChart({ keys, experiments }: { keys: string[]; experiments: ExperimentResult[] }) {
  const config: ChartConfig = Object.fromEntries(
    experiments.map((experiment, index) => [
      experiment.key,
      { label: experimentLabel(experiment.key), color: SERIES_COLORS[index % SERIES_COLORS.length] },
    ]),
  );
  const data = keys.map((key) => {
    const row: Record<string, string | number | [number, number]> = { metric: metricLabel(key) };
    for (const experiment of experiments) {
      const stat = experiment.metrics[key];
      if (!stat) continue;
      row[experiment.key] = Math.round(stat.mean * 1000) / 10;
      row[`${experiment.key}_range`] = [
        Math.round((stat.mean - stat.min) * 1000) / 10,
        Math.round((stat.max - stat.mean) * 1000) / 10,
      ];
    }
    return row;
  });

  return (
    <ChartContainer config={config} className="w-full" style={{ height: Math.max(160, keys.length * 64) }}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 4 }} barGap={2}>
        <CartesianGrid horizontal={false} stroke="var(--graticule)" />
        <XAxis type="number" domain={[0, 100]} unit="%" tickLine={false} axisLine={false} fontSize={11} />
        <YAxis type="category" dataKey="metric" tickLine={false} axisLine={false} width={170} fontSize={12} />
        <ChartTooltip content={<ChartTooltipContent />} />
        {experiments.map((experiment) => (
          <Bar key={experiment.key} dataKey={experiment.key} fill={`var(--color-${experiment.key})`} radius={3} barSize={10}>
            <ErrorBar dataKey={`${experiment.key}_range`} width={4} stroke="var(--readout)" direction="x" />
          </Bar>
        ))}
      </BarChart>
    </ChartContainer>
  );
}
