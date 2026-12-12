"use client";

import { CheckIcon, CopyIcon, ExternalLinkIcon } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { EvidenceLink, EvidenceLinks, useEvidenceTarget } from "@/components/report/evidence";
import { Mono, NotReached, ReportSection, SubHeading } from "@/components/report/section";
import { StatusBadge } from "@/components/report/status-badge";
import { VerdictBadge } from "@/components/report/verdict-badge";
import { NumberTicker } from "@/components/ui/number-ticker";
import type { ReportDetail, Schemas } from "@/lib/api/client";
import { githubSource } from "@/lib/config";
import { evidenceRefs } from "@/lib/evidence";
import { SEVERITY_LABELS, SEVERITY_SIGNAL, SIGNAL_TEXT } from "@/lib/format";
import { cn } from "@/lib/utils";

type Summary = NonNullable<ReportDetail["summary"]>;
type Claim = Schemas["Claim"];
type Cvss = NonNullable<ReportDetail["cvss"]>;
type CvssMetric = Schemas["CvssMetric"];
type CodeLocation = Schemas["CodeLocationDto"];

const SUMMARY_GROUPS: { key: keyof Summary; title: string }[] = [
  { key: "what_was_reported", title: "What was reported" },
  { key: "what_was_tested", title: "What was tested" },
  { key: "how_it_was_reproduced", title: "How it was reproduced" },
  { key: "baseline_vs_candidate", title: "Baseline vs candidate" },
  { key: "duplicates_and_related", title: "Duplicates and related" },
  { key: "severity", title: "Severity" },
  { key: "responsible_code", title: "Responsible code" },
];

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      aria-label={label}
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        });
      }}
      className="inline-flex size-7 items-center justify-center rounded-md text-muted-foreground transition-colors duration-100 hover:bg-accent hover:text-foreground"
    >
      {copied ? <CheckIcon className="size-3.5 text-pass" /> : <CopyIcon className="size-3.5" />}
    </button>
  );
}

function ClaimItem({ claim }: { claim: Claim }) {
  return (
    <li
      className={cn(
        "flex max-w-[75ch] flex-col gap-1.5 border-l-2 py-0.5 pl-4",
        claim.unsupported ? "border-caution" : "border-border",
      )}
    >
      <span className="leading-relaxed">{claim.text}</span>
      {claim.unsupported && (
        <span className="text-xs text-caution">No evidence found for this claim</span>
      )}
      <EvidenceLinks refs={claim.evidence_refs} />
    </li>
  );
}

export function SummarySection({ summary }: { summary: Summary }) {
  return (
    <ReportSection section="summary" title="Summary" aside={<span>Written by {summary.model}</span>}>
      <div className="flex flex-col gap-7">
        <p className="max-w-[75ch] text-xl leading-snug">{summary.headline}</p>
        {SUMMARY_GROUPS.map(({ key, title }) => {
          const claims = summary[key];
          if (!Array.isArray(claims) || claims.length === 0) return null;
          return (
            <div key={key} className="flex flex-col gap-3">
              <SubHeading>{title}</SubHeading>
              <ul className="flex flex-col gap-3">
                {claims.map((claim, index) => (
                  <ClaimItem key={index} claim={claim} />
                ))}
              </ul>
            </div>
          );
        })}
        <div className="flex max-w-[75ch] flex-col gap-2 rounded-md border border-border bg-chassis p-4">
          <SubHeading>Recommended next action</SubHeading>
          <p className="text-lg leading-snug">{summary.recommended_next_action}</p>
        </div>
      </div>
    </ReportSection>
  );
}

const METRIC_NAMES: Record<CvssMetric["metric"], string> = {
  AV: "Attack vector",
  AC: "Attack complexity",
  PR: "Privileges required",
  UI: "User interaction",
  S: "Scope",
  C: "Confidentiality",
  I: "Integrity",
  A: "Availability",
};

