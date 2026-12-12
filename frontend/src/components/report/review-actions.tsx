"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckIcon, ExternalLinkIcon, GitPullRequestIcon, XIcon } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";

import { VerdictBadge } from "@/components/report/verdict-badge";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import { api, type ReportDetail, type Schemas, type Verdict } from "@/lib/api/client";
import { formatDate, formatRelative, isConfirmed } from "@/lib/format";
import { ApiError, unwrap } from "@/lib/problem";
import { cn } from "@/lib/utils";

type DecisionAction = Schemas["DecisionRequest"]["action"];
type PrStatus = Schemas["PrStatusResponse"];

const REASON_MAX = 2000;
const PR_STATUS_POLL_MS = 10_000;
const BAR_LAYOUT_ID = "report-action-bar";
const BAR_SPRING = { type: "spring", stiffness: 320, damping: 32 } as const;

const CHECK_LOOK: Record<PrStatus["checks"], { label: string; className: string; dot: string }> = {
  pending: { label: "CI running", className: "text-hold", dot: "bg-hold animate-signal-pulse" },
  success: { label: "CI passed", className: "text-pass", dot: "bg-pass" },
  failure: { label: "CI failed", className: "text-fault", dot: "bg-fault" },
  none: { label: "No CI checks", className: "text-muted-foreground", dot: "bg-scale" },
};

function BarShell({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <motion.div
      layoutId={BAR_LAYOUT_ID}
      transition={BAR_SPRING}
      className={cn(
        "sticky bottom-4 z-30 mt-6 rounded-lg border border-border bg-chassis/95 px-4 py-3 shadow-[0_8px_32px_-8px_var(--bench)] backdrop-blur-md",
        className,
      )}
    >
      {children}
    </motion.div>
  );
}

