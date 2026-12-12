# Tech Stack: vrPipe

| | |
|---|---|
| **Status** | Draft v1.0, decisions agreed |
| **Date** | 2026-12-01 |
| **Depends on** | `docs/my/PRD.md`, `docs/my/architecture_and_repo_structure.md` |

The versions below were the latest stable ones on 2026-12-01. **Lockfiles are the real pins** (`uv.lock`, `package-lock.json`). `pyproject.toml` uses `>=X.Y,<next-major` ranges. Don't upgrade anything during the 14 days unless something is broken.

---

## 1. At a glance

| Layer | Choice | Version |
|---|---|---|
| Python runtime | CPython | **3.12** |
| Node runtime | Node.js LTS | **22** |
| Python packaging | uv | latest |
| Python lint/format | ruff | 0.17.x |
| JS packaging | **npm** | ships with Node 22 |
| Agent framework | LangChain + LangGraph | 1.5.x / 1.2.x |
| Backend API | FastAPI + Uvicorn | 0.165.x / 0.55.x |
| DB | PostgreSQL + pgvector | 17 + 0.8.7 |
| ORM / migrations | SQLModel + Alembic | 0.0.50 / 1.20.x |
| Vector store | langchain-postgres (`PGVectorStore`) | 0.0.19 |
| Embeddings | fastembed, `BAAI/bge-small-en-v1.5` | 0.9.x |
| LLM gateway | OmniRoute (OpenAI-compatible) | your existing setup |
| Observability / eval | LangSmith | SDK 0.16.x |
| Exploit runner | ExploitSpec | **v0.2.0** (pinned + SHA256) |
| Target app | VAmPI | fork, pinned submodule commit |
| Frontend | Next.js (App Router) + React | 16.x / 19.x |
| UI | shadcn/ui + Tailwind CSS | latest CLI / 4.x |
| Containers | Docker Compose | v2 |
| CI | GitHub Actions | – |

---

## 2. Backend (`backend/`)

