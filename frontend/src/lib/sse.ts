import { fetchEventSource } from "@microsoft/fetch-event-source";
import { useEffect, useState } from "react";

import { api, type Problem, type ReportEvent } from "@/lib/api/client";
import { apiToken, apiUrl } from "@/lib/config";

export type StreamStatus = "connecting" | "open" | "closed" | "error";

export type ReportStream = { events: ReportEvent[]; status: StreamStatus; error: string | null };

type StreamState = {
  key: string;
  events: ReportEvent[];
  status: StreamStatus;
  error: string | null;
};

const RECONNECT_DELAY_MS = 2000;

class FatalStreamError extends Error {}

function initialState(key: string): StreamState {
  return { key, events: [], status: "connecting", error: null };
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
 * `Last-Event-ID` after network errors or a server restart. When the server closes the stream it
 * stops only if the report is terminal, so a retried report keeps streaming past its old failure.
 * Changing `generation` reconnects from the start, e.g. after a retry or a decision.
 */
export function useReportEvents(reportId: string, generation = 0): ReportStream {
  const key = `${reportId}:${generation}`;
  const [state, setState] = useState(() => initialState(key));

  useEffect(() => {
    const controller = new AbortController();
    let disposed = false;
    let lastId = 0;

    const update = (change: (current: StreamState) => Partial<StreamState>) => {
      if (disposed) return;
      setState((prev) => {
        const current = prev.key === key ? prev : initialState(key);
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
  }, [reportId, key]);

  const current = state.key === key ? state : initialState(key);
  return { events: current.events, status: current.status, error: current.error };
}
