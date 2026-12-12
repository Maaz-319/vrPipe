"use client";

import Link from "next/link";

import { EvidenceLinks, useEvidenceTarget } from "@/components/report/evidence";
import { Field, NotReached, Section } from "@/components/report/report-cards";
import { StatusBadge } from "@/components/report/status-badge";
import { VerdictBadge } from "@/components/report/verdict-badge";
import { Badge } from "@/components/ui/badge";
import type { ReportDetail, Schemas } from "@/lib/api/client";
import { githubSource } from "@/lib/config";
import { evidenceRefs } from "@/lib/evidence";
import { SEVERITY_LABELS } from "@/lib/format";

type Summary = NonNullable<ReportDetail["summary"]>;
type Claim = Schemas["Claim"];
type CvssMetric = Schemas["CvssMetric"];
type CodeLocation = Schemas["CodeLocationDto"];

const SUMMARY_SECTIONS: { key: keyof Summary; title: string }[] = [
  { key: "what_was_reported", title: "What was reported" },
  { key: "what_was_tested", title: "What was tested" },
  { key: "how_it_was_reproduced", title: "How it was reproduced" },
  { key: "baseline_vs_candidate", title: "Baseline vs candidate" },
  { key: "duplicates_and_related", title: "Duplicates and related" },
  { key: "severity", title: "Severity" },
  { key: "responsible_code", title: "Responsible code" },
];

function ClaimItem({ claim }: { claim: Claim }) {
  return (
    <li
      className={`flex flex-col gap-1 rounded-md border-l-2 py-1 pl-3 ${
        claim.unsupported ? "border-amber-500 bg-amber-500/10" : "border-border"
      }`}
    >
      <span>
        {claim.unsupported && (
          <Badge variant="outline" className="mr-2 border-amber-500 text-amber-700 dark:text-amber-400">
            Unsupported
          </Badge>
        )}
        {claim.text}
      </span>
      <EvidenceLinks refs={claim.evidence_refs} />
    </li>
  );
}

export function SummaryCard({ summary }: { summary: ReportDetail["summary"] }) {
  return (
    <Section title="Summary">
      {summary ? (
        <div className="flex flex-col gap-4">
          <p className="text-base font-medium">{summary.headline}</p>
          {SUMMARY_SECTIONS.map(({ key, title }) => {
            const claims = summary[key];
            if (!Array.isArray(claims) || claims.length === 0) return null;
            return (
              <div key={key} className="flex flex-col gap-2">
                <h4 className="font-medium">{title}</h4>
                <ul className="flex flex-col gap-2">
                  {claims.map((claim, index) => (
                    <ClaimItem key={index} claim={claim} />
                  ))}
                </ul>
              </div>
            );
          })}
          <div className="flex flex-col gap-1">
            <h4 className="font-medium">Recommended next action</h4>
            <p>{summary.recommended_next_action}</p>
          </div>
          <p className="text-xs text-muted-foreground">Written by {summary.model}</p>
        </div>
      ) : (
        <NotReached />
      )}
    </Section>
  );
}

function MetricRow({ metric }: { metric: CvssMetric }) {
  const target = useEvidenceTarget(evidenceRefs.cvss(metric.metric));
  return (
    <tr id={target.id} className={target.className}>
      <td className="py-1 pr-4 font-mono">{metric.metric}</td>
      <td className="py-1 pr-4 font-mono">{metric.value}</td>
      <td className="py-1">{metric.why}</td>
    </tr>
  );
}

export function CvssCard({ cvss }: { cvss: ReportDetail["cvss"] }) {
  return (
    <Section title="Severity (CVSS 3.1)">
      {cvss ? (
        <dl className="flex flex-col gap-2">
          <Field label="Score">
            <span className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{cvss.base_score.toFixed(1)}</span>
              <Badge variant={cvss.rating === "high" || cvss.rating === "critical" ? "destructive" : "outline"}>
                {SEVERITY_LABELS[cvss.rating]}
              </Badge>
              <span className="text-muted-foreground">
                Claimed: {cvss.claimed_severity ?? "not stated"}
              </span>
            </span>
          </Field>
          <Field label="Vector">
            <code className="break-all">{cvss.vector}</code>
          </Field>
          <table className="mt-2 text-left">
            <thead className="text-muted-foreground">
              <tr>
                <th className="pr-4 font-normal">Metric</th>
                <th className="pr-4 font-normal">Value</th>
                <th className="font-normal">Why</th>
              </tr>
            </thead>
            <tbody className="align-top">
              {cvss.metrics.map((metric) => (
                <MetricRow key={metric.metric} metric={metric} />
              ))}
            </tbody>
          </table>
        </dl>
      ) : (
        <NotReached />
      )}
    </Section>
  );
}

function lineRange(location: CodeLocation): string {
  if (location.start_line === null) return "";
  if (location.end_line === null || location.end_line === location.start_line) {
    return ` (L${location.start_line})`;
  }
  return ` (L${location.start_line}-${location.end_line})`;
}

