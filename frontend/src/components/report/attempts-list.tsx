"use client";

import { CheckIcon, XIcon } from "lucide-react";

import { AttemptDetail, type InspectorTab } from "@/components/report/attempt-detail";
import type { ReportDetail } from "@/lib/api/client";
import { OUTCOME_LABELS, OUTCOME_SIGNAL, SIGNAL_BORDER, SIGNAL_TEXT } from "@/lib/format";
import { cn } from "@/lib/utils";

type Repro = NonNullable<ReportDetail["repro"]>;

const REPRO_OUTCOME: Record<Repro["outcome"], { label: string; className: string }> = {
  red: { label: "Reproduced on vulnerable VAmPI", className: "text-fault" },
  not_vulnerable: { label: "Not vulnerable", className: "text-pass" },
  inconclusive: { label: "Inconclusive", className: "text-caution" },
};

const MAX_ATTEMPTS = 3;

function OutcomeLine({ repro }: { repro: Repro }) {
  const outcome = REPRO_OUTCOME[repro.outcome];
  return (
    <div className="flex flex-col gap-1">
      <p className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <span className={cn("text-lg font-medium", outcome.className)}>{outcome.label}</span>
        <span className="tabular text-sm text-muted-foreground">
          {repro.attempts_used} of {MAX_ATTEMPTS} attempts used
        </span>
        {repro.fixed_in_candidate !== null && (
          <span className={cn("text-sm", repro.fixed_in_candidate ? "text-pass" : "text-caution")}>
            {repro.fixed_in_candidate ? "Fixed in the secure build" : "Not fixed in the secure build"}
          </span>
        )}
      </p>
      {repro.last_error && <p className="text-sm text-caution">{repro.last_error}</p>}
    </div>
  );
}

export function ReproductionPanel({
  reportId,
  attempts,
  repro,
  selected,
  onSelect,
  tab,
  onTabChange,
}: {
  reportId: string;
  attempts: ReportDetail["attempts"];
  repro: ReportDetail["repro"];
  selected: number | null;
  onSelect: (attemptNo: number) => void;
  tab: InspectorTab;
  onTabChange: (tab: InspectorTab) => void;
}) {
  const fallback = repro?.final_attempt_no ?? attempts.at(-1)?.attempt_no ?? null;
  const current = selected ?? fallback;

  return (
    <div className="flex flex-col gap-6">
      {repro && <OutcomeLine repro={repro} />}
      {attempts.length === 0 ? (
        <p className="text-sm text-muted-foreground">No attempts yet.</p>
      ) : (
        <>
          <div role="tablist" aria-label="Attempts" className="flex flex-wrap gap-2">
            {attempts.map((attempt) => {
              const signal = OUTCOME_SIGNAL[attempt.outcome];
              const active = attempt.attempt_no === current;
              return (
                <button
                  key={attempt.attempt_no}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => onSelect(attempt.attempt_no)}
                  className={cn(
                    "inline-flex h-9 items-center gap-2 rounded-full border px-3.5 text-sm transition-colors duration-100",
                    active ? cn(SIGNAL_BORDER[signal], "bg-chassis-raised") : "border-border hover:bg-accent",
                  )}
                >
                  <span className="font-mono">A{attempt.attempt_no}</span>
                  <span className={SIGNAL_TEXT[signal]}>{OUTCOME_LABELS[attempt.outcome]}</span>
                  {attempt.claim_check_passed !== null &&
                    (attempt.claim_check_passed ? (
                      <CheckIcon className="size-3.5 text-pass" aria-label="Claim check passed" />
                    ) : (
                      <XIcon className="size-3.5 text-fault" aria-label="Claim check failed" />
                    ))}
                </button>
              );
            })}
          </div>
          {current !== null && (
            <div className="rounded-md border border-border bg-chassis p-4 sm:p-5">
              <AttemptDetail
                key={current}
                reportId={reportId}
                attemptNo={current}
                tab={tab}
                onTabChange={onTabChange}
              />
            </div>
          )}
        </>
      )}
    </div>
  );
}
