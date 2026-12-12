import type { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { ConfusionMatrix } from "./confusion-matrix";
import { EXPERIMENT_LABELS, type ExperimentResult } from "./metrics";
import { MetricsChart } from "./metrics-chart";
import { MetricsTable } from "./metrics-table";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-sm font-medium">{title}</h3>
      {children}
    </section>
  );
}

export function ExperimentCard({ experiment }: { experiment: ExperimentResult }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{EXPERIMENT_LABELS[experiment.key] ?? experiment.key}</CardTitle>
        <CardDescription>
          <span className="font-mono">{experiment.key}</span> · {experiment.runs.length} run
          {experiment.runs.length === 1 ? "" : "s"}. Each number is the mean over the runs, with
          the min–max range and n.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        <Section title="Runs">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Run</TableHead>
                <TableHead className="text-right">Complete</TableHead>
                <TableHead className="text-right">Infra errors</TableHead>
                <TableHead className="text-right">Failed</TableHead>
                <TableHead>Ran by</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {experiment.runs.map((run) => (
                <TableRow key={run.run}>
                  <TableCell>{run.run}</TableCell>
                  <TableCell className="text-right">{run.complete}</TableCell>
                  <TableCell className="text-right">{run.infra_errors}</TableCell>
                  <TableCell className="text-right">{run.failed}</TableCell>
                  <TableCell>{run.ran_by.join(", ")}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
        <Section title="Main metrics">
          <MetricsChart metrics={experiment.metrics} />
        </Section>
        <div className="grid gap-6 lg:grid-cols-2">
          <Section title="All metrics">
            <MetricsTable metrics={experiment.metrics} />
          </Section>
          <Section title="Reports that don't need history">
            <p className="text-xs text-muted-foreground">
              Leaves out duplicate and covered reports, so the baseline compares fairly.
            </p>
            <MetricsTable metrics={experiment.subset_no_history} />
          </Section>
        </div>
        <Section title="Confusion matrix">
          <ConfusionMatrix confusion={experiment.confusion} />
        </Section>
      </CardContent>
    </Card>
  );
}
