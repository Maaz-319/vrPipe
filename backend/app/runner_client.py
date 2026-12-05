import httpx


class RunnerClient:
    """Typed HTTP client for the runner container (technical_plan §9.2)."""

    def __init__(self, http: httpx.AsyncClient, base_url: str) -> None:
        self._http = http
        self._base_url = base_url.rstrip("/")

    async def health(self, timeout: float) -> bool:
        """True if the runner answers GET /health with 200."""
        response = await self._http.get(f"{self._base_url}/health", timeout=timeout)
        return response.status_code == 200