const METRIC_LEVELS: Record<CvssMetric["metric"], Record<string, number>> = {
  AV: { N: 4, A: 3, L: 2, P: 1 },
  AC: { L: 4, H: 2 },
  PR: { N: 4, L: 3, H: 2 },
  UI: { N: 4, R: 2 },
  S: { C: 4, U: 2 },
  C: { H: 4, L: 2, N: 0 },
  I: { H: 4, L: 2, N: 0 },
  A: { H: 4, L: 2, N: 0 },
};

function levelColor(level: number): string {
  if (level >= 4) return "bg-fault";
  if (level === 3) return "bg-caution";
  if (level >= 1) return "bg-scale";
  return "bg-graticule";
}

function MetricCell({
  metric,
  selected,
  onSelect,
}: {
  metric: CvssMetric;
  selected: boolean;
  onSelect: () => void;
}) {
  const target = useEvidenceTarget(evidenceRefs.cvss(metric.metric));
  const level = METRIC_LEVELS[metric.metric][metric.value] ?? 0;
  return (
    <button
      type="button"
      id={target.id}
      title={`${METRIC_NAMES[metric.metric]}: ${metric.why}`}
      aria-pressed={selected}
      onClick={onSelect}
      className={cn(
        "flex flex-col gap-2 rounded-md border p-2 text-left transition-colors duration-100 hover:bg-accent",
        selected ? "border-hold" : "border-border",
        target.className,
      )}
    >
      <Mono className="text-xs">
        <span className="text-muted-foreground">{metric.metric}:</span>
        {metric.value}
      </Mono>
      <span aria-hidden className="flex gap-0.5">
        {[1, 2, 3, 4].map((tick) => (
          <span
            key={tick}
            className={cn("h-1.5 flex-1 rounded-full", tick <= level ? levelColor(level) : "bg-graticule")}
          />
        ))}
      </span>
    </button>
  );
}

