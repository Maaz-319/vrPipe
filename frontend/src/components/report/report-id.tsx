import { ViewTransition } from "react";

import { cn } from "@/lib/utils";

export function ReportIdMorph({ id, className }: { id: string; className?: string }) {
  return (
    <ViewTransition name={`report-id-${id}`} share="morph" default="none">
      <span className={cn("font-mono", className)}>{id}</span>
    </ViewTransition>
  );
}
