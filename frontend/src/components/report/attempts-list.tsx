"use client";

import { Fragment } from "react";

import { AttemptDetail } from "@/components/report/attempt-detail";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ReportDetail } from "@/lib/api/client";
import { formatDate } from "@/lib/format";

function checkText(passed: boolean | null): string {
  if (passed === null) return "–";
  return passed ? "Passed" : "Failed";
}

export function AttemptsList({
  reportId,
  attempts,
  open,
  onOpenChange,
}: {
  reportId: string;
  attempts: ReportDetail["attempts"];
  open: number | null;
  onOpenChange: (attemptNo: number | null) => void;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Attempts</CardTitle>
      </CardHeader>
      <CardContent>
        {attempts.length === 0 ? (
          <p className="text-sm text-muted-foreground">No attempts yet.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>#</TableHead>
                <TableHead>Outcome</TableHead>
                <TableHead>Claim check</TableHead>
                <TableHead>Stopped at</TableHead>
                <TableHead>When</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {attempts.map((attempt) => (
                <Fragment key={attempt.attempt_no}>
                  <TableRow>
                    <TableCell>{attempt.attempt_no}</TableCell>
                    <TableCell className="font-mono">{attempt.outcome}</TableCell>
                    <TableCell>{checkText(attempt.claim_check_passed)}</TableCell>
                    <TableCell>{attempt.stopped_at ?? "–"}</TableCell>
                    <TableCell className="text-muted-foreground">
                      {formatDate(attempt.created_at)}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-expanded={open === attempt.attempt_no}
                        onClick={() =>
                          onOpenChange(open === attempt.attempt_no ? null : attempt.attempt_no)
                        }
                      >
                        {open === attempt.attempt_no ? "Hide" : "Details"}
                      </Button>
                    </TableCell>
                  </TableRow>
                  {open === attempt.attempt_no && (
                    <TableRow>
                      <TableCell colSpan={6} className="whitespace-normal">
                        <AttemptDetail reportId={reportId} attemptNo={attempt.attempt_no} />
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
