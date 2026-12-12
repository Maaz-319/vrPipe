"""Compute `eval_version` on the host (technical_plan §17.4). Standard library only.

`python3 evals/versioning.py` prints `EVAL_VERSION=..`, `GIT_SHA=..` and `VAMPI_COMMIT=..` lines.
"""

import hashlib
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
VERSION_LENGTH = 10


def eval_version(backend_tree: str, knowledge_tree: str, vampi_commit: str) -> str:
    """The first 10 hex chars of sha1 over the backend tree, knowledge tree and VAmPI commit."""
    joined = f"{backend_tree}\n{knowledge_tree}\n{vampi_commit}"
    return hashlib.sha1(joined.encode()).hexdigest()[:VERSION_LENGTH]


def _rev_parse(ref: str) -> str:
    return subprocess.run(
        ["git", "rev-parse", ref],
        cwd=REPO_DIR,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def main() -> int:
    vampi_commit = _rev_parse("HEAD:targets/vampi")
    version = eval_version(
        _rev_parse("HEAD:backend"), _rev_parse("HEAD:knowledge"), vampi_commit
    )
    print(f"EVAL_VERSION={version}")
    print(f"GIT_SHA={_rev_parse('HEAD')}")
    print(f"VAMPI_COMMIT={vampi_commit}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
