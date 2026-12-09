import socket
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import LiteralString

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings

TEST_DB = "vrpipe_test"
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
HOST_LOOPBACK = "127.0.0.1"


def _reachable_database_url(url: str) -> str:
    """The URL, with its host swapped for the loopback when the Compose host name doesn't resolve (tests run on the host)."""
    parsed = make_url(url)
    try:
        socket.getaddrinfo(parsed.host or HOST_LOOPBACK, parsed.port)
    except socket.gaierror:
        return parsed.set(host=HOST_LOOPBACK).render_as_string(hide_password=False)
    return url


settings.DATABASE_URL = _reachable_database_url(settings.DATABASE_URL)


def _admin_dsn() -> str:
    return settings.DATABASE_URL


def _test_dsn() -> str:
    return (
        make_url(settings.DATABASE_URL)
        .set(database=TEST_DB)
        .render_as_string(hide_password=False)
    )


def alembic_config() -> Config:
    """Alembic config pointed at the throwaway test database."""
    config = Config(str(ALEMBIC_INI))
    url = make_url(_test_dsn()).set(drivername="postgresql+psycopg")
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    return config


def run_sql(sql: LiteralString) -> list[tuple]:
    with psycopg.connect(_test_dsn(), autocommit=True) as conn:
        cur = conn.execute(sql)
        return cur.fetchall() if cur.description else []


@pytest.fixture(scope="session", autouse=True)
def test_database() -> Iterator[None]:
    try:
        admin = psycopg.connect(_admin_dsn(), autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"postgres not reachable: {exc}")
    with admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
    command.upgrade(alembic_config(), "head")
    yield
    with psycopg.connect(_admin_dsn(), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    url = make_url(_test_dsn()).set(drivername="postgresql+psycopg")
    engine = create_async_engine(url)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
        await session.rollback()
    await engine.dispose()


@pytest.fixture
async def session_maker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    url = make_url(_test_dsn()).set(drivername="postgresql+psycopg")
    engine = create_async_engine(url)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def saver() -> AsyncIterator[AsyncPostgresSaver]:
    """A checkpointer on the test database. Afterwards it drops its tables and every committed report."""
    async with AsyncPostgresSaver.from_conn_string(_test_dsn()) as saver:
        await saver.setup()
        yield saver
    run_sql("DELETE FROM reports")
    run_sql(
        "DROP TABLE checkpoints, checkpoint_blobs, checkpoint_writes, checkpoint_migrations"
    )
