"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { api } from "@/lib/api/client";
import { ApiError, unwrap } from "@/lib/problem";
import { queryKeys } from "@/lib/queries";

export const MAX_REPORT_BYTES = 100 * 1024;
export const REPORT_FILE_ACCEPT = ".md,text/markdown";
const ROW_SETTLE_MS = 450;

export type UploadProblem = { title: string; detail: string };
export type UploadPhase = "idle" | "dragging" | "uploading" | "error";

type UploadState = { phase: UploadPhase; fileName: string | null; problem: UploadProblem | null };

type UploadApi = UploadState & {
  pick: () => void;
  upload: (files: File[]) => void;
  setDragging: (dragging: boolean) => void;
  dismiss: () => void;
};

const IDLE: UploadState = { phase: "idle", fileName: null, problem: null };

/** Client checks before sending (frontend_plan §5.1). The server stays the authority. */
export function checkReportFiles(files: File[]): UploadProblem | null {
  if (files.length !== 1) {
    return { title: "One file at a time", detail: "Drop a single .md report file." };
  }
  const file = files[0];
  if (!file.name.toLowerCase().endsWith(".md")) {
    return { title: "Not a Markdown file", detail: "Reports are .md files. Pick a .md file and try again." };
  }
  if (file.size === 0) {
    return { title: "Empty file", detail: "This file has no text. Pick a report with content in it." };
  }
  if (file.size > MAX_REPORT_BYTES) {
    return { title: "File too large", detail: "Reports can be up to 100 KB. Shorten the file and try again." };
  }
  return null;
}

const UploadContext = createContext<UploadApi | null>(null);

export function UploadProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [state, setState] = useState<UploadState>(IDLE);

  const mutation = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return unwrap(
        await api().POST("/api/reports", {
          body: { file: file.name },
          bodySerializer: () => form,
        }),
      );
    },
    onSuccess: async (created) => {
      await queryClient.refetchQueries({ queryKey: queryKeys.reports, type: "active" });
      setState(IDLE);
      if (pathname === "/") await new Promise((resolve) => setTimeout(resolve, ROW_SETTLE_MS));
      router.push(`/reports/${created.id}`);
    },
    onError: (error) => {
      setState((current) => ({
        ...current,
        phase: "error",
        problem: {
          title: error instanceof ApiError && error.title ? error.title : "Upload failed",
          detail: error.message,
        },
      }));
    },
  });

  const { mutate } = mutation;

  const upload = useCallback(
    (files: File[]) => {
      const problem = checkReportFiles(files);
      const fileName = files[0]?.name ?? null;
      if (problem) {
        setState({ phase: "error", fileName, problem });
        return;
      }
      setState({ phase: "uploading", fileName, problem: null });
      mutate(files[0]);
    },
    [mutate],
  );

  const pick = useCallback(() => input.current?.click(), []);

  const setDragging = useCallback((dragging: boolean) => {
    setState((current) => {
      if (current.phase === "uploading") return current;
      if (dragging) return { phase: "dragging", fileName: null, problem: null };
      return current.phase === "dragging" ? IDLE : current;
    });
  }, []);

  const dismiss = useCallback(() => {
    setState((current) => (current.phase === "uploading" ? current : IDLE));
  }, []);

  const value = useMemo(
    () => ({ ...state, pick, upload, setDragging, dismiss }),
    [state, pick, upload, setDragging, dismiss],
  );

  return (
    <UploadContext.Provider value={value}>
      {children}
      <input
        ref={input}
        type="file"
        accept={REPORT_FILE_ACCEPT}
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          if (files.length > 0) upload(files);
        }}
      />
    </UploadContext.Provider>
  );
}

/** Upload state and actions: `pick()` opens the file picker, `upload(files)` checks and sends, `setDragging` drives the drop overlay. */
export function useUpload(): UploadApi {
  const upload = useContext(UploadContext);
  if (!upload) throw new Error("useUpload must be used inside UploadProvider");
  return upload;
}
