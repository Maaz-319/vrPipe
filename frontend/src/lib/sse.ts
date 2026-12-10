import { fetchEventSource } from "@microsoft/fetch-event-source";
import { useEffect, useState } from "react";

import { api, type Problem, type ReportEvent } from "@/lib/api/client";
import { apiToken, apiUrl } from "@/lib/config";

export type StreamStatus = "connecting" | "open" | "closed" | "error";

type StreamState = {
  reportId: string;
  events: ReportEvent[];
  status: StreamStatus;
  error: string | null;
};

const RECONNECT_DELAY_MS = 2000;

class FatalStreamError extends Error {}

function initialState(reportId: string): StreamState {
  return { reportId, events: [], status: "connecting", error: null };
}

function wait(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        resolve();
      },
      { once: true },
    );
  });
}

async function describeFailure(response: Response): Promise<string> {
  try {
    const problem: Problem = await response.json();
    return `${problem.status} ${problem.code}: ${problem.detail}`;
  } catch {
    return `HTTP ${response.status}`;
  }
}

async function reportIsTerminal(reportId: string): Promise<boolean> {
  try {
    const { data } = await api().GET("/api/reports/{report_id}", {
      params: { path: { report_id: reportId } },
    });
    return data?.terminal ?? false;
  } catch {
    return false;
  }
}

/**
 * Streams a report's audit events (technical_plan §10.3). Replays history, resumes with
 * `Last-Event-ID` after network errors or a server restart, and stops after a terminal status.
 */
export function useReportEvents(reportId: string) {
  const [state, setState] = useState(() => initialState(reportId));

  useEffect(() => {
    const controller = new AbortController();
    let disposed = false;
    let lastId = 0;

    const update = (change: (current: StreamState) => Partial<StreamState>) => {
      if (disposed) return;
      setState((prev) => {
        const current = prev.reportId === reportId ? prev : initialState(reportId);
        return { ...current, ...change(current) };
      });
    };

    const connect = () =>
      fetchEventSource(`${apiUrl()}/api/reports/${encodeURIComponent(reportId)}/events`, {
        headers: {
          Authorization: `Bearer ${apiToken()}`,
          ...(lastId > 0 ? { "last-event-id": String(lastId) } : {}),
        },
        signal: controller.signal,
        openWhenHidden: true,
        async onopen(response) {
          if (response.status >= 400 && response.status < 500) {
            throw new FatalStreamError(await describeFailure(response));
          }
          if (!response.ok) throw new Error(await describeFailure(response));
          update(() => ({ status: "open", error: null }));
        },
        onmessage(message) {
          if (!message.data) return;
          const event: ReportEvent = JSON.parse(message.data);
          if (event.id <= lastId) return;
          lastId = event.id;
          update((current) => ({ events: [...current.events, event] }));
          if (event.kind === "status_changed" && event.payload.terminal) {
            controller.abort();
          }
        },
        onerror(err) {
          if (err instanceof FatalStreamError) throw err;
          update(() => ({ status: "connecting" }));
          return RECONNECT_DELAY_MS;
        },
      });

    const run = async () => {
      try {
        while (!controller.signal.aborted) {
          await connect();
          if (controller.signal.aborted || (await reportIsTerminal(reportId))) break;
          update(() => ({ status: "connecting" }));
          await wait(RECONNECT_DELAY_MS, controller.signal);
        }
        update(() => ({ status: "closed" }));
      } catch (err) {
        update(() => ({
          status: "error",
          error: err instanceof Error ? err.message : String(err),
        }));
      }
    };

    void run();
    return () => {
      disposed = true;
      controller.abort();
    };
  }, [reportId]);

  const current = state.reportId === reportId ? state : initialState(reportId);
  return { events: current.events, status: current.status, error: current.error };
}
