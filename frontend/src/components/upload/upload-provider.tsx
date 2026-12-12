"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileUpIcon } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/problem";

const MAX_BYTES = 100 * 1024;
const HANDOFF_TIMEOUT_MS = 4000;

type UploadState = { pickFile: () => void; uploading: boolean; handoff: (reportId: string) => void };

const UploadContext = createContext<UploadState | null>(null);

function checkFiles(files: File[]): string | null {
  if (files.length === 0) return null;
  if (files.length > 1) return "Drop one report at a time.";
  const [file] = files;
  if (!file.name.toLowerCase().endsWith(".md")) return "Only Markdown (.md) files can be uploaded.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_BYTES) return "This file is larger than 100 KB.";
  return null;
}

function hasFiles(event: DragEvent): boolean {
  return Array.from(event.dataTransfer?.types ?? []).includes("Files");
}

export function UploadProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const depth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [created, setCreated] = useState<string | null>(null);

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return unwrap(
        await api().POST("/api/reports", { body: { file: file.name }, bodySerializer: () => form }),
      );
    },
    onSuccess: (report) => {
      setProblem(null);
      setDragging(false);
      setCreated(report.id);
      toast.success(`Uploaded as ${report.id}`);
      void queryClient.invalidateQueries({ queryKey: ["reports"] });
      router.push(`/reports/${encodeURIComponent(report.id)}`);
    },
    onError: (error) => setProblem(error.message),
  });

  const start = useCallback(
    (files: File[]) => {
      const invalid = checkFiles(files);
      if (invalid) {
        setProblem(invalid);
        return;
      }
      if (files[0]) upload.mutate(files[0]);
    },
    [upload],
  );

  const close = useCallback(() => {
    depth.current = 0;
    setDragging(false);
    setProblem(null);
    setCreated(null);
  }, []);

  useEffect(() => {
    if (created === null) return;
    const timer = setTimeout(() => setCreated(null), HANDOFF_TIMEOUT_MS);
    return () => clearTimeout(timer);
  }, [created]);

  const dropEnabled = pathname === "/";

  useEffect(() => {
    if (!dropEnabled) return;
    const onEnter = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth.current += 1;
      setProblem(null);
      setDragging(true);
    };
    const onOver = (event: DragEvent) => {
      if (hasFiles(event)) event.preventDefault();
    };
    const onLeave = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      depth.current = Math.max(0, depth.current - 1);
      if (depth.current === 0) setDragging(false);
    };
    const onDrop = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth.current = 0;
      start(Array.from(event.dataTransfer?.files ?? []));
    };
    window.addEventListener("dragenter", onEnter);
    window.addEventListener("dragover", onOver);
    window.addEventListener("dragleave", onLeave);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("dragenter", onEnter);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("dragleave", onLeave);
      window.removeEventListener("drop", onDrop);
    };
  }, [dropEnabled, start]);

  const visible = dragging || upload.isPending || problem !== null || created !== null;

  useEffect(() => {
    if (!visible) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !upload.isPending) close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visible, close, upload.isPending]);

  const pickFile = useCallback(() => input.current?.click(), []);
  const handoff = useCallback(
    (reportId: string) => setCreated((current) => (current === reportId ? null : current)),
    [],
  );
  const value = useMemo(
    () => ({ pickFile, uploading: upload.isPending, handoff }),
    [pickFile, upload.isPending, handoff],
  );

  return (
    <UploadContext.Provider value={value}>
      {children}
      <input
        ref={input}
        type="file"
        accept=".md,text/markdown"
        className="hidden"
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          start(files);
        }}
      />
      <AnimatePresence>
        {visible && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            role="dialog"
            aria-modal="true"
            aria-label="Upload a report"
            className="graticule fixed inset-0 z-[60] flex items-center justify-center bg-bench/90 p-6 backdrop-blur-sm"
            onClick={(event) => {
              if (event.target === event.currentTarget && !upload.isPending && !dragging) close();
            }}
          >
            <motion.div
              initial={{ scale: 0.97 }}
              animate={{ scale: dragging ? 1.02 : 1 }}
              transition={{ type: "spring", stiffness: 400, damping: 30 }}
              className="flex w-full max-w-xl flex-col items-center gap-4 rounded-xl border-2 border-dashed border-hold/60 bg-chassis/80 px-8 py-14 text-center"
            >
              <FileUpIcon className="size-10 text-hold" />
              {created ? (
                <>
                  <motion.span layoutId={`report-id-${created}`} className="font-mono text-2xl text-foreground">
                    {created}
                  </motion.span>
                  <p className="text-sm text-muted-foreground">Starting the run…</p>
                </>
              ) : upload.isPending ? (
                <p className="flex items-center gap-2 text-lg">
                  <span className="size-2 animate-signal-pulse rounded-full bg-hold" />
                  Uploading…
                </p>
              ) : problem ? (
                <>
                  <p className="text-lg font-medium text-fault">Can&apos;t upload this file</p>
                  <p className="max-w-prose text-sm">{problem}</p>
                  <div className="flex gap-2">
                    <Button variant="ghost" onClick={close}>
                      Close
                    </Button>
                    <Button onClick={pickFile}>Pick another file</Button>
                  </div>
                </>
              ) : (
                <>
                  <p className="text-xl font-medium">Drop a report .md file</p>
                  <p className="text-sm text-muted-foreground">Up to 100 KB. The agent starts on it right away.</p>
                </>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </UploadContext.Provider>
  );
}

export function useUpload(): UploadState {
  const upload = useContext(UploadContext);
  if (!upload) throw new Error("useUpload must be used inside UploadProvider");
  return upload;
}
