"use client";

import Markdown, { type Components } from "react-markdown";

import { SegmentTabs } from "@/components/motion/segment-tabs";
import { Field, Mono, NotReached, ReportSection, SubHeading } from "@/components/report/section";
import type { ReportDetail } from "@/lib/api/client";
import { evidenceRefs } from "@/lib/evidence";
import { humanize } from "@/lib/format";
import { cn } from "@/lib/utils";

type Facts = NonNullable<ReportDetail["facts"]>;
type Screening = NonNullable<ReportDetail["screening"]>;

const INERT_MARKDOWN: Components = {
  a: ({ children }) => (
    <span className="underline decoration-dotted underline-offset-2">{children}</span>
  ),
  img: ({ alt }) => <span className="text-muted-foreground">[image: {alt ?? "no description"}]</span>,
};

const MARKDOWN_STYLES =
  "max-w-[75ch] text-[0.9375rem] leading-relaxed [&_code]:rounded [&_code]:bg-chassis [&_code]:px-1 [&_code]:font-mono [&_code]:text-[0.8125rem] [&_h1]:text-xl [&_h1]:font-semibold [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:font-semibold [&_li]:ml-5 [&_ol]:list-decimal [&_pre]:overflow-x-auto [&_pre]:rounded-md [&_pre]:border [&_pre]:border-border [&_pre]:bg-chassis [&_pre]:p-3 [&_pre_code]:bg-transparent [&_pre_code]:p-0 [&_ul]:list-disc [&>*+*]:mt-3";

function TextList({ items, ordered = false }: { items: string[]; ordered?: boolean }) {
  if (items.length === 0) return <span className="text-muted-foreground">None</span>;
  const Tag = ordered ? "ol" : "ul";
  return (
    <Tag className={cn("flex flex-col gap-1 pl-5", ordered ? "list-decimal" : "list-disc")}>
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </Tag>
  );
}

function OriginalReport({ filename, markdown }: { filename: string; markdown: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <SubHeading>
          Original report · <Mono>{filename}</Mono>
        </SubHeading>
      </div>
      <SegmentTabs
        label="Report view"
        tabs={[
          {
            value: "rendered",
            label: "Rendered",
            content: (
              <div className={MARKDOWN_STYLES}>
                <Markdown skipHtml components={INERT_MARKDOWN}>
                  {markdown}
                </Markdown>
              </div>
            ),
          },
          {
            value: "raw",
            label: "Raw",
            content: (
              <pre className="max-h-[40rem] overflow-auto rounded-md border border-border bg-chassis p-4 font-mono text-[0.8125rem] whitespace-pre-wrap">
                {markdown}
              </pre>
            ),
          },
        ]}
      />
      <p className="text-xs text-muted-foreground">Untrusted text from the reporter. Links are not clickable.</p>
    </div>
  );
}

function FactsList({ facts }: { facts: Facts }) {
  return (
    <dl className="flex flex-col divide-y divide-border">
      <Field label="Class" evidenceRef={evidenceRefs.fact("vuln_class")}>
        {humanize(facts.vuln_class)}
      </Field>
      <Field label="Endpoints" evidenceRef={evidenceRefs.fact("endpoints")}>
        {facts.endpoints.length === 0 ? (
          <span className="text-muted-foreground">None</span>
        ) : (
          <ul className="flex flex-col gap-1">
            {facts.endpoints.map((endpoint, index) => (
              <li key={index}>
                <Mono>
                  <span className="text-hold">{endpoint.method ?? "?"}</span> {endpoint.path}
                </Mono>
              </li>
            ))}
          </ul>
        )}
      </Field>
      <Field label="Required role" evidenceRef={evidenceRefs.fact("required_role")}>
        {humanize(facts.required_role)}
      </Field>
      <Field label="Preconditions" evidenceRef={evidenceRefs.fact("preconditions")}>
        <TextList items={facts.preconditions} />
      </Field>
      <Field label="Steps" evidenceRef={evidenceRefs.fact("steps")}>
        <TextList items={facts.steps} ordered />
      </Field>
      <Field label="Claimed impact" evidenceRef={evidenceRefs.fact("claimed_impact")}>
        {facts.claimed_impact}
      </Field>
      <Field label="Expected secure behavior" evidenceRef={evidenceRefs.fact("expected_secure_behavior")}>
        {facts.expected_secure_behavior}
      </Field>
      <Field label="Claimed severity" evidenceRef={evidenceRefs.fact("claimed_severity")}>
        {facts.claimed_severity ?? <span className="text-muted-foreground">Not stated</span>}
      </Field>
      {facts.version_referenced && (
        <Field label="Version referenced" evidenceRef={evidenceRefs.fact("version_referenced")}>
          <Mono>{facts.version_referenced}</Mono>
        </Field>
      )}
      <Field label="Distinct issues" evidenceRef={evidenceRefs.fact("distinct_vulnerabilities")}>
        <span className="tabular">{facts.distinct_vulnerabilities}</span>
      </Field>
    </dl>
  );
}

function ScreeningBlock({ screening }: { screening: Screening }) {
  const why = screening.out_of_scope_reason ?? screening.needs_info_reason;
  return (
    <dl className="flex flex-col divide-y divide-border">
      <Field label="Decision" evidenceRef={evidenceRefs.screening()}>
        <span className={screening.decision === "testable" ? "text-pass" : "text-caution"}>
          {humanize(screening.decision)}
        </span>
        {why && <span className="text-muted-foreground"> · {humanize(why)}</span>}
        <span className="text-muted-foreground"> · decided by {screening.decided_by === "rule" ? "a rule" : "the model"}</span>
      </Field>
      <Field label="Reason">{screening.reason}</Field>
      <Field label="Endpoint mapping">
        {screening.mappings.length === 0 ? (
          <span className="text-muted-foreground">No endpoints to map</span>
        ) : (
          <ul className="flex flex-col gap-1.5">
            {screening.mappings.map((mapping, index) => (
              <li key={index} className="flex flex-wrap items-center gap-x-2">
                <Mono>
                  {mapping.claimed_method ?? "?"} {mapping.claimed_path}
                </Mono>
                <span aria-hidden className="text-muted-foreground">→</span>
                {mapping.operation_id ? (
                  <Mono className="text-hold">{mapping.operation_id}</Mono>
                ) : (
                  <span className="text-caution">not in VAmPI</span>
                )}
                {mapping.operation_id && !mapping.method_matches && (
                  <span className="text-caution">method differs</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Field>
    </dl>
  );
}

export function ReportAndFactsSection({ report }: { report: ReportDetail }) {
  return (
    <ReportSection section="report" title="Report and extracted facts">
      <div className="grid gap-10 lg:grid-cols-2">
        <OriginalReport filename={report.filename} markdown={report.original_md} />
        <div className="flex min-w-0 flex-col gap-8">
          <div className="flex flex-col gap-2">
            <SubHeading>
              What the agent extracted
              {report.facts && <span className="font-normal"> · {report.facts.model}</span>}
            </SubHeading>
            {report.facts ? <FactsList facts={report.facts} /> : <NotReached />}
          </div>
          <div className="flex flex-col gap-2">
            <SubHeading>Screening</SubHeading>
            {report.screening ? <ScreeningBlock screening={report.screening} /> : <NotReached />}
          </div>
        </div>
      </div>
    </ReportSection>
  );
}
