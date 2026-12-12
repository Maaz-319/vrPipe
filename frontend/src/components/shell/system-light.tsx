"use client";

import { useQuery } from "@tanstack/react-query";

import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { Schemas } from "@/lib/api/client";
import { SIGNAL_BG, SIGNAL_TEXT, type Signal } from "@/lib/format";
import { cn } from "@/lib/utils";

import { fetchHealth, HEALTH_KEY } from "./queries";

type Health = Schemas["HealthResponse"];

const POLL_MS = 30_000;

const PARTS: { key: "db" | "runner" | "omniroute" | "rag"; label: string }[] = [
  { key: "db", label: "Database" },
  { key: "runner", label: "Runner" },
  { key: "omniroute", label: "LLM gateway" },
  { key: "rag", label: "RAG index" },
];

function partSignal(state: Health[keyof Health]): Signal {
  if (state === "ok") return "pass";
  if (state === "stale") return "caution";
  return "fault";
}

function overall(health: Health | undefined, failed: boolean): { signal: Signal; text: string } {
  if (failed) return { signal: "fault", text: "API unreachable" };
  if (!health) return { signal: "scale", text: "Checking" };
  const states = PARTS.map(({ key }) => health[key]);
  if (states.includes("error")) return { signal: "fault", text: "Degraded" };
  if (states.includes("stale")) return { signal: "caution", text: "RAG stale" };
  return { signal: "pass", text: "All systems ok" };
}

export function SystemLight() {
  const health = useQuery({ queryKey: HEALTH_KEY, queryFn: fetchHealth, refetchInterval: POLL_MS });
  const { signal, text } = overall(health.data, health.isError);

  return (
    <Popover>
      <PopoverTrigger
        className="inline-flex h-8 items-center gap-2 rounded-md px-2 text-sm text-muted-foreground transition-colors duration-100 hover:bg-accent hover:text-foreground"
        aria-label={`System status: ${text}`}
      >
        <span className={cn("size-2 rounded-full", SIGNAL_BG[signal])} />
        <span className="hidden md:inline">System</span>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-64 gap-0 border border-border p-0 ring-0">
        <p className={cn("border-b border-border px-3 py-2 font-medium", SIGNAL_TEXT[signal])}>{text}</p>
        <ul className="flex flex-col py-1">
          {PARTS.map(({ key, label }) => {
            const state = health.data?.[key];
            const partSig = state ? partSignal(state) : "scale";
            return (
              <li key={key} className="flex items-center justify-between px-3 py-1.5">
                <span>{label}</span>
                <span className={cn("inline-flex items-center gap-2", SIGNAL_TEXT[partSig])}>
                  <span className={cn("size-1.5 rounded-full", SIGNAL_BG[partSig])} />
                  {state ?? "–"}
                </span>
              </li>
            );
          })}
        </ul>
      </PopoverContent>
    </Popover>
  );
}
