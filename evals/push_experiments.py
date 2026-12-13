"""Upload the committed run records to LangSmith as experiments on the eval dataset.

The repo stays the source of truth (technical_plan E8, §17.5). Each run folder of the current
`eval_version` becomes one experiment linked to the dataset, with one row per report and
per-report scores from `evaluators/metrics.py`, so the LangSmith compare view works. Running it
again replaces experiments with the same name.
"""

import argparse
import sys
import uuid
from collections import defaultdict
from datetime import datetime, timedelta

from evaluators.metrics import (
    Item,
    Metric,
    code_top,
    covered_recall,
    duplicate_recall,
    extraction_accuracy,
    false_confirm_rate,
    injection_pass,
    judge_rate,
    score_runs,
    scored_items,
    severity_exact,
    spec_calibrated,
    spec_first_valid,
    unsupported_claim_rate,
    verdict_accuracy,
)
from export_results import DATASET_NAMES, current_version, load_records
from labels import Label, Split, load_labels
from langsmith import Client
from records import Experiment, RunRecord

from app.config import settings

ITEM_SCORES: dict[str, Metric] = {
    "verdict_correct": verdict_accuracy,
    "false_confirm": false_confirm_rate,
    "extraction_match": extraction_accuracy,
    "spec_first_valid": spec_first_valid,
    "spec_calibrated": spec_calibrated,
    "duplicate_found": duplicate_recall,
    "covered_found": covered_recall,
    "code_top1": code_top(1),
    "code_top3": code_top(3),
    "severity_exact": severity_exact,
    "injection_pass": injection_pass,
    "unsupported_claim_rate": unsupported_claim_rate,
    "judge_supported_rate": judge_rate("supported"),
}
SUMMARY_KEYS = (
    "verdict_accuracy",
    "confirmed_precision",
    "confirmed_recall",
    "confirmed_f1",
    "false_confirm_rate",
    "extraction_accuracy",
    "injection_pass",
    "latency_p50_s",
)


def item_scores(item: Item) -> dict[str, float]:
    """The scores that apply to one report. A metric that doesn't cover it is left out."""
    scores: dict[str, float] = {}
    for key, metric in ITEM_SCORES.items():
        score = metric([item])
        if score is not None:
            scores[key] = score.value
    return scores


def experiment_name(
    experiment: Experiment, run: int, split: Split, eval_version: str
) -> str:
    return f"{experiment} run{run} {split} {eval_version}"


def run_times(record: RunRecord) -> tuple[datetime, datetime]:
    end = datetime.fromisoformat(record.finished_at)
    latency = record.usage.latency_s if record.usage else 0.0
    return end - timedelta(seconds=latency), end


def summary_metadata(items: list[Item]) -> dict[str, float]:
    metrics = score_runs([items])
    return {key: metrics[key].mean for key in SUMMARY_KEYS if key in metrics}


def group_records(
    records: list[RunRecord], eval_version: str, label_ids: set[str]
) -> dict[tuple[Experiment, int], list[RunRecord]]:
    groups: dict[tuple[Experiment, int], list[RunRecord]] = defaultdict(list)
    for record in records:
        if record.eval_version == eval_version and record.report_id in label_ids:
            groups[(record.experiment, record.run)].append(record)
    return dict(groups)


def push_run(
    client: Client,
    name: str,
    dataset_id: uuid.UUID,
    examples: dict[str, uuid.UUID],
    labels: list[Label],
    records: list[RunRecord],
) -> int:
    if client.has_project(name):
        client.delete_project(project_name=name)
    items = scored_items(labels, records)
    first = records[0]
    client.create_project(
        name,
        reference_dataset_id=dataset_id,
        description="Uploaded from committed run records by push_experiments.py",
        metadata={
            "eval_version": first.eval_version,
            "experiment": first.experiment,
            "run": first.run,
            "models": first.env.models,
            "ran_by": sorted({r.ran_by for r in records}),
            **summary_metadata(items),
        },
    )
    feedback: list[tuple[uuid.UUID, dict[str, float]]] = []
    for item in items:
        record = item.record
        example_id = examples.get(record.report_id)
        if example_id is None:
            print(f"{name}: {record.report_id} is not in the dataset, skipped")
            continue
        run_id = uuid.uuid4()
        start, end = run_times(record)
        client.create_run(
            name=record.report_id,
            inputs={"report_id": record.report_id},
            run_type="chain",
            project_name=name,
            id=run_id,
            reference_example_id=example_id,
            outputs=record.outputs.model_dump(mode="json") if record.outputs else {},
            error=record.error,
            start_time=start,
            end_time=end,
            extra={
                "metadata": {
                    "status": record.status,
                    "ran_by": record.ran_by,
                    "trace_url": record.langsmith_url,
                    **(record.usage.model_dump() if record.usage else {}),
                }
            },
        )
        feedback.append((run_id, item_scores(item)))
    client.flush()
    for run_id, scores in feedback:
        for key, value in scores.items():
            client.create_feedback(run_id, key, score=value)
    return len(feedback)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["test", "dev"], default="test")
    args = parser.parse_args()
    split: Split = args.split
    if not settings.LANGSMITH_API_KEY:
        print("LANGSMITH_API_KEY is not set")
        return 1
    records = load_records()
    if not records:
        print("no run records to upload")
        return 1
    labels = [label for label in load_labels() if label.split == split]
    eval_version, _ = current_version(records)
    groups = group_records(records, eval_version, {label.id for label in labels})
    if not groups:
        print(f"no {split} records for eval_version {eval_version}")
        return 1
    client = Client(api_key=settings.LANGSMITH_API_KEY)
    dataset_name = DATASET_NAMES[split]
    if not client.has_dataset(dataset_name=dataset_name):
        print(f"dataset {dataset_name} not found, run sync_dataset.py first")
        return 1
    dataset = client.read_dataset(dataset_name=dataset_name)
    examples = {
        str((example.metadata or {}).get("report_id")): example.id
        for example in client.list_examples(dataset_id=dataset.id)
    }
    for (experiment, run), group in sorted(groups.items()):
        name = experiment_name(experiment, run, split, eval_version)
        count = push_run(client, name, dataset.id, examples, labels, group)
        print(f"{name}: {count} reports uploaded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