function codeUrl(location: CodeLocation): string | null {
  const source = githubSource();
  if (!source) return null;
  const path = location.file.split("/").map(encodeURIComponent).join("/");
  let url = `https://github.com/${source.repo}/blob/${encodeURIComponent(source.branch)}/${path}`;
  if (location.start_line !== null) {
    url += `#L${location.start_line}`;
    if (location.end_line !== null && location.end_line !== location.start_line) {
      url += `-L${location.end_line}`;
    }
  }
  return url;
}

function CodeLocationItem({ location }: { location: CodeLocation }) {
  const target = useEvidenceTarget(evidenceRefs.code(location.file, location.function));
  const url = codeUrl(location);
  const label = `${location.file}::${location.function}${lineRange(location)}`;
  return (
    <li id={target.id} className={`flex flex-col gap-1 ${target.className}`}>
      <span className="flex flex-wrap items-center gap-2">
        {url ? (
          <a href={url} target="_blank" rel="noreferrer" className="font-mono underline underline-offset-2">
            {label}
          </a>
        ) : (
          <span className="font-mono">{label}</span>
        )}
        <Badge variant="outline">{location.role}</Badge>
      </span>
      <span className="text-muted-foreground">{location.why}</span>
    </li>
  );
}

export function CodeLocationsCard({ locations }: { locations: ReportDetail["code_locations"] }) {
  const sorted = [...locations].sort((a, b) => a.rank - b.rank);
  return (
    <Section title="Responsible code">
      {sorted.length === 0 ? (
        <p className="text-muted-foreground">No code located.</p>
      ) : (
        <ol className="flex flex-col gap-3">
          {sorted.map((location) => (
            <CodeLocationItem key={`${location.file}#${location.function}`} location={location} />
          ))}
        </ol>
      )}
    </Section>
  );
}

function ReportLink({ reportId }: { reportId: string }) {
  return (
    <Link href={`/reports/${encodeURIComponent(reportId)}`} className="font-mono underline underline-offset-2">
      {reportId}
    </Link>
  );
}

function DuplicateItem({ match }: { match: Schemas["DuplicateDto"] }) {
  const target = useEvidenceTarget(evidenceRefs.dup(match.report_id));
  return (
    <li id={target.id} className={`flex flex-col gap-1 ${target.className}`}>
      <span className="flex flex-wrap items-center gap-2">
        <ReportLink reportId={match.report_id} />
        <Badge variant={match.confirmed ? "default" : "outline"}>
          {match.confirmed ? "confirmed duplicate" : "not confirmed"}
        </Badge>
        <span className="text-muted-foreground">
          {match.match_kind} · score {match.score.toFixed(2)}
        </span>
      </span>
      <span className="text-muted-foreground">{match.reason}</span>
    </li>
  );
}

function RelatedItem({ match }: { match: Schemas["RelatedDto"] }) {
  const target = useEvidenceTarget(evidenceRefs.related(match.report_id));
  return (
    <li id={target.id} className={`flex flex-wrap items-center gap-2 ${target.className}`}>
      <ReportLink reportId={match.report_id} />
      <StatusBadge status={match.status} />
      <VerdictBadge verdict={match.verdict} />
      <span className="text-muted-foreground">
        {match.match_kind} · score {match.score.toFixed(2)}
      </span>
    </li>
  );
}

function CoveredItem({ match }: { match: Schemas["CoveredDto"] }) {
  const target = useEvidenceTarget(evidenceRefs.covered(match.spec_id));
  return (
    <li id={target.id} className={`flex flex-wrap items-center gap-2 ${target.className}`}>
      <span className="font-mono">{match.spec_id}</span>
      <span className="text-muted-foreground">from</span>
      <ReportLink reportId={match.report_id} />
      <Badge variant={match.covered ? "default" : "outline"}>
        {match.covered ? "covers this report" : "doesn't cover it"}
      </Badge>
    </li>
  );
}

export function RelatedCard({
  duplicates,
  related,
  coveredBy,
}: {
  duplicates: ReportDetail["duplicates"];
  related: ReportDetail["related"];
  coveredBy: ReportDetail["covered_by"];
}) {
  const empty = duplicates.length === 0 && related.length === 0 && coveredBy.length === 0;
  return (
    <Section title="Duplicates and related">
      {empty ? (
        <p className="text-muted-foreground">No matching reports or saved specs.</p>
      ) : (
        <div className="flex flex-col gap-4">
          {duplicates.length > 0 && (
            <div className="flex flex-col gap-2">
              <h4 className="font-medium">Duplicate candidates</h4>
              <ul className="flex flex-col gap-2">
                {duplicates.map((match) => (
                  <DuplicateItem key={match.report_id} match={match} />
                ))}
              </ul>
            </div>
          )}
          {related.length > 0 && (
            <div className="flex flex-col gap-2">
              <h4 className="font-medium">Related reports</h4>
              <ul className="flex flex-col gap-2">
                {related.map((match) => (
                  <RelatedItem key={match.report_id} match={match} />
                ))}
              </ul>
            </div>
          )}
          {coveredBy.length > 0 && (
            <div className="flex flex-col gap-2">
              <h4 className="font-medium">Saved specs</h4>
              <ul className="flex flex-col gap-2">
                {coveredBy.map((match) => (
                  <CoveredItem key={match.spec_id} match={match} />
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Section>
  );
}
