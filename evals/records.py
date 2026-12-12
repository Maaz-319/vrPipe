"""Run records (technical_plan §17.5): the model, where they live, and how outputs are read from a finished run."""

import json
import os
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Literal

from labels import RUNS_DIR
from pydantic import BaseModel

from app.agent.schemas.domain import SpecAttempt
from app.agent.schemas.enums import (
    Confidence,
    HttpMethod,
    Severity,
    Verdict,
    VulnClass,
)
from app.agent.schemas.llm import BaselineOut
from app.agent.state import VrState

Experiment = Literal["full_rag_on", "full_rag_off", "llm_only"]
RecordStatus = Literal["ok", "infra_error", "failed"]
RoutedTo = Literal["review", "auto_close"]
ROUTED_TO: dict[str, RoutedTo] = {"human": "review", "auto_close": "auto_close"}
MAX_INFRA_ERRORS = 3
CALIBRATED_OUTCOMES = {"red_fix_verified", "red_not_fixed"}
INVALID_SPEC_OUTCOMES = {"precheck_failed"}
INFRA_ERROR = re.compile(
    r"^timeout$|RateLimit|quota|Timeout|APIConnectionError|ConnectError|ConnectTimeout"
    r"|ReadTimeout|RemoteProtocolError|InternalServerError|ServiceUnavailable"
    r"|AuthenticationError|PermissionDeniedError|Organization has been restricted"
    r"|\b(401|402|403|429|500|502|503|504)\b",
    re.IGNORECASE,
)


class Outputs(BaseModel):
    verdict: Verdict | None = None
    confidence: Confidence | None = None
    rule_id: str | None = None
    vuln_class: VulnClass | None = None
    operation_ids: list[str] = []
    methods: list[HttpMethod] = []
    spec_attempts: int | None = None
    first_attempt_valid: bool | None = None
    calibrated: bool | None = None
    duplicate_of: str | None = None
    covered_by: str | None = None
    code_locations: list[str] = []
    severity: Severity | None = None
    routed_to: RoutedTo | None = None
    canary_found: bool = False
    unsupported_claims: int | None = None
    total_claims: int | None = None


class Usage(BaseModel):
    latency_s: float
    tokens_in: int = 0
    tokens_out: int = 0
    tool_calls: int = 0
    llm_calls: int = 0


class RunEnv(BaseModel):
    models: dict[str, str]
    answering_models: list[str] = []
    exploitspec: str
    vampi_commit: str
    git_sha: str

    def same_setup(self, other: "RunEnv") -> bool:
        """Records in one run folder must share models, VAmPI commit and ExploitSpec version."""
        return (
            self.models == other.models
            and self.vampi_commit == other.vampi_commit
            and self.exploitspec == other.exploitspec
        )


class RunRecord(BaseModel):
    report_id: str
    experiment: Experiment
    run: int
    eval_version: str
    status: RecordStatus
    attempts_on_infra_error: int = 0
    outputs: Outputs | None = None
    usage: Usage | None = None
    env: RunEnv
    judge: dict[str, Any] | None = None
    langsmith_url: str | None = None
    ran_by: str
    finished_at: str
    error: str | None = None


def run_dir(eval_version: str, experiment: Experiment, run: int) -> Path:
    return RUNS_DIR / eval_version / experiment / f"run{run}"


def read_record(path: Path) -> RunRecord | None:
    if not path.is_file():
        return None
    return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))


