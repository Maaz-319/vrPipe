import asyncio

from langchain_core.runnables import RunnableConfig

from app.agent.schemas.enums import RunTarget
from app.agent.schemas.runner import CalibrateResult, RunResult, ValidateResult
from app.runner_client import Runner

RUNNER_CONFIG_KEY = "runner"
SANDBOX_LOCK = asyncio.Lock()


class MissingRunnerError(KeyError):
    """The graph ran without a runner in `config["configurable"]`."""


class SandboxRunner:
    """A runner that holds the process-wide sandbox lock for calls that touch VAmPI (calibrate, run)."""

    def __init__(self, inner: Runner) -> None:
        self.inner = inner

    async def health(self, timeout: float) -> bool:
        return await self.inner.health(timeout)

    async def validate(self, spec_yaml: str) -> ValidateResult:
        return await self.inner.validate(spec_yaml)

    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult:
        async with SANDBOX_LOCK:
            return await self.inner.calibrate(spec_yaml, runs)

    async def run(self, spec_yaml: str, target: RunTarget) -> RunResult:
        async with SANDBOX_LOCK:
            return await self.inner.run(spec_yaml, target)


def runner_from(config: RunnableConfig) -> Runner:
    """The runner a node must use for every runner call. Calibrate and run already hold the sandbox lock."""
    runner = config.get("configurable", {}).get(RUNNER_CONFIG_KEY)
    if runner is None:
        raise MissingRunnerError(RUNNER_CONFIG_KEY)
    return runner
