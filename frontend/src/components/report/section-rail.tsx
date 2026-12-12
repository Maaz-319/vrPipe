"use client";

import { Highlight, HighlightItem } from "@animate-ui/react/primitives/effects/highlight";
import { useEffect, useState } from "react";

import { SECTION_IDS, SECTION_ORDER, type SectionKey } from "@/components/report/section";
import { cn } from "@/lib/utils";

const LABELS: Record<SectionKey, string> = {
  summary: "Summary",
  reproduction: "Reproduction",
  severity: "Severity",
  code: "Code",
  matches: "Matches",
  report: "Report",
  audit: "Audit trail",
};

function useActiveSection(sections: SectionKey[]): SectionKey | null {
  const [active, setActive] = useState<SectionKey | null>(sections[0] ?? null);
  const signature = sections.join(",");

  useEffect(() => {
    const wanted = signature.split(",");
    const keys = SECTION_ORDER.filter((key) => wanted.includes(key));
    const visible = new Map<SectionKey, number>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const key = keys.find((candidate) => SECTION_IDS[candidate] === entry.target.id);
          if (!key) continue;
          if (entry.isIntersecting) visible.set(key, entry.boundingClientRect.top);
          else visible.delete(key);
        }
        const first = keys.find((key) => visible.has(key));
        if (first) setActive(first);
      },
      { rootMargin: "-80px 0px -55% 0px" },
    );
    for (const key of keys) {
      const element = document.getElementById(SECTION_IDS[key]);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, [signature]);

  return active;
}

function scrollToSection(key: SectionKey) {
  document.getElementById(SECTION_IDS[key])?.scrollIntoView({ behavior: "smooth", block: "start" });
}

export function SectionRail({ sections }: { sections: SectionKey[] }) {
  const active = useActiveSection(sections);
  return (
    <>
      <nav aria-label="Report sections" className="sticky top-20 hidden self-start lg:block">
        <Highlight
          controlledItems
          value={active}
          className="rounded-md bg-chassis-raised"
          transition={{ type: "spring", stiffness: 400, damping: 34 }}
        >
          <ul className="flex flex-col gap-0.5 border-l border-border pl-2">
            {sections.map((key) => (
              <li key={key}>
                <HighlightItem value={key}>
                  <button
                    type="button"
                    onClick={() => scrollToSection(key)}
                    aria-current={active === key ? "location" : undefined}
                    className={cn(
                      "relative z-10 flex h-8 w-full items-center rounded-md px-3 text-left text-sm transition-colors duration-100",
                      active === key ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                    )}
                  >
                    {LABELS[key]}
                  </button>
                </HighlightItem>
              </li>
            ))}
          </ul>
        </Highlight>
      </nav>
      <nav
        aria-label="Report sections"
        className="sticky top-14 z-30 -mx-4 overflow-x-auto border-b border-border bg-background/90 px-4 py-2 backdrop-blur-md lg:hidden"
      >
        <ul className="flex gap-1.5">
          {sections.map((key) => (
            <li key={key}>
              <button
                type="button"
                onClick={() => scrollToSection(key)}
                className={cn(
                  "h-7 rounded-full border px-3 text-xs whitespace-nowrap",
                  active === key ? "border-hold text-foreground" : "border-border text-muted-foreground",
                )}
              >
                {LABELS[key]}
              </button>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}
