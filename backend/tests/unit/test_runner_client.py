from collections.abc import AsyncIterator, Callable

import httpx
import pytest

from app.runner_client import RunnerClient

Handler = Callable[[httpx.Request], httpx.Response]

VALIDATE = {
    "ok": True,
    "errors": [],
    "prechecks": {
        "has_oracle": True,
        "oracle_last": True,
        "size_ok": True,
        "placeholders_ok": True,
    },
}


@pytest.fixture
async def make_runner() -> AsyncIterator[Callable[[Handler], RunnerClient]]:
    clients: list[httpx.AsyncClient] = []

    def make(handler: Handler) -> RunnerClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        clients.append(http)
        return RunnerClient(http, "http://runner", retry_delay=0)

    yield make

    for http in clients:
        await http.aclose()


async def test_validate_retries_a_server_error_once(
    make_runner: Callable[[Handler], RunnerClient],
) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(503, json={"detail": "reset failed"})
        return httpx.Response(200, json=VALIDATE)

    result = await make_runner(handler).validate("id: x")

    assert result.ok is True
    assert calls == ["/validate", "/validate"]


async def test_validate_gives_up_after_one_retry(
    make_runner: Callable[[Handler], RunnerClient],
) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(500)

    with pytest.raises(httpx.HTTPStatusError):
        await make_runner(handler).validate("id: x")

    assert len(calls) == 2


async def test_validate_does_not_retry_a_gateway_timeout(
    make_runner: Callable[[Handler], RunnerClient],
) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(504, json={"detail": "spec did not finish"})

    with pytest.raises(httpx.HTTPStatusError):
        await make_runner(handler).validate("id: x")

    assert len(calls) == 1


async def test_validate_retries_a_connection_error(
    make_runner: Callable[[Handler], RunnerClient],
) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 1:
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json=VALIDATE)

    result = await make_runner(handler).validate("id: x")

    assert result.ok is True
    assert len(calls) == 2
