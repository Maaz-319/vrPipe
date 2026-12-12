"use client";

import { useQuery } from "@tanstack/react-query";
import { BarChart3Icon, InboxIcon, LayoutListIcon, SettingsIcon, UploadIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { VerdictMark } from "@/components/report/verdict-badge";
import { useShell } from "@/components/shell/shell-context";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { useUpload } from "@/components/upload/upload-provider";
import { api } from "@/lib/api/client";
import { STATUS_LABELS } from "@/lib/format";
import { unwrap } from "@/lib/problem";

const SEARCH_DELAY_MS = 200;
const RESULT_LIMIT = 8;

type Action = { id: string; label: string; icon: ReactNode; run: () => void };

function useDebounced(value: string, delay: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function CommandPalette() {
  const router = useRouter();
  const { paletteOpen, setPaletteOpen, setSettingsOpen } = useShell();
  const { pickFile } = useUpload();
  const [text, setText] = useState("");
  const q = useDebounced(text.trim(), SEARCH_DELAY_MS);

  const results = useQuery({
    queryKey: ["reports", "palette", q],
    queryFn: async () =>
      unwrap(await api().GET("/api/reports", { params: { query: { q, limit: RESULT_LIMIT } } })),
    enabled: paletteOpen && q.length > 0,
  });

  const close = () => {
    setPaletteOpen(false);
    setText("");
  };
  const go = (href: string) => {
    close();
    router.push(href);
  };

  const actions: Action[] = [
    { id: "upload", label: "Upload a report", icon: <UploadIcon />, run: () => { close(); pickFile(); } },
    { id: "awaiting", label: "Show reports awaiting review", icon: <InboxIcon />, run: () => go("/?status=awaiting_review") },
    { id: "dashboard", label: "Go to the dashboard", icon: <LayoutListIcon />, run: () => go("/") },
    { id: "eval", label: "Go to eval", icon: <BarChart3Icon />, run: () => go("/eval") },
    { id: "settings", label: "Open settings", icon: <SettingsIcon />, run: () => { close(); setSettingsOpen(true); } },
  ];
  const needle = text.trim().toLowerCase();
  const shownActions = needle ? actions.filter((action) => action.label.toLowerCase().includes(needle)) : actions;
  const reports = q.length > 0 ? (results.data?.items ?? []) : [];

  return (
    <CommandDialog
      open={paletteOpen}
      onOpenChange={(open) => (open ? setPaletteOpen(true) : close())}
      title="Search and actions"
      description="Find a report by ID or title, or run an action."
      className="border border-border bg-chassis sm:max-w-xl"
    >
      <Command shouldFilter={false} className="bg-chassis">
        <CommandInput placeholder="Search reports or type an action…" value={text} onValueChange={setText} />
        <CommandList>
          <CommandEmpty>
            {results.isFetching ? "Searching…" : results.error ? results.error.message : "Nothing found."}
          </CommandEmpty>
          {reports.length > 0 && (
            <CommandGroup heading="Reports">
              {reports.map((report) => (
                <CommandItem
                  key={report.id}
                  value={`report-${report.id}`}
                  onSelect={() => go(`/reports/${encodeURIComponent(report.id)}`)}
                >
                  <span className="w-20 shrink-0 font-mono text-xs">{report.id}</span>
                  <span className="min-w-0 flex-1 truncate">{report.title ?? "Untitled"}</span>
                  {report.verdict ? (
                    <VerdictMark verdict={report.verdict} />
                  ) : (
                    <span className="text-xs text-muted-foreground">{STATUS_LABELS[report.status]}</span>
                  )}
                </CommandItem>
              ))}
            </CommandGroup>
          )}
          {shownActions.length > 0 && (
            <CommandGroup heading="Actions">
              {shownActions.map((action) => (
                <CommandItem key={action.id} value={`action-${action.id}`} onSelect={action.run}>
                  {action.icon}
                  {action.label}
                </CommandItem>
              ))}
            </CommandGroup>
          )}
        </CommandList>
      </Command>
    </CommandDialog>
  );
}
