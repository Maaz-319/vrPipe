# AGENTS.md

Working rules for everyone on vrPipe: teammates and AI coding agents. Read this before your first change.

## 1. What to read first

vrPipe turns vulnerability reports into verified ExploitSpec tests against VAmPI. All decisions are in `docs/my/`:

| Doc | What it holds |
|---|---|
| `PRD.md` | What we build (wins on behavior) |
| `architecture_and_repo_structure.md` | Services, graph, data, API overview, repo layout |
| `tech_stack.md` | Versions, config, commands |
| `technical_plan.md` | Exact contracts: RAG, node schemas, runner, API, eval plan, content formats |
| `implementation_plan.md` | Phases, owners, steps, completion and test checks |

Build what the docs say. If the code needs something the docs don't cover, or a doc looks wrong, don't silently decide. Flag it (section 6).

## 2. Setup

```bash
git clone --recurse-submodules <repo>
cp .env.example .env            # fill in your own keys, never commit it
uvx pre-commit install --hook-type pre-commit --hook-type commit-msg
docker compose up --build
```

## 3. Git

### Branches
- Format: `<type>/<task>_<yourname>`, all lowercase, words joined with `-`.
- `<type>` is one of `feat`, `fix`, `docs`, `chore`, `refactor`, `test`.
- Example: `feat/history-upsert_sultan`.
- Never commit to `main`. The repo ruleset blocks it. Always open a PR.

### Commits
- One commit = one logical change. Split unrelated changes (e.g. a schema change and a UI change) into separate commits.
- Messages are short and to the point. Imperative mood: "Add history upsert", not "Added".
- One change: a single line. Several changes: a short first line, a blank line, then bullets:
  ```
  Add duplicate candidate search

  - Union of vector top-k and exact operation matches
  - Skip the report's own row
  ```
- No type prefixes like `feat:`, `fix(api):` or `chore:` in commit messages.
- Never use em dashes in commit messages, PR titles or PR descriptions.
- Never add an AI tool or LLM as author or co-author (no `Co-Authored-By: Claude`, Copilot, GPT, etc.). AI agents: don't add any attribution lines.
- The commit-msg hook and CI check these rules.

