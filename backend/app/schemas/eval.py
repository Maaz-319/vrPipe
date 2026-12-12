from pydantic import BaseModel


class MetricStat(BaseModel):
    mean: float
    min: float
    max: float
    n: int


class RunSummary(BaseModel):
    run: int
    complete: int
    infra_errors: int
    failed: int
    ran_by: list[str]


class Confusion(BaseModel):
    labels: list[str]
    matrix: list[list[int]]


class ExperimentResult(BaseModel):
    key: str
    runs: list[RunSummary]
    metrics: dict[str, MetricStat]
    confusion: Confusion
    subset_no_history: dict[str, MetricStat]


class DatasetInfo(BaseModel):
    name: str
    n: int
    labels_sha: str


class EvalEnv(BaseModel):
    models: dict[str, str]
    exploitspec: str
    vampi_commit: str


class PairedRow(BaseModel):
    report_id: str
    category: str
    expected: str
    results: dict[str, list[str | None]]


class LatestEval(BaseModel):
    """The exported eval results (technical_plan §17.10)."""

    generated_at: str
    eval_version: str
    outdated_versions: list[str]
    dataset: DatasetInfo
    env: EvalEnv | None
    experiments: list[ExperimentResult]
    paired: list[PairedRow]
