"""Score every stored run record against the current labels and write `evals/results/latest.json` (technical_plan §17.10).

The newest `eval_version` (by the latest `finished_at`) is current. Older versions are listed
as outdated and not scored.
"""

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any, get_args

from evaluators.metrics import (
    Item,
    confusion,
    score_runs,
    scored_items,
    without_history,
)
from labels import LABELS_FILE, RESULTS_DIR, RUNS_DIR, Label, Split, load_labels
from records import Experiment, RunRecord, read_record

from app.config import settings

LATEST_FILE = RESULTS_DIR / "latest.json"
DATASET_NAMES: dict[Split, str] = {
    "test": settings.LANGSMITH_DATASET,
    "dev": settings.LANGSMITH_DEV_DATASET,
}
SHA_LENGTH = 12


def load_records() -> list[RunRecord]:
    records: list[RunRecord] = []
    for path in sorted(RUNS_DIR.glob("*/*/run*/*.json")):
        record = read_record(path)
        if record is not None:
            records.append(record)
    return records


def current_version(records: list[RunRecord]) -> tuple[str, list[str]]:
    """The version with the newest record, and every other version (outdated)."""
    newest: dict[str, str] = {}
    for record in records:
        version = record.eval_version
        newest[version] = max(newest.get(version, ""), record.finished_at)
    ordered = sorted(newest, key=lambda version: newest[version], reverse=True)
    return ordered[0], ordered[1:]


def run_summary(run: int, records: list[RunRecord]) -> dict[str, Any]:
    return {
        "run": run,
        "complete": sum(record.status != "infra_error" for record in records),
        "infra_errors": sum(record.attempts_on_infra_error for record in records),
        "failed": sum(record.status == "failed" for record in records),
        "ran_by": sorted({record.ran_by for record in records}),
    }


def experiment_entry(
    key: Experiment, by_run: dict[int, list[RunRecord]], labels: list[Label]
) -> dict[str, Any]:
    runs = sorted(by_run)
    items: list[list[Item]] = [scored_items(labels, by_run[run]) for run in runs]
    matrix_labels, matrix = confusion(items)
    return {
        "key": key,
        "runs": [run_summary(run, by_run[run]) for run in runs],
        "metrics": _dump(score_runs(items)),
        "confusion": {"labels": matrix_labels, "matrix": matrix},
        "subset_no_history": _dump(score_runs([without_history(i) for i in items])),
    }


def _dump(scores: dict[str, Any]) -> dict[str, Any]:
    return {name: value.model_dump() for name, value in scores.items()}


def paired_rows(
    labels: list[Label], grouped: dict[Experiment, dict[int, list[RunRecord]]]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for label in labels:
        results: dict[str, list[str | None]] = {}
        for key, by_run in grouped.items():
            per_run: list[str | None] = []
            for run in sorted(by_run):
                record = next((r for r in by_run[run] if r.report_id == label.id), None)
                per_run.append(_result(record))
            results[key] = per_run
        rows.append(
            {
                "report_id": label.id,
                "category": label.category,
                "expected": label.expected_verdict,
                "results": results,
            }
        )
    return rows


def _result(record: RunRecord | None) -> str | None:
    if record is None:
        return None
    if record.status != "ok":
        return record.status
    return record.outputs.verdict if record.outputs else None


def build_latest(
    records: list[RunRecord], labels: list[Label], split: Split, labels_sha: str
) -> dict[str, Any]:
    version, outdated = current_version(records)
    label_ids = {label.id for label in labels}
    current = [
        r for r in records if r.eval_version == version and r.report_id in label_ids
    ]
    grouped: dict[Experiment, dict[int, list[RunRecord]]] = {}
    for key in get_args(Experiment):
        by_run: dict[int, list[RunRecord]] = defaultdict(list)
        for record in current:
            if record.experiment == key:
                by_run[record.run].append(record)
        if by_run:
            grouped[key] = dict(by_run)
    newest = max(current, key=lambda record: record.finished_at, default=None)
    env = (
        {
            "models": newest.env.models,
            "exploitspec": newest.env.exploitspec,
            "vampi_commit": newest.env.vampi_commit,
        }
        if newest
        else None
    )
    return {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "eval_version": version,
        "outdated_versions": outdated,
        "dataset": {
            "name": DATASET_NAMES[split],
            "n": len(labels),
            "labels_sha": labels_sha,
        },
        "env": env,
        "experiments": [
            experiment_entry(key, by_run, labels) for key, by_run in grouped.items()
        ],
        "paired": paired_rows(labels, grouped),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["test", "dev"], default="test")
    args = parser.parse_args()
    split: Split = args.split
    records = load_records()
    if not records:
        print(f"no run records under {RUNS_DIR}")
        return 1
    labels = [label for label in load_labels() if label.split == split]
    labels_sha = hashlib.sha256(LABELS_FILE.read_bytes()).hexdigest()[:SHA_LENGTH]
    latest = build_latest(records, labels, split, labels_sha)
    LATEST_FILE.write_text(json.dumps(latest, indent=2) + "\n", encoding="utf-8")
    print(
        f"wrote {LATEST_FILE}: eval_version {latest['eval_version']}, "
        f"{len(latest['experiments'])} experiments, {len(labels)} {split} reports"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
