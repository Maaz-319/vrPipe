import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { isLabelKey, VERDICT_LABELS } from "@/lib/format";
import { cn } from "@/lib/utils";

import { EXPERIMENT_LABELS } from "./metrics";

function shortVerdict(value: string | null): string {
  if (value === null) return "—";
  return isLabelKey(VERDICT_LABELS, value) ? VERDICT_LABELS[value] : value;
}

export function PairedTable({
  rows,
  experiments,
}: {
  rows: Schemas["PairedRow"][];
  experiments: string[];
}) {
  return (
    <div className="overflow-x-auto">
      <Table className="text-xs">
        <TableHeader>
          <TableRow>
            <TableHead>Report</TableHead>
            <TableHead>Category</TableHead>
            <TableHead>Expected</TableHead>
            {experiments.map((key) => (
              <TableHead key={key}>{EXPERIMENT_LABELS[key] ?? key}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.report_id}>
              <TableCell className="font-mono">{row.report_id}</TableCell>
              <TableCell>{row.category}</TableCell>
              <TableCell>{shortVerdict(row.expected)}</TableCell>
              {experiments.map((key) => (
                <TableCell key={key}>
                  <div className="flex flex-col gap-0.5">
                    {(row.results[key] ?? []).map((result, run) => (
                      <span
                        key={run}
                        className={cn(
                          result === null && "text-muted-foreground",
                          result !== null &&
                            (result === row.expected
                              ? "text-green-700 dark:text-green-400"
                              : "text-destructive"),
                        )}
                      >
                        Run {run + 1}: {shortVerdict(result)}
                      </span>
                    ))}
                  </div>
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
