"use client";

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api/client";
import { formatDate } from "@/lib/format";
import { ApiError, problemMessage, unwrap } from "@/lib/problem";

import { ExperimentCard } from "./experiment-card";
import type { LatestEval } from "./metrics";
import { PairedTable } from "./paired-table";

const EXPORT_COMMAND =
  "PYTHONPATH=backend:evals uv run --project backend python evals/export_results.py";

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-mono text-xs break-all">{children}</dd>
    </div>
  );
}

function Overview({ latest }: { latest: LatestEval }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Results for {latest.dataset.name}</CardTitle>
        <CardDescription>Exported {formatDate(latest.generated_at)}</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <Field label="Eval version">{latest.eval_version}</Field>
          <Field label="Reports">{latest.dataset.n}</Field>
          <Field label="Labels sha">{latest.dataset.labels_sha}</Field>
          {latest.env && (
            <>
              <Field label="ExploitSpec">{latest.env.exploitspec}</Field>
              <Field label="VAmPI commit">{latest.env.vampi_commit.slice(0, 12)}</Field>
              {Object.entries(latest.env.models).map(([tier, model]) => (
                <Field key={tier} label={`Model (${tier})`}>
                  {model}
                </Field>
              ))}
            </>
          )}
        </dl>
      </CardContent>
    </Card>
  );
}

function EmptyState() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>No eval results yet</CardTitle>
        <CardDescription>
          Run an experiment, then export the results from the repo root:
        </CardDescription>
      </CardHeader>
      <CardContent>
        <pre className="overflow-x-auto rounded-md bg-muted p-3 text-xs">{EXPORT_COMMAND}</pre>
      </CardContent>
    </Card>
  );
}

export function EvalPage() {
  const latest = useQuery({
    queryKey: ["eval", "latest"],
    queryFn: async () => unwrap(await api().GET("/api/eval/latest")),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">Eval</h1>
      {latest.isPending && (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-96 w-full" />
        </div>
      )}
      {latest.isError &&
        (latest.error instanceof ApiError && latest.error.status === 404 ? (
          <EmptyState />
        ) : (
          <Alert variant="destructive">
            <AlertTitle>Couldn&apos;t load the eval results</AlertTitle>
            <AlertDescription>{problemMessage(latest.error)}</AlertDescription>
          </Alert>
        ))}
      {latest.data && (
        <>
          {latest.data.outdated_versions.length > 0 && (
            <Alert>
              <AlertTitle>Older results are not shown</AlertTitle>
              <AlertDescription>
                Records from {latest.data.outdated_versions.join(", ")} were made with older code
                and are outdated. Only {latest.data.eval_version} is scored.
              </AlertDescription>
            </Alert>
          )}
          <Overview latest={latest.data} />
          {latest.data.experiments.length === 0 && (
            <p className="text-sm text-muted-foreground">No experiments in this export.</p>
          )}
          {latest.data.experiments.map((experiment) => (
            <ExperimentCard key={experiment.key} experiment={experiment} />
          ))}
          {latest.data.paired.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Per report</CardTitle>
                <CardDescription>
                  The verdict of every run next to the expected one. Green matches, red misses.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <PairedTable
                  rows={latest.data.paired}
                  experiments={latest.data.experiments.map((experiment) => experiment.key)}
                />
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
