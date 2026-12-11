"use client";

import { useEffect, useRef } from "react";

import type { EvidenceIndex, EvidenceItem, RunTarget } from "@/lib/api/client";
import { flashElement, prefersReducedMotion, waitForElement } from "@/lib/motion";

const RUN_TARGET_REF: Record<RunTarget, string> = { vulnerable: "baseline", secure: "candidate" };

/** Builders for evidence refs, following the technical_plan §7 grammar. */
export const evidenceRef = {
  attempt: (attemptNo: number) => `attempt:${attemptNo}`,
  spec: (attemptNo: number) => `attempt:${attemptNo}/spec`,
  step: (attemptNo: number, target: RunTarget, runNo: number, stepIndex: number) =>
    `attempt:${attemptNo}/${RUN_TARGET_REF[target]}/run:${runNo}/step:${stepIndex}`,
  exchange: (attemptNo: number, seq: number) => `attempt:${attemptNo}/exchange:${seq}`,
  claimCheck: (attemptNo: number) => `claim_check:${attemptNo}`,
  duplicate: (reportId: string) => `dup:${reportId}`,
  related: (reportId: string) => `related:${reportId}`,
  covered: (specId: string) => `covered:${specId}`,
  cvss: (metric: string) => `cvss:${metric}`,
  code: (file: string, fn: string) => `code:${file}#${fn}`,
  facts: (field: string) => `facts:${field}`,
  screening: "screening",
  verdict: "verdict",
} as const;

export type EvidenceTarget = {
  ref: string;
  attemptNo: number | null;
  spec: boolean;
  claimCheck: boolean;
  exchangeSeq: number | null;
  step: { target: RunTarget; runNo: number; stepIndex: number } | null;
};

/** What a ref points at inside the attempt inspector, so it can select the attempt and open the right part first. */
export function parseEvidenceRef(ref: string): EvidenceTarget {
  const target: EvidenceTarget = {
    ref,
    attemptNo: null,
    spec: false,
    claimCheck: false,
    exchangeSeq: null,
    step: null,
  };
  const claimCheck = /^claim_check:(\d+)$/.exec(ref);
  if (claimCheck) {
    target.attemptNo = Number(claimCheck[1]);
    target.claimCheck = true;
    return target;
  }
  const attempt = /^attempt:(\d+)(?:\/(.*))?$/.exec(ref);
  if (!attempt) return target;
  target.attemptNo = Number(attempt[1]);
  const rest = attempt[2] ?? "";
  if (rest === "spec") target.spec = true;
  const exchange = /^exchange:(\d+)$/.exec(rest);
  if (exchange) target.exchangeSeq = Number(exchange[1]);
  const step = /^(baseline|candidate)\/run:(\d+)\/step:(\d+)$/.exec(rest);
  if (step) {
    target.step = {
      target: step[1] === "baseline" ? "vulnerable" : "secure",
      runNo: Number(step[2]),
      stepIndex: Number(step[3]),
    };
  }
  return target;
}

/** The DOM id for a ref, or undefined when the ref isn't in this report's evidence index. */
export function anchorId(index: EvidenceIndex, ref: string): string | undefined {
  return index[ref]?.ui_anchor;
}

type RevealListener = (target: EvidenceTarget) => void;

const listeners = new Set<RevealListener>();

/**
 * Evidence jump (frontend_plan §3.5): tells listeners to open the target (e.g. select an attempt),
 * waits for the `ui_anchor` element, scrolls to it and outlines it in hold for 1.2 s.
 */
export async function revealEvidence(item: EvidenceItem): Promise<void> {
  const target = parseEvidenceRef(item.ref);
  listeners.forEach((listener) => listener(target));
  const element = await waitForElement(item.ui_anchor);
  if (!element) return;
  element.scrollIntoView({
    behavior: prefersReducedMotion() ? "auto" : "smooth",
    block: "center",
  });
  flashElement(element);
}

/** Runs `listener` for every evidence jump, so a section can open the part a ref points at. */
export function useEvidenceReveal(listener: RevealListener): void {
  const latest = useRef(listener);
  useEffect(() => {
    latest.current = listener;
  });
  useEffect(() => {
    const forward: RevealListener = (target) => latest.current(target);
    listeners.add(forward);
    return () => {
      listeners.delete(forward);
    };
  }, []);
}
