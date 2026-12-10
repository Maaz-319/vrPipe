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

### 5. Build the RAG indexes

Run once after the first start, and again when `knowledge/` or the VAmPI code changes:

```bash
docker compose exec backend python -m app.rag.index --all
```

Add `--rebuild` to drop and re-embed everything.

### 6. Check it works

```bash
curl http://localhost:8000/api/health
```

Every part should report `ok`. If `omniroute` shows `error`, OmniRoute isn't running or isn't reachable at `OMNIROUTE_BASE_URL`. If `rag` shows `stale`, run step 5 again.

## Day-to-day commands

For a manual review of a local report, run this from `backend/`. Replace `./report.md` with the path to an existing Markdown file. Quote the path if it contains spaces.

```bash
uv run python -m app.report_triage ./report.md
```

The checklist points out conventional sections for summary, observed behavior, expected behavior, and impact. Review any unmarked topic in the report itself because free-form reports can cover it without a heading. The command runs locally and works without OmniRoute or Docker services.

### Backend (inside `backend/`)

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pyright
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

Same commands as the backend.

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

### Stop

```bash
docker compose down
```

Add `-v` to also delete the database and the embedding cache.
