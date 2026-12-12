# vrPipe

vrPipe turns vulnerability reports into verified ExploitSpec tests against VAmPI.

Project decisions live in `docs/my/`. Team rules for branches, commits, PRs and code are in `AGENTS.md`. Read it before your first change.

## Local setup

### What you need

- Git
- Docker with Compose v2
- [uv](https://docs.astral.sh/uv/) (Python 3.12 is installed by uv as needed)
- Node.js and npm (only if you work on `frontend/`)
- An OmniRoute instance running on your machine, for LLM calls

### 1. Clone with the VAmPI submodule

```bash
git clone --recurse-submodules https://github.com/Maaz-319/vrPipe.git
cd vrPipe
```

If you already cloned without submodules:

```bash
git submodule update --init
```

### 2. Create your `.env`

```bash
cp .env.example .env
```

Fill in your own values:

| Key | What to put |
|---|---|
| `OMNIROUTE_BASE_URL` | Your OmniRoute URL. The default reaches OmniRoute on your host from inside Docker. |
| `OMNIROUTE_API_KEY` | Your OmniRoute key |
| `LANGSMITH_API_KEY` | Your own free LangSmith key (tracing is off by default) |
| `GITHUB_TOKEN` | Fine-grained token for the VAmPI fork only: contents RW and pull requests RW |
| `API_TOKEN` | Any long random string, for example `openssl rand -hex 32` |

Leave the other values as they are unless you know you need a change. Never commit `.env`. The repo is public.

### 3. Install the git hooks

```bash
uvx pre-commit install --hook-type pre-commit --hook-type commit-msg
```

The hooks check lint and the commit message rules.

### 4. Start the stack

```bash
docker compose up --build
```

| Service | Where |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 (docs at `/docs`) |
| Postgres | `localhost:5432`, user, password and database all `vrpipe` |
| Runner, VAmPI vuln and secure | internal Docker networks only |

The backend runs database migrations on start.

### 5. Load the seed history

```bash
docker compose exec backend python -m app.seed
```

This loads the 10 past reports from `knowledge/seed/` (`SEED-001` to `SEED-010`) into the database, with their 2 saved specs, and indexes them into the `history` and `saved_specs` RAG collections. Duplicate and "already covered" checks match new reports against these.

It is safe to run again. A second run prints `added 0, updated 0` for both collections. Run it again after you change anything in `knowledge/seed/`, or after `docker compose down -v`.

If the folder has a bad entry, it stops with `Seed load failed, nothing was written` and lists the problems.

### 6. Build the RAG indexes

Run once after the first start, and again when `knowledge/playbook/` or the VAmPI code changes:

```bash
docker compose exec backend python -m app.rag.index --all
```

Add `--rebuild` to drop and re-embed the playbook and code. It doesn't touch the seed collections; step 5 keeps those up to date.

### 7. Check it works

```bash
curl http://localhost:8000/api/health
```

Every part should report `ok`. If `omniroute` shows `error`, OmniRoute isn't running or isn't reachable at `OMNIROUTE_BASE_URL`. If `rag` shows `stale`, run step 6 again.

## Day-to-day commands

### Backend (inside `backend/`)

```bash
uv sync
uv run ruff check . ../evals && uv run ruff format --check . ../evals && uv run pyright
uv run pytest -m "not integration"
```

Integration tests need `docker compose up` running:

```bash
uv run pytest -m integration
```

New migration:

```bash
docker compose exec backend alembic revision --autogenerate -m "Describe the change"
```

### Runner (inside `runner/`)

Same commands as the backend. The runner integration tests run in their own container against both VAmPI targets:

```bash
docker compose --profile test run --rm runner-tests
```

### Frontend (inside `frontend/`)

```bash
npm ci
npm run lint && npx tsc --noEmit && npm run build
```

Regenerate the API types after a backend API change (the backend must be running):

```bash
npm run gen:api
```

Use `npm ci`, not `npm install`. Don't commit `package.json` or `package-lock.json` changes. Ask the repo owner for new packages.

### Rebuild after Dockerfile or dependency changes

```bash
docker compose build <service>
docker compose up -d
```

Backend code is baked into the image, so rebuild `backend` after pulling backend changes. `knowledge/` and `targets/vampi/` are mounted, so content changes there only need steps 5 or 6 again.

### Stop

```bash
docker compose down
```

Add `-v` to also delete the database and the embedding cache. After that, run setup steps 5 and 6 again.

## Evals

The eval contract (datasets, records, metrics) is `docs/my/technical_plan.md` §17. Every person runs on their own machine against their own VAmPI and runner.

Check the labels after you change anything in `evals/dataset/` (CI runs this too). From the repo root:

```bash
PYTHONPATH=backend uv run --project backend python evals/check_labels.py
```

Add `--strict` to also fail on reports that nobody has reviewed yet.

Push both splits to your LangSmith account (needs `LANGSMITH_API_KEY`):

```bash
docker compose exec -e PYTHONPATH=/app backend uv run python /evals/sync_dataset.py
```

Run an experiment. Commit your `backend/` and `knowledge/` changes first, and rebuild the backend image if backend code changed:

```bash
scripts/run_eval.sh --target full --rag on --run 1 --split dev --ran-by <your initials>
scripts/run_eval.sh --target full --rag off --run 1 --ran-by <your initials>
scripts/run_eval.sh --target llm_only --run 1 --ran-by <your initials>
```

- One JSON record per report lands in `evals/results/runs/<eval_version>/<experiment>/run<N>/`. Stopping the run and starting it again with the same arguments skips the finished reports and retries infra errors.
- `--only E-001,E-002` runs a few reports. The test split refuses reports whose label has no `reviewed_by`.
- Don't process reports through the UI while an eval runs on the same machine: the sandbox lock only works inside one process.

Score the records and write `evals/results/latest.json`, which the Eval page reads:

```bash
PYTHONPATH=backend:evals uv run --project backend python evals/export_results.py
```

Add `--split dev` to score the dev split instead. Commit records through a `chore/eval-run<N>_<name>` PR.
