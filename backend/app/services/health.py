import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Literal

import httpx
import psycopg
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.runner_client import Runner
from app.schemas.health import HealthResponse, ServiceState

CHECK_TIMEOUT_SECONDS = 3.0
logger = logging.getLogger(__name__)

type RagModelCheck = Callable[[], Awaitable[list[str]]]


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


async def rag_models_match(check: RagModelCheck, *, log_mismatch: bool = False) -> bool:
    mismatches = await check()
    if mismatches and log_mismatch:
        logger.error(
            "Stored embeddings use a different model in collections: %s",
            ", ".join(mismatches),
        )
    return not mismatches


async def rag_model_state(
    check: RagModelCheck | None, *, log_mismatch: bool = False
) -> Literal["ok", "stale"]:
    if check is None:
        return "stale"
    try:
        matched = await asyncio.wait_for(
            rag_models_match(check, log_mismatch=log_mismatch), CHECK_TIMEOUT_SECONDS
        )
    except (SQLAlchemyError, psycopg.Error, TimeoutError, OSError):
        if log_mismatch:
            logger.error("Could not check the stored embedding model")
        return "stale"
    return "ok" if matched else "stale"


async def check_health(
    pool: AsyncConnectionPool,
    runner: Runner,
    http: httpx.AsyncClient,
    rag_model_check: RagModelCheck | None = None,
) -> HealthResponse:
    """Check service connectivity and the configured RAG model concurrently."""
    db, runner_state, omniroute, rag = await asyncio.gather(
        _state(_db_ok(pool)),
        _state(runner.health(CHECK_TIMEOUT_SECONDS)),
        _state(_omniroute_ok(http)),
        rag_model_state(rag_model_check),
    )
    return HealthResponse(
        status="ok" if db == "ok" and runner_state == "ok" else "error",
        db=db,
        runner=runner_state,
        omniroute=omniroute,
        rag=rag,
    )
