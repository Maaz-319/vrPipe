import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

pytestmark = pytest.mark.integration

BASE_URL = os.environ.get("RUNNER_URL", "http://127.0.0.1:8080")
TIMEOUT_SECONDS = 300
HEALTH_ATTEMPTS = 30
HEALTH_INTERVAL_SECONDS = 1.0
SPECS = Path(__file__).parent / "specs"

EXPECTED: dict[str, tuple[int, str | None]] = {
    "HW-bola": (0, None),
    "HW-excessive_data_exposure": (1, "GREEN"),
    "HW-mass_assignment": (0, None),
    "HW-sqli": (0, None),
    "HW-unauthorized_password_change": (0, None),
    "HW-user_enumeration": (0, None),
}

BAD_SPEC = """version: "1"
id: VR-9999-X1
name: "rejected spec"
steps:
  - name: fetch a profile
    request:
      method: GET
      path: /users/v1/${TOKEN}
"""


async def _wait_for_runner(http: httpx.AsyncClient) -> None:
    for _ in range(HEALTH_ATTEMPTS):
        try:
            response = await http.get("/health", timeout=5)
        except httpx.HTTPError:
            await asyncio.sleep(HEALTH_INTERVAL_SECONDS)
            continue
        if response.status_code == 200:
            health = response.json()
            if health["vampi_vulnerable"] and health["vampi_secure"]:
                return
        await asyncio.sleep(HEALTH_INTERVAL_SECONDS)
    pytest.fail(
        f"the runner and both VAmPI targets must be up at {BASE_URL}, run docker compose up"
    )


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=TIMEOUT_SECONDS) as http:
        await _wait_for_runner(http)
        yield http


def test_cases_cover_every_hand_written_spec() -> None:
    found = sorted(
        path.name.removesuffix(".exploit.yaml")
        for path in SPECS.glob("HW-*.exploit.yaml")
    )
    assert found == sorted(EXPECTED)


@pytest.mark.parametrize(
    ("stem", "exit_code", "stopped_at"),
    [
        pytest.param(stem, exit_code, stopped_at, id=stem)
        for stem, (exit_code, stopped_at) in EXPECTED.items()
    ],
)
async def test_hand_written_spec_calibrates(
    client: httpx.AsyncClient,
    stem: str,
    exit_code: int,
    stopped_at: str | None,
) -> None:
    yaml = (SPECS / f"{stem}.exploit.yaml").read_text(encoding="utf-8")

    response = await client.post("/calibrate", json={"yaml": yaml, "runs": 3})

    assert response.status_code == 200
    result = response.json()
    assert result["exit_code"] == exit_code
    assert result["stopped_at"] == stopped_at

    vulnerable: dict[str, Any] = result["runs"][0]
    secure: list[dict[str, Any]] = result["runs"][1:]
    assert vulnerable["target"] == "vulnerable"
    assert vulnerable["status"] == "failed"
    assert vulnerable["failed_step_is_oracle"] is True

    if stopped_at is None:
        assert len(secure) == 3
        assert [run["status"] for run in secure] == ["passed"] * 3
    else:
        assert len(secure) == 1
        assert secure[0]["target"] == "secure"
        assert secure[0]["status"] == "failed"
        assert secure[0]["failed_step_is_oracle"] is True


async def test_validate_accepts_a_hand_written_spec(
    client: httpx.AsyncClient,
) -> None:
    yaml = (SPECS / "HW-bola.exploit.yaml").read_text(encoding="utf-8")

    response = await client.post("/validate", json={"yaml": yaml})

    assert response.status_code == 200
    assert response.json()["ok"] is True


async def test_validate_rejects_a_foreign_placeholder_and_a_missing_oracle(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post("/validate", json={"yaml": BAD_SPEC})

    assert response.status_code == 200
    result = response.json()
    assert result["ok"] is False
    assert result["prechecks"]["placeholders_ok"] is False
    assert result["prechecks"]["has_oracle"] is False
    errors = result["errors"]
    assert any("RUN_ID" in error for error in errors)
    assert any("oracle" in error for error in errors)
