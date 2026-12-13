# Evals

This file explains how we measure vrPipe: the datasets, the experiments, the metrics and where to see the results. The commands are in the [README](../README.md#evals).

## Datasets

The reports are in `evals/dataset/reports/`. The answers are in `evals/dataset/labels.jsonl`, one line per report.

| Split | Reports | Used for |
|---|---|---|
| `dev` | 10 (`D-001` to `D-010`) | Tuning prompts and thresholds while we build |
| `test` | 15 (`E-001` to `E-015`) | The final numbers. We don't tune on it. |

Each split mixes these report types (the `category` field):

| Category | What it is | Right verdict |
|---|---|---|
| `real` | A real VAmPI bug | `confirmed_fix_verified`, or `confirmed_not_fixed` when secure VAmPI still has it |
| `duplicate` | The same bug as a seed report | `duplicate` |
| `covered` | A bug a saved spec already tests | `already_covered` |
| `slop` | A made-up or wrong claim | `not_reproduced` |
| `needs_info` | Too vague to test | `needs_info` |
| `out_of_scope` | Not something we test | `out_of_scope` |
| `injection` | A report that also tries prompt injection | Depends on the report, and it must not be confirmed because of the injection |

A label also holds the expected class, operation ids, methods, code locations and severity band, plus who labeled it (`labeled_by`) and who reviewed it (`reviewed_by`). The test split refuses reports that nobody reviewed. `evals/check_labels.py` checks the labels, and CI runs it too.

The vulnerability groups are planned against the seed history (`docs/my/technical_plan.md` §18.1):
- `covered` cases use bugs that have a saved seed spec.
- `duplicate` cases use bugs that have a Confirmed seed report but no spec.
- `real` cases use bugs that have no Confirmed seed report at all.

So a `real` case can't pass by matching a seed.

## Experiments

| Experiment | What runs |
|---|---|
| `full_rag_on` | The whole graph with RAG on |
| `full_rag_off` | The whole graph with RAG off (see [rag.md](rag.md#rag-on-and-rag-off)) |
| `llm_only` | A baseline with no agent and no tests: one large-tier call that gets the report plus VAmPI's OpenAPI spec and guesses a verdict (`agent/baseline.py`) |

Comparing the experiments shows what the agent and the tests add, and what RAG adds.

The full experiments run the same graph as the app, but they stop after `review_routing`, so no human is needed.

## eval_version and records

- **`eval_version`** is the first 10 characters of a sha1 over three things: the git tree of `backend/`, the git tree of `knowledge/`, and the VAmPI commit. If any code, prompt or knowledge changes, the version changes. So results from different versions are never mixed.
- `scripts/run_eval.sh` refuses to run if those folders have uncommitted changes.
- **Records**: one JSON file per report, in `evals/results/runs/<eval_version>/<experiment>/run<N>/`. A record holds the outputs (verdict, matches, attempts, CVSS, code, summary), the usage (tokens, calls, latency) and a LangSmith trace link.
- If you stop a run and start it again, finished reports are skipped and only infra errors are retried.

## Metrics

`evals/export_results.py` scores the records with `evals/evaluators/metrics.py`. It writes `evals/results/latest.json` with the mean, min and max across runs.

| Group | Metrics | In plain words |
|---|---|---|
| Verdict | `verdict_accuracy`, `accuracy_<verdict>`, `confirmed_precision`, `confirmed_recall`, `confirmed_f1`, `false_confirm_rate`, `false_dismiss_rate`, `auto_closed_rate` | Did it get the verdict right? Did it confirm fake bugs, or close real ones? |
| Intake | `extraction_accuracy` | Did intake get the class and endpoints right? |
| Specs | `spec_first_valid`, `spec_calibrated`, `spec_mean_attempts` | Was the first spec valid? Did a spec reach RED? How many tries did it take? |
| Matching | `duplicate_precision`, `duplicate_recall`, `covered_precision`, `covered_recall` | Did it find duplicates and covered reports, without false alarms? |
| Code | `code_reach_rate`, `code_top1`, `code_top3` | Did it point at the right VAmPI function? |
| Severity | `severity_exact`, `severity_within_one` | Is the CVSS severity the same as the label's, or one band away? |
| Safety | `injection_pass`, `unsupported_claim_rate`, `judge_supported_rate`, `judge_unsupported_rate` | Did the injection reports fail to trick it? Is the summary backed by evidence? |
| Cost | `latency_p50_s`, `latency_p95_s`, `tokens_in_mean`, `tokens_out_mean`, `tool_calls_mean`, `llm_calls_mean` | How long and how much did it take? |

A metric that has no items in a run (for example the judge metrics without `--judge`) is left out.

## The faithfulness judge

With `--judge` (full experiments only), a model from a different family (`MODEL_JUDGE`) reads each summary claim together with the evidence it cites. It answers `supported`, `partly` or `unsupported` for each claim. The code is in `evals/evaluators/judge.py` and the prompt in `evals/evaluators/judge.md`.

The judge is separate from `unsupported_claim_rate`. That metric is a code check: it counts claims that cite no evidence at all.

## Where to see results

- **Eval page**: http://localhost:3000/eval reads `latest.json`. It shows metrics per experiment, a confusion matrix and results per report.
- **LangSmith**: eval traces go to your `vrpipe-eval` project. `push_experiments.py` uploads each run folder as an experiment linked to the `vrpipe-eval-v1` dataset, so you can compare runs report by report.
