"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckIcon, XIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

import { SegmentTabs } from "@/components/motion/segment-tabs";
import { CopyButton } from "@/components/report/analysis-cards";
import { CalibrationTrace } from "@/components/report/calibration-trace";
import { useEvidenceTarget } from "@/components/report/evidence";
import { Mono, SubHeading } from "@/components/report/section";
import { YamlBlock } from "@/components/report/yaml-block";
import { Skeleton } from "@/components/ui/skeleton";
import { api, type Schemas } from "@/lib/api/client";
import { evidenceRefs } from "@/lib/evidence";
import { formatDuration } from "@/lib/format";
import { unwrap } from "@/lib/problem";
import { cn } from "@/lib/utils";

type AttemptData = Schemas["AttemptDetailResponse"];
type TargetRun = Schemas["TargetRun"];
type StepResult = TargetRun["steps"][number];
type Exchange = Schemas["ExchangeDto"];
type ClaimCheck = Schemas["ClaimCheckDto"];
type Validate = Schemas["ValidateDto"];

export type InspectorTab = "result" | "spec";

type SelectedStep = { target: TargetRun["target"]; runNo: number; index: number };

const PRECHECKS: { key: keyof Validate["prechecks"]; label: string }[] = [
  { key: "has_oracle", label: "Has an oracle step" },
  { key: "oracle_last", label: "Oracle is the last step" },
  { key: "size_ok", label: "Spec size is within limits" },
  { key: "placeholders_ok", label: "Placeholders are filled" },
];

const CLAIM_CHECKS: { key: keyof ClaimCheck; label: string; good: boolean }[] = [
  { key: "targets_claimed_endpoint", label: "Targets the claimed endpoint", good: true },
  { key: "oracle_matches_claimed_impact", label: "Oracle matches the claimed impact", good: true },
  { key: "setup_creates_needed_actors", label: "Setup creates the needed actors", good: true },
  { key: "trivially_passing_risk", label: "Can't pass by accident", good: false },
];

function Check({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <li className="flex items-start gap-2 text-sm">
      {ok ? (
        <CheckIcon className="mt-0.5 size-4 shrink-0 text-pass" aria-label="Passed" />
      ) : (
        <XIcon className="mt-0.5 size-4 shrink-0 text-fault" aria-label="Failed" />
      )}
      <span>{children}</span>
    </li>
  );
}

function ChecksBlock({
  attemptNo,
  validation,
  claimCheck,
}: {
  attemptNo: number;
  validation: Validate | null;
  claimCheck: ClaimCheck | null;
}) {
  const claimTarget = useEvidenceTarget(evidenceRefs.claimCheck(attemptNo));
  if (!validation && !claimCheck) return null;
  return (
    <div className="grid gap-6 md:grid-cols-2">
      {validation && (
        <div className="flex flex-col gap-2">
          <SubHeading>Validation {validation.ok ? "passed" : "failed"}</SubHeading>
          <ul className="flex flex-col gap-1.5">
            {PRECHECKS.map(({ key, label }) => (
              <Check key={key} ok={validation.prechecks[key]}>
                {label}
              </Check>
            ))}
            {validation.errors.map((message, index) => (
              <Check key={`error-${index}`} ok={false}>
                <Mono className="break-all">{message}</Mono>
              </Check>
            ))}
          </ul>
        </div>
      )}
      {claimCheck && (
        <div id={claimTarget.id} className={cn("flex flex-col gap-2", claimTarget.className)}>
          <SubHeading>
            Claim check {claimCheck.passed ? "passed" : "failed"}
            <span className="font-normal"> · {claimCheck.model}</span>
          </SubHeading>
          <ul className="flex flex-col gap-1.5">
            {CLAIM_CHECKS.map(({ key, label, good }) => (
              <Check key={key} ok={(claimCheck[key] === true) === good}>
                {label}
              </Check>
            ))}
          </ul>
          <p className="max-w-[75ch] text-sm text-muted-foreground">{claimCheck.reason}</p>
        </div>
      )}
    </div>
  );
}

function stepColor(step: StepResult): string {
  if (step.status === "passed") return "bg-pass/80";
  if (step.status === "skipped") return "bg-graticule";
  return "bg-fault";
}

function StepCell({
  attemptNo,
  run,
  step,
  selected,
  onSelect,
}: {
  attemptNo: number;
  run: TargetRun;
  step: StepResult;
  selected: boolean;
  onSelect: () => void;
}) {
  const target = useEvidenceTarget(evidenceRefs.step(attemptNo, run.target, run.run_no, step.index));
  const title = [
    `${step.index}. ${step.name}`,
    step.is_oracle ? "oracle step" : null,
    `${step.status} · ${formatDuration(step.duration_ms)}`,
    ...step.failed_assertions,
  ]
    .filter(Boolean)
    .join("\n");
  return (
    <button
      type="button"
      id={target.id}
      title={title}
      aria-label={`Step ${step.index} ${step.name}: ${step.status}`}
      aria-pressed={selected}
      onClick={onSelect}
      className={cn(
        "h-7 min-w-5 flex-1 rounded-[3px] transition-transform duration-100 hover:scale-y-110",
        stepColor(step),
        step.is_oracle && "ring-2 ring-readout/80 ring-offset-1 ring-offset-chassis",
        selected && "outline-2 outline-offset-2 outline-hold outline-solid",
        target.className,
      )}
    />
  );
}

