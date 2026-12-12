import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from unittest.mock import patch

import httpx
import pytest
from pydantic import SecretStr
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.deps import get_github, require_token
from app.db.models import Report
from app.db.session import get_session
from app.main import create_app
from app.schemas.reports import PrStatusResponse
from app.services.github import GitHubService

REPORT_ID = "VR-9001"
ROUTE = f"/api/reports/{REPORT_ID}/pr-status"
TOKEN = "synthetic-token"
PR_URL = "https://github.com/example/synthetic/pull/7"


@asynccontextmanager
async def status_client(
    handler: Callable[[httpx.Request], httpx.Response],
    number: int | None = 7,
    token: str = TOKEN,
) -> AsyncIterator[httpx.AsyncClient]:
    report = Report(
        id=REPORT_ID, source="app", status="approved_closed", original_md="Synthetic"
    )
    report.pr_number = number
    app = create_app()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as upstream:
        github = GitHubService(upstream, "example/synthetic", SecretStr(token))

        async def get_synthetic_github() -> GitHubService:
            return github

        async def authenticate() -> None:
            return None

        async def unused_session() -> AsyncIterator[AsyncSession]:
            async with AsyncSession() as session:
                yield session

        app.dependency_overrides.update(
            {
                get_github: get_synthetic_github,
                require_token: authenticate,
                get_session: unused_session,
            }
        )
        with patch(
            "app.services.reports.get_report_or_404", autospec=True, return_value=report
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                yield client


async def test_pr_status_combines_checks_and_caches_for_30_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = 0
    pr_reads = 0
    monkeypatch.setattr("app.services.github.monotonic", lambda: clock)

    def github(request: httpx.Request) -> httpx.Response:
        nonlocal pr_reads
        assert request.method == "GET" and request.url.host == "api.github.com"
        path = request.url.path
        if path.endswith("/pulls/7"):
            pr_reads += 1
            assert request.headers["authorization"] == f"Bearer {TOKEN}"
            return httpx.Response(
                200,
                json={
                    "state": "open" if pr_reads == 1 else "closed",
                    "merged": pr_reads > 1,
                    "head": {"sha": "synthetic-commit"},
                },
            )
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        if path.endswith("/commits/synthetic-commit/status"):
            return httpx.Response(200, json={"state": "success", "total_count": 1})
        assert path.endswith("/commits/synthetic-commit/check-runs")
        if pr_reads > 1 and request.url.params["page"] == "1":
            return httpx.Response(
                200,
                headers={"link": '<https://example.invalid>; rel="next"'},
                json={"check_runs": [{"status": "completed", "conclusion": "success"}]},
            )
        run = (
            {"status": "queued", "conclusion": None}
            if pr_reads == 1
            else {"status": "completed", "conclusion": "failure"}
        )
        return httpx.Response(200, json={"check_runs": [run]})

    async with status_client(github) as client:
        first, concurrent = await asyncio.gather(client.get(ROUTE), client.get(ROUTE))
        assert first.status_code == concurrent.status_code == 200
        status = PrStatusResponse.model_validate_json(first.content)
        assert (status.state, status.checks) == ("open", "pending")
        assert status.pr_url == PR_URL and status.checks_url == f"{PR_URL}/checks"
        assert first.json() == concurrent.json() and pr_reads == 1

        clock = 29
        assert (await client.get(ROUTE)).json() == first.json()
        assert pr_reads == 1

        clock = 30
        refreshed = await client.get(ROUTE)
        assert refreshed.status_code == 200
        status = PrStatusResponse.model_validate_json(refreshed.content)
        assert (status.state, status.checks) == ("merged", "failure")
        assert pr_reads == 2


@pytest.mark.parametrize("number", [None, 7])
async def test_pr_status_returns_problem_when_no_pr_exists(number: int | None) -> None:
    def github(request: httpx.Request) -> httpx.Response:
        assert number is not None and request.url.path.endswith(f"/pulls/{number}")
        return httpx.Response(404)

    async with status_client(github, number) as client:
        response = await client.get(ROUTE)

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "not_found"
    assert response.json()["report_id"] == REPORT_ID


@pytest.mark.parametrize(
    ("upstream_status", "headers", "delays"),
    [(503, {}, [1, 2, 4]), (429, {"retry-after": "2"}, [2, 2, 4]), (401, {}, [])],
)
async def test_pr_status_sanitizes_errors_and_retries_transient_failures(
    upstream_status: int, headers: dict[str, str], delays: list[int]
) -> None:
    attempts = 0

    def github(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        assert request.url.path.endswith("/pulls/7")
        attempts += 1
        return httpx.Response(upstream_status, headers=headers, text=TOKEN)

    async with status_client(github) as client:
        with patch("app.services.github.asyncio.sleep", autospec=True) as sleep:
            response = await client.get(ROUTE)

    assert attempts == len(delays) + 1
    assert [call.args[0] for call in sleep.await_args_list] == delays
    assert response.status_code == 502
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "github_unavailable"
    assert TOKEN not in response.text


async def test_pr_status_without_a_token_skips_status_and_caches_for_180_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = 0
    paths: list[str] = []
    monkeypatch.setattr("app.services.github.monotonic", lambda: clock)

    def github(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in request.headers
        path = request.url.path
        paths.append(path)
        if path.endswith("/pulls/7"):
            return httpx.Response(
                200,
                json={
                    "state": "open",
                    "merged": False,
                    "head": {"sha": "synthetic-commit"},
                },
            )
        assert path.endswith("/commits/synthetic-commit/check-runs")
        return httpx.Response(
            200,
            json={"check_runs": [{"status": "completed", "conclusion": "success"}]},
        )

    async with status_client(github, token="") as client:
        first = await client.get(ROUTE)
        assert first.status_code == 200
        assert first.json()["checks"] == "success"
        assert not any(path.endswith("/status") for path in paths)
        reads = len(paths)

        clock = 179
        await client.get(ROUTE)
        assert len(paths) == reads

        clock = 180
        await client.get(ROUTE)
        assert len(paths) == 2 * reads


async def test_pr_status_gives_up_after_the_overall_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.services.github.FETCH_DEADLINE_SECONDS", 0.01)

    def github(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async with status_client(github) as client:
        response = await client.get(ROUTE)

    assert response.status_code == 502
    assert response.json()["code"] == "github_unavailable"
    assert "took too long" in response.text
