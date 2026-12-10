"use client";

import { useQuery } from "@tanstack/react-query";

import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api/client";
import { formatDuration } from "@/lib/format";
import { unwrap } from "@/lib/problem";

export function AttemptDetail({ reportId, attemptNo }: { reportId: string; attemptNo: number }) {
  const attempt = useQuery({
    queryKey: ["attempt", reportId, attemptNo],
    queryFn: async () =>
      unwrap(
        await api().GET("/api/reports/{report_id}/attempts/{attempt_no}", {
          params: { path: { report_id: reportId, attempt_no: attemptNo } },
        }),
      ),
  });

  if (attempt.isPending) return <Skeleton className="h-24 w-full" />;
  if (attempt.error) return <p className="text-sm text-destructive">{attempt.error.message}</p>;

  const { claim_check, validation, calibrate, yaml } = attempt.data;
  return (
    <div className="flex flex-col gap-4 text-sm">
      {claim_check && (
        <div>
          <h4 className="font-medium">
            Claim check: {claim_check.passed ? "passed" : "failed"}
          </h4>
          <p className="text-muted-foreground">{claim_check.reason}</p>
        </div>
      )}
      {validation && !validation.ok && (
        <div>
          <h4 className="font-medium">Validation errors</h4>
          <ul className="list-disc pl-5 text-destructive">
            {validation.errors.map((message, index) => (
              <li key={index}>{message}</li>
            ))}
          </ul>
        </div>
      )}
      {calibrate && (
        <div>
          <h4 className="font-medium">
            Calibration{calibrate.stopped_at && `, stopped at ${calibrate.stopped_at}`} ·{" "}
            {formatDuration(calibrate.duration_ms)}
          </h4>
          <table className="mt-2 text-left">
            <thead className="text-muted-foreground">
              <tr>
                <th className="pr-6 font-normal">Target</th>
                <th className="pr-6 font-normal">Run</th>
                <th className="pr-6 font-normal">Result</th>
                <th className="font-normal">Failed step</th>
              </tr>
            </thead>
            <tbody>
              {calibrate.runs.map((run) => (
                <tr key={`${run.target}-${run.run_no}`}>
                  <td className="pr-6">{run.target}</td>
                  <td className="pr-6">{run.run_no}</td>
                  <td className="pr-6">{run.status}</td>
                  <td>
                    {run.failed_step === null
                      ? "–"
                      : `${run.steps.find((step) => step.index === run.failed_step)?.name ?? run.failed_step}${
                          run.failed_step_is_oracle ? " (oracle)" : ""
                        }`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div>
        <h4 className="font-medium">Spec</h4>
        <pre className="mt-2 max-h-96 overflow-auto rounded-md bg-muted p-3 text-xs">{yaml}</pre>
      </div>
    </div>
  );
}
