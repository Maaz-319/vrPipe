"use client";

import { LinkIcon } from "lucide-react";

import type { EvidenceIndex } from "@/lib/api/client";
import { revealEvidence } from "@/lib/evidence";
import { cn } from "@/lib/utils";

export function EvidenceChips({
  refs,
  index,
  className,
}: {
  refs: string[];
  index: EvidenceIndex;
  className?: string;
}) {
  if (refs.length === 0) return null;
  return (
    <span className={cn("inline-flex flex-wrap gap-1.5", className)}>
      {refs.map((ref) => {
        const item = index[ref];
        if (!item) {
          return (
            <span
              key={ref}
              className="inline-flex h-6 items-center rounded-full px-2 font-mono text-xs text-faint ring-1 ring-graticule ring-inset"
            >
              {ref}
            </span>
          );
        }
        return (
          <button
            key={ref}
            type="button"
            title={ref}
            onClick={() => void revealEvidence(item)}
            className="relative inline-flex h-6 items-center gap-1 rounded-full bg-hold/10 px-2 text-xs text-hold-ink ring-1 ring-hold/25 transition-colors duration-120 ring-inset after:absolute after:-inset-y-1 after:inset-x-0 hover:bg-hold/20"
          >
            <LinkIcon aria-hidden className="size-3" />
            {item.label}
          </button>
        );
      })}
    </span>
  );
}
