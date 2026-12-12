import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException

import executor
import mapping
import spec as specs
from config import Settings, load_settings
from models import (
    CalibrateRequest,
    CalibrateResult,
    RunnerHealth,
    RunRequest,
    RunResult,
    ValidateRequest,
    ValidateResult,
)
from proxy import ExchangeLog, ProxyPair, build_proxy_app

SPEC_FILE = "spec.exploit.yaml"


class RunnerState:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.log = ExchangeLog()
        self.lock = asyncio.Lock()
        self.client = httpx.AsyncClient(timeout=15.0)
        self.proxies = ProxyPair(
            [
                (
                    build_proxy_app(
                        "vulnerable",
                        settings.vampi_vulnerable_url,
                        self.log,
                        self.client,
                    ),
                    settings.proxy_vulnerable_port,
                ),
                (
                    build_proxy_app(
                        "secure", settings.vampi_secure_url, self.log, self.client
                    ),
                    settings.proxy_secure_port,
                ),
            ]
        )
        self.version = "unknown"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    state = RunnerState(load_settings())
    state.version = await executor.read_version()
    await state.proxies.start()
    app.state.runner = state
    yield
    await state.proxies.stop()
    await state.client.aclose()


app = FastAPI(title="vrPipe runner", lifespan=lifespan)


def state_of() -> RunnerState:
    return app.state.runner


def prepare(yaml_text: str) -> tuple[dict[str, Any], list[str]]:
    try:
        loaded = specs.load_spec(yaml_text)
        names = specs.step_names(loaded)
        rewritten = specs.rewrite_spec(loaded)
    except specs.SpecRejected as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    errors = specs.precheck_errors(yaml_text, specs.prechecks(yaml_text, loaded))
    if errors:
        raise HTTPException(status_code=422, detail="; ".join(errors))
    return rewritten, names


def parse_json_output(
    stdout: str, stderr: str, exit_code: int
) -> tuple[dict[str, Any] | None, str]:
    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError:
        detail = (stderr or stdout).strip()[-500:]
        return (
            None,
            f"exploitspec exit {exit_code}, no JSON output: {detail}",
        )
    if not isinstance(parsed, dict):
        return None, "exploitspec JSON output is not an object"
    return parsed, ""


@app.get("/health")
async def health() -> RunnerHealth:
    state = state_of()
    vulnerable, secure = await asyncio.gather(
        executor.target_is_up(state.client, state.settings, "vulnerable"),
        executor.target_is_up(state.client, state.settings, "secure"),
    )
    return RunnerHealth(
        exploitspec_version=state.version,
        vampi_vulnerable=vulnerable,
        vampi_secure=secure,
    )


@app.post("/validate")
async def validate(request: ValidateRequest) -> ValidateResult:
    state = state_of()
    try:
        loaded: dict[str, Any] | None = specs.load_spec(request.yaml)
    except specs.SpecRejected as error:
        return ValidateResult(
            ok=False, errors=[str(error)], prechecks=specs.prechecks(request.yaml, None)
        )
    checks = specs.prechecks(request.yaml, loaded)
    errors = specs.precheck_errors(request.yaml, checks)
    if loaded is not None and not errors:
        try:
            rewritten = specs.rewrite_spec(loaded)
        except specs.SpecRejected as error:
            return ValidateResult(ok=False, errors=[str(error)], prechecks=checks)
        with executor.Workdir() as workdir:
            (workdir / SPEC_FILE).write_text(specs.dump_spec(rewritten))
            try:
                code, stdout, stderr = await executor.run_cli(
                    [executor.BINARY, "validate", SPEC_FILE],
                    str(workdir),
                    executor.new_run_id(),
                    state.settings.timeout_seconds,
                )
            except executor.ExecutionTimeout as error:
                raise HTTPException(status_code=504, detail=str(error)) from error
        if code != 0:
            output = (stdout + "\n" + stderr).strip().splitlines()
            errors.extend(line.strip() for line in output if line.strip())
    return ValidateResult(ok=not errors, errors=errors, prechecks=checks)


@app.post("/run")
async def run(request: RunRequest) -> RunResult:
    state = state_of()
    rewritten, names = prepare(request.yaml)
    port = (
        state.settings.proxy_vulnerable_port
        if request.target == "vulnerable"
        else state.settings.proxy_secure_port
    )
    async with state.lock:
        started = time.perf_counter()
        try:
            await executor.reset_target(state.client, state.settings, request.target)
            state.log.clear()
            with executor.Workdir() as workdir:
                (workdir / SPEC_FILE).write_text(specs.dump_spec(rewritten))
                code, stdout, stderr = await executor.run_cli(
                    [
                        executor.BINARY,
                        "run",
                        "--base-url",
                        f"http://127.0.0.1:{port}",
                        "--format",
                        "json",
                        SPEC_FILE,
                    ],
                    str(workdir),
                    executor.new_run_id(),
                    state.settings.timeout_seconds,
                )
        except executor.ExecutionTimeout as error:
            raise HTTPException(status_code=504, detail=str(error)) from error
        except executor.ResetFailed as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        raw, detail = parse_json_output(stdout, stderr, code)
        duration_ms = executor.elapsed_ms(started)
        if raw is None:
            return mapping.error_run_result(
                detail, code, state.log.snapshot(), duration_ms
            )
        try:
            return mapping.map_run_result(
                raw, names, state.log.snapshot(), code, duration_ms
            )
        except mapping.ExploitSpecOutputError as error:
            return mapping.error_run_result(
                str(error), code, state.log.snapshot(), duration_ms
            )


@app.post("/calibrate")
async def calibrate(request: CalibrateRequest) -> CalibrateResult:
    state = state_of()
    if request.runs > state.settings.max_calibrate_runs:
        raise HTTPException(
            status_code=422,
            detail=f"runs must be at most {state.settings.max_calibrate_runs}",
        )
    rewritten, names = prepare(request.yaml)
    argv = [
        executor.BINARY,
        "calibrate",
        "--vulnerable-url",
        f"http://127.0.0.1:{state.settings.proxy_vulnerable_port}",
        "--fixed-url",
        f"http://127.0.0.1:{state.settings.proxy_secure_port}",
        "--runs",
        str(request.runs),
        "--format",
        "json",
        SPEC_FILE,
    ]
    async with state.lock:
        started = time.perf_counter()
        try:
            await executor.reset_target(state.client, state.settings, "vulnerable")
            await executor.reset_target(state.client, state.settings, "secure")
            state.log.clear()
            with executor.Workdir() as workdir:
                (workdir / SPEC_FILE).write_text(specs.dump_spec(rewritten))
                code, stdout, stderr = await executor.run_cli(
                    argv,
                    str(workdir),
                    executor.new_run_id(),
                    state.settings.calibrate_timeout_seconds,
                )
        except executor.ExecutionTimeout as error:
            raise HTTPException(status_code=504, detail=str(error)) from error
        except executor.ResetFailed as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        raw, detail = parse_json_output(stdout, stderr, code)
        duration_ms = executor.elapsed_ms(started)
        if raw is None:
            return mapping.error_calibrate(
                detail,
                code,
                state.log.snapshot(),
                argv,
                state.version,
                duration_ms,
            )
        return mapping.map_calibrate(
            raw,
            names,
            state.log.snapshot(),
            code,
            argv,
            state.version,
            duration_ms,
        )
