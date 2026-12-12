import asyncio
import os
import tempfile
import time
import uuid
from pathlib import Path

import httpx

from config import Settings
from models import RunTarget

BINARY = "exploitspec"


class ExecutionTimeout(RuntimeError):
    pass


class ResetFailed(RuntimeError):
    pass


def new_run_id() -> str:
    return f"r{uuid.uuid4().hex[:12]}"


async def run_cli(
    argv: list[str], cwd: str, run_id: str, timeout: float
) -> tuple[int, str, str]:
    process = await asyncio.create_subprocess_exec(
        *argv,
        cwd=cwd,
        env={
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "RUN_ID": run_id,
        },
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError as error:
        process.kill()
        await process.wait()
        raise ExecutionTimeout(
            f"exploitspec did not finish within {timeout:.0f} s"
        ) from error
    return (
        process.returncode or 0,
        stdout.decode(errors="replace"),
        stderr.decode(errors="replace"),
    )


async def read_version() -> str:
    try:
        code, stdout, stderr = await run_cli(
            [BINARY, "version"], tempfile.gettempdir(), "unused", 10
        )
    except (ExecutionTimeout, OSError):
        return "unknown"
    text = (stdout or stderr).strip()
    return text.splitlines()[0] if code == 0 and text else "unknown"


def upstream_url(settings: Settings, target: RunTarget) -> str:
    return (
        settings.vampi_vulnerable_url
        if target == "vulnerable"
        else settings.vampi_secure_url
    )


async def reset_target(
    client: httpx.AsyncClient, settings: Settings, target: RunTarget
) -> None:
    url = f"{upstream_url(settings, target)}/createdb"
    for attempt in range(settings.reset_attempts):
        try:
            response = await client.get(url, timeout=settings.reset_timeout_seconds)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if attempt + 1 < settings.reset_attempts:
            await asyncio.sleep(0.2 * (attempt + 1))
    raise ResetFailed(
        f"{target} VAmPI did not reset after {settings.reset_attempts} attempts"
    )


async def target_is_up(
    client: httpx.AsyncClient, settings: Settings, target: RunTarget
) -> bool:
    try:
        response = await client.get(f"{upstream_url(settings, target)}/")
    except httpx.HTTPError:
        return False
    return response.status_code == 200


class Workdir:
    def __enter__(self) -> Path:
        self._dir = tempfile.TemporaryDirectory(prefix="vrpipe-runner-")
        return Path(self._dir.name)

    def __exit__(self, *exc: object) -> None:
        self._dir.cleanup()


def elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
