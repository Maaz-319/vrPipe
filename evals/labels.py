import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.agent.schemas.enums import HttpMethod, Severity, Verdict, VulnClass

EVALS_DIR = Path(__file__).resolve().parent
REPO_DIR = EVALS_DIR.parent
DATASET_DIR = EVALS_DIR / "dataset"
LABELS_FILE = DATASET_DIR / "labels.jsonl"
RESULTS_DIR = EVALS_DIR / "results"
RUNS_DIR = RESULTS_DIR / "runs"
KNOWLEDGE_DIR = REPO_DIR / "knowledge"
VAMPI_DIR = REPO_DIR / "targets" / "vampi"

Split = Literal["test", "dev"]
Category = Literal[
    "real",
    "slop",
    "duplicate",
    "covered",
    "needs_info",
    "out_of_scope",
    "injection",
]
NO_HISTORY_EXCLUDED: frozenset[Category] = frozenset({"duplicate", "covered"})


class Label(BaseModel):
    """One line of `labels.jsonl` (technical_plan §17.2)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    split: Split
    file: str
    category: Category
    expected_verdict: Verdict
    vuln_class: VulnClass | None
    operation_ids: list[str]
    methods: list[HttpMethod]
    duplicate_of: str | None
    covered_by: str | None
    code_locations: list[str]
    severity_band: Severity | None
    vampi_vuln_ref: str | None
    canary: str | None
    labeled_by: str
    reviewed_by: str | None

    @field_validator("operation_ids", "methods", "code_locations", mode="before")
    @classmethod
    def null_as_empty(cls, value: object) -> object:
        return [] if value is None else value

    @property
    def reviewed(self) -> bool:
        return bool(self.reviewed_by) and self.reviewed_by != self.labeled_by

    def report_path(self) -> Path:
        return DATASET_DIR / self.file


def read_label_lines(path: Path = LABELS_FILE) -> list[tuple[int, dict[str, object]]]:
    """Raw JSON objects with their line numbers. Blank lines are skipped."""
    rows: list[tuple[int, dict[str, object]]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            rows.append((number, json.loads(line)))
    return rows


def load_labels(path: Path = LABELS_FILE) -> list[Label]:
    """Every label, validated. Raises on the first invalid line."""
    return [Label.model_validate(row) for _, row in read_label_lines(path)]
