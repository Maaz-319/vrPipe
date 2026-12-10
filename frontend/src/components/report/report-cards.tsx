import type { ReactNode } from "react";
import Markdown from "react-markdown";

import { VerdictBadge } from "@/components/report/verdict-badge";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ReportDetail } from "@/lib/api/client";
import { CONFIDENCE_LABELS } from "@/lib/format";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">{children}</CardContent>
    </Card>
  );
}

function NotReached() {
  return <p className="text-muted-foreground">Not reached yet.</p>;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[12rem_1fr]">
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function List({ items }: { items: string[] }) {
  if (items.length === 0) return <span className="text-muted-foreground">None</span>;
  return (
    <ul className="list-disc pl-5">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  );
}

export function FactsCard({ facts }: { facts: ReportDetail["facts"] }) {
  return (
    <Section title="Extracted facts">
      {facts ? (
        <dl className="flex flex-col gap-2">
          <Field label="Title">{facts.title}</Field>
          <Field label="Class">{facts.vuln_class}</Field>
          <Field label="Endpoints">
            <List items={facts.endpoints.map((e) => `${e.method ?? "?"} ${e.path}`)} />
          </Field>
          <Field label="Required role">{facts.required_role}</Field>
          <Field label="Preconditions">
            <List items={facts.preconditions} />
          </Field>
          <Field label="Steps">
            <List items={facts.steps} />
          </Field>
          <Field label="Claimed impact">{facts.claimed_impact}</Field>
          <Field label="Expected secure behavior">{facts.expected_secure_behavior}</Field>
          <Field label="Claimed severity">{facts.claimed_severity ?? "Not stated"}</Field>
        </dl>
      ) : (
        <NotReached />
      )}
    </Section>
  );
}

export function ScreeningCard({ screening }: { screening: ReportDetail["screening"] }) {
  return (
    <Section title="Screening">
      {screening ? (
        <dl className="flex flex-col gap-2">
          <Field label="Decision">
            <Badge variant={screening.decision === "testable" ? "default" : "outline"}>
              {screening.decision}
            </Badge>
          </Field>
          {(screening.out_of_scope_reason || screening.needs_info_reason) && (
            <Field label="Why">{screening.out_of_scope_reason ?? screening.needs_info_reason}</Field>
          )}
          <Field label="Reason">{screening.reason}</Field>
          <Field label="Endpoint mapping">
            <List
              items={screening.mappings.map(
                (m) =>
                  `${m.claimed_method ?? "?"} ${m.claimed_path} → ${m.operation_id ?? "no match"}${
                    m.method_matches ? "" : " (method differs)"
                  }`,
              )}
            />
          </Field>
          <Field label="Decided by">{screening.decided_by}</Field>
        </dl>
      ) : (
        <NotReached />
      )}
    </Section>
  );
}

export function VerdictCard({ verdict }: { verdict: ReportDetail["verdict_detail"] }) {
  return (
    <Section title="Verdict">
      {verdict ? (
        <dl className="flex flex-col gap-2">
          <Field label="Verdict">
            <span className="flex items-center gap-2">
              <VerdictBadge verdict={verdict.value} />
              <span className="text-muted-foreground">{CONFIDENCE_LABELS[verdict.confidence]}</span>
            </span>
          </Field>
          <Field label="Reason">{verdict.reason}</Field>
          <Field label="Rule">
            <code>{verdict.rule_id}</code>
          </Field>
        </dl>
      ) : (
        <NotReached />
      )}
    </Section>
  );
}

export function OriginalReportCard({ filename, markdown }: { filename: string; markdown: string }) {
  return (
    <Section title={`Original report · ${filename}`}>
      <div className="max-h-[32rem] overflow-y-auto rounded-md border p-4 [&_a]:underline [&_code]:font-mono [&_h1]:text-lg [&_h1]:font-semibold [&_h2]:font-semibold [&_h3]:font-semibold [&_li]:ml-5 [&_ol]:list-decimal [&_pre]:overflow-x-auto [&_pre]:rounded [&_pre]:bg-muted [&_pre]:p-2 [&_ul]:list-disc [&>*+*]:mt-3">
        <Markdown skipHtml>{markdown}</Markdown>
      </div>
    </Section>
  );
}
