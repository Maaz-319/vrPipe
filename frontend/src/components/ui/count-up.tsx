"use client";

import { useCountUp } from "@/lib/motion";
import { cn } from "@/lib/utils";

const whole = (value: number) => Math.round(value).toString();

export function CountUp({
  value,
  format = whole,
  className,
}: {
  value: number;
  format?: (value: number) => string;
  className?: string;
}) {
  const display = useCountUp(value);
  return (
    <span className={cn("tabular-nums", className)}>
      <span aria-hidden>{format(display)}</span>
      <span className="sr-only">{format(value)}</span>
    </span>
  );
}