function runLabel(run: TargetRun, runs: TargetRun[]): string {
  if (run.target === "vulnerable") return `RED · run ${run.run_no}`;
  const first = runs.find((other) => other.target === "secure");
  return `${first === run ? "GREEN" : "STABLE"} · run ${run.run_no}`;
}

function Lane({
  title,
  runs,
  allRuns,
  attemptNo,
  selected,
  onSelect,
}: {
  title: string;
  runs: TargetRun[];
  allRuns: TargetRun[];
  attemptNo: number;
  selected: SelectedStep | null;
  onSelect: (step: SelectedStep) => void;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <SubHeading>{title}</SubHeading>
      {runs.length === 0 ? (
        <p className="text-sm text-muted-foreground">Not run.</p>
      ) : (
        runs.map((run) => (
          <div key={`${run.target}-${run.run_no}`} className="flex flex-col gap-1.5">
            <span className="flex items-center justify-between text-xs text-muted-foreground">
              <span>{runLabel(run, allRuns)}</span>
              <span className={run.status === "passed" ? "text-pass" : "text-fault"}>{run.status}</span>
            </span>
            <div className="flex gap-1">
              {run.steps.map((step) => (
                <StepCell
                  key={step.index}
                  attemptNo={attemptNo}
                  run={run}
                  step={step}
                  selected={
                    selected?.target === run.target &&
                    selected.runNo === run.run_no &&
                    selected.index === step.index
                  }
                  onSelect={() => onSelect({ target: run.target, runNo: run.run_no, index: step.index })}
                />
              ))}
            </div>
          </div>
        ))
      )}
    </div>
  );
}

function prettyBody(body: string | null): string {
  if (body === null || body === "") return "(none)";
  try {
    return JSON.stringify(JSON.parse(body), null, 2);
  } catch {
    return body;
  }
}

function BodyPanel({ label, text }: { label: string; text: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="flex items-center justify-between text-xs text-muted-foreground">
        {label}
        <CopyButton text={text} label={`Copy ${label.toLowerCase()}`} />
      </span>
      <pre className="max-h-72 overflow-auto rounded-md border border-border bg-bench p-3 font-mono text-xs break-all whitespace-pre-wrap">
        {text}
      </pre>
    </div>
  );
}

function ExchangeItem({
  attemptNo,
  exchange,
  open,
  highlighted,
  onToggle,
}: {
  attemptNo: number;
  exchange: Exchange;
  open: boolean;
  highlighted: boolean;
  onToggle: (open: boolean) => void;
}) {
  const target = useEvidenceTarget(evidenceRefs.exchange(attemptNo, exchange.seq));
  const headers = Object.entries(exchange.request_headers)
    .map(([name, value]) => `${name}: ${value}`)
    .join("\n");
  const ok = exchange.status !== null && exchange.status < 400;
  return (
    <li>
      <details
        id={target.id}
        open={open}
        onToggle={(event) => onToggle(event.currentTarget.open)}
        className={cn(
          "rounded-md border bg-bench/40",
          highlighted ? "border-hold/60" : "border-border",
          target.className,
        )}
      >
        <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 font-mono text-xs">
          <span className="text-muted-foreground">#{exchange.seq}</span>
          <span className={exchange.target === "vulnerable" ? "text-fault" : "text-pass"}>{exchange.target}</span>
          <span className="min-w-0 break-all">
            <span className="text-hold">{exchange.method}</span> {exchange.path}
          </span>
          <span className={cn("tabular", ok ? "text-pass" : "text-caution")}>{exchange.status ?? "no response"}</span>
          <span className="tabular text-muted-foreground">{formatDuration(exchange.ms)}</span>
        </summary>
        <div className="flex flex-col gap-3 border-t border-border p-3">
          {headers && <BodyPanel label="Request headers" text={headers} />}
          <div className="grid gap-3 lg:grid-cols-2">
            <BodyPanel label="Request body" text={prettyBody(exchange.request_body)} />
            <BodyPanel label="Response body" text={prettyBody(exchange.response_body)} />
          </div>
        </div>
      </details>
    </li>
  );
}