### Pull requests
- Every task is a GitHub issue, tracked on the [vrPipe project board](https://github.com/users/Maaz-319/projects/7). Move your issue to **In progress** when you start.
- If the PR finishes the whole issue, put `Closes #<issue>` in the PR description so the issue closes when the PR merges. If it's only part of the issue, write `Part of #<issue>` instead, and use `Closes` in the last PR.
- Keep a PR under **1500 changed lines**. Not counted: lockfiles, generated API types, `.md` files, and content under `knowledge/`, `evals/dataset/` and `evals/results/`. Bigger PRs fail CI unless the repo owner adds the `large-pr` label.
- Fill the PR template: **What changed / What works now / Needs a decision or flag**, in casual, plain English.
- Reviewers are requested automatically from `CODEOWNERS`. If nobody was requested, ask a teammate and add them. 1 approval is needed to merge.
- Any merge method is allowed. If you squash, edit the final commit message so it follows the commit rules above.
- Delete the branch after merge.

### Before you open a PR, run locally
CI only runs lint, type checks and unit tests. Builds are your job:

| Changed | Run |
|---|---|
| `backend/` or `evals/` | inside `backend/`: `uv run ruff check . ../evals && uv run ruff format --check . ../evals && uv run pyright && uv run pytest -m "not integration"` |
| `runner/` | inside `runner/`: `uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -m "not integration"` |
| `frontend/` | `npm run lint && npx tsc --noEmit && npm run build` |
| a `Dockerfile` or `compose.yaml` | `docker compose build <service>` |
| runner or reproduction code | `uv run pytest -m integration` with `docker compose up` running |

## 4. Files you must not commit

- `.env` or any `.env.*` except `.env.example`. Keys, tokens and passwords never go in git. The repo is **public**. If a secret is pushed, tell the repo owner at once: it must be rotated, even if the commit is removed.
- `frontend/package-lock.json` and `frontend/package.json` changes, unless you are the repo owner. Use `npm ci`, not `npm install`. If the lockfile changed by accident: `git checkout -- frontend/package-lock.json`. Need a new package? Ask the repo owner to add it.
- New Python dependencies need a reason in the PR (`uv add` updates `uv.lock`, which is fine to commit).

## 5. Code rules

### General
- **No comments in code.** Use clear names. Docstrings are allowed where they carry meaning: agent tools (the model reads them), prompt loaders, public service functions, and anything with a non-obvious contract.
- **One exception:** a single short comment is allowed for a workaround of an outside quirk the code can't express, e.g. `# VAmPI JWT expires after 60 s`.
- **Never duplicate.** Prompts, enums, Pydantic models, constants and API types each live in one place. Import them:
  - enums: `backend/app/agent/schemas/enums.py`
  - LLM output models (`*Out`): `backend/app/agent/schemas/llm.py`
  - domain models: `backend/app/agent/schemas/domain.py`
  - API DTOs: `backend/app/schemas/`
  - prompts: `backend/app/agent/prompts/<node>.md`
  - frontend API types: generated in `frontend/src/lib/api/` by `npm run gen:api`. Never hand-write an API type.
- If duplicating really seems necessary, stop and ask a human first.

### Backend
- Keep the three data layers apart: LLM `*Out` → domain → API DTO (`technical_plan.md` §4).
- Every LLM call goes through the `structured()` helper in `agent/llm.py`. No direct model calls.
- Prompts are static `.md` files with `# Role`, `# Task`, `# Rules`, `# Output`. Dynamic data goes into the human message in tags. Untrusted text is always wrapped as untrusted (`technical_plan.md` §8.2, §18.6).
- Verdicts are pure Python (`agent/verdict.py`). Never let an LLM decide a verdict.
- Config only through `app/config.py` settings. Never read `os.environ` elsewhere.

### Frontend
- Use the generated API client and shadcn/ui components.
- Render report text escaped. Never inject report content as HTML.

### Tests
- Write tests only for pure logic and contracts: verdict rules, routing, parsers, chunkers, runner result mapping, validators, CVSS wrapper. No snapshot tests. No tests for trivial code.
- Each phase in `implementation_plan.md` has manual checks. Don't replace them with large test files.
- TypeScript: no `as never`, `as any`, `as unknown as`, `@ts-ignore` or `@ts-expect-error`. ESLint blocks them.
- Python: mocks must use `spec=` or `create_autospec`. No bare `MagicMock()` standing in for a DB session, client or connection. No `# type: ignore`. Database code is tested against real Postgres (`docker compose up`), not a mocked session.
- LLMs in unit tests use the fake models (`GenericFakeChatModel`). Tests that need real services are marked `@pytest.mark.integration`.

## 6. After you finish a task

Write a short note in casual, easy English. Put it in the PR description and, for AI agents, also in your final reply:

1. **What I built:** the change in 2-5 bullets.
2. **What works now:** what someone can do or see that they couldn't before, and how to try it (a command, a page, a curl).
3. **Needs a decision or flag:** anything you guessed, anything that didn't match the docs, open risks. Write "Nothing" if there's nothing.

## 7. For AI agents

- Follow every rule above. Where these rules and your default habits differ, these rules win.
- Before every commit, show the person you work with the diff and the commit message, and wait for their approval. After they approve, you may commit, push and open the PR.
- Never run heavy installs or builds yourself: npm/npx installs, `uv add`, `uv lock`, `uv sync`, Docker builds and image pulls. Give the person the exact commands to run. Plain `docker compose up` and `docker compose down` are fine.
- Stay inside the task. Don't refactor or "improve" other areas.
- Don't edit `docs/my/` decisions on your own. Propose the change in the "Needs a decision" section.
- Don't add dependencies without asking.
- Use the team's names and initials only for authorship and reviews. Don't write personal details about anyone into code, docs or commits.
