"use client";

import { Tabs } from "@animate-ui/react/primitives/base-ui/tabs";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export type SegmentTab<T extends string> = { value: T; label: ReactNode; content: ReactNode };

export function SegmentTabs<T extends string>({
  tabs,
  value,
  defaultValue,
  onValueChange,
  label,
  className,
  listClassName,
}: {
  tabs: SegmentTab<T>[];
  value?: T;
  defaultValue?: T;
  onValueChange?: (value: T) => void;
  label: string;
  className?: string;
  listClassName?: string;
}) {
  return (
    <Tabs.Root
      value={value}
      defaultValue={defaultValue ?? tabs[0]?.value}
      onValueChange={(next) => {
        const match = tabs.find((tab) => tab.value === next);
        if (match) onValueChange?.(match.value);
      }}
      className={cn("flex flex-col gap-3", className)}
    >
      <Tabs.List
        aria-label={label}
        className={cn(
          "relative inline-flex w-fit items-center gap-0.5 rounded-md border border-border bg-bench p-0.5",
          listClassName,
        )}
      >
        {tabs.map((tab) => (
          <Tabs.Tab
            key={tab.value}
            value={tab.value}
            className="relative z-10 inline-flex h-7 items-center gap-1.5 rounded-[4px] px-3 text-sm text-muted-foreground transition-colors duration-100 hover:text-foreground data-active:bg-chassis-raised data-active:text-foreground"
          >
            {tab.label}
          </Tabs.Tab>
        ))}
      </Tabs.List>
      {tabs.map((tab) => (
        <Tabs.Panel key={tab.value} value={tab.value}>
          {tab.content}
        </Tabs.Panel>
      ))}
    </Tabs.Root>
  );
}
