"use client";

import { motion, useReducedMotion } from "motion/react";

import type { Schemas } from "@/lib/api/client";

type TargetRun = Schemas["TargetRun"];
type CalibrateStage = NonNullable<Schemas["CalibrateDto"]["stopped_at"]>;

type Segment = { stage: CalibrateStage; run: TargetRun; ok: boolean };

const SEGMENT_WIDTH = 120;
const HIGH = 12;
const LOW = 48;
const HEIGHT = 60;

function segments(runs: TargetRun[]): Segment[] {
  const secure = runs.filter((run) => run.target === "secure");
  return runs.map((run) => {
    if (run.target === "vulnerable") {
      return { stage: "RED", run, ok: run.status === "failed" && run.failed_step_is_oracle === true };
    }
    return { stage: secure[0] === run ? "GREEN" : "STABLE", run, ok: run.status === "passed" };
  });
}

function levelOf(segment: Segment): number {
  if (!segment.ok) return (HIGH + LOW) / 2;
  return segment.stage === "RED" ? HIGH : LOW;
}

function strokeOf(segment: Segment): string {
  if (!segment.ok) return "stroke-caution";
  return segment.stage === "RED" ? "stroke-fault" : segment.stage === "GREEN" ? "stroke-pass" : "stroke-hold";
}

function textOf(segment: Segment): string {
  if (!segment.ok) return "text-caution";
  return segment.stage === "RED" ? "text-fault" : segment.stage === "GREEN" ? "text-pass" : "text-hold";
}

export function CalibrationTrace({
  runs,
  stoppedAt,
}: {
  runs: TargetRun[];
  stoppedAt: CalibrateStage | null;
}) {
  const reduce = useReducedMotion();
  const parts = segments(runs);
  if (parts.length === 0) {
    return <p className="text-sm text-muted-foreground">No runs recorded.</p>;
  }
  const width = parts.length * SEGMENT_WIDTH;
  const stepDelay = 0.35;

  return (
    <figure className="flex flex-col gap-2">
      <div className="graticule overflow-x-auto rounded-md border border-border p-3">
        <svg
          width={width}
          height={HEIGHT}
          viewBox={`0 0 ${width} ${HEIGHT}`}
          role="img"
          aria-label={`Calibration trace: ${parts.map((part) => `${part.stage} ${part.ok ? "ok" : "failed"}`).join(", ")}${stoppedAt ? `, stopped at ${stoppedAt}` : ""}`}
        >
          {parts.map((part, index) => {
            const x0 = index * SEGMENT_WIDTH;
            const y = levelOf(part);
            const previous = parts[index - 1];
            const fromY = previous ? levelOf(previous) : y;
            const d = `M ${x0} ${fromY} L ${x0} ${y} L ${x0 + SEGMENT_WIDTH - 8} ${y}`;
            return (
              <motion.path
                key={`${part.run.target}-${part.run.run_no}`}
                d={d}
                fill="none"
                strokeWidth={2.5}
                strokeLinecap="round"
                strokeLinejoin="round"
                className={strokeOf(part)}
                initial={reduce ? false : { pathLength: 0 }}
                animate={{ pathLength: 1 }}
                transition={{ duration: 0.4, delay: index * stepDelay, ease: "easeOut" }}
              />
            );
          })}
          {stoppedAt && (
            <motion.g
              initial={reduce ? false : { opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: parts.length * stepDelay }}
            >
              <line
                x1={width - 6}
                x2={width - 6}
                y1={HIGH - 6}
                y2={LOW + 6}
                strokeWidth={2}
                className="stroke-caution"
                strokeDasharray="3 3"
              />
            </motion.g>
          )}
        </svg>
      </div>
      <figcaption className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {parts.map((part) => (
          <span key={`${part.run.target}-${part.run.run_no}`} className={textOf(part)}>
            {part.stage} run {part.run.run_no}: {part.ok ? "as expected" : part.run.status}
          </span>
        ))}
        {stoppedAt && <span className="text-caution">Stopped at {stoppedAt}</span>}
      </figcaption>
    </figure>
  );
}
