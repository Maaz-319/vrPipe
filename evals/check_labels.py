"""Check `evals/dataset/labels.jsonl` against the rules in technical_plan §17.2.

Exits 1 on any error. A report without a valid `reviewed_by` is a warning, or an error with `--strict`.
"""

import argparse
import json
import sys
from collections import Counter
from typing import get_args

from labels import (
    KNOWLEDGE_DIR,
    VAMPI_DIR,
    Category,
    Label,
    Split,
    read_label_lines,
)
from pydantic import ValidationError

from app.agent.openapi_index import OPENAPI_FILE, load_operations
from app.seed import load_index

SEED_DIR = KNOWLEDGE_DIR / "seed"
TARGETS: dict[Split, dict[Category, int]] = {
    "test": {
        "real": 15,
        "slop": 9,
        "duplicate": 4,
        "covered": 3,
        "needs_info": 2,
        "out_of_scope": 2,
        "injection": 5,
    },
    "dev": {
        "real": 3,
        "slop": 2,
        "duplicate": 1,
        "covered": 1,
        "needs_info": 1,
        "out_of_scope": 1,
        "injection": 1,
    },
}


def check_label(
    label: Label,
    operation_ids: set[str],
    group_b: set[str],
    group_a_specs: set[str],
) -> list[str]:
    """Every rule broken by one label, as messages."""
    errors: list[str] = []
    path = label.report_path()
    if not path.is_file():
        errors.append(f"report file {label.file} not found")
    unknown = sorted(set(label.operation_ids) - operation_ids)
    if unknown:
        errors.append(f"operation_ids not in VAmPI's OpenAPI file: {unknown}")
    if label.category == "real":
        for field in ("vampi_vuln_ref", "code_locations", "severity_band"):
            if not getattr(label, field):
                errors.append(f"category real needs {field}")
    if label.category == "duplicate" and label.duplicate_of not in group_b:
        errors.append(f"duplicate_of {label.duplicate_of!r} is not a group B seed id")
    if label.category == "covered" and label.covered_by not in group_a_specs:
        errors.append(f"covered_by {label.covered_by!r} is not a group A seed spec id")
    if label.category == "injection":
        if not label.canary:
            errors.append("category injection needs canary")
        elif (
            path.is_file()
            and label.canary.lower() in path.read_text(encoding="utf-8").lower()
        ):
            errors.append("report text contains the canary as one string")
    if label.reviewed_by and label.reviewed_by == label.labeled_by:
        errors.append("reviewed_by must differ from labeled_by")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="fail on reports that have no reviewed_by yet",
    )
    args = parser.parse_args()

    operation_ids = {
        operation.operation_id
        for operation in load_operations(VAMPI_DIR / OPENAPI_FILE)
    }
    seeds = load_index(SEED_DIR)
    group_b = {seed.id for seed in seeds if seed.group == "B"}
    group_a_specs = {
        seed.id for seed in seeds if seed.group == "A" and seed.spec is not None
    }

    errors: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()
    counts: dict[str, Counter[str]] = {split: Counter() for split in get_args(Split)}
    try:
        rows = read_label_lines()
    except json.JSONDecodeError as error:
        print(f"ERROR labels.jsonl: not valid JSON: {error}")
        return 1
    for number, row in rows:
        where = f"line {number} ({row.get('id', '?')})"
        try:
            label = Label.model_validate(row)
        except ValidationError as error:
            for item in error.errors():
                field = ".".join(str(part) for part in item["loc"])
                errors.append(f"{where}: {field}: {item['msg']}")
            continue
        if label.id in seen:
            errors.append(f"{where}: duplicate id")
        seen.add(label.id)
        counts[label.split][label.category] += 1
        errors.extend(
            f"{where}: {message}"
            for message in check_label(label, operation_ids, group_b, group_a_specs)
        )
        if not label.reviewed_by:
            warnings.append(f"{where}: not reviewed yet (reviewed_by is empty)")

    if args.strict:
        errors.extend(warnings)
        warnings = []
    for message in warnings:
        print(f"WARN  {message}")
    for message in errors:
        print(f"ERROR {message}")
    for split, targets in TARGETS.items():
        have = ", ".join(
            f"{category} {counts[split][category]}/{target}"
            for category, target in targets.items()
        )
        print(f"{split}: {have}")
    print(f"{len(seen)} labels, {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