function ResultView({ attemptNo, data }: { attemptNo: number; data: AttemptData }) {
  const [selected, setSelected] = useState<SelectedStep | null>(null);
  const [openSeqs, setOpenSeqs] = useState<Set<number>>(new Set());
  const runs = data.calibrate?.runs ?? [];
  const selectedRun = selected
    ? runs.find((run) => run.target === selected.target && run.run_no === selected.runNo)
    : undefined;
  const selectedStep = selectedRun?.steps.find((step) => step.index === selected?.index);
  const runSeqs = new Set(selectedRun?.exchange_seqs ?? []);

  const selectStep = (step: SelectedStep) => {
    setSelected(step);
    const run = runs.find((candidate) => candidate.target === step.target && candidate.run_no === step.runNo);
    if (run) setOpenSeqs(new Set(run.exchange_seqs));
  };

  const toggle = (seq: number, open: boolean) =>
    setOpenSeqs((current) => {
      if (current.has(seq) === open) return current;
      const next = new Set(current);
      if (open) next.add(seq);
      else next.delete(seq);
      return next;
    });

  return (
    <div className="flex flex-col gap-8">
      <ChecksBlock attemptNo={attemptNo} validation={data.validation} claimCheck={data.claim_check} />
      {data.calibrate && (
        <div className="flex flex-col gap-3">
          <SubHeading>Calibration</SubHeading>
          <CalibrationTrace runs={runs} stoppedAt={data.calibrate.stopped_at} />
        </div>
      )}
      {runs.length > 0 && (
        <div className="flex flex-col gap-4">
          <div className="grid gap-6 md:grid-cols-2">
            <Lane
              title="Vulnerable VAmPI"
              runs={runs.filter((run) => run.target === "vulnerable")}
              allRuns={runs}
              attemptNo={attemptNo}
              selected={selected}
              onSelect={selectStep}
            />
            <Lane
              title="Secure VAmPI"
              runs={runs.filter((run) => run.target === "secure")}
              allRuns={runs}
              attemptNo={attemptNo}
              selected={selected}
              onSelect={selectStep}
            />
          </div>
          <p className="text-xs text-muted-foreground">
            Each cell is a step. Ringed cells are oracle steps. Pick a cell to open its run&apos;s requests.
          </p>
          {selectedStep && (
            <div className="rounded-md border border-border bg-bench/40 p-3 text-sm">
              <p>
                <span className="text-muted-foreground">Step {selectedStep.index}:</span> {selectedStep.name}
                {selectedStep.is_oracle && <span className="text-muted-foreground"> · oracle</span>}
                <span className={selectedStep.status === "passed" ? "text-pass" : "text-fault"}>
                  {" "}
                  · {selectedStep.status}
                </span>
              </p>
              {selectedStep.failed_assertions.length > 0 && (
                <ul className="mt-2 flex flex-col gap-1 font-mono text-xs text-fault">
                  {selectedStep.failed_assertions.map((assertion, index) => (
                    <li key={index} className="break-all">
                      {assertion}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
      {data.exchanges.length > 0 && (
        <div className="flex flex-col gap-2">
          <SubHeading>Requests ({data.exchanges.length})</SubHeading>
          <ol className="flex flex-col gap-1.5">
            {data.exchanges.map((exchange) => (
              <ExchangeItem
                key={exchange.seq}
                attemptNo={attemptNo}
                exchange={exchange}
                open={openSeqs.has(exchange.seq)}
                highlighted={runSeqs.has(exchange.seq)}
                onToggle={(open) => toggle(exchange.seq, open)}
              />
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

function SpecView({ attemptNo, data }: { attemptNo: number; data: AttemptData }) {
  const specTarget = useEvidenceTarget(evidenceRefs.spec(attemptNo));
  const calibrate = data.calibrate;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <SubHeading>ExploitSpec YAML</SubHeading>
        <CopyButton text={data.yaml} label="Copy spec YAML" />
      </div>
      <YamlBlock code={data.yaml} id={specTarget.id} className={specTarget.className} />
      {calibrate && (
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[10rem_1fr]">
          <dt className="text-muted-foreground">Command</dt>
          <dd>
            <Mono className="break-all">{calibrate.command.join(" ")}</Mono>
          </dd>
          <dt className="text-muted-foreground">ExploitSpec</dt>
          <dd>
            <Mono>{calibrate.exploitspec_version}</Mono>
          </dd>
          <dt className="text-muted-foreground">Exit code</dt>
          <dd>
            <Mono>{calibrate.exit_code}</Mono>
          </dd>
          <dt className="text-muted-foreground">Duration</dt>
          <dd className="tabular">{formatDuration(calibrate.duration_ms)}</dd>
        </dl>
      )}
    </div>
  );
}

export function AttemptDetail({
  reportId,
  attemptNo,
  tab,
  onTabChange,
}: {
  reportId: string;
  attemptNo: number;
  tab: InspectorTab;
  onTabChange: (tab: InspectorTab) => void;
}) {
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

  if (attempt.isPending) return <Skeleton className="h-48 w-full" />;
  if (attempt.error) return <p className="text-sm text-fault">{attempt.error.message}</p>;

  return (
    <div id={attemptTarget.id} className={cn("flex flex-col", attemptTarget.className)}>
      <SegmentTabs<InspectorTab>
        label={`Attempt ${attemptNo} views`}
        value={tab}
        onValueChange={onTabChange}
        tabs={[
          { value: "result", label: "Result", content: <ResultView attemptNo={attemptNo} data={attempt.data} /> },
          { value: "spec", label: "Spec", content: <SpecView attemptNo={attemptNo} data={attempt.data} /> },
        ]}
      />
    </div>
  );
}
