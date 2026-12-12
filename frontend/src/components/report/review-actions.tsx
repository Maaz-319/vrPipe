"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, type ReportDetail, type Schemas, type Verdict } from "@/lib/api/client";
import { formatDate, formatTime } from "@/lib/format";
import { ApiError, unwrap } from "@/lib/problem";

type DecisionAction = Schemas["DecisionRequest"]["action"];
type PrStatus = Schemas["PrStatusResponse"];

const REASON_MAX = 2000;
const PR_STATUS_POLL_MS = 30_000;
const CONFIRMED: Verdict[] = ["confirmed_fix_verified", "confirmed_not_fixed"];

const CHECK_LABELS: Record<PrStatus["checks"], string> = {
  pending: "CI running",
  success: "CI passed",
  failure: "CI failed",
  none: "No CI checks",
};

function useDecision(reportId: string, onDecided: () => void, onDone: () => void) {
  return useMutation({
    mutationFn: async ({ action, reason }: { action: DecisionAction; reason?: string }) =>
      unwrap(
        await api().POST("/api/reports/{report_id}/decision", {
          params: { path: { report_id: reportId } },
          body: { action, reason },
        }),
      ),
    onSuccess: (_, { action }) => {
      toast.success(action === "approve" ? "Approved" : "Rejected");
      onDone();
      onDecided();
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        toast.error(error.message);
        onDone();
        onDecided();
      }
    },
  });
}

function ApproveDialog({
  reportId,
  verdict,
  onDecided,
}: {
  reportId: string;
  verdict: Verdict | null;
  onDecided: () => void;
}) {
  const [open, setOpen] = useState(false);
  const decision = useDecision(reportId, onDecided, () => setOpen(false));
  const opensPr = verdict !== null && CONFIRMED.includes(verdict);

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) decision.reset();
      }}
    >
      <DialogTrigger render={<Button />}>Approve</DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Approve {reportId}?</DialogTitle>
          <DialogDescription>
            {opensPr
              ? "This opens a pull request in the VAmPI fork that adds the spec as a regression test."
              : "This closes the report as approved. No pull request is opened."}
          </DialogDescription>
        </DialogHeader>
        {decision.error && <p className="text-sm text-destructive">{decision.error.message}</p>}
        <DialogFooter>
          <DialogClose render={<Button variant="outline" />}>Cancel</DialogClose>
          <Button disabled={decision.isPending} onClick={() => decision.mutate({ action: "approve" })}>
            {decision.isPending ? "Approving…" : "Approve"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RejectDialog({ reportId, onDecided }: { reportId: string; onDecided: () => void }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const decision = useDecision(reportId, onDecided, () => setOpen(false));
  const trimmed = reason.trim();
  const tooLong = trimmed.length > REASON_MAX;
  const valid = trimmed.length > 0 && !tooLong;

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) decision.reset();
      }}
    >
      <DialogTrigger render={<Button variant="outline" />}>Reject</DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Reject {reportId}?</DialogTitle>
          <DialogDescription>The reason is stored with the report. Nothing is sent to GitHub.</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-2">
          <Label htmlFor="reject-reason">Reason</Label>
          <Textarea
            id="reject-reason"
            value={reason}
            aria-invalid={tooLong}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Why is this report rejected?"
          />
          <p className={`text-xs ${tooLong ? "text-destructive" : "text-muted-foreground"}`}>
            {trimmed.length}/{REASON_MAX}
          </p>
        </div>
        {decision.error && <p className="text-sm text-destructive">{decision.error.message}</p>}
        <DialogFooter>
          <DialogClose render={<Button variant="outline" />}>Cancel</DialogClose>
          <Button
            variant="destructive"
            disabled={!valid || decision.isPending}
            onClick={() => decision.mutate({ action: "reject", reason: trimmed })}
          >
            {decision.isPending ? "Rejecting…" : "Reject"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function ReviewActions({
  reportId,
  verdict,
  onDecided,
}: {
  reportId: string;
  verdict: Verdict | null;
  onDecided: () => void;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Awaiting your review</CardTitle>
        <CardAction className="flex gap-2">
          <RejectDialog reportId={reportId} onDecided={onDecided} />
          <ApproveDialog reportId={reportId} verdict={verdict} onDecided={onDecided} />
        </CardAction>
      </CardHeader>
    </Card>
  );
}

export function DecisionCard({ decision }: { decision: NonNullable<ReportDetail["decision"]> }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{decision.action === "approve" ? "Approved" : "Rejected"}</CardTitle>
        <CardAction className="text-sm text-muted-foreground">{formatDate(decision.decided_at)}</CardAction>
      </CardHeader>
      {decision.reason && (
        <CardContent className="text-sm whitespace-pre-wrap">{decision.reason}</CardContent>
      )}
    </Card>
  );
}

export function PrCard({ reportId, pr }: { reportId: string; pr: NonNullable<ReportDetail["pr"]> }) {
  const status = useQuery({
    queryKey: ["pr-status", reportId],
    queryFn: async () =>
      unwrap(
        await api().GET("/api/reports/{report_id}/pr-status", {
          params: { path: { report_id: reportId } },
        }),
      ),
    retry: false,
    refetchInterval: (query) =>
      query.state.status === "error" || query.state.data?.checks === "pending"
        ? PR_STATUS_POLL_MS
        : false,
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <a href={pr.url} target="_blank" rel="noreferrer" className="underline underline-offset-2">
            Pull request #{pr.number}
          </a>
        </CardTitle>
        <CardAction className="flex flex-wrap items-center gap-2">
          {status.data && (
            <>
              <Badge variant="outline">{status.data.state}</Badge>
              <Badge
                variant={
                  status.data.checks === "failure"
                    ? "destructive"
                    : status.data.checks === "success"
                      ? "default"
                      : "outline"
                }
              >
                {CHECK_LABELS[status.data.checks]}
              </Badge>
            </>
          )}
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-1 text-sm">
        <p className="text-muted-foreground">
          Branch <code>{pr.branch}</code>
        </p>
        {status.isPending && <p className="text-muted-foreground">Checking CI status…</p>}
        {status.error && (
          <p className="text-destructive">
            Couldn&apos;t load CI status: {status.error.message}. Trying again in 30 s.
          </p>
        )}
        {status.data && (
          <p className="text-muted-foreground">
            {status.data.checks_url && (
              <>
                <a
                  href={status.data.checks_url}
                  target="_blank"
                  rel="noreferrer"
                  className="underline underline-offset-2"
                >
                  CI details
                </a>
                {" · "}
              </>
            )}
            Checked at {formatTime(status.data.fetched_at)}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
