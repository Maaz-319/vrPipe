import asyncio
import contextlib
import time
from collections.abc import Iterator

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from models import Exchange, RunTarget

BODY_CAP_BYTES = 8 * 1024
START_TIMEOUT_SECONDS = 10.0
REQUEST_HEADERS_DROPPED = {"host", "content-length", "connection", "accept-encoding"}
RESPONSE_HEADERS_DROPPED = {
    "content-length",
    "content-encoding",
    "transfer-encoding",
    "connection",
}
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    return {
        name: "Bearer <redacted>" if name.lower() == "authorization" else value
        for name, value in headers.items()
    }


def cap_body(body: bytes) -> str | None:
    if not body:
        return None
    return body[:BODY_CAP_BYTES].decode("utf-8", errors="replace")


class ExchangeLog:
    def __init__(self) -> None:
        self._items: list[Exchange] = []
        self._seq = 0

    def clear(self) -> None:
        self._items = []
        self._seq = 0

    def add(
        self,
        target: RunTarget,
        method: str,
        path: str,
        status: int | None,
        request_headers: dict[str, str],
        request_body: bytes,
        response_body: bytes,
        ms: int,
    ) -> None:
        self._seq += 1
        self._items.append(
            Exchange(
                seq=self._seq,
                target=target,
                method=method,
                path=path,
                status=status,
                request_headers=redact_headers(request_headers),
                request_body=cap_body(request_body),
                response_body=cap_body(response_body),
                ms=ms,
            )
        )

    def snapshot(self) -> list[Exchange]:
        return list(self._items)


def build_proxy_app(
    target: RunTarget, upstream: str, log: ExchangeLog, client: httpx.AsyncClient
) -> Starlette:
    async def forward(request: Request) -> Response:
        raw_path = request.scope.get("raw_path") or request.url.path.encode()
        path = raw_path.decode()
        if request.url.query:
            path = f"{path}?{request.url.query}"
        body = await request.body()
        headers = dict(request.headers)
        outgoing = {
            k: v for k, v in headers.items() if k.lower() not in REQUEST_HEADERS_DROPPED
        }
        started = time.perf_counter()
        try:
            upstream_response = await client.request(
                request.method, f"{upstream}{path}", headers=outgoing, content=body
            )
        except httpx.HTTPError:
            elapsed = int((time.perf_counter() - started) * 1000)
            log.add(target, request.method, path, None, headers, body, b"", elapsed)
            return Response(b"upstream unreachable", status_code=502)
        elapsed = int((time.perf_counter() - started) * 1000)
        log.add(
            target,
            request.method,
            path,
            upstream_response.status_code,
            headers,
            body,
            upstream_response.content,
            elapsed,
        )
        return Response(
            upstream_response.content,
            status_code=upstream_response.status_code,
            headers={
                k: v
                for k, v in upstream_response.headers.items()
                if k.lower() not in RESPONSE_HEADERS_DROPPED
            },
        )

    return Starlette(routes=[Route("/{path:path}", forward, methods=METHODS)])


class EmbeddedServer(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield

    def install_signal_handlers(self) -> None:
        return None


class ProxyPair:
    def __init__(self, apps: list[tuple[Starlette, int]]) -> None:
        self._servers = [
            EmbeddedServer(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    log_level="warning",
                    access_log=False,
                )
            )
            for app, port in apps
        ]
        self._tasks: list[asyncio.Task[None]] = []

    async def start(self) -> None:
        self._tasks = [asyncio.create_task(server.serve()) for server in self._servers]
        loop = asyncio.get_running_loop()
        deadline = loop.time() + START_TIMEOUT_SECONDS
        for server in self._servers:
            while not server.started:
                if loop.time() > deadline:
                    raise RuntimeError("a logging proxy did not start")
                await asyncio.sleep(0.02)

    async def stop(self) -> None:
        for server in self._servers:
            server.should_exit = True
        await asyncio.gather(*self._tasks, return_exceptions=True)
