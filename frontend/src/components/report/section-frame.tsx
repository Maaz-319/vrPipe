import type { ReactNode } from "react";

import { SECTION_LABELS, sectionId, type SectionKey } from "@/lib/report";
import { cn } from "@/lib/utils";

export function SectionFrame({
  section,
  title,
  aside,
  className,
  children,
}: {
  section: SectionKey;
  title?: string;
  aside?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  const id = sectionId(section);
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={cn("scroll-mt-24 border-t border-graticule pt-8 pb-10", className)}
    >
      <header className="mb-6 flex flex-wrap items-baseline justify-between gap-3">
        <h2 id={`${id}-title`} className="text-lg font-semibold tracking-tight text-readout">
          {title ?? SECTION_LABELS[section]}
        </h2>
        {aside}
      </header>
      {children}
    </section>
  );
}
