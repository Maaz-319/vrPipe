"use client";

import { Bar, BarChart, CartesianGrid, ErrorBar, XAxis, YAxis } from "recharts";

import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";

import { CHART_METRICS, metricLabel, type MetricStat } from "./metrics";

const config = {
  mean: { label: "Mean", color: "var(--chart-2)" },
} satisfies ChartConfig;

export function MetricsChart({ metrics }: { metrics: Record<string, MetricStat> }) {
  const data = CHART_METRICS.filter((key) => key in metrics).map((key) => {
    const stat = metrics[key];
    return {
      metric: metricLabel(key),
      mean: Math.round(stat.mean * 1000) / 10,
      spread: [
        Math.round((stat.mean - stat.min) * 1000) / 10,
        Math.round((stat.max - stat.mean) * 1000) / 10,
      ],
    };
  });
  if (data.length === 0) return null;
  return (
    <ChartContainer config={config} className="h-64 w-full">
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="metric" tickLine={false} axisLine={false} interval={0} fontSize={11} />
        <YAxis domain={[0, 100]} unit="%" tickLine={false} axisLine={false} width={44} />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Bar dataKey="mean" fill="var(--color-mean)" radius={4}>
          <ErrorBar dataKey="spread" width={6} stroke="var(--foreground)" />
        </Bar>
      </BarChart>
    </ChartContainer>
  );
}
