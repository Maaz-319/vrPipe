import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/problem";

export const STATS_KEY = ["reports", "stats"] as const;
export const SETTINGS_KEY = ["settings"] as const;
export const HEALTH_KEY = ["health"] as const;

export async function fetchStats() {
  return unwrap(await api().GET("/api/reports/stats"));
}

export async function fetchSettings() {
  return unwrap(await api().GET("/api/settings"));
}

export async function fetchHealth() {
  return unwrap(await api().GET("/api/health"));
}