function ScoreDial({ cvss }: { cvss: Cvss }) {
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const arc = circumference * 0.75;
  const filled = arc * Math.min(1, Math.max(0, cvss.base_score / 10));
  const signal = SEVERITY_SIGNAL[cvss.rating];
  return (
    <div className="relative size-32 shrink-0">
      <svg viewBox="0 0 100 100" className="size-full -rotate-[225deg]" aria-hidden>
        <circle
          cx="50"
          cy="50"
          r={radius}
          fill="none"
          strokeWidth="6"
          strokeLinecap="round"
          className="stroke-graticule"
          strokeDasharray={`${arc} ${circumference}`}
        />
        <circle
          cx="50"
          cy="50"
          r={radius}
          fill="none"
          strokeWidth="6"
          strokeLinecap="round"
          className={cn("transition-[stroke-dasharray] duration-700 ease-out", {
            "stroke-fault": signal === "fault",
            "stroke-caution": signal === "caution",
            "stroke-scale": signal === "scale",
          })}
          strokeDasharray={`${filled} ${circumference}`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <NumberTicker
          value={cvss.base_score}
          decimalPlaces={1}
          className="text-[2.4rem] leading-none font-semibold tracking-tight text-foreground dark:text-foreground"
        />
        <span className={cn("text-sm", SIGNAL_TEXT[signal])}>{SEVERITY_LABELS[cvss.rating]}</span>
      </div>
    </div>
  );
}

export function SeveritySection({ cvss, claimedVector }: { cvss: Cvss; claimedVector: string | null }) {
  const [selected, setSelected] = useState<CvssMetric["metric"] | null>(null);
  const pinned = cvss.metrics.find((metric) => metric.metric === selected);
  return (
    <ReportSection section="severity" title="Severity" aside="CVSS 3.1">
      <div className="flex flex-col gap-6 md:flex-row md:items-start">
        <ScoreDial cvss={cvss} />
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <div className="grid grid-cols-4 gap-2 lg:grid-cols-8">
            {cvss.metrics.map((metric) => (
              <MetricCell
                key={metric.metric}
                metric={metric}
                selected={metric.metric === selected}
                onSelect={() => setSelected(metric.metric === selected ? null : metric.metric)}
              />
            ))}
          </div>
          <p className="min-h-10 max-w-[75ch] text-sm" aria-live="polite">
            {pinned ? (
              <>
                <span className="font-medium">{METRIC_NAMES[pinned.metric]}.</span> {pinned.why}
              </>
            ) : (
              <span className="text-muted-foreground">Pick a metric to see why it was chosen.</span>
            )}
          </p>
          <div className="flex items-center gap-1">
            <Mono className="break-all text-muted-foreground">{cvss.vector}</Mono>
            <CopyButton text={cvss.vector} label="Copy CVSS vector" />
          </div>
          <div className="flex flex-col gap-1 border-t border-border pt-3 text-sm">
            <span>
              <span className="text-muted-foreground">Claimed by the reporter: </span>
              {cvss.claimed_severity ?? "not stated"}
              {claimedVector && (
                <>
                  {" · "}
                  <Mono>{claimedVector}</Mono>
                </>
              )}
            </span>
            <span className="text-xs text-muted-foreground">Claimed, not used for the score.</span>
          </div>
        </div>
      </div>
    </ReportSection>
  );
}

function lineRange(location: CodeLocation): string | null {
  if (location.start_line === null) return null;
  if (location.end_line === null || location.end_line === location.start_line) return `L${location.start_line}`;
  return `L${location.start_line}-${location.end_line}`;
}

function codeUrl(location: CodeLocation): string | null {
  const source = githubSource();
  if (!source) return null;
  const path = location.file.split("/").map(encodeURIComponent).join("/");
  let url = `https://github.com/${source.repo}/blob/${encodeURIComponent(source.branch)}/${path}`;
  if (location.start_line !== null) {
    url += `#L${location.start_line}`;
    if (location.end_line !== null && location.end_line !== location.start_line) url += `-L${location.end_line}`;
  }
  return url;
}

function CodeLocationItem({ location, top }: { location: CodeLocation; top: boolean }) {
  const target = useEvidenceTarget(evidenceRefs.code(location.file, location.function));
  const url = codeUrl(location);
  const lines = lineRange(location);
  const label = (
    <Mono className={cn(top && "text-[0.9375rem]")}>
      {location.file}
      <span className="text-muted-foreground"> : </span>
      {location.function}
      {lines && <span className="text-muted-foreground"> {lines}</span>}
    </Mono>
  );
  return (
    <li id={target.id} className={cn("flex gap-4 py-3", target.className)}>
      <span className={cn("tabular w-6 shrink-0 text-muted-foreground", top && "text-foreground")}>
        {location.rank}
      </span>
      <div className="flex min-w-0 flex-col gap-1">
        <span className="flex flex-wrap items-center gap-2">
          {url ? (
            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 break-all text-hold hover:underline"
            >
              {label}
              <ExternalLinkIcon className="size-3.5 shrink-0" />
            </a>
          ) : (
            label
          )}
          <span className="rounded-full border border-border px-2 text-xs text-muted-foreground">
            {location.role}
          </span>
        </span>
        <span className={cn("max-w-[75ch] text-sm", top ? "text-foreground" : "text-muted-foreground")}>
          {location.why}
        </span>
      </div>
    </li>
  );
}

export function CodeSection({ locations }: { locations: CodeLocation[] }) {
  const sorted = [...locations].sort((a, b) => a.rank - b.rank);
  return (
    <ReportSection section="code" title="Responsible code">
      <ol className="flex flex-col divide-y divide-border">
        {sorted.map((location, index) => (
          <CodeLocationItem
            key={`${location.file}#${location.function}`}
            location={location}
            top={index === 0}
          />
        ))}
      </ol>
    </ReportSection>
  );
}

function ReportLink({ reportId }: { reportId: string }) {
  return (
    <Link href={`/reports/${encodeURIComponent(reportId)}`} className="font-mono text-[0.8125rem] text-hold hover:underline">
      {reportId}
    </Link>
  );
}

function ScoreMeter({ score }: { score: number }) {
  const percent = Math.round(Math.min(1, Math.max(0, score)) * 100);
  return (
    <span className="inline-flex items-center gap-2 text-xs text-muted-foreground" title={`Similarity ${score.toFixed(2)}`}>
      <span className="relative h-1 w-14 overflow-hidden rounded-full bg-graticule">
        <span className="absolute inset-y-0 left-0 rounded-full bg-hold" style={{ width: `${percent}%` }} />
      </span>
      <span className="tabular">{score.toFixed(2)}</span>
    </span>
  );
}

function DuplicateItem({ match }: { match: Schemas["DuplicateDto"] }) {
  const target = useEvidenceTarget(evidenceRefs.dup(match.report_id));
  return (
    <li id={target.id} className={cn("flex flex-col gap-1 py-2.5", target.className)}>
      <span className="flex flex-wrap items-center gap-3">
        <ReportLink reportId={match.report_id} />
        <ScoreMeter score={match.score} />
        <span className="text-xs text-muted-foreground">{match.match_kind} match</span>
      </span>
      <span className="max-w-[75ch] text-sm text-muted-foreground">{match.reason}</span>
    </li>
  );
}

function RelatedItem({ match }: { match: Schemas["RelatedDto"] }) {
  const target = useEvidenceTarget(evidenceRefs.related(match.report_id));
  return (
    <li id={target.id} className={cn("flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5", target.className)}>
      <ReportLink reportId={match.report_id} />
      <ScoreMeter score={match.score} />
      <span className="text-xs text-muted-foreground">{match.match_kind} match</span>
      <StatusBadge status={match.status} />
      <VerdictBadge verdict={match.verdict} />
    </li>
  );
}

function CoveredItem({ match }: { match: Schemas["CoveredDto"] }) {
  const target = useEvidenceTarget(evidenceRefs.covered(match.spec_id));
  return (
    <li id={target.id} className={cn("flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5", target.className)}>
      <Mono>{match.spec_id}</Mono>
      <span className="text-sm text-muted-foreground">from</span>
      <ReportLink reportId={match.report_id} />
      <span className={cn("text-sm", match.covered ? "text-hold" : "text-muted-foreground")}>
        {match.covered ? "covers this report" : "doesn't cover it"}
      </span>
      <EvidenceLink evidenceRef={match.run_ref} />
    </li>
  );
}

function MatchGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <SubHeading>{title}</SubHeading>
      <ul className="flex flex-col divide-y divide-border">{children}</ul>
    </div>
  );
}

