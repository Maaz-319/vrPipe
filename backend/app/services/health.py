import asyncio
from collections.abc import Awaitable

import httpx
import psycopg
from psycopg_pool import AsyncConnectionPool

from app.config import settings
from app.runner_client import RunnerClient
from app.schemas.health import HealthResponse, ServiceState

CHECK_TIMEOUT_SECONDS = 3.0


async def _db_ok(pool: AsyncConnectionPool) -> bool:
    async with pool.connection(timeout=CHECK_TIMEOUT_SECONDS) as conn:
        await conn.execute("SELECT 1")
    return True


async def _omniroute_ok(http: httpx.AsyncClient) -> bool:
    response = await http.get(
        f"{settings.OMNIROUTE_BASE_URL.rstrip('/')}/models",
        headers={"Authorization": f"Bearer {settings.OMNIROUTE_API_KEY}"},
        timeout=CHECK_TIMEOUT_SECONDS,
    )
    return response.is_success


async def _state(check: Awaitable[bool]) -> ServiceState:
    try:
        ok = await asyncio.wait_for(check, CHECK_TIMEOUT_SECONDS + 1)
    except (httpx.HTTPError, psycopg.Error, TimeoutError, OSError):
        return "error"
    return "ok" if ok else "error"


async def check_health(
    pool: AsyncConnectionPool, runner: RunnerClient, http: httpx.AsyncClient
) -> HealthResponse:
    """Check Postgres, the runner and OmniRoute concurrently. RAG is stale until indexing lands."""
    db, runner_state, omniroute = await asyncio.gather(
        _state(_db_ok(pool)),
        _state(runner.health(CHECK_TIMEOUT_SECONDS)),
        _state(_omniroute_ok(http)),
    )
    return HealthResponse(
        status="ok" if db == "ok" and runner_state == "ok" else "error",
        db=db,
        runner=runner_state,
        omniroute=omniroute,
        rag="stale",
    )
