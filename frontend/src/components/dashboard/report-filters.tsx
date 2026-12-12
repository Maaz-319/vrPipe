"use client";

import { SearchIcon, XIcon } from "lucide-react";
import { useRef } from "react";

import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { isLabelKey, SEVERITY_LABELS, STATUS_LABELS, VERDICT_LABELS } from "@/lib/format";

export type FilterKey = "status" | "verdict" | "severity" | "q" | "sort";

export const SORT_LABELS = {
  "-created_at": "Newest first",
  created_at: "Oldest first",
  "-updated_at": "Recently updated",
} as const;

export type SortKey = keyof typeof SORT_LABELS;

export function parseSort(value: string | null): SortKey {
  return value !== null && isLabelKey(SORT_LABELS, value) ? value : "-created_at";
}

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
  const items = [{ value: ALL, label }].concat(
    Object.entries(labels).map(([key, text]) => ({ value: key, label: text })),
  );
  return (
    <Select items={items} value={value ?? ALL} onValueChange={(next) => onChange(next === ALL ? null : next)}>
      <SelectTrigger aria-label={label} className="h-9 min-w-36 bg-bench">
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

function Chip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <button
      type="button"
      onClick={onRemove}
      aria-label={`Remove filter ${label}`}
      className="inline-flex h-7 items-center gap-1.5 rounded-full border border-hold/40 px-2.5 text-xs text-foreground transition-colors duration-100 hover:bg-hold/10"
    >
      {label}
      <XIcon className="size-3 text-muted-foreground" />
    </button>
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
  const search = useRef<HTMLInputElement>(null);
  const sort = parseSort(values.sort);

  const chips: { key: FilterKey; label: string }[] = [];
  if (values.status && isLabelKey(STATUS_LABELS, values.status)) chips.push({ key: "status", label: STATUS_LABELS[values.status] });
  if (values.verdict && isLabelKey(VERDICT_LABELS, values.verdict)) chips.push({ key: "verdict", label: VERDICT_LABELS[values.verdict] });
  if (values.severity && isLabelKey(SEVERITY_LABELS, values.severity)) chips.push({ key: "severity", label: SEVERITY_LABELS[values.severity] });
  if (values.q) chips.push({ key: "q", label: `“${values.q}”` });

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            ref={search}
            type="search"
            placeholder="Search ID or title"
            aria-label="Search reports"
            defaultValue={values.q ?? ""}
            className="h-9 bg-bench pl-9"
            onChange={(event) => {
              const text = event.target.value.trim();
              clearTimeout(timer.current);
              timer.current = setTimeout(() => onChange("q", text || null), SEARCH_DELAY_MS);
            }}
          />
        </div>
        <FilterSelect label="Any status" labels={STATUS_LABELS} value={values.status} onChange={(value) => onChange("status", value)} />
        <FilterSelect label="Any verdict" labels={VERDICT_LABELS} value={values.verdict} onChange={(value) => onChange("verdict", value)} />
        <FilterSelect label="Any severity" labels={SEVERITY_LABELS} value={values.severity} onChange={(value) => onChange("severity", value)} />
        <div className="sm:ml-auto">
          <FilterSelect
            label="Newest first"
            labels={{ created_at: SORT_LABELS.created_at, "-updated_at": SORT_LABELS["-updated_at"] }}
            value={sort === "-created_at" ? null : sort}
            onChange={(value) => onChange("sort", value)}
          />
        </div>
      </div>
      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {chips.map((chip) => (
            <Chip
              key={chip.key}
              label={chip.label}
              onRemove={() => {
                if (chip.key === "q" && search.current) search.current.value = "";
                onChange(chip.key, null);
              }}
            />
          ))}
        </div>
      )}
    </div>
  );
}
