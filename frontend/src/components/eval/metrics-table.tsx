import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { formatStat, metricLabel, orderedMetrics, type MetricStat } from "./metrics";

export function MetricsTable({ metrics }: { metrics: Record<string, MetricStat> }) {
  const rows = orderedMetrics(metrics);
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">No metrics scored.</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Metric</TableHead>
          <TableHead>Mean (min–max)</TableHead>
          <TableHead className="text-right">n</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map(([key, stat]) => (
          <TableRow key={key}>
            <TableCell>{metricLabel(key)}</TableCell>
            <TableCell className="font-mono text-xs">{formatStat(key, stat)}</TableCell>
            <TableCell className="text-right">{stat.n}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
