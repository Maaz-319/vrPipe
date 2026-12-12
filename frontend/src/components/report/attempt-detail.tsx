"use client";

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { useEvidenceTarget } from "@/components/report/evidence";
import { YamlBlock } from "@/components/report/yaml-block";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { api, type Schemas } from "@/lib/api/client";
import { evidenceRefs } from "@/lib/evidence";
import { formatDuration } from "@/lib/format";
import { unwrap } from "@/lib/problem";

type Calibrate = Schemas["CalibrateDto"];
type TargetRun = Schemas["TargetRun"];
type StepResult = TargetRun["steps"][number];
type Exchange = Schemas["ExchangeDto"];
type ClaimCheck = Schemas["ClaimCheckDto"];
type CalibrateStage = NonNullable<Calibrate["stopped_at"]>;

const STAGES: CalibrateStage[] = ["RED", "GREEN", "STABLE"];

const CLAIM_CHECK_FIELDS: { key: keyof ClaimCheck; label: string; good: boolean }[] = [
  { key: "targets_claimed_endpoint", label: "Targets the claimed endpoint", good: true },
  { key: "oracle_matches_claimed_impact", label: "Oracle matches the claimed impact", good: true },
  { key: "setup_creates_needed_actors", label: "Setup creates the needed actors", good: true },
  { key: "trivially_passing_risk", label: "Risk of passing trivially", good: false },
];

function Block({ title, children, target }: { title: ReactNode; children: ReactNode; target?: string }) {
  const props = useEvidenceTarget(target ?? "");
  return (
    <div id={target ? props.id : undefined} className={`flex flex-col gap-2 ${props.className}`}>
      <h4 className="font-medium">{title}</h4>
      {children}
    </div>
  );
}

function stageState(stage: CalibrateStage, stoppedAt: Calibrate["stopped_at"]) {
  const stopIndex = stoppedAt === null ? STAGES.length : STAGES.indexOf(stoppedAt);
  const index = STAGES.indexOf(stage);
  if (index < stopIndex) return "passed";
  return index === stopIndex ? "stopped" : "not reached";
}

function StageStrip({ stoppedAt }: { stoppedAt: Calibrate["stopped_at"] }) {
  return (
    <ol className="flex flex-wrap items-center gap-2">
      {STAGES.map((stage) => {
        const state = stageState(stage, stoppedAt);
        return (
          <li key={stage}>
            <Badge
              variant={
                state === "passed" ? "default" : state === "stopped" ? "destructive" : "outline"
              }
            >
              {stage} · {state}
            </Badge>
          </li>
        );
      })}
    </ol>
  );
}

function runStage(run: TargetRun, runs: TargetRun[]): CalibrateStage {
  if (run.target === "vulnerable") return "RED";
  return runs.filter((other) => other.target === "secure").indexOf(run) === 0 ? "GREEN" : "STABLE";
}

