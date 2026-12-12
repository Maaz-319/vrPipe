import asyncio
import re
from collections import OrderedDict
from datetime import UTC, datetime
from time import monotonic, time
from typing import Literal
from urllib.parse import quote
from weakref import WeakValueDictionary

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from app.schemas.reports import PrStatusResponse

STATUS_TTL_SECONDS = 30
PUBLIC_STATUS_TTL_SECONDS = 180
FETCH_DEADLINE_SECONDS = 20
STATUS_CACHE_SIZE = 512
REQUEST_TIMEOUT_SECONDS = 10
MAX_RETRIES = 3
MAX_RETRY_DELAY_SECONDS = 10


class GitHubError(Exception):
    """A GitHub error with a public-safe message and no upstream response attached."""

    def __init__(
        self, message: str, *, retryable: bool = False, delay: float = 0
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.delay = delay


class PullRequestNotFound(GitHubError):
    pass


class _Head(BaseModel):
    sha: str


class _PullRequest(BaseModel):
    state: Literal["open", "closed"]
    merged: bool
    head: _Head


class _CombinedStatus(BaseModel):
    state: Literal["pending", "success", "failure"]
    total_count: int


class _CheckRun(BaseModel):
    status: str
    conclusion: str | None


class _CheckPage(BaseModel):
    check_runs: list[_CheckRun]


class GitHubService:
    """Read GitHub pull request state and checks.

    With a token every call is authenticated and cached for 30 s. Without one, calls
    use GitHub's 60/hour anonymous limit, so results are cached for 180 s and the
    legacy commit status call is skipped (checks come from check-runs only).
    """

    def __init__(self, http: httpx.AsyncClient, repo: str, token: SecretStr) -> None:
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("GITHUB_REPO must be a GitHub owner/repository")
        self._http = http
        self._api = f"https://api.github.com/repos/{repo}"
        self._web = f"https://github.com/{repo}"
        self._token = token
        self._authenticated = bool(token.get_secret_value())
        self._ttl = (
            STATUS_TTL_SECONDS if self._authenticated else PUBLIC_STATUS_TTL_SECONDS
        )
        self._cache: OrderedDict[str, tuple[int, float, PrStatusResponse]] = (
            OrderedDict()
        )
        self._status_locks: WeakValueDictionary[str, asyncio.Lock] = (
            WeakValueDictionary()
        )

    async def _get(
        self,
        path: str,
        *,
        params: dict[str, str | int] | None = None,
        allow_not_found: bool = False,
    ) -> httpx.Response:
        headers = {"Accept": "application/vnd.github+json"}
        if self._authenticated:
            headers["Authorization"] = f"Bearer {self._token.get_secret_value()}"
        try:
            response = await self._http.get(
                f"{self._api}/{path}",
                params=params,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS,
                follow_redirects=False,
            )
        except httpx.RequestError:
            raise GitHubError("Could not reach GitHub", retryable=True) from None
        if response.is_success or (allow_not_found and response.status_code == 404):
            return response
        status = response.status_code
        if status == 429 or (
            status == 403
            and (
                "retry-after" in response.headers
                or response.headers.get("x-ratelimit-remaining") == "0"
                or "rate limit" in response.text.lower()
            )
        ):
            wait = response.headers.get("retry-after", "")
            reset = response.headers.get("x-ratelimit-reset", "")
            delay = 60.0
            if re.fullmatch(r"[0-9]{1,10}", wait):
                delay = float(wait)
            elif response.headers.get("x-ratelimit-remaining") == "0" and re.fullmatch(
                r"[0-9]{1,12}", reset
            ):
                delay = max(0, float(reset) - time())
            raise GitHubError("GitHub rate limit reached", retryable=True, delay=delay)
        if status in (401, 403):
            raise GitHubError("GitHub denied access. Check the repository permissions.")
        raise GitHubError(f"GitHub returned HTTP {status}", retryable=status >= 500)

    async def _fetch_with_retry(self, number: int) -> PrStatusResponse:
        for attempt in range(MAX_RETRIES + 1):
            try:
                return await self._fetch_status(number)
            except GitHubError as error:
                if (
                    not error.retryable
                    or attempt == MAX_RETRIES
                    or error.delay > MAX_RETRY_DELAY_SECONDS
                ):
                    raise
                await asyncio.sleep(max(2**attempt, error.delay))
            except ValidationError:
                raise GitHubError("GitHub returned an unexpected response") from None
        raise AssertionError("GitHub retries exhausted")

    async def status(self, report_id: str, number: int) -> PrStatusResponse:
        """Cache successful reads by report and PR number; coalesce concurrent reads."""
        lock = self._status_locks.setdefault(report_id, asyncio.Lock())
        async with lock:
            cached = self._cache.get(report_id)
            if cached is not None and cached[0] == number and cached[1] > monotonic():
                self._cache.move_to_end(report_id)
                return cached[2].model_copy()
            try:
                async with asyncio.timeout(FETCH_DEADLINE_SECONDS):
                    result = await self._fetch_with_retry(number)
            except TimeoutError:
                raise GitHubError("GitHub took too long to answer") from None
            self._cache[report_id] = (number, monotonic() + self._ttl, result)
            self._cache.move_to_end(report_id)
            if len(self._cache) > STATUS_CACHE_SIZE:
                self._cache.popitem(last=False)
            return result.model_copy()

    async def _fetch_status(self, number: int) -> PrStatusResponse:
        response = await self._get(f"pulls/{number}", allow_not_found=True)
        if response.status_code == 404:
            raise PullRequestNotFound("GitHub pull request could not be found")
        pull = _PullRequest.model_validate_json(response.content)
        url = f"{self._web}/pull/{number}"
        ref = quote(pull.head.sha, safe="")
        checks: Literal["pending", "success", "failure", "none"] = "none"
        if self._authenticated:
            combined = await self._get(f"commits/{ref}/status")
            status = _CombinedStatus.model_validate_json(combined.content)
            if status.total_count:
                checks = status.state
        page = 1
        while True:
            response = await self._get(
                f"commits/{ref}/check-runs",
                params={"filter": "latest", "per_page": 100, "page": page},
            )
            for run in _CheckPage.model_validate_json(response.content).check_runs:
                if run.status == "completed" and run.conclusion not in {
                    "success",
                    "neutral",
                    "skipped",
                }:
                    checks = "failure"
                elif run.status != "completed" and checks != "failure":
                    checks = "pending"
                elif checks == "none":
                    checks = "success"
            if "next" not in response.links:
                break
            page += 1
        return PrStatusResponse(
            pr_url=url,
            state="merged" if pull.merged else pull.state,
            checks=checks,
            checks_url=f"{url}/checks" if checks != "none" else None,
            fetched_at=datetime.now(UTC),
        )
