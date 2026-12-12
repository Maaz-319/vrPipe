"use client";

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { CopyButton } from "@/components/report/analysis-cards";
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api/client";
import { formatDate } from "@/lib/format";
import { ApiError, problemMessage, unwrap } from "@/lib/problem";

import { AllMetrics } from "./all-metrics";
import { ConfusionSection } from "./confusion-matrix";
import type { LatestEval } from "./metrics";
import { PairedTable } from "./paired-table";
import { RunDetails } from "./run-details";
import { Scoreboard } from "./scoreboard";

const EXPORT_COMMAND =
  "PYTHONPATH=backend:evals uv run --project backend python evals/export_results.py";

function EvalSection({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 border-t border-border pt-6">
      <div className="flex flex-col gap-1">
        <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
        {description && <p className="max-w-[75ch] text-sm text-muted-foreground">{description}</p>}
      </div>
      {children}
    </section>
  );
}

function Header({ latest }: { latest?: LatestEval }) {
  return (
    <header className="flex flex-col gap-2">
      <h1 className="text-[1.9375rem] leading-tight font-semibold tracking-tight">Evaluation</h1>
      {latest ? (
        <p className="flex flex-wrap gap-x-2 text-sm text-muted-foreground">
          <span className="font-mono text-foreground">{latest.dataset.name}</span>
          <span aria-hidden>·</span>
          <span className="tabular">{latest.dataset.n} reports</span>
          <span aria-hidden>·</span>
          <span>
            version <span className="font-mono">{latest.eval_version}</span>
          </span>
          <span aria-hidden>·</span>
          <span>exported {formatDate(latest.generated_at)}</span>
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">How well vrPipe works, measured on a labelled set of reports.</p>
      )}
    </header>
  );
}

function EmptyState() {
  return (
    <div className="graticule flex flex-col gap-4 rounded-lg border border-dashed border-border p-8">
      <div className="flex flex-col gap-1">
        <h2 className="text-xl font-semibold">No eval results yet</h2>
        <p className="text-sm text-muted-foreground">Run the experiments, then export them from the repo root:</p>
      </div>
      <div className="flex items-start gap-2 rounded-md border border-border bg-chassis p-3">
        <pre className="min-w-0 flex-1 overflow-x-auto font-mono text-xs">{EXPORT_COMMAND}</pre>
        <CopyButton text={EXPORT_COMMAND} label="Copy export command" />
      </div>
    </div>
  );
}

export function EvalPage() {
  const latest = useQuery({
    queryKey: ["eval", "latest"],
    queryFn: async () => unwrap(await api().GET("/api/eval/latest")),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
  const data = latest.data;

  return (
    <div className="flex flex-col gap-10">
      <Header latest={data} />
      {latest.isPending && (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-80 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      )}
      {latest.isError &&
        (latest.error instanceof ApiError && latest.error.status === 404 ? (
          <EmptyState />
        ) : (
          <Alert variant="destructive">
            <AlertTitle>Couldn&apos;t load the eval results</AlertTitle>
            <AlertDescription>{problemMessage(latest.error)}</AlertDescription>
            <AlertAction>
              <Button size="sm" variant="outline" onClick={() => void latest.refetch()}>
                Try again
              </Button>
            </AlertAction>
          </Alert>
        ))}
      {data && (
        <>
          {data.outdated_versions.length > 0 && (
            <p className="-mt-6 rounded-md border border-caution/40 bg-caution/5 px-4 py-2.5 text-sm">
              <span className="text-caution">
                Showing version <span className="font-mono">{data.eval_version}</span>.
              </span>{" "}
              Runs from {data.outdated_versions.length} older version
              {data.outdated_versions.length === 1 ? " are" : "s are"} left out.
            </p>
          )}
          {data.experiments.length === 0 ? (
            <p className="text-sm text-muted-foreground">No experiments in this export.</p>
          ) : (
            <>
              <Scoreboard experiments={data.experiments} />
              <EvalSection
                title="All metrics"
                description="Mean over runs, with the min to max range and the number of runs."
              >
                <AllMetrics experiments={data.experiments} />
              </EvalSection>
              <EvalSection
                title="Confusion matrix"
                description="Expected verdict by row, predicted by column, summed over runs. Ringed cells are false confirms."
              >
                <ConfusionSection experiments={data.experiments} />
              </EvalSection>
            </>
          )}
          {data.paired.length > 0 && (
            <EvalSection title="Per report" description="The verdict of every run next to the expected one.">
              <PairedTable rows={data.paired} experiments={data.experiments.map((experiment) => experiment.key)} />
            </EvalSection>
          )}
          <EvalSection title="Run details">
            <RunDetails latest={data} />
          </EvalSection>
        </>
      )}
    </div>
  );
}
