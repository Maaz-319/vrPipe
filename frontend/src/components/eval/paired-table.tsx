"use client";

import { useState } from "react";

import type { Schemas } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { experimentLabel, verdictName } from "./metrics";

type PairedRow = Schemas["PairedRow"];

function missed(row: PairedRow): boolean {
  return Object.values(row.results).some((runs) => runs.some((result) => result !== null && result !== row.expected));
}

function Dot({ result, expected, run }: { result: string | null; expected: string; run: number }) {
  const label =
    result === null ? `Run ${run}: not scored` : `Run ${run}: ${verdictName(result)}${result === expected ? " (match)" : ""}`;
  return (
    <span
      title={label}
      aria-label={label}
      role="img"
      className={cn(
        "inline-block size-3 rounded-full",
        result === null && "border border-graticule",
        result !== null && (result === expected ? "bg-pass" : "bg-fault"),
      )}
    />
  );
}

export function PairedTable({ rows, experiments }: { rows: PairedRow[]; experiments: string[] }) {
  const categories = [...new Set(rows.map((row) => row.category))].sort();
  const [category, setCategory] = useState<string | null>(null);
  const shown = rows
    .filter((row) => category === null || row.category === category)
    .sort((a, b) => Number(missed(b)) - Number(missed(a)) || a.report_id.localeCompare(b.report_id));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter by category">
        {[null, ...categories].map((value) => (
          <button
            key={value ?? "all"}
            type="button"
            aria-pressed={category === value}
            onClick={() => setCategory(value)}
            className={cn(
              "h-7 rounded-full border px-3 text-xs transition-colors duration-100",
              category === value ? "border-hold text-foreground" : "border-border text-muted-foreground hover:text-foreground",
            )}
          >
            {value ?? "All categories"}
          </button>
        ))}
        <span className="ml-auto flex items-center gap-3 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-pass" />match</span>
          <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-fault" />miss</span>
          <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full border border-graticule" />not scored</span>
        </span>
      </div>
      <div className="max-h-[36rem] overflow-auto rounded-lg border border-border">
        <table className="w-full min-w-[40rem] border-collapse text-sm">
          <thead className="sticky top-0 z-10 bg-chassis">
            <tr className="border-b border-border text-left text-xs text-muted-foreground">
              <th className="px-4 py-2.5 font-normal">Report</th>
              <th className="px-4 py-2.5 font-normal">Category</th>
              <th className="px-4 py-2.5 font-normal">Expected</th>
              {experiments.map((key) => (
                <th key={key} className="px-4 py-2.5 font-normal">
                  {experimentLabel(key)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => (
              <tr key={row.report_id} className="border-t border-border/50 hover:bg-chassis/60">
                <td className="px-4 py-2 font-mono text-[0.8125rem]">{row.report_id}</td>
                <td className="px-4 py-2 text-muted-foreground">{row.category}</td>
                <td className="px-4 py-2">{verdictName(row.expected)}</td>
                {experiments.map((key) => (
                  <td key={key} className="px-4 py-2">
                    <span className="flex gap-1.5">
                      {(row.results[key] ?? []).map((result, run) => (
                        <Dot key={run} result={result} expected={row.expected} run={run + 1} />
                      ))}
                    </span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
