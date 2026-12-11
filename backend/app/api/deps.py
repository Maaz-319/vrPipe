import secrets
from typing import Annotated

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langgraph.graph.state import CompiledStateGraph
from psycopg_pool import AsyncConnectionPool

from app.api.problems import ProblemError
from app.config import settings
from app.runner_client import Runner
from app.services.events import EventBus
from app.services.github import GitHubService
from app.services.jobs import JobRunner

bearer_scheme = HTTPBearer(auto_error=False)


def require_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> None:
    """Reject the call unless it carries Authorization: Bearer API_TOKEN.

    An empty API_TOKEN rejects every call.
    """
    expected = settings.API_TOKEN
    supplied = credentials.credentials if credentials else ""
    if not expected or not secrets.compare_digest(supplied.encode(), expected.encode()):
        raise ProblemError(
            "unauthorized",
            "Missing or invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_pool(request: Request) -> AsyncConnectionPool:
    return request.app.state.pool


def get_runner(request: Request) -> Runner:
    return request.app.state.runner


def get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http


def get_github(request: Request) -> GitHubService:
    return request.app.state.github


def get_jobs(request: Request) -> JobRunner:
    return request.app.state.jobs


def get_events(request: Request) -> EventBus:
    return request.app.state.events


def get_graph(request: Request) -> CompiledStateGraph:
    return request.app.state.jobs.graph
