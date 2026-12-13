# Tech stack

This file lists the tools vrPipe uses and why, in one line each. The exact pinned versions and the reasons for each choice are in [docs/my/tech_stack.md](my/tech_stack.md).

## Backend (`backend/`)

| Tool | Why we use it |
|---|---|
| Python 3.12 + uv | One language for the agent, the API and the evals. uv installs and locks fast. |
| FastAPI + Uvicorn | Async REST API with an OpenAPI schema for free |
| sse-starlette | Server-Sent Events for the live view |
| SQLModel + psycopg 3 | Typed tables on Postgres, with async access |
| Alembic | Database migrations, run when the backend starts |
| pydantic-settings | All config from `.env` in one place (`app/config.py`) |
| httpx | Calls to the runner and the GitHub REST API |
| cvss | Computes the CVSS 3.1 score from the metrics the model picks |
| PyYAML | Reads and rewrites ExploitSpec files |

## Agent and LLM

| Tool | Why we use it |
|---|---|
| LangGraph | The fixed graph, its state, `interrupt()` for human review, and parallel branches |
| langgraph-checkpoint-postgres | Saves graph state after every node, so reports can pause and resume |
| LangChain `create_agent` + middleware | The reproduction agent loop with call limits, retries, PII redaction and audit hooks |
| langchain-openai | Talks to OmniRoute through its OpenAI-compatible API |
| OmniRoute | One local gateway for every model provider |
| LangSmith | Traces, the eval dataset and experiments |

### Model tiers

| Key | Model | Used by |
|---|---|---|
| `MODEL_SMALL` | `groq/openai/gpt-oss-20b` | intake, screening, dup_check, code_locate, summary |
| `MODEL_LARGE` | `groq/openai/gpt-oss-120b` | reproduction, claim check, cvss, the `llm_only` baseline |
| `MODEL_JUDGE` | `gemini/gemini-3-flash-preview` | The faithfulness judge, in evals only. It is a different model family on purpose. |

## RAG

| Tool | Why we use it |
|---|---|
| pgvector | Vectors live in the same Postgres, so there is no extra service |
| langchain-postgres (`PGVectorStore`) | Stores the vectors and runs the searches |
| FastEmbed + `BAAI/bge-small-en-v1.5` | Small local embedding model (384 dimensions). It needs no API key. |

## Runner (`runner/`)

| Tool | Why we use it |
|---|---|
| ExploitSpec CLI 0.2.0 | Runs the YAML attack tests and calibrates them on two targets |
| FastAPI + httpx | A small HTTP wrapper around the CLI, plus the recording proxies |
| VAmPI (our fork) | A deliberately vulnerable API. It is built twice: vulnerable and secure. |

## Frontend (`frontend/`)

| Tool | Why we use it |
|---|---|
| Next.js + React | The web app |
| TypeScript | Types end to end |
| openapi-typescript + openapi-fetch | API types are generated from the backend schema, never written by hand |
| TanStack Query | Data fetching and caching |
| @microsoft/fetch-event-source | SSE with an auth header |
| shadcn/ui, Base UI, Tailwind CSS | UI components and styling |
| Recharts | Charts on the Eval page |
| react-markdown, Shiki | Safe report rendering and code highlighting |

## Data and infra

| Tool | Why we use it |
|---|---|
| Docker Compose | Runs the whole stack locally with one command |
| Postgres 17 + pgvector 0.8.7 | App data, checkpoints and vectors in one database |
| GitHub + Actions | Our repo's CI, and the VAmPI fork where specs are opened as PRs and run |

## Quality tools

| Tool | Why we use it |
|---|---|
| Ruff | Lint and format for Python |
| Pyright | Type checks for Python |
| pytest | Unit tests, and integration tests marked `integration` |
| ESLint + `tsc` | Lint and type checks for the frontend |
| pre-commit + gitleaks | Blocks secrets, `.env` files and bad commit messages before a commit |
