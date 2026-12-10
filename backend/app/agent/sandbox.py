import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langchain_core.runnables import RunnableConfig

from app.agent.schemas.enums import RunTarget
from app.agent.schemas.runner import CalibrateResult, RunResult, ValidateResult
from app.runner_client import Runner

RUNNER_CONFIG_KEY = "runner"
SANDBOX_LOCK = asyncio.Lock()

logger = logging.getLogger(__name__)


class MissingRunnerError(KeyError):
    """The graph ran without a runner in `config["configurable"]`."""


@asynccontextmanager
async def _sandbox_lock(call: str) -> AsyncIterator[None]:
    if SANDBOX_LOCK.locked():
        logger.info("%s waits for the sandbox lock", call)
    async with SANDBOX_LOCK:
        logger.info("%s holds the sandbox lock", call)
        try:
            yield
        finally:
            logger.info("%s released the sandbox lock", call)


class SandboxRunner:
    """A runner that holds the process-wide sandbox lock for calls that touch VAmPI (calibrate, run)."""

    def __init__(self, inner: Runner) -> None:
        self.inner = inner

    async def health(self, timeout: float) -> bool:
        return await self.inner.health(timeout)

    async def validate(self, spec_yaml: str) -> ValidateResult:
        return await self.inner.validate(spec_yaml)

    async def calibrate(self, spec_yaml: str, runs: int) -> CalibrateResult:
        async with _sandbox_lock("calibrate"):
            return await self.inner.calibrate(spec_yaml, runs)

    async def run(self, spec_yaml: str, target: RunTarget) -> RunResult:
        async with _sandbox_lock("run"):
            return await self.inner.run(spec_yaml, target)


def runner_from(config: RunnableConfig) -> Runner:
    """The runner a node must use for every runner call. Calibrate and run already hold the sandbox lock."""
    runner = config.get("configurable", {}).get(RUNNER_CONFIG_KEY)
    if runner is None:
        raise MissingRunnerError(RUNNER_CONFIG_KEY)
    return runner
