from typing import Any, get_args

from models import (
    CalibrateResult,
    Exchange,
    RunResult,
    RunStatus,
    StepResult,
    StoppedAt,
    TargetRun,
)
from spec import is_oracle_name

STEP_STATUSES = get_args(StepResult.model_fields["status"].annotation)
RUN_STATUSES = get_args(TargetRun.model_fields["status"].annotation)


class ExploitSpecOutputError(ValueError):
    pass


def stopped_at(raw: dict[str, Any]) -> StoppedAt | None:
    if not raw.get("red"):
        return "RED"
    if not raw.get("green"):
        return "GREEN"
    if not raw.get("stable"):
        return "STABLE"
    return None


def ns_to_ms(value: Any) -> int:
    if not isinstance(value, (int, float)):
        return 0
    return int(value / 1_000_000)


def failed_assertions(step: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for assertion in step.get("assertions") or []:
        if assertion.get("passed"):
            continue
        line = f"{assertion.get('kind', 'assertion')}: expected {assertion.get('expected')}"
        if "actual" in assertion:
            line += f", got {assertion['actual']}"
        lines.append(line)
    error = step.get("error")
    if error:
        lines.append(str(error))
    return lines


def step_status(value: Any) -> Any:
    return value if value in STEP_STATUSES else "error"


def run_status(value: Any) -> RunStatus:
    return value if value in RUN_STATUSES else "error"


def map_steps(
    raw_steps: list[dict[str, Any]], spec_names: list[str]
) -> list[StepResult]:
    steps = [
        StepResult(
            index=index,
            name=str(raw.get("name", "")),
            is_oracle=is_oracle_name(str(raw.get("name", ""))),
            status=step_status(raw.get("status")),
            failed_assertions=failed_assertions(raw),
            duration_ms=ns_to_ms(raw.get("duration_ns")),
        )
        for index, raw in enumerate(raw_steps)
    ]
    for index in range(len(steps), len(spec_names)):
        steps.append(
            StepResult(
                index=index,
                name=spec_names[index],
                is_oracle=is_oracle_name(spec_names[index]),
                status="skipped",
                failed_assertions=[],
                duration_ms=0,
            )
        )
    return steps


def first_failure(steps: list[StepResult]) -> StepResult | None:
    for step in steps:
        if step.status in ("failed", "error"):
            return step
    return None


def map_run(
    raw: dict[str, Any],
    spec_names: list[str],
    target: str,
    run_no: int,
    exchange_seqs: list[int],
) -> TargetRun:
    steps = map_steps(raw.get("steps") or [], spec_names)
    failure = first_failure(steps)
    return TargetRun(
        target="vulnerable" if target == "vulnerable" else "secure",
        run_no=run_no,
        status=run_status(raw.get("status")),
        failed_step=failure.index if failure else None,
        failed_step_is_oracle=failure.is_oracle if failure else None,
        steps=steps,
        exchange_seqs=exchange_seqs,
    )


def split_exchange_seqs(
    exchanges: list[Exchange], run_step_counts: list[int]
) -> list[list[int]]:
    """Split the proxy log per run using step counts.

    ExploitSpec does not say which step sent which request, so the split is exact
    only when every step sends one request. Extra requests in a target's log stay
    on that target's last run instead of being dropped.
    """
    vulnerable = [e.seq for e in exchanges if e.target == "vulnerable"]
    secure = [e.seq for e in exchanges if e.target == "secure"]
    if not run_step_counts:
        return []
    chunks: list[list[int]] = [vulnerable[: run_step_counts[0]]]
    if len(vulnerable) > run_step_counts[0]:
        chunks[0].extend(vulnerable[run_step_counts[0] :])
    cursor = 0
    for count in run_step_counts[1:]:
        chunks.append(secure[cursor : cursor + count])
        cursor += count
    if len(chunks) > 1 and len(secure) > cursor:
        chunks[-1].extend(secure[cursor:])
    return chunks


def map_calibrate(
    raw: dict[str, Any],
    spec_names: list[str],
    exchanges: list[Exchange],
    exit_code: int,
    command: list[str],
    exploitspec_version: str,
    duration_ms: int,
) -> CalibrateResult:
    runs_raw: list[dict[str, Any]] = []
    if isinstance(raw.get("vulnerable"), dict):
        runs_raw.append(raw["vulnerable"])
    fixed = raw.get("fixed")
    if isinstance(fixed, list):
        runs_raw.extend(run for run in fixed if isinstance(run, dict))
    step_counts = [len(run.get("steps") or []) for run in runs_raw]
    chunks = split_exchange_seqs(exchanges, step_counts)
    runs = [
        map_run(
            run,
            spec_names,
            "vulnerable" if index == 0 else "secure",
            index + 1,
            chunks[index] if index < len(chunks) else [],
        )
        for index, run in enumerate(runs_raw)
    ]
    return CalibrateResult(
        exit_code=exit_code,
        stopped_at=stopped_at(raw),
        runs=runs,
        exchanges=exchanges,
        raw=raw,
        command=command,
        exploitspec_version=exploitspec_version,
        duration_ms=duration_ms,
    )


def error_calibrate(
    detail: str,
    exit_code: int,
    exchanges: list[Exchange],
    command: list[str],
    exploitspec_version: str,
    duration_ms: int,
) -> CalibrateResult:
    """A calibrate result for when ExploitSpec exits without JSON output.

    A zero exit code with no output is a protocol failure, so it becomes exit 2.
    """
    return CalibrateResult(
        exit_code=exit_code if exit_code != 0 else 2,
        stopped_at="RED",
        runs=[],
        exchanges=exchanges,
        raw={"error": detail},
        command=command,
        exploitspec_version=exploitspec_version,
        duration_ms=duration_ms,
    )


def error_run_result(
    detail: str,
    exit_code: int,
    exchanges: list[Exchange],
    duration_ms: int,
) -> RunResult:
    """A run result for when ExploitSpec exits without JSON output."""
    return RunResult(
        status="error",
        failed_step=None,
        failed_step_is_oracle=None,
        steps=[],
        exchanges=exchanges,
        exit_code=exit_code if exit_code != 0 else 2,
        duration_ms=duration_ms,
    )


def map_run_result(
    raw: dict[str, Any],
    spec_names: list[str],
    exchanges: list[Exchange],
    exit_code: int,
    duration_ms: int,
) -> RunResult:
    results = raw.get("results")
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        raise ExploitSpecOutputError("run output has no results")
    steps = map_steps(results[0].get("steps") or [], spec_names)
    failure = first_failure(steps)
    return RunResult(
        status=run_status(results[0].get("status")),
        failed_step=failure.index if failure else None,
        failed_step_is_oracle=failure.is_oracle if failure else None,
        steps=steps,
        exchanges=exchanges,
        exit_code=exit_code,
        duration_ms=duration_ms,
    )
