import asyncio
from typing import Literal, Protocol

import httpx

from app.agent.schemas.enums import RunStatus, RunTarget, StoppedAt
from app.agent.schemas.runner import (
    CalibrateRequest,
    CalibrateResult,
    Exchange,
    Prechecks,
    RunRequest,
    RunResult,
    StepResult,
    TargetRun,
    ValidateRequest,
    ValidateResult,
)
from app.config import settings

RUNNER_RESPONSE_MARGIN_SECONDS = 30
RUNNER_RETRY_DELAY_SECONDS = 3.0
RUNNER_RETRIES = 1
RETRYABLE_STATUS_CODES = frozenset({500, 502, 503})
RETRYABLE_TRANSPORT_ERRORS = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.PoolTimeout,
    httpx.ReadError,
    httpx.RemoteProtocolError,
    httpx.WriteError,
)

FakeScenario = Literal[
    "accepted", "red_failed", "green_failed", "stable_failed", "error"
]


class Runner(Protocol):
    """What backend code needs from a runner, real or fake."""

    async def health(self, timeout: float) -> bool: ...

    async def validate(self, spec_yaml: str) -> ValidateResult: ...

    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult: ...

    async def run(self, spec_yaml: str, target: RunTarget) -> RunResult: ...


class RunnerClient:
    """Typed HTTP client for the runner container (technical_plan §9.2)."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        base_url: str,
        *,
        retry_delay: float = RUNNER_RETRY_DELAY_SECONDS,
    ) -> None:
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._retry_delay = retry_delay

    async def health(self, timeout: float) -> bool:
        """True if the runner answers GET /health with 200."""
        response = await self._http.get(f"{self._base_url}/health", timeout=timeout)
        return response.status_code == 200

    async def validate(self, spec_yaml: str) -> ValidateResult:
        body = ValidateRequest(yaml=spec_yaml).model_dump()
        response = await self._post(
            "validate",
            body,
            settings.RUNNER_TIMEOUT_SECONDS + RUNNER_RESPONSE_MARGIN_SECONDS,
        )
        return ValidateResult.model_validate_json(response.content)

    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult:
        body = CalibrateRequest(yaml=spec_yaml, runs=runs).model_dump()
        response = await self._post(
            "calibrate",
            body,
            settings.RUNNER_CALIBRATE_TIMEOUT_SECONDS + RUNNER_RESPONSE_MARGIN_SECONDS,
        )
        return CalibrateResult.model_validate_json(response.content)

    async def run(self, spec_yaml: str, target: RunTarget) -> RunResult:
        body = RunRequest(yaml=spec_yaml, target=target).model_dump()
        response = await self._post(
            "run",
            body,
            settings.RUNNER_TIMEOUT_SECONDS + RUNNER_RESPONSE_MARGIN_SECONDS,
        )
        return RunResult.model_validate_json(response.content)

    async def _post(
        self, path: str, body: dict[str, object], timeout: float
    ) -> httpx.Response:
        url = f"{self._base_url}/{path}"
        for attempt in range(RUNNER_RETRIES + 1):
            retry = False
            try:
                response = await self._http.post(url, json=body, timeout=timeout)
            except httpx.TransportError as error:
                if attempt == RUNNER_RETRIES or not isinstance(
                    error, RETRYABLE_TRANSPORT_ERRORS
                ):
                    raise
                retry = True
            else:
                if response.status_code in RETRYABLE_STATUS_CODES:
                    if attempt == RUNNER_RETRIES:
                        response.raise_for_status()
                    retry = True
                else:
                    response.raise_for_status()
                    return response
            if retry:
                await asyncio.sleep(self._retry_delay)
        raise RuntimeError("runner request retry loop ended without a response")


_FAKE_OUTCOMES: dict[FakeScenario, tuple[int, StoppedAt | None, RunStatus]] = {
    "accepted": (0, None, "failed"),
    "red_failed": (1, "RED", "passed"),
    "green_failed": (1, "GREEN", "failed"),
    "stable_failed": (1, "STABLE", "failed"),
    "error": (2, "RED", "error"),
}

_EXIT_CODES: dict[RunStatus, int] = {"passed": 0, "failed": 1, "error": 2}


class FakeRunner:
    """Canned runner results, so backend work never waits on Docker."""

    def __init__(self, scenario: FakeScenario = "accepted") -> None:
        self._scenario: FakeScenario = scenario

    async def health(self, timeout: float) -> bool:
        return True

    async def validate(self, spec_yaml: str) -> ValidateResult:
        prechecks = Prechecks(
            has_oracle=True, oracle_last=True, size_ok=True, placeholders_ok=True
        )
        return ValidateResult(ok=True, errors=[], prechecks=prechecks)

    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult:
        """Return the chosen scenario with `runs` secure runs where the scenario reaches them.

        `stable_failed` fails on the last secure run. With `runs=1` that run is GREEN, so it stops at GREEN.
        """
        exit_code, stopped_at, baseline = _FAKE_OUTCOMES[self._scenario]
        candidates = _secure_statuses(self._scenario, runs)
        if self._scenario == "stable_failed" and runs == 1:
            stopped_at = "GREEN"
        outcomes: list[tuple[RunTarget, RunStatus]] = [("vulnerable", baseline)]
        outcomes.extend(("secure", status) for status in candidates)
        target_runs: list[TargetRun] = []
        exchanges: list[Exchange] = []
        for run_no, (target, status) in enumerate(outcomes, start=1):
            target_run, sent = _fake_run(target, status, run_no, len(exchanges) + 1)
            target_runs.append(target_run)
            exchanges += sent
        return CalibrateResult(
            exit_code=exit_code,
            stopped_at=stopped_at,
            runs=target_runs,
            exchanges=exchanges,
            raw={},
            command=["exploitspec", "calibrate"],
            exploitspec_version="0.2.0",
            duration_ms=100,
        )

    async def run(self, spec_yaml: str, target: RunTarget) -> RunResult:
        calibration = await self.calibrate(spec_yaml, 1)
        match = next((r for r in calibration.runs if r.target == target), None)
        status: RunStatus = match.status if match else "passed"
        if self._scenario == "error":
            status = "error"
        target_run, exchanges = _fake_run(target, status, 1, 1)
        return RunResult(
            status=target_run.status,
            failed_step=target_run.failed_step,
            failed_step_is_oracle=target_run.failed_step_is_oracle,
            steps=target_run.steps,
            exchanges=exchanges,
            exit_code=_EXIT_CODES[status],
            duration_ms=100,
        )


def _secure_statuses(scenario: FakeScenario, runs: int) -> list[RunStatus]:
    statuses: list[RunStatus] = []
    if scenario == "accepted":
        statuses.extend("passed" for _ in range(runs))
    elif scenario == "green_failed":
        statuses.append("failed")
    elif scenario == "stable_failed":
        statuses.extend("passed" for _ in range(runs - 1))
        statuses.append("failed")
    return statuses


def _fake_run(
    target: RunTarget, status: RunStatus, run_no: int, first_seq: int
) -> tuple[TargetRun, list[Exchange]]:
    setup = StepResult(
        index=0,
        name="log in attacker",
        is_oracle=False,
        status="error" if status == "error" else "passed",
        failed_assertions=[],
        duration_ms=5,
    )
    oracle = StepResult(
        index=1,
        name="oracle: attacker cannot read the victim's book",
        is_oracle=True,
        status="skipped" if status == "error" else status,
        failed_assertions=["status: expected 404, got 200"]
        if status == "failed"
        else [],
        duration_ms=0 if status == "error" else 5,
    )
    exchanges = [
        _fake_exchange(
            first_seq,
            target,
            "POST",
            "/users/v1/login",
            None if status == "error" else 200,
        )
    ]
    if status != "error":
        code = 200 if status == "failed" else 404
        exchanges.append(
            _fake_exchange(first_seq + 1, target, "GET", "/books/v1/book_demo", code)
        )
    failed = {"passed": None, "failed": oracle, "error": setup}[status]
    target_run = TargetRun(
        target=target,
        run_no=run_no,
        status=status,
        failed_step=failed.index if failed else None,
        failed_step_is_oracle=failed.is_oracle if failed else None,
        steps=[setup, oracle],
        exchange_seqs=[e.seq for e in exchanges],
    )
    return target_run, exchanges


def _fake_exchange(
    seq: int, target: RunTarget, method: str, path: str, status: int | None
) -> Exchange:
    return Exchange(
        seq=seq,
        target=target,
        method=method,
        path=path,
        status=status,
        request_headers={},
        request_body=None,
        response_body=None,
        ms=5,
    )
