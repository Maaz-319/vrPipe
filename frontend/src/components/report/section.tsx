"use client";

import type { ReactNode } from "react";

import { useEvidenceTarget } from "@/components/report/evidence";
import { cn } from "@/lib/utils";

export const SECTION_IDS = {
  summary: "section-summary",
  reproduction: "section-reproduction",
  severity: "section-severity",
  code: "section-code",
  matches: "section-matches",
  report: "section-report",
  audit: "section-audit",
} as const;

export type SectionKey = keyof typeof SECTION_IDS;

export const SECTION_ORDER: SectionKey[] = [
  "summary",
  "reproduction",
  "severity",
  "code",
  "matches",
  "report",
  "audit",
];

export function ReportSection({
  section,
  title,
  aside,
  children,
  className,
}: {
  section: SectionKey;
  title: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const headingId = `${SECTION_IDS[section]}-title`;
  return (
    <section
      id={SECTION_IDS[section]}
      aria-labelledby={headingId}
      className={cn("scroll-mt-20 border-t border-border pt-6 pb-10", className)}
    >
      <div className="mb-5 flex flex-wrap items-baseline justify-between gap-3">
        <h2 id={headingId} className="text-xl font-semibold tracking-tight">
          {title}
        </h2>
        {aside && <div className="text-sm text-muted-foreground">{aside}</div>}
      </div>
      {children}
    </section>
  );
}

export function SubHeading({ children, className }: { children: ReactNode; className?: string }) {
  return <h3 className={cn("text-sm font-medium text-muted-foreground", className)}>{children}</h3>;
}

export function Field({
  label,
  evidenceRef,
  children,
}: {
  label: string;
  evidenceRef?: string;
  children: ReactNode;
}) {
  const target = useEvidenceTarget(evidenceRef ?? "");
  return (
    <div
      id={evidenceRef ? target.id : undefined}
      className={cn("grid gap-1 py-2 sm:grid-cols-[11rem_1fr] sm:gap-4", target.className)}
    >
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="text-sm">{children}</dd>
    </div>
  );
}

export function NotReached({ children = "Not reached yet." }: { children?: ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}

export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("font-mono text-[0.8125rem]", className)}>{children}</span>;
}
