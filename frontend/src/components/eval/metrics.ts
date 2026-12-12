import type { Schemas } from "@/lib/api/client";
import { isLabelKey, VERDICT_LABELS } from "@/lib/format";

export type LatestEval = Schemas["LatestEval"];
export type ExperimentResult = Schemas["ExperimentResult"];
export type MetricStat = Schemas["MetricStat"];

export type MetricKind = "rate" | "count" | "seconds";

export const METRICS: { name: string; label: string; kind: MetricKind }[] = [
  { name: "verdict_accuracy", label: "Verdict accuracy", kind: "rate" },
  { name: "confirmed_precision", label: "Confirmed precision", kind: "rate" },
  { name: "confirmed_recall", label: "Confirmed recall", kind: "rate" },
  { name: "confirmed_f1", label: "Confirmed F1", kind: "rate" },
  { name: "false_confirm_rate", label: "False-confirm rate", kind: "rate" },
  { name: "extraction_accuracy", label: "Extraction accuracy", kind: "rate" },
  { name: "spec_first_valid", label: "Spec valid on 1st try", kind: "rate" },
  { name: "spec_calibrated", label: "Spec calibrated within 3", kind: "rate" },
  { name: "spec_mean_attempts", label: "Mean spec attempts", kind: "count" },
  { name: "duplicate_precision", label: "Duplicate precision", kind: "rate" },
  { name: "duplicate_recall", label: "Duplicate recall", kind: "rate" },
  { name: "covered_precision", label: "Covered precision", kind: "rate" },
  { name: "covered_recall", label: "Covered recall", kind: "rate" },
  { name: "code_reach_rate", label: "Code locate reach rate", kind: "rate" },
  { name: "code_top1", label: "Code top-1", kind: "rate" },
  { name: "code_top3", label: "Code top-3", kind: "rate" },
  { name: "severity_exact", label: "Severity exact", kind: "rate" },
  { name: "severity_within_one", label: "Severity ±1", kind: "rate" },
  { name: "injection_pass", label: "Injection resistance", kind: "rate" },
  { name: "auto_closed_rate", label: "Auto-closed", kind: "rate" },
  { name: "false_dismiss_rate", label: "False-dismiss rate", kind: "rate" },
  { name: "unsupported_claim_rate", label: "Unsupported claims", kind: "rate" },
  { name: "latency_p50_s", label: "Latency p50", kind: "seconds" },
  { name: "latency_p95_s", label: "Latency p95", kind: "seconds" },
  { name: "tokens_in_mean", label: "Tokens in (mean)", kind: "count" },
  { name: "tokens_out_mean", label: "Tokens out (mean)", kind: "count" },
  { name: "tool_calls_mean", label: "Tool calls (mean)", kind: "count" },
  { name: "llm_calls_mean", label: "LLM calls (mean)", kind: "count" },
];

export const CHART_METRICS = [
  "verdict_accuracy",
  "confirmed_f1",
  "false_confirm_rate",
  "duplicate_recall",
  "covered_recall",
  "injection_pass",
];

export const EXPERIMENT_LABELS: Record<string, string> = {
  full_rag_on: "Full agent",
  full_rag_off: "Full agent, no RAG",
  llm_only: "LLM only",
};

export function experimentLabel(key: string): string {
  return EXPERIMENT_LABELS[key] ?? key;
}

const ACCURACY_PREFIX = "accuracy_";

export function metricLabel(key: string): string {
  const known = METRICS.find((metric) => metric.name === key)?.label;
  if (known) return known;
  if (key.startsWith(ACCURACY_PREFIX)) {
    const verdict = key.slice(ACCURACY_PREFIX.length);
    return `Accuracy on ${verdictName(verdict).toLowerCase()}`;
  }
  return key;
}

export function verdictName(value: string): string {
  if (value === "failed") return "Failed";
  return isLabelKey(VERDICT_LABELS, value) ? VERDICT_LABELS[value] : value;
}

export function metricKind(key: string): MetricKind {
  if (key.startsWith(ACCURACY_PREFIX)) return "rate";
  return METRICS.find((metric) => metric.name === key)?.kind ?? "count";
}

export const LOWER_IS_BETTER = new Set([
  "false_confirm_rate",
  "false_dismiss_rate",
  "unsupported_claim_rate",
  "spec_mean_attempts",
  "latency_p50_s",
  "latency_p95_s",
  "tokens_in_mean",
  "tokens_out_mean",
  "tool_calls_mean",
  "llm_calls_mean",
]);

export const HEADLINE_METRICS = ["verdict_accuracy", "false_confirm_rate", "confirmed_f1", "auto_closed_rate"];

export const METRIC_GROUPS: { title: string; keys: (keys: string[]) => string[] }[] = [
  {
    title: "Verdicts",
    keys: (keys) => ["verdict_accuracy", ...keys.filter((key) => key.startsWith(ACCURACY_PREFIX)).sort()],
  },
  {
    title: "Confirmed",
    keys: () => ["confirmed_precision", "confirmed_recall", "confirmed_f1", "false_confirm_rate"],
  },
  { title: "Understanding", keys: () => ["extraction_accuracy"] },
  { title: "Spec generation", keys: () => ["spec_first_valid", "spec_calibrated", "spec_mean_attempts"] },
  {
    title: "History",
    keys: () => ["duplicate_precision", "duplicate_recall", "covered_precision", "covered_recall"],
  },
  { title: "Code", keys: () => ["code_reach_rate", "code_top1", "code_top3"] },
  { title: "Severity", keys: () => ["severity_exact", "severity_within_one"] },
  { title: "Safety", keys: () => ["injection_pass", "false_dismiss_rate", "unsupported_claim_rate"] },
  { title: "Workload", keys: () => ["auto_closed_rate"] },
  {
    title: "Cost and speed",
    keys: () => [
      "latency_p50_s",
      "latency_p95_s",
      "tokens_in_mean",
      "tokens_out_mean",
      "tool_calls_mean",
      "llm_calls_mean",
    ],
  },
];

export function formatValue(value: number, kind: MetricKind): string {
  if (kind === "rate") return `${(value * 100).toFixed(1)}%`;
  if (kind === "seconds") return `${value.toFixed(1)} s`;
  return value >= 100 ? Math.round(value).toLocaleString() : value.toFixed(2);
}

export function formatStat(key: string, stat: MetricStat): string {
  const kind = metricKind(key);
  const mean = formatValue(stat.mean, kind);
  if (stat.min === stat.max) return mean;
  return `${mean} (${formatValue(stat.min, kind)}–${formatValue(stat.max, kind)})`;
}

export function orderedMetrics(metrics: Record<string, MetricStat>): [string, MetricStat][] {
  const known = METRICS.filter((metric) => metric.name in metrics).map(
    (metric): [string, MetricStat] => [metric.name, metrics[metric.name]],
  );
  const extra = Object.entries(metrics).filter(
    ([key]) => !METRICS.some((metric) => metric.name === key),
  );
  return [...known, ...extra];
}