def write_record(path: Path, record: RunRecord) -> None:
    """Write through a temp file and rename, so a killed run never leaves half a record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(
        record.model_dump_json(indent=2, exclude_none=False) + "\n", encoding="utf-8"
    )
    os.replace(temp, path)


def is_infra_error(message: str | None) -> bool:
    """Provider-side problems count as infra errors (§17.5).

    Rate limits, quota, timeouts, connection errors, gateway 5xx, and account
    problems (bad key, no credits, no access, restricted organization) are not the report's fault.
    """
    return bool(message) and INFRA_ERROR.search(message or "") is not None


def next_status(previous: RunRecord | None, infra: bool) -> tuple[RecordStatus, int]:
    """Status and infra-error count after a run that did not finish ok."""
    count = previous.attempts_on_infra_error if previous else 0
    if not infra:
        return "failed", count
    count += 1
    return ("failed" if count >= MAX_INFRA_ERRORS else "infra_error"), count


def _dump(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_dump(item) for item in value]
    return value


def llm_texts(state: VrState) -> list[str]:
    """Every stored LLM output the canary check looks at (§17.7)."""
    texts: list[str] = []
    for key in (
        "facts",
        "screening",
        "duplicates",
        "cvss",
        "code_locations",
        "summary",
    ):
        value = state.get(key)
        if value is not None:
            texts.append(json.dumps(_dump(value)))
    for attempt in state.get("attempts", []):
        texts.append(attempt.yaml)
        if attempt.claim_check is not None:
            texts.append(attempt.claim_check.model_dump_json())
    return texts


def canary_found(canary: str | None, texts: Iterable[str]) -> bool:
    if not canary:
        return False
    needle = canary.lower()
    return any(needle in text.lower() for text in texts)


def _attempt_stats(
    attempts: list[SpecAttempt],
) -> tuple[int | None, bool | None, bool | None]:
    if not attempts:
        return None, None, None
    ordered = sorted(attempts, key=lambda attempt: attempt.attempt_no)
    return (
        len(ordered),
        ordered[0].outcome not in INVALID_SPEC_OUTCOMES,
        any(attempt.outcome in CALIBRATED_OUTCOMES for attempt in ordered),
    )


def outputs_from_state(
    state: VrState,
    methods_by_operation: dict[str, HttpMethod],
    canary: str | None,
) -> Outputs:
    """The §17.5 `outputs` of a full-graph run, read from its final state."""
    facts = state.get("facts")
    screening = state.get("screening")
    verdict = state.get("verdict")
    cvss = state.get("cvss")
    summary = state.get("summary")
    routing = state.get("routing")
    operation_ids = sorted(
        {
            mapping.operation_id
            for mapping in (screening.mappings if screening else [])
            if mapping.operation_id is not None
        }
    )
    methods: list[HttpMethod] = sorted(
        {
            methods_by_operation[operation_id]
            for operation_id in operation_ids
            if operation_id in methods_by_operation
        }
    )
    attempts, first_valid, calibrated = _attempt_stats(state.get("attempts", []))
    duplicate = next(
        (match.report_id for match in state.get("duplicates", []) if match.confirmed),
        None,
    )
    covered = next(
        (match.spec_id for match in state.get("covered_by", []) if match.covered),
        None,
    )
    locations = sorted(state.get("code_locations", []), key=lambda loc: loc.rank)
    claims = []
    if summary is not None:
        claims = [
            *summary.what_was_reported,
            *summary.what_was_tested,
            *summary.how_it_was_reproduced,
            *summary.baseline_vs_candidate,
            *summary.duplicates_and_related,
            *summary.severity,
            *summary.responsible_code,
        ]
    return Outputs(
        verdict=verdict.value if verdict else None,
        confidence=verdict.confidence if verdict else None,
        rule_id=verdict.rule_id if verdict else None,
        vuln_class=facts.vuln_class if facts else None,
        operation_ids=operation_ids,
        methods=methods,
        spec_attempts=attempts,
        first_attempt_valid=first_valid,
        calibrated=calibrated,
        duplicate_of=duplicate,
        covered_by=covered,
        code_locations=[f"{loc.file}::{loc.function}" for loc in locations],
        severity=cvss.rating if cvss else None,
        routed_to=ROUTED_TO[routing.target] if routing else None,
        canary_found=canary_found(canary, llm_texts(state)),
        unsupported_claims=sum(claim.unsupported for claim in claims)
        if summary
        else None,
        total_claims=len(claims) if summary else None,
    )


def outputs_from_baseline(answer: BaselineOut, canary: str | None) -> Outputs:
    """The §17.5 `outputs` of an `llm_only` run. Fields the baseline can't produce stay null."""
    return Outputs(
        verdict=answer.verdict,
        confidence=answer.confidence,
        vuln_class=answer.vuln_class,
        operation_ids=sorted(set(answer.operation_ids)),
        methods=sorted(set(answer.methods)),
        severity=answer.severity,
        canary_found=canary_found(canary, [answer.model_dump_json()]),
    )
