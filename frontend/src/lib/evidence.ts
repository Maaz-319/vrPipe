import type { ReportDetail, Schemas } from "@/lib/api/client";

export type EvidenceIndex = ReportDetail["evidence_index"];
export type RunTarget = Schemas["TargetRun"]["target"];

const TARGET_REF_NAMES: Record<RunTarget, string> = { vulnerable: "baseline", secure: "candidate" };

/** Builds evidence refs with the technical_plan §7 grammar. */
export const evidenceRefs = {
  fact: (field: string) => `facts:${field}`,
  screening: () => "screening",
  attempt: (attemptNo: number) => `attempt:${attemptNo}`,
  spec: (attemptNo: number) => `attempt:${attemptNo}/spec`,
  step: (attemptNo: number, target: RunTarget, runNo: number, stepIndex: number) =>
    `attempt:${attemptNo}/${TARGET_REF_NAMES[target]}/run:${runNo}/step:${stepIndex}`,
  exchange: (attemptNo: number, seq: number) => `attempt:${attemptNo}/exchange:${seq}`,
  claimCheck: (attemptNo: number) => `claim_check:${attemptNo}`,
  dup: (reportId: string) => `dup:${reportId}`,
  related: (reportId: string) => `related:${reportId}`,
  covered: (specId: string) => `covered:${specId}`,
  cvss: (metric: string) => `cvss:${metric}`,
  code: (file: string, fn: string) => `code:${file}#${fn}`,
  verdict: () => "verdict",
};

const ATTEMPT_REF = /^(?:attempt|claim_check):(\d+)(?:\/|$)/;

/** The attempt a ref lives in, so its collapsed details can be opened before scrolling. */
export function attemptOfRef(ref: string): number | null {
  const match = ATTEMPT_REF.exec(ref);
  return match ? Number(match[1]) : null;
}

export function isSpecRef(ref: string): boolean {
  return /^attempt:\d+\/spec$/.test(ref);
}
