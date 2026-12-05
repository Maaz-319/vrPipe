import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from psycopg_pool import AsyncConnectionPool

from app.api import eval as eval_api
from app.api import health, reports
from app.api import settings as settings_api
from app.api.deps import require_token
from app.api.problems import register_problem_handlers
from app.config import settings
from app.runner_client import RunnerClient
from app.services.health import RagModelCheck, rag_model_state

logger = logging.getLogger(__name__)

DB_OPEN_TIMEOUT_SECONDS = 10


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the DB pool (fail fast if Postgres is unreachable) and the shared HTTP client."""
    if not settings.API_TOKEN:
        logger.warning("API_TOKEN is empty: every protected endpoint will return 401")
    pool = AsyncConnectionPool(settings.DATABASE_URL, open=False)
    await pool.open(wait=True, timeout=DB_OPEN_TIMEOUT_SECONDS)
    async with pool.connection() as conn:
        await conn.execute("SELECT 1")
    http = httpx.AsyncClient()
    app.state.pool = pool
    app.state.http = http
    app.state.runner = RunnerClient(http, settings.RUNNER_URL)
    try:
        rag_model_check: RagModelCheck | None = app.state.rag_model_check
        await rag_model_state(rag_model_check, log_mismatch=True)
        yield
    finally:
        await http.aclose()
        await pool.close()


def create_app(*, rag_model_check: RagModelCheck | None = None) -> FastAPI:
    """Build the FastAPI app: CORS, problem+json errors and the /api routers."""
    app = FastAPI(title="vrPipe", lifespan=lifespan)
    app.state.rag_model_check = rag_model_check
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_ORIGIN],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
    )
    register_problem_handlers(app)

    protected = APIRouter(dependencies=[Depends(require_token)])
    protected.include_router(reports.router)
    protected.include_router(settings_api.router)
    protected.include_router(eval_api.router)

    app.include_router(health.router, prefix="/api")
    app.include_router(protected, prefix="/api")
    return app


app = create_app()
