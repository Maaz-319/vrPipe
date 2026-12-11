"use client";

import { useQuery } from "@tanstack/react-query";

import { api, type ReportQuery, type ReportStats } from "@/lib/api/client";
import { ApiError, unwrap } from "@/lib/problem";

export const FAST_POLL_MS = 5_000;
export const SLOW_POLL_MS = 30_000;
export const HEALTH_POLL_MS = 30_000;
export const PR_POLL_MS = 10_000;

export const queryKeys = {
  reports: ["reports"] as const,
  reportList: (query: ReportQuery) => ["reports", "list", query] as const,
  reportSearch: (q: string) => ["reports", "search", q] as const,
  stats: ["reports", "stats"] as const,
  report: (id: string) => ["report", id] as const,
  attempt: (id: string, attemptNo: number) => ["attempt", id, attemptNo] as const,
  prStatus: (id: string) => ["pr-status", id] as const,
  settings: ["settings"] as const,
  health: ["health"] as const,
  evalLatest: ["eval", "latest"] as const,
};

/** 5 s while anything is processing, 30 s otherwise (frontend_plan §9 flag 3). */
export function pollInterval(stats: ReportStats | undefined): number {
  return (stats?.processing ?? 0) > 0 ? FAST_POLL_MS : SLOW_POLL_MS;
}

export function notFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

function retryUnlessClientError(count: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return count < 3;
}

export function useStats() {
  return useQuery({
    queryKey: queryKeys.stats,
    queryFn: async () => unwrap(await api().GET("/api/reports/stats")),
    refetchInterval: (query) => pollInterval(query.state.data),
  });
}

export function useSettings() {
  return useQuery({
    queryKey: queryKeys.settings,
    queryFn: async () => unwrap(await api().GET("/api/settings")),
  });
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: async () => unwrap(await api().GET("/api/health")),
    refetchInterval: HEALTH_POLL_MS,
  });
}

export function useReport(id: string) {
  return useQuery({
    queryKey: queryKeys.report(id),
    queryFn: async () =>
      unwrap(await api().GET("/api/reports/{report_id}", { params: { path: { report_id: id } } })),
    retry: retryUnlessClientError,
  });
}

export function useAttempt(id: string, attemptNo: number | null) {
  return useQuery({
    queryKey: queryKeys.attempt(id, attemptNo ?? 0),
    queryFn: async () =>
      unwrap(
        await api().GET("/api/reports/{report_id}/attempts/{attempt_no}", {
          params: { path: { report_id: id, attempt_no: attemptNo ?? 0 } },
        }),
      ),
    enabled: attemptNo !== null,
    staleTime: Infinity,
    retry: retryUnlessClientError,
  });
}

export function useReportSearch(q: string) {
  const text = q.trim();
  return useQuery({
    queryKey: queryKeys.reportSearch(text),
    queryFn: async () =>
      unwrap(await api().GET("/api/reports", { params: { query: { q: text, limit: 8 } } })),
    enabled: text.length > 0,
    staleTime: 10_000,
    placeholderData: (previous) => previous,
  });
}