export function MatchesSection({
  duplicates,
  related,
  coveredBy,
}: {
  duplicates: ReportDetail["duplicates"];
  related: ReportDetail["related"];
  coveredBy: ReportDetail["covered_by"];
}) {
  const confirmed = duplicates.filter((match) => match.confirmed);
  const dismissed = duplicates.filter((match) => !match.confirmed);
  const empty = duplicates.length === 0 && related.length === 0 && coveredBy.length === 0;
  return (
    <ReportSection section="matches" title="Matches">
      {empty ? (
        <NotReached>No earlier reports or saved specs matched.</NotReached>
      ) : (
        <div className="flex flex-col gap-6">
          {confirmed.length > 0 && (
            <MatchGroup title="Duplicate of">
              {confirmed.map((match) => (
                <DuplicateItem key={match.report_id} match={match} />
              ))}
            </MatchGroup>
          )}
          {coveredBy.length > 0 && (
            <MatchGroup title="Already covered by">
              {coveredBy.map((match) => (
                <CoveredItem key={match.spec_id} match={match} />
              ))}
            </MatchGroup>
          )}
          {related.length > 0 && (
            <MatchGroup title="Related reports">
              {related.map((match) => (
                <RelatedItem key={match.report_id} match={match} />
              ))}
            </MatchGroup>
          )}
          {dismissed.length > 0 && (
            <details className="group">
              <summary className="cursor-pointer text-sm text-muted-foreground hover:text-foreground">
                {dismissed.length} candidate{dismissed.length === 1 ? "" : "s"} checked and dismissed
              </summary>
              <ul className="mt-1 flex flex-col divide-y divide-border">
                {dismissed.map((match) => (
                  <DuplicateItem key={match.report_id} match={match} />
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </ReportSection>
  );
}
