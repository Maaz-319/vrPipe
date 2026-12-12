import httpx
import pytest

import executor
from config import Settings


def settings() -> Settings:
    return Settings(
        vampi_vulnerable_url="http://vulnerable",
        vampi_secure_url="http://secure",
        timeout_seconds=10,
        calibrate_timeout_seconds=20,
    )


async def _no_sleep(seconds: float) -> None:
    return None


async def test_reset_target_retries_until_200(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(executor.asyncio, "sleep", _no_sleep)
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) < 3:
            return httpx.Response(500)
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await executor.reset_target(client, settings(), "vulnerable")

    assert calls == ["/createdb", "/createdb", "/createdb"]


async def test_reset_target_gives_up_after_the_configured_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(executor.asyncio, "sleep", _no_sleep)
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(executor.ResetFailed):
            await executor.reset_target(client, settings(), "secure")

    assert len(calls) == settings().reset_attempts


async def test_reset_target_retries_a_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(executor.asyncio, "sleep", _no_sleep)
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await executor.reset_target(client, settings(), "vulnerable")

    assert len(calls) == 2


async def test_read_version_falls_back_when_the_binary_times_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def burst(*args: object, **kwargs: object) -> tuple[int, str, str]:
        raise executor.ExecutionTimeout("slow")

    monkeypatch.setattr(executor, "run_cli", burst)

    assert await executor.read_version() == "unknown"


async def test_read_version_falls_back_when_the_binary_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def missing(*args: object, **kwargs: object) -> tuple[int, str, str]:
        raise FileNotFoundError("exploitspec")

    monkeypatch.setattr(executor, "run_cli", missing)

    assert await executor.read_version() == "unknown"