| Package | Version | Why we use it |
|---|---|---|
| `langchain` | `>=1.5,<2` | `create_agent`, built-in middleware (call limits, retry, PII, tool errors), `init_chat_model` |
| `langgraph` | `>=1.2,<2` | `StateGraph`, `interrupt()`, `Command`, streaming (`updates` + `custom`) |
| `langgraph-checkpoint-postgres` | `>=3.2,<4` | `AsyncPostgresSaver`: paused reviews survive restarts (FR-26b, NFR-R1) |
| `langchain-openai` | `>=1.8,<2` | The OpenAI-compatible client that `init_chat_model(model_provider="openai")` uses for OmniRoute |
| `langchain-postgres` | `>=0.0.19,<0.1` | `PGVectorStore` for the playbook, code, history and saved-spec collections |
| `fastembed` | `>=0.9,<1` | Local CPU embeddings: free, no rate limits, reproducible evals. Wrapped in a ~15-line LangChain `Embeddings` class (so we don't pull in `langchain-community`). |
| `langsmith` | `>=0.16,<1` | Tracing, datasets, `aevaluate` |
| `fastapi` | `>=0.165,<1` | REST API, auto OpenAPI → typed frontend client |
| `uvicorn[standard]` | `>=0.55,<1` | ASGI server |
| `sse-starlette` | `>=3.7,<4` | `EventSourceResponse` for live progress (FR-36) |
| `python-multipart` | `>=0.0.20` | Multipart parsing FastAPI needs for the `POST /reports` file upload |
| `sqlmodel` | `>=0.0.50` | Table models = Pydantic models; readable for everyone |
| `alembic` | `>=1.20,<2` | Schema migrations, run automatically on backend start |
| `psycopg[binary,pool]` | `>=3.3,<4` | Postgres driver (used by SQLModel, the checkpointer and langchain-postgres) |
| `pydantic-settings` | `>=2.16,<3` | Typed `Settings` read from `.env` |
| `httpx` | `>=0.29` | Calls to the runner and GitHub check status |
| `PyGithub` | `>=2.10,<3` | Branch, file and PR creation in the VAmPI fork (FR-28) |
| `cvss` | `>=3.6,<4` | CVSS 3.1 vector → score/rating (FR-22). The LLM never does the math. |
| `pyyaml` | `>=6.0` | Parse playbook front matter, seed index and specs |

**Dev:** `pytest`, `pytest-asyncio`, `ruff`, `pyright` (basic mode).

**Explicitly not used** (decided in discussion):
- **Deep Agents:** too token-heavy and non-deterministic for a bounded pipeline that we have to eval.
- **MCP:** all our tools are local, and the GitHub MCP server would need a wider token than least privilege allows.
- **LangGraph Server / Platform:** we need custom endpoints (settings, stats). FastAPI + the library is simpler.
- **Celery/Redis:** in-process asyncio tasks plus Postgres checkpoints are enough.
- **langchain-community:** too heavy for one embeddings wrapper.
- **LangGraph Store:** PGVector already covers the history.

### Backend Docker image
`python:3.12-slim` + uv (copied from `ghcr.io/astral-sh/uv`). `uv sync --frozen --no-dev`. The fastembed model cache is a named volume, so it downloads once.

### CORS
The browser calls FastAPI directly from `localhost:3000`, so FastAPI allows CORS for `FRONTEND_ORIGIN` (default `http://localhost:3000`) only. Every call except `/api/health` also needs `Authorization: Bearer ${API_TOKEN}`, and Compose binds ports to `127.0.0.1`.

---

## 3. Runner (`runner/`)

| Item | Choice |
|---|---|
| Base image | `python:3.12-slim` |
| App | FastAPI + Uvicorn (4 endpoints, ~150 lines) |
| ExploitSpec | `v0.2.0`, downloaded in the Dockerfile from the GitHub release (`exploitspec_0.2.0_linux_amd64.tar.gz` or `_linux_arm64`, picked by `TARGETARCH`) and checked against the release's `SHA256SUMS` |
| Secrets | **none**. No env file is mounted. |
| Networks | `runner_net` + `sandbox_net`, both `internal: true` |

> This replaces the PRD's "keep the binary in our repo". The version is just as pinned, and the checksum is verified, without a binary blob in git. PRD §6 and §15 have been updated to match.

---

## 4. LLMs (via OmniRoute)

### 4.1 Tiers

| Tier | Used by | Needs | Candidates to test on day 1 *(placeholders, not decided)* |
|---|---|---|---|
| `small` | intake, screening, dup confirmation, code explanation, summary | Reliable **structured output**, fast, cheap | A fast Groq-hosted model; a small Cloudflare Workers AI instruct model |
| `large` | reproduction (tool loop), CVSS | Strong **tool calling**, good YAML writing, ≥32k context | A large Groq-hosted model; a Codex-account model |
| `judge` | LangSmith summary-faithfulness evaluator only | A **different model family** from `large` | Whichever strong model is not chosen as `large` |

### 4.2 How models are chosen (day 1, ~1 hour)
1. List the OmniRoute model IDs available on your accounts.
2. For each candidate, run 3–4 seed reports through `intake` (structured output) and `reproduction` (tool calling + valid YAML).
3. Pick the winners, write them into `.env`, and record them in this doc (§8).

**Rules:**
- Use OmniRoute's **direct model ID**, not a combo/fallback route, for every eval run (NFR-X2). Confirm on day 1 how your OmniRoute config disables fallback.
- `temperature=0` everywhere.
- The actual answering model is logged per call.

### 4.3 Code

```python
init_chat_model(settings.MODEL_LARGE, model_provider="openai",
                base_url=settings.OMNIROUTE_BASE_URL,
                api_key=settings.OMNIROUTE_API_KEY, temperature=0)
```

---

## 5. Frontend (`frontend/`)

| Package | Version | Why we use it |
|---|---|---|
| `next` | 16.x | App Router, file-based pages (dashboard, upload, report detail, settings, eval) |
| `react` / `react-dom` | 19.x | – |
| `typescript` | whatever `create-next-app` installs | Type safety. Don't force a newer major than Next supports. |
| `tailwindcss` | 4.x | Styling |
| shadcn/ui (`npx shadcn@latest`) | CLI 4.x | Copy-in components: Table, Badge, Card, Dialog, Switch, Tabs, Textarea, Toast (sonner) |
| `@tanstack/react-query` | 5.x | Fetching and caching, refetch after a decision |
| `openapi-typescript` + `openapi-fetch` | 7.x / 0.17.x | Typed client generated from FastAPI's `/openapi.json` (`npm run gen:api`) |
| `recharts` | 3.x | Dashboard and eval charts (bar, confusion matrix heat table) |
| `shiki` | 4.x | YAML syntax highlighting on report detail (FR-37) |
| `lucide-react` | – | Icons (ships with shadcn) |
| SSE | `@microsoft/fetch-event-source` 2.x | Live timeline. Native `EventSource` can't send the `Authorization` header (technical_plan §10.3). |

**Lint:** ESLint (the Next.js config) + `tsc --noEmit`. Prettier is optional. If added, it's `prettier` + `prettier-plugin-tailwindcss`.

**Docker image:** `node:22-alpine`, `next build` with `output: "standalone"`.

> Your local Node is 24. That's fine for running inside Docker. If you run the frontend outside Docker, use Node 22 (`.nvmrc`) so it matches CI.

---

## 6. Data & infra

| Item | Choice |
|---|---|
| Postgres image | `pgvector/pgvector:0.8.7-pg17` |
| Volumes | `pgdata`, `fastembed_cache` |
| Networks | `app_net` (bridge), `runner_net` (internal), `sandbox_net` (internal) |
| Resource limits | `runner`: 1 CPU / 512 MB. Each VAmPI: 0.5 CPU / 256 MB. Tune on day 1. |
| VAmPI | Built from `targets/vampi` (git submodule → team fork, pinned commit). Two services: `vulnerable=1` and `vulnerable=0`. |

---

## 7. Configuration (`.env`: everything lives here)

The `.env` file is gitignored. `.env.example` is committed with every variable and a comment. The backend reads it through a `pydantic-settings` `Settings` class. Compose passes it **only** to `backend`.

```dotenv
# ── LLM gateway ─────────────────────────
OMNIROUTE_BASE_URL=http://host.docker.internal:20128/v1   # your OmniRoute URL
OMNIROUTE_API_KEY=
MODEL_SMALL=            # set after day-1 check
MODEL_LARGE=
MODEL_JUDGE=

# ── LangSmith ───────────────────────────
LANGSMITH_TRACING=false                     # free plan: 5k traces/month per account; turn on when debugging. Evals turn it on themselves.
LANGSMITH_API_KEY=                          # your own free account
LANGSMITH_PROJECT=vrpipe-dev                # evals use vrpipe-eval
LANGSMITH_DATASET=vrpipe-eval-v1

# ── GitHub (fine-grained token, VAmPI fork only: contents RW + pull requests RW) ──
GITHUB_TOKEN=
GITHUB_REPO=Maaz-319/VAmPI
GITHUB_BASE_BRANCH=master          # Compose also passes GITHUB_REPO and GITHUB_BASE_BRANCH to the frontend build as NEXT_PUBLIC_GITHUB_REPO / NEXT_PUBLIC_GITHUB_BASE_BRANCH (code-location links)

# ── App ─────────────────────────────────
DATABASE_URL=postgresql://vrpipe:vrpipe@postgres:5432/vrpipe
RUNNER_URL=http://runner:8080
FRONTEND_ORIGIN=http://localhost:3000
MAX_CONCURRENT_REPORTS=2
MAX_SPEC_ATTEMPTS=3
CALIBRATE_RUNS=3
RUNNER_TIMEOUT_SECONDS=60
RUNNER_CALIBRATE_TIMEOUT_SECONDS=120
REPORT_TIMEOUT_SECONDS=1200
MAX_VALIDATE_CALLS=6
MAX_AGENT_MODEL_CALLS=20
MAX_TOKENS_SMALL=1500
MAX_TOKENS_LARGE=4000
MAX_TOKENS_JUDGE=1500
LLM_TIMEOUT_SECONDS=60
LLM_MAX_RETRIES=4                # transport retries, 2 s → 30 s backoff with jitter (technical_plan §11)
API_TOKEN=                       # long random string; Compose also passes it to the frontend as NEXT_PUBLIC_API_TOKEN
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
```

`DATABASE_URL` keeps the plain `postgresql://` form (the LangGraph checkpointer needs it). SQLModel and Alembic use `settings.sqlalchemy_url`, which swaps in the psycopg 3 driver (`postgresql+psycopg://`).

The `review_all` switch is **not** in `.env`. It's a runtime setting in the `app_settings` table, changed from the Settings page.

---

## 8. Pinned-at-runtime record (fill in on day 1)

| Item | Value |
|---|---|
| `MODEL_SMALL` | `groq/openai/gpt-oss-20b`: valid `ReportFactsOut` and `CvssOut` through function calling, about 1-2 s per call (2026-12-06) |
| `MODEL_LARGE` | `groq/openai/gpt-oss-120b`: larger model for tool calling and YAML, ≥32k context, valid `ReportFactsOut` and `CvssOut` (2026-12-06) |
| `MODEL_JUDGE` | `gemini/gemini-3-flash-preview`: Google family, so different from the OpenAI-family `large`. Valid on both schemas. `groq/qwen/qwen3.8-27b` was the first pick but its Groq account is restricted (2026-12-06) |
| Cloudflare Clef via OmniRoute | No (no model ID contains `clef`, 2026-12-06) |
| OmniRoute fallback (NFR-X2) | Off for direct IDs: `groq/openai/gpt-oss-20b`, `groq/openai/gpt-oss-120b` and `gemini/gemini-3-flash-preview` each answered as the model asked for, and an unknown `groq/does-not-exist` returned `model_not_found` instead of falling back. None of the `MODEL_*` IDs is a combo (2026-12-12) |
| VAmPI fork commit | `f16052dce83f05847133ec98f01c5193a41de7d8` (same as upstream HEAD on 2026-12-01) |
| ExploitSpec SHA256 (linux_amd64) | `a2e852de7b82629751d3251b2d06391ea3924e9908fc11f929a820c6d985ceee` (from `SHA256SUMS`) |

---

## 9. Developer workflow

| Task | Command |
|---|---|
| First setup | `git clone --recurse-submodules …` → `cp .env.example .env` → fill in keys → `docker compose up --build` |
| Build the RAG indexes | `docker compose exec backend python -m app.rag.index --all` (plain `python`: `uv run` tries to install dev tools in the container) |
| Load seed history | `docker compose exec backend python -m app.seed` |
| Backend tests | `cd backend && uv run pytest` |
| Lint and format | `uv run ruff check --fix . && uv run ruff format .` |
| New migration | `docker compose exec backend uv run alembic revision --autogenerate -m "…"` |
| Regenerate the API client | `cd frontend && npm run gen:api` (backend must be running) |
| Sync the eval dataset | `docker compose exec backend uv run python /evals/sync_dataset.py` |
| Run an experiment | `docker compose exec backend uv run python /evals/run_experiment.py --target full --rag on --run 1` |

**Git, code and PR conventions:** see `AGENTS.md`. First-time setup also runs `uvx pre-commit install --hook-type pre-commit --hook-type commit-msg`.
