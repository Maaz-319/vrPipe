# Architecture

This file shows the main parts of vrPipe and how they talk to each other.

## The big picture

A maintainer uploads a vulnerability report. vrPipe reads it, writes an **ExploitSpec** test for the claim, and runs that test against two copies of VAmPI:

- **baseline**: VAmPI with the bugs (`vampi-vuln`)
- **candidate**: VAmPI with the fixes (`vampi-secure`)

Code then turns the results into a **verdict**. A human checks Confirmed reports, and on approve vrPipe opens a PR in the VAmPI fork with the test.

```mermaid
flowchart TB
  user(["Maintainer"])
  ui["Frontend<br/>Next.js"]
  subgraph backend["Backend (FastAPI)"]
    api["REST API + SSE"]
    jobs["Job runner"]
    agentgraph["Agent graph<br/>(LangGraph)"]
    rag["RAG"]
  end
  db[("Postgres + pgvector")]
  subgraph sandbox["Sandbox (no internet)"]
    runner["Runner<br/>ExploitSpec CLI"]
    vuln["VAmPI vulnerable"]
    secure["VAmPI secure"]
  end
  llm["OmniRoute<br/>LLM gateway"]
  ls["LangSmith<br/>traces + evals"]
  gh["GitHub<br/>VAmPI fork"]

  user --> ui
  ui <-->|"REST / SSE"| api
  api --> jobs --> agentgraph
  agentgraph --> rag
  agentgraph <--> db
  rag <--> db
  agentgraph -->|"HTTP"| runner
  runner --> vuln
  runner --> secure
  agentgraph --> llm
  agentgraph -.->|"traces"| ls
  agentgraph -->|"PR"| gh
```

## The parts

**Frontend (`frontend/`)**: A Next.js app. You upload reports there, watch each step live, read the verdict and evidence, approve or reject, change settings and see eval results. It only talks to the backend API.

**Backend API (`backend/app/api/`)**: FastAPI routes under `/api`. Every call needs the `API_TOKEN` as a bearer token. Live progress goes to the browser as Server-Sent Events (SSE). See [api.md](api.md).

**Job runner (`backend/app/services/jobs.py`)**: It runs each report through the graph as a background task, at most `MAX_CONCURRENT_REPORTS` (2) at a time. The LangGraph thread id is the report id. If the backend restarts, it resumes every report that was still `processing`.

**Agent graph (`backend/app/agent/`)**: The LangGraph `StateGraph` that does the real work: reading the report, the duplicate check, reproduction, severity, code location, the verdict, the summary, the human review and the PR. See [agentic_design.md](agentic_design.md).

**RAG (`backend/app/rag/`)**: Vector search over four collections: the playbook, the VAmPI code, past reports and saved specs. See [rag.md](rag.md).

**Postgres + pgvector**: One database holds three kinds of data:
- the app tables (reports, attempts, audit events, settings)
- the LangGraph checkpoints, which let a paused or crashed report continue
- the RAG vector tables

See [database.md](database.md).

**Runner (`runner/`)**: A small FastAPI service that runs the ExploitSpec CLI. It resets VAmPI, runs a spec through a recording proxy, and returns the steps and the HTTP exchanges. It only sees the two VAmPI containers. See [exploitspec.md](exploitspec.md).

**VAmPI vulnerable and secure (`targets/vampi`)**: Our VAmPI fork is built twice, with `vulnerable=1` and `vulnerable=0`. They are the only things the specs ever hit.

**OmniRoute**: The LLM gateway running on your machine. Every model call goes through its OpenAI-compatible API. There are three tiers: small, large and judge. See [tech_stack.md](tech_stack.md).

**LangSmith**: It stores traces and runs eval experiments. Tracing is off by default, and evals turn it on. See [evals.md](evals.md).

**GitHub**: On approve, vrPipe opens a PR in the VAmPI fork with the spec. The fork's `exploitspec.yml` workflow runs the spec on that PR.

## Docker Compose services

| Service | What it is | Networks | Port on your machine |
|---|---|---|---|
| `postgres` | Postgres 17 with pgvector | `app_net` | `5432` |
| `backend` | FastAPI app and agent graph | `app_net`, `runner_net` | `8000` |
| `frontend` | Next.js app | `app_net` | `3000` |
| `runner` | ExploitSpec runner | `runner_net`, `sandbox_net` | none |
| `vampi-vuln` | VAmPI with bugs (baseline) | `sandbox_net` | none |
| `vampi-secure` | VAmPI with fixes (candidate) | `sandbox_net` | none |
| `runner-tests` | Runner integration tests (`test` profile only) | `runner_net` | none |

All ports are bound to `127.0.0.1`, so only your machine can reach them.

## Networks

```mermaid
flowchart LR
  frontend -->|"app_net"| backend
  backend -->|"app_net"| postgres
  backend -->|"runner_net (internal)"| runner
  runner -->|"sandbox_net (internal)"| vuln["vampi-vuln"]
  runner -->|"sandbox_net (internal)"| secure["vampi-secure"]
```

- `runner_net` and `sandbox_net` are `internal`, so they have no internet.
- The backend can reach the runner, but it can't reach VAmPI directly.
- The runner can reach VAmPI, but it can't reach the database or the internet.
- The runner gets no secrets, only two timeout values.

More on this in [security.md](security.md).

## Where things are stored

| Data | Where |
|---|---|
| Reports, attempts, events, settings | Postgres app tables |
| Graph state for each report | LangGraph checkpoint tables in Postgres |
| Embeddings | `rag_*` tables in Postgres (pgvector) |
| Embedding model files | the `fastembed_cache` Docker volume |
| Playbooks and seed history | `knowledge/` (mounted read-only) |
| VAmPI code | `targets/vampi` (mounted read-only) |
| Eval records | `evals/results/` |
