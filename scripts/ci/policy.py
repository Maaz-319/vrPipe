"""Repo policy checks shared by the git hooks and the CI policy job.

Usage:
    policy.py pr                 CI, reads $GITHUB_EVENT_PATH
    policy.py staged             pre-commit hook
    policy.py commit-msg <file>  commit-msg hook
"""

import fnmatch
import json
import os
import re
import subprocess
import sys

REPO_OWNER_LOGIN = "Maaz-319"
MAX_PR_LINES = 1500
LARGE_PR_LABEL = "large-pr"

BRANCH_RE = re.compile(
    r"^(feat|fix|docs|chore|refactor|test)/[a-z0-9]+(-[a-z0-9]+)*_[a-z]+$"
)
TYPE_PREFIX_RE = re.compile(r"^\w+(\(.+\))?!?:")
EM_DASH = "\u2014"
SCISSORS = "# ------------------------ >8 ------------------------"
AI_TOOLS = r"(claude|anthropic|copilot|openai|gpt|codex|gemini|cursor)"
AI_LINE_RES = (
    re.compile(rf"^\s*co-authored-by:.*{AI_TOOLS}", re.IGNORECASE),
    re.compile(rf"generated with.*{AI_TOOLS}", re.IGNORECASE),
)
ENV_PATH_RE = re.compile(r"(^|/)\.env(\..+)?$")
ENV_ALLOWED = {".env.example", "frontend/.env.example"}
LOCKFILE = "frontend/package-lock.json"
PACKAGE_JSON = "frontend/package.json"
SIZE_EXCLUDED = (
    "*.lock",
    "package-lock.json",
    "*/package-lock.json",
    "frontend/src/lib/api/schema.d.ts",
    "knowledge/*",
    "evals/dataset/*",
    "evals/results/*",
    "*.md",
)


def branch_errors(branch: str) -> list[str]:
    if BRANCH_RE.match(branch):
        return []
    return [
        f"branch '{branch}' must look like <type>/<task>_<name>, e.g. feat/history-upsert_sultan"
    ]


def message_errors(message: str, where: str) -> list[str]:
    message = message.split(SCISSORS, 1)[0]
    lines = [line for line in message.splitlines() if not line.startswith("#")]
    errors = []
    subject = next((line for line in lines if line.strip()), "")
    if TYPE_PREFIX_RE.match(subject):
        errors.append(f"{where}: no type prefix like 'feat:' in '{subject}'")
    errors += text_errors("\n".join(lines), where)
    return errors


def text_errors(text: str, where: str) -> list[str]:
    errors = []
    if EM_DASH in text:
        errors.append(f"{where}: contains an em dash")
    for line in text.splitlines():
        if any(r.search(line) for r in AI_LINE_RES):
            errors.append(f"{where}: AI attribution line '{line.strip()}'")
    return errors


def is_env_path(path: str) -> bool:
    return bool(ENV_PATH_RE.search(path)) and path not in ENV_ALLOWED


def env_errors(paths: list[str]) -> list[str]:
    return [f"env file '{p}' must not be committed" for p in paths if is_env_path(p)]


def lockfile_errors(paths: list[str], author: str) -> list[str]:
    errors = []
    touched = {LOCKFILE, PACKAGE_JSON} & set(paths)
    if touched and author != REPO_OWNER_LOGIN:
        errors.append(
            f"only {REPO_OWNER_LOGIN} may change {', '.join(sorted(touched))}"
        )
    if LOCKFILE in paths and PACKAGE_JSON not in paths:
        errors.append(f"{LOCKFILE} changed without {PACKAGE_JSON}")
    return errors


def is_size_excluded(path: str) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in SIZE_EXCLUDED)


def counted_lines(numstat: str) -> int:
    total = 0
    for line in numstat.splitlines():
        added, deleted, path = line.split("\t", 2)
        if added == "-" or is_size_excluded(path):
            continue
        total += int(added) + int(deleted)
    return total


def size_errors(numstat: str, labels: list[str]) -> list[str]:
    if LARGE_PR_LABEL in labels:
        return []
    lines = counted_lines(numstat)
    if lines > MAX_PR_LINES:
        return [
            f"PR changes {lines} counted lines, the limit is {MAX_PR_LINES} (ask for the {LARGE_PR_LABEL} label)"
        ]
    return []


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def check_pr() -> list[str]:
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        pr = json.load(f)["pull_request"]
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    labels = [label["name"] for label in pr.get("labels", [])]
    errors = branch_errors(pr["head"]["ref"])
    errors += text_errors(pr.get("title") or "", "PR title")
    errors += text_errors(pr.get("body") or "", "PR body")
    for sha in git("rev-list", f"{base}..{head}").split():
        errors += message_errors(
            git("log", "-1", "--format=%B", sha), f"commit {sha[:7]}"
        )
    changed = git(
        "diff", "--name-only", "--diff-filter=ACMR", f"{base}...{head}"
    ).split("\n")
    changed = [p for p in changed if p]
    errors += env_errors(changed)
    errors += lockfile_errors(changed, pr["user"]["login"])
    errors += size_errors(git("diff", "--numstat", f"{base}...{head}"), labels)
    return errors


def check_staged() -> list[str]:
    staged = git("diff", "--cached", "--name-only", "--diff-filter=ACMR").split("\n")
    return env_errors([p for p in staged if p])


def check_commit_msg(path: str) -> list[str]:
    with open(path, encoding="utf-8") as f:
        return message_errors(f.read(), "commit message")


def main(argv: list[str]) -> int:
    modes = {"pr": check_pr, "staged": check_staged}
    if len(argv) == 3 and argv[1] == "commit-msg":
        errors = check_commit_msg(argv[2])
    elif len(argv) == 2 and argv[1] in modes:
        errors = modes[argv[1]]()
    else:
        print(__doc__)
        return 2
    for error in errors:
        print(f"policy: {error}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
