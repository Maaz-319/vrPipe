import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.ext.asyncio import create_async_engine

from app.agent.graph import build_graph
from app.api import eval as eval_api
from app.api import health, reports
from app.api import settings as settings_api
from app.api.deps import require_token
from app.api.problems import register_problem_handlers
from app.config import settings
from app.db.session import SessionMaker
from app.rag.runtime import build_store, rag_collections
from app.rag.stores import PostgresVectorStore
from app.runner_client import RunnerClient
from app.services.events import EventBus
from app.services.github import GitHubService
from app.services.health import RagModelCheck, rag_model_state
from app.services.jobs import JobRunner

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_OPEN_TIMEOUT_SECONDS = 10
CHECKPOINT_POOL_SIZE = 4


async def open_checkpointer() -> tuple[
    AsyncConnectionPool[AsyncConnection[DictRow]], AsyncPostgresSaver
]:
    """Open the LangGraph checkpointer on its own pool and create its tables."""
    pool = AsyncConnectionPool(
        settings.DATABASE_URL,
        open=False,
        max_size=CHECKPOINT_POOL_SIZE,
        connection_class=AsyncConnection[DictRow],
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    await pool.open(wait=True, timeout=DB_OPEN_TIMEOUT_SECONDS)
    saver = AsyncPostgresSaver(pool)
    await saver.setup()
    return pool, saver


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the DB pool (fail fast if Postgres is unreachable), the RAG store, the HTTP client and the job runner."""
    if not settings.API_TOKEN:
        logger.warning("API_TOKEN is empty: every protected endpoint will return 401")
    pool = AsyncConnectionPool(settings.DATABASE_URL, open=False)
    await pool.open(wait=True, timeout=DB_OPEN_TIMEOUT_SECONDS)
    async with pool.connection() as conn:
        await conn.execute("SELECT 1")
    http = httpx.AsyncClient()
    app.state.pool = pool
    app.state.http = http
    runner = RunnerClient(http, settings.RUNNER_URL)
    app.state.runner = runner
    rag_engine = create_async_engine(settings.sqlalchemy_url)
    checkpoint_pool, saver = await open_checkpointer()
    events = EventBus(SessionMaker)
    app.state.events = events
    jobs: JobRunner | None = None
    try:
        app.state.github = GitHubService(
            http,
            settings.GITHUB_REPO,
            settings.GITHUB_TOKEN,
            settings.GITHUB_BASE_BRANCH,
        )
        store: PostgresVectorStore | None = None
        if app.state.rag_model_check is None:
            store = build_store(rag_engine, rag_collections())
            await store.initialize()
            app.state.rag_store = store
            app.state.rag_model_check = store.mismatched_collections
        jobs = JobRunner(
            build_graph(saver), events, SessionMaker, runner, store, app.state.github
        )
        app.state.jobs = jobs
        rag_model_check: RagModelCheck = app.state.rag_model_check
        await rag_model_state(rag_model_check, log_mismatch=True)
        await jobs.recover()
        yield
    finally:
        if jobs is not None:
            await jobs.shutdown()
        await checkpoint_pool.close()
        await rag_engine.dispose()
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
