import asyncio

import pytest

from app.agent import sandbox
from app.agent.sandbox import MissingRunnerError, SandboxRunner, runner_from
from app.agent.schemas.enums import RunTarget
from app.agent.schemas.runner import CalibrateResult, RunResult, ValidateResult
from app.runner_client import FakeRunner

CALL_SECONDS = 0.05
FREE_CALL_TIMEOUT_SECONDS = 1


class OverlapTrackingRunner(FakeRunner):
    def __init__(self) -> None:
        super().__init__("accepted")
        self.active = 0
        self.max_active = 0

    async def _track(self) -> None:
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(CALL_SECONDS)
        self.active -= 1

    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult:
        await self._track()
        return await super().calibrate(spec_yaml, runs)

    async def run(self, spec_yaml: str, target: RunTarget) -> RunResult:
        await self._track()
        return await super().run(spec_yaml, target)


@pytest.fixture(autouse=True)
def fresh_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandbox, "SANDBOX_LOCK", asyncio.Lock())


async def test_calibrate_and_run_never_overlap_across_runners() -> None:
    inner = OverlapTrackingRunner()
    first, second = SandboxRunner(inner), SandboxRunner(inner)
    await asyncio.gather(
        first.calibrate("id: x", 2),
        second.calibrate("id: x", 2),
        first.run("id: x", "vulnerable"),
        second.run("id: x", "secure"),
    )
    assert inner.max_active == 1


async def test_validate_and_health_skip_the_lock() -> None:
    runner = SandboxRunner(FakeRunner("accepted"))
    async with sandbox.SANDBOX_LOCK:
        async with asyncio.timeout(FREE_CALL_TIMEOUT_SECONDS):
            result = await runner.validate("id: x")
            healthy = await runner.health(FREE_CALL_TIMEOUT_SECONDS)
    assert isinstance(result, ValidateResult)
    assert healthy


def test_runner_from_reads_the_config() -> None:
    runner = SandboxRunner(FakeRunner("accepted"))
    assert runner_from({"configurable": {sandbox.RUNNER_CONFIG_KEY: runner}}) is runner
    with pytest.raises(MissingRunnerError):
        runner_from({"configurable": {}})
