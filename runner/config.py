import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    vampi_vulnerable_url: str
    vampi_secure_url: str
    timeout_seconds: float
    calibrate_timeout_seconds: float
    proxy_vulnerable_port: int = 9001
    proxy_secure_port: int = 9002
    max_calibrate_runs: int = 10
    reset_attempts: int = 5
    reset_timeout_seconds: float = 1.5


def load_settings() -> Settings:
    return Settings(
        vampi_vulnerable_url=os.environ.get(
            "VAMPI_VULNERABLE_URL", "http://vampi-vuln:5000"
        ),
        vampi_secure_url=os.environ.get("VAMPI_SECURE_URL", "http://vampi-secure:5000"),
        timeout_seconds=float(os.environ.get("RUNNER_TIMEOUT_SECONDS", "60")),
        calibrate_timeout_seconds=float(
            os.environ.get("RUNNER_CALIBRATE_TIMEOUT_SECONDS", "120")
        ),
    )
