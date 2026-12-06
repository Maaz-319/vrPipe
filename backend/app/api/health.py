from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Request
from psycopg_pool import AsyncConnectionPool

from app.api.deps import get_http, get_pool, get_runner
from app.runner_client import Runner
from app.schemas.health import HealthResponse
from app.services.health import check_health

router = APIRouter(tags=["health"])


@router.get("/health", operation_id="getHealth")
async def health(
    request: Request,
    pool: Annotated[AsyncConnectionPool, Depends(get_pool)],
    runner: Annotated[Runner, Depends(get_runner)],
    http: Annotated[httpx.AsyncClient, Depends(get_http)],
) -> HealthResponse:
    return await check_health(pool, runner, http, request.app.state.rag_model_check)
