"use client";

import { useRef } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SEVERITY_LABELS, STATUS_LABELS, VERDICT_LABELS } from "@/lib/format";

export type FilterKey = "status" | "verdict" | "severity" | "q" | "sort";

const ALL = "all";
const SEARCH_DELAY_MS = 300;

function FilterSelect({
  label,
  labels,
  value,
  onChange,
}: {
  label: string;
  labels: Record<string, string>;
  value: string | null;
  onChange: (value: string | null) => void;
}) {
  const items = [{ value: ALL, label: `All ${label}` }].concat(
    Object.entries(labels).map(([key, text]) => ({ value: key, label: text })),
  );
  return (
    <Select
      items={items}
      value={value ?? ALL}
      onValueChange={(next) => onChange(next === ALL ? null : next)}
    >
      <SelectTrigger aria-label={label} className="min-w-40">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export function ReportFilters({
  values,
  onChange,
}: {
  values: Record<FilterKey, string | null>;
  onChange: (key: FilterKey, value: string | null) => void;
}) {
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const oldestFirst = values.sort === "created_at";

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Input
        type="search"
        placeholder="Search reports"
        aria-label="Search reports"
        defaultValue={values.q ?? ""}
        className="w-56"
        onChange={(event) => {
          const text = event.target.value.trim();
          clearTimeout(timer.current);
          timer.current = setTimeout(() => onChange("q", text || null), SEARCH_DELAY_MS);
        }}
      />
      <FilterSelect
        label="statuses"
        labels={STATUS_LABELS}
        value={values.status}
        onChange={(value) => onChange("status", value)}
      />
      <FilterSelect
        label="verdicts"
        labels={VERDICT_LABELS}
        value={values.verdict}
        onChange={(value) => onChange("verdict", value)}
      />
      <FilterSelect
        label="severities"
        labels={SEVERITY_LABELS}
        value={values.severity}
        onChange={(value) => onChange("severity", value)}
      />
      <Button
        variant="outline"
        onClick={() => onChange("sort", oldestFirst ? null : "created_at")}
      >
        {oldestFirst ? "Oldest first" : "Newest first"}
      </Button>
    </div>
  );
}
