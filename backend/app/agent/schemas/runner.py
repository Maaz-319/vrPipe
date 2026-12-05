from typing import Any, Literal

from pydantic import BaseModel, Field

RunTarget = Literal["vulnerable", "secure"]
StoppedAt = Literal["RED", "GREEN", "STABLE"]


class Exchange(BaseModel):
    seq: int
    target: RunTarget
    method: str
    path: str
    status: int | None
    request_headers: dict[str, str]
    request_body: str | None
    response_body: str | None
    ms: int


class StepResult(BaseModel):
    index: int
    name: str
    is_oracle: bool
    status: Literal["passed", "failed", "error", "skipped"]
    failed_assertions: list[str]
    duration_ms: int


class TargetRun(BaseModel):
    target: RunTarget
    run_no: int
    status: Literal["passed", "failed", "error"]
    failed_step: int | None
    failed_step_is_oracle: bool | None
    steps: list[StepResult]
    exchange_seqs: list[int]


class Prechecks(BaseModel):
    has_oracle: bool
    oracle_last: bool
    size_ok: bool
    placeholders_ok: bool


class ValidateResult(BaseModel):
    ok: bool
    errors: list[str]
    prechecks: Prechecks


class CalibrateResult(BaseModel):
    exit_code: int
    stopped_at: StoppedAt | None
    runs: list[TargetRun]
    exchanges: list[Exchange]
    raw: dict[str, Any]
    command: list[str]
    exploitspec_version: str
    duration_ms: int


class RunResult(BaseModel):
    status: Literal["passed", "failed", "error"]
    failed_step: int | None
    failed_step_is_oracle: bool | None
    steps: list[StepResult]
    exchanges: list[Exchange]
    exit_code: int
    duration_ms: int


class ValidateRequest(BaseModel):
    yaml: str


class CalibrateRequest(BaseModel):
    yaml: str
    runs: int = Field(ge=1)


class RunRequest(BaseModel):
    yaml: str
    target: RunTarget


class RunnerHealth(BaseModel):
    exploitspec_version: str
    vampi_vulnerable: bool
    vampi_secure: bool
