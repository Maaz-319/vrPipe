"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { attemptOfRef, type EvidenceIndex } from "@/lib/evidence";

const FIND_TIMEOUT_MS = 5000;
const FLASH_MS = 1200;

type EvidenceContextValue = {
  index: EvidenceIndex;
  flashing: string | null;
  jump: (ref: string) => void;
};

const EvidenceContext = createContext<EvidenceContextValue>({
  index: {},
  flashing: null,
  jump: () => {},
});

function openDisclosures(element: HTMLElement) {
  if (element instanceof HTMLDetailsElement) element.open = true;
  for (let parent = element.parentElement?.closest("details"); parent; parent = parent.parentElement?.closest("details")) {
    parent.open = true;
  }
}

function scrollWhenRendered(anchor: string, onFound: () => void) {
  const started = performance.now();
  const tick = () => {
    const element = document.getElementById(anchor);
    if (element) {
      openDisclosures(element);
      element.scrollIntoView({ behavior: "smooth", block: "center" });
      onFound();
    } else if (performance.now() - started < FIND_TIMEOUT_MS) {
      requestAnimationFrame(tick);
    }
  };
  requestAnimationFrame(tick);
}

export function EvidenceProvider({
  index,
  onOpenAttempt,
  children,
}: {
  index: EvidenceIndex;
  onOpenAttempt: (attemptNo: number, ref: string) => void;
  children: ReactNode;
}) {
  const [flashing, setFlashing] = useState<string | null>(null);

  useEffect(() => {
    if (flashing === null) return;
    const timer = setTimeout(() => setFlashing(null), FLASH_MS);
    return () => clearTimeout(timer);
  }, [flashing]);

  const jump = useCallback(
    (ref: string) => {
      const item = index[ref];
      if (!item) return;
      const attemptNo = attemptOfRef(ref);
      if (attemptNo !== null) onOpenAttempt(attemptNo, ref);
      scrollWhenRendered(item.ui_anchor, () => setFlashing(item.ui_anchor));
    },
    [index, onOpenAttempt],
  );

  const value = useMemo(() => ({ index, flashing, jump }), [index, flashing, jump]);
  return <EvidenceContext.Provider value={value}>{children}</EvidenceContext.Provider>;
}

/** Props that make an element the scroll target of an evidence ref, if the ref exists for this report. */
export function useEvidenceTarget(ref: string): { id?: string; className: string } {
  const { index, flashing } = useContext(EvidenceContext);
  const anchor = index[ref]?.ui_anchor;
  return {
    id: anchor,
    className:
      anchor !== undefined && anchor === flashing
        ? "scroll-mt-28 rounded-md outline-2 outline-offset-4 outline-solid animate-evidence-flash"
        : "scroll-mt-28",
  };
}

export function EvidenceLink({ evidenceRef }: { evidenceRef: string }) {
  const { index, jump } = useContext(EvidenceContext);
  const item = index[evidenceRef];
  if (!item) {
    return (
      <span className="inline-flex h-6 items-center rounded-full border border-dashed border-border px-2 font-mono text-xs text-muted-foreground">
        {evidenceRef}
      </span>
    );
  }
  return (
    <button
      type="button"
      title={item.ref}
      onClick={() => jump(evidenceRef)}
      className="inline-flex h-6 items-center rounded-full border border-hold/40 px-2 text-xs text-hold transition-colors duration-100 hover:bg-hold/10"
    >
      {item.label}
    </button>
  );
}

export function EvidenceLinks({ refs }: { refs: string[] }) {
  if (refs.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1.5">
      {refs.map((ref) => (
        <EvidenceLink key={ref} evidenceRef={ref} />
      ))}
    </span>
  );
}
