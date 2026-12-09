from datetime import UTC, datetime
from typing import Any

from app.schemas.reports import PrStatusResponse


def pr_status() -> PrStatusResponse:
    return PrStatusResponse(
        pr_url="https://github.com/Maaz-319/VAmPI/pull/1",
        state="open",
        checks="pending",
        checks_url=None,
        fetched_at=datetime.now(UTC),
    )


EVAL_LATEST: dict[str, Any] = {
    "generated_at": "2026-12-05T09:00:00Z",
    "eval_version": "fixture000",
    "outdated_versions": [],
    "dataset": {"name": "vrpipe-eval-v1", "n": 40, "labels_sha": "fixture"},
    "env": {
        "models": {
            "small": "fixture-small",
            "large": "fixture-large",
            "judge": "fixture-judge",
        },
        "exploitspec": "0.2.0",
        "vampi_commit": "fixture",
    },
    "experiments": [
        {
            "key": "full_rag_on",
            "runs": [
                {
                    "run": 1,
                    "complete": 40,
                    "infra_errors": 0,
                    "failed": 0,
                    "ran_by": ["MB"],
                }
            ],
            "metrics": {
                "verdict_accuracy": {"mean": 0.8, "min": 0.775, "max": 0.825, "n": 40}
            },
            "confusion": {
                "labels": ["confirmed_fix_verified", "not_reproduced"],
                "matrix": [[10, 2], [1, 27]],
            },
            "subset_no_history": {
                "verdict_accuracy": {"mean": 0.76, "min": 0.73, "max": 0.79, "n": 33}
            },
        }
    ],
    "paired": [
        {
            "report_id": "E-001",
            "category": "real",
            "expected": "confirmed_fix_verified",
            "results": {"full_rag_on": ["confirmed_fix_verified"] * 3},
        }
    ],
}
