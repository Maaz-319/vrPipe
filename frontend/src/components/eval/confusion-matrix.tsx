"use client";

import { SegmentTabs } from "@/components/motion/segment-tabs";
import type { Schemas } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { experimentLabel, verdictName, type ExperimentResult } from "./metrics";

const CONFIRMED_LABELS = new Set(["confirmed_fix_verified", "confirmed_not_fixed"]);

function Matrix({ confusion }: { confusion: Schemas["Confusion"] }) {
  const { labels, matrix } = confusion;
  return (
    <div className="overflow-x-auto">
      <div
        className="grid min-w-[44rem] gap-1 text-xs"
        style={{ gridTemplateColumns: `10rem repeat(${labels.length}, minmax(3.5rem, 1fr))` }}
        role="table"
        aria-label="Confusion matrix, expected verdict by row, predicted verdict by column"
      >
        <div role="columnheader" className="flex items-end pb-1 text-muted-foreground">
          Expected ↓ predicted →
        </div>
        {labels.map((label) => (
          <div key={label} role="columnheader" className="flex items-end justify-center pb-1 text-center leading-tight text-muted-foreground">
            {verdictName(label)}
          </div>
        ))}
        {matrix.map((row, rowIndex) => {
          const total = row.reduce((sum, count) => sum + count, 0);
          const expected = labels[rowIndex];
          return [
            <div key={`${expected}-label`} role="rowheader" className="flex items-center pr-2">
              {verdictName(expected)}
            </div>,
            ...row.map((count, columnIndex) => {
              const share = total > 0 ? count / total : 0;
              const diagonal = rowIndex === columnIndex;
              const falseConfirm = !CONFIRMED_LABELS.has(expected) && CONFIRMED_LABELS.has(labels[columnIndex]);
              const tone = diagonal ? "var(--pass)" : "var(--fault)";
              const strength = count === 0 ? 0 : Math.round((0.15 + share * (falseConfirm ? 0.85 : 0.6)) * 100);
              return (
                <div
                  key={`${expected}-${labels[columnIndex]}`}
                  role="cell"
                  title={`Expected ${verdictName(expected)}, predicted ${verdictName(labels[columnIndex])}: ${count} (${Math.round(share * 100)}% of row)`}
                  className={cn(
                    "tabular flex h-11 items-center justify-center rounded-[4px] border border-border/60",
                    count === 0 ? "text-muted-foreground/50" : "font-medium text-foreground",
                    falseConfirm && count > 0 && "ring-1 ring-fault",
                  )}
                  style={{ backgroundColor: `color-mix(in oklab, ${tone} ${strength}%, transparent)` }}
                >
                  {count}
                </div>
              );
            }),
          ];
        })}
      </div>
    </div>
  );
}

export function ConfusionSection({ experiments }: { experiments: ExperimentResult[] }) {
  if (experiments.length === 0) return null;
  return (
    <SegmentTabs
      label="Experiment"
      tabs={experiments.map((experiment) => ({
        value: experiment.key,
        label: experimentLabel(experiment.key),
        content: <Matrix confusion={experiment.confusion} />,
      }))}
    />
  );
}