function StepRow({ attemptNo, run, step }: { attemptNo: number; run: TargetRun; step: StepResult }) {
  const target = useEvidenceTarget(evidenceRefs.step(attemptNo, run.target, run.run_no, step.index));
  return (
    <li id={target.id} className={`flex flex-col gap-1 ${target.className}`}>
      <span className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-muted-foreground">{step.index}</span>
        <span>{step.name}</span>
        {step.is_oracle && <Badge variant="outline">oracle</Badge>}
        <Badge variant={step.status === "failed" || step.status === "error" ? "destructive" : "secondary"}>
          {step.status}
        </Badge>
        <span className="text-muted-foreground">{formatDuration(step.duration_ms)}</span>
      </span>
      {step.failed_assertions.length > 0 && (
        <ul className="list-disc pl-8 font-mono text-xs text-muted-foreground">
          {step.failed_assertions.map((assertion, index) => (
            <li key={index} className="break-all">
              {assertion}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function RunDetails({ attemptNo, run, runs }: { attemptNo: number; run: TargetRun; runs: TargetRun[] }) {
  const failed = run.steps.find((step) => step.index === run.failed_step);
  return (
    <details className="rounded-md border p-2" open={run.status !== "passed"}>
      <summary className="flex cursor-pointer flex-wrap items-center gap-2">
        <Badge variant="outline">{runStage(run, runs)}</Badge>
        <span>
          {run.target} · run {run.run_no}
        </span>
        <Badge variant={run.status === "passed" ? "secondary" : "destructive"}>{run.status}</Badge>
        {failed && (
          <span className="text-muted-foreground">
            failed at {failed.name}
            {run.failed_step_is_oracle ? " (oracle)" : ""}
          </span>
        )}
      </summary>
      <ol className="mt-2 flex flex-col gap-2">
        {run.steps.map((step) => (
          <StepRow key={step.index} attemptNo={attemptNo} run={run} step={step} />
        ))}
      </ol>
    </details>
  );
}

function ExchangeRow({ attemptNo, exchange }: { attemptNo: number; exchange: Exchange }) {
  const target = useEvidenceTarget(evidenceRefs.exchange(attemptNo, exchange.seq));
  const headers = Object.entries(exchange.request_headers);
  return (
    <li>
      <details id={target.id} className={`rounded-md border p-2 ${target.className}`}>
        <summary className="flex cursor-pointer flex-wrap items-center gap-2 font-mono text-xs">
          <span className="text-muted-foreground">#{exchange.seq}</span>
          <span>{exchange.target}</span>
          <span>
            {exchange.method} {exchange.path}
          </span>
          <Badge variant={exchange.status !== null && exchange.status < 400 ? "secondary" : "outline"}>
            {exchange.status ?? "no response"}
          </Badge>
          <span className="text-muted-foreground">{formatDuration(exchange.ms)}</span>
        </summary>
        <div className="mt-2 flex flex-col gap-2 text-xs">
          {headers.length > 0 && (
            <div>
              <p className="text-muted-foreground">Request headers</p>
              <pre className="overflow-x-auto rounded bg-muted p-2">
                {headers.map(([name, value]) => `${name}: ${value}`).join("\n")}
              </pre>
            </div>
          )}
          <div>
            <p className="text-muted-foreground">Request body</p>
            <pre className="max-h-64 overflow-auto rounded bg-muted p-2 break-all whitespace-pre-wrap">
              {exchange.request_body ?? "(none)"}
            </pre>
          </div>
          <div>
            <p className="text-muted-foreground">Response body</p>
            <pre className="max-h-64 overflow-auto rounded bg-muted p-2 break-all whitespace-pre-wrap">
              {exchange.response_body ?? "(none)"}
            </pre>
          </div>
        </div>
      </details>
    </li>
  );
}

function ClaimCheckBlock({ attemptNo, claimCheck }: { attemptNo: number; claimCheck: ClaimCheck }) {
  return (
    <Block title={`Claim check: ${claimCheck.passed ? "passed" : "failed"}`} target={evidenceRefs.claimCheck(attemptNo)}>
      <ul className="flex flex-col gap-1">
        {CLAIM_CHECK_FIELDS.map(({ key, label, good }) => {
          const value = claimCheck[key] === true;
          return (
            <li key={key} className="flex items-center gap-2">
              <Badge variant={value === good ? "secondary" : "destructive"}>{value ? "yes" : "no"}</Badge>
              {label}
            </li>
          );
        })}
      </ul>
      <p className="text-muted-foreground">{claimCheck.reason}</p>
    </Block>
  );
}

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
  const attemptTarget = useEvidenceTarget(evidenceRefs.attempt(attemptNo));
  const specTarget = useEvidenceTarget(evidenceRefs.spec(attemptNo));

  if (attempt.isPending) return <Skeleton className="h-24 w-full" />;
  if (attempt.error) return <p className="text-sm text-destructive">{attempt.error.message}</p>;

  const { claim_check, validation, calibrate, exchanges, yaml } = attempt.data;
  return (
    <div id={attemptTarget.id} className={`flex flex-col gap-5 text-sm ${attemptTarget.className}`}>
      {claim_check && <ClaimCheckBlock attemptNo={attemptNo} claimCheck={claim_check} />}
      {validation && (
        <Block title={`Validation: ${validation.ok ? "ok" : "failed"}`}>
          {validation.errors.length > 0 && (
            <ul className="list-disc pl-5 text-destructive">
              {validation.errors.map((message, index) => (
                <li key={index}>{message}</li>
              ))}
            </ul>
          )}
        </Block>
      )}
      {calibrate && (
        <Block title={`Calibration · ${formatDuration(calibrate.duration_ms)}`}>
          <StageStrip stoppedAt={calibrate.stopped_at} />
          <div className="flex flex-col gap-2">
            {calibrate.runs.map((run) => (
              <RunDetails key={run.run_no} attemptNo={attemptNo} run={run} runs={calibrate.runs} />
            ))}
          </div>
        </Block>
      )}
      {exchanges.length > 0 && (
        <Block title={`Exchanges (${exchanges.length})`}>
          <ol className="flex flex-col gap-2">
            {exchanges.map((exchange) => (
              <ExchangeRow key={exchange.seq} attemptNo={attemptNo} exchange={exchange} />
            ))}
          </ol>
        </Block>
      )}
      <Block title="Spec">
        <YamlBlock code={yaml} id={specTarget.id} className={specTarget.className} />
      </Block>
    </div>
  );
}