function ApprovePopover({
  reportId,
  verdict,
  pending,
  onConfirm,
}: {
  reportId: string;
  verdict: Verdict | null;
  pending: boolean;
  onConfirm: () => void;
}) {
  const [open, setOpen] = useState(false);
  const opensPr = isConfirmed(verdict);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger render={<Button disabled={pending} />}>
        {opensPr ? "Approve and open PR" : "Approve verdict"}
      </PopoverTrigger>
      <PopoverContent side="top" align="end" className="w-80 gap-3 border border-border p-4 ring-0">
        {opensPr ? (
          <>
            <p className="font-medium">This opens a pull request in the VAmPI fork.</p>
            <dl className="grid grid-cols-[4rem_1fr] gap-x-3 gap-y-1 text-xs">
              <dt className="text-muted-foreground">Branch</dt>
              <dd className="font-mono break-all">vrpipe/{reportId}</dd>
              <dt className="text-muted-foreground">File</dt>
              <dd className="font-mono break-all">security/exploits/{reportId}.exploit.yaml</dd>
            </dl>
            {verdict === "confirmed_not_fixed" && (
              <p className="text-xs text-caution">CI is expected to fail, because the bug isn&apos;t fixed yet.</p>
            )}
          </>
        ) : (
          <p className="font-medium">This closes the report with its verdict. No PR is opened.</p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            size="sm"
            onClick={() => {
              setOpen(false);
              onConfirm();
            }}
          >
            {opensPr ? "Open PR" : "Approve"}
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}

export function ActionBar({
  reportId,
  verdict,
  onDecided,
}: {
  reportId: string;
  verdict: Verdict | null;
  onDecided: () => void;
}) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [sent, setSent] = useState(false);
  const trimmed = reason.trim();
  const tooLong = trimmed.length > REASON_MAX;

  const decision = useMutation({
    mutationFn: async ({ action, reason }: { action: DecisionAction; reason?: string }) =>
      unwrap(
        await api().POST("/api/reports/{report_id}/decision", {
          params: { path: { report_id: reportId } },
          body: { action, reason },
        }),
      ),
    onSuccess: (_, { action }) => {
      setSent(true);
      toast.success(action === "approve" ? (isConfirmed(verdict) ? "Opening the PR" : "Approved") : "Rejected");
      onDecided();
    },
    onError: (error) => {
      if (error instanceof ApiError && (error.status === 409 || error.status === 422)) onDecided();
    },
  });

  const busy = decision.isPending || sent;

  return (
    <BarShell>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="flex min-w-0 items-center gap-3">
            <span className="text-sm text-caution">Awaiting your review</span>
            <VerdictBadge verdict={verdict} className="hidden sm:inline-flex" />
          </span>
          {busy ? (
            <span className="flex items-center gap-2 text-sm text-muted-foreground">
              <span className="size-2 animate-signal-pulse rounded-full bg-hold" />
              Waiting for the pipeline…
            </span>
          ) : (
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                className="border-fault/50 text-fault hover:bg-fault/10 hover:text-fault"
                aria-expanded={rejecting}
                onClick={() => setRejecting((open) => !open)}
              >
                Reject
              </Button>
              <ApprovePopover
                reportId={reportId}
                verdict={verdict}
                pending={busy}
                onConfirm={() => decision.mutate({ action: "approve" })}
              />
            </div>
          )}
        </div>
        <AnimatePresence initial={false}>
          {rejecting && !busy && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="overflow-hidden"
            >
              <div className="flex flex-col gap-2 pt-1">
                <label htmlFor="reject-reason" className="text-sm">
                  Why are you rejecting this report?
                </label>
                <Textarea
                  id="reject-reason"
                  value={reason}
                  aria-invalid={tooLong}
                  onChange={(event) => setReason(event.target.value)}
                  className="min-h-20 bg-bench"
                />
                <div className="flex items-center justify-between gap-3">
                  <span className={cn("tabular text-xs", tooLong ? "text-fault" : "text-muted-foreground")}>
                    {trimmed.length}/{REASON_MAX}
                  </span>
                  <div className="flex gap-2">
                    <Button variant="ghost" size="sm" onClick={() => setRejecting(false)}>
                      Cancel
                    </Button>
                    <Button
                      variant="destructive"
                      size="sm"
                      disabled={trimmed.length === 0 || tooLong}
                      onClick={() => decision.mutate({ action: "reject", reason: trimmed })}
                    >
                      Reject report
                    </Button>
                  </div>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
        {decision.error && <p className="text-sm text-fault">{decision.error.message}</p>}
      </div>
    </BarShell>
  );
}

export function PrBar({ reportId, pr }: { reportId: string; pr: NonNullable<ReportDetail["pr"]> }) {
  const status = useQuery({
    queryKey: ["pr-status", reportId],
    queryFn: async () =>
      unwrap(
        await api().GET("/api/reports/{report_id}/pr-status", {
          params: { path: { report_id: reportId } },
        }),
      ),
    retry: false,
    refetchInterval: (query) => (query.state.data?.checks === "pending" ? PR_STATUS_POLL_MS : false),
  });
  const look = status.data ? CHECK_LOOK[status.data.checks] : null;

  return (
    <BarShell>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <span className="flex min-w-0 items-center gap-3">
          <GitPullRequestIcon className="size-4 shrink-0 text-pass" />
          <a
            href={pr.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 font-medium hover:underline"
          >
            PR #{pr.number}
            <ExternalLinkIcon className="size-3.5" />
          </a>
          <span className="truncate font-mono text-xs text-muted-foreground">{pr.branch}</span>
        </span>
        <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          {status.isPending && <span className="text-muted-foreground">Checking CI…</span>}
          {status.error && (
            <span className="text-caution">
              {status.error instanceof ApiError && status.error.status === 502
                ? "CI status unavailable right now"
                : status.error.message}
            </span>
          )}
          {status.data && look && (
            <>
              <span className="text-muted-foreground">PR {status.data.state}</span>
              <motion.span
                key={status.data.checks}
                initial={{ scale: 0.9, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                className={cn("inline-flex items-center gap-2", look.className)}
              >
                {status.data.checks === "success" ? (
                  <CheckIcon className="size-4" />
                ) : status.data.checks === "failure" ? (
                  <XIcon className="size-4" />
                ) : (
                  <span className={cn("size-2 rounded-full", look.dot)} />
                )}
                {status.data.checks_url ? (
                  <a href={status.data.checks_url} target="_blank" rel="noreferrer" className="hover:underline">
                    {look.label}
                  </a>
                ) : (
                  look.label
                )}
              </motion.span>
              <span className="text-xs text-muted-foreground" title={formatDate(status.data.fetched_at)}>
                checked {formatRelative(status.data.fetched_at)}
              </span>
            </>
          )}
        </span>
      </div>
    </BarShell>
  );
}

export function DecisionLine({ decision }: { decision: NonNullable<ReportDetail["decision"]> }) {
  const approved = decision.action === "approve";
  return (
    <div className="flex flex-col gap-1 rounded-md border border-border px-4 py-3 text-sm">
      <p>
        <span className={approved ? "text-pass" : "text-fault"}>{approved ? "Approved" : "Rejected"}</span>
        <span className="text-muted-foreground" title={formatDate(decision.decided_at)}>
          {" "}
          {formatRelative(decision.decided_at)}
        </span>
      </p>
      {decision.reason && <p className="max-w-[75ch] whitespace-pre-wrap">{decision.reason}</p>}
    </div>
  );
}

export function FailedPanel({
  error,
  retrying,
  onRetry,
}: {
  error: ReportDetail["error"];
  retrying: boolean;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-md border border-fault/40 bg-fault/5 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex min-w-0 flex-col gap-1">
        <p className="font-medium text-fault">
          Failed{error ? <> at <span className="font-mono text-sm">{error.node}</span></> : null}
        </p>
        <p className="text-sm break-words">{error?.message ?? "The run stopped with a system error."}</p>
      </div>
      {error?.retryable !== false && (
        <Button disabled={retrying} onClick={onRetry} className="shrink-0">
          {retrying ? "Retrying…" : "Retry"}
        </Button>
      )}
    </div>
  );
}
