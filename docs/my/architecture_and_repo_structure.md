# Architecture & Repo Structure: vrPipe

| | |
|---|---|
| **Status** | Draft v1.0, decisions agreed |
| **Date** | 2026-12-01 |
| **Depends on** | `docs/my/PRD.md` (what we build), `docs/my/tech_stack.md` (versions and tooling), `docs/my/technical_plan.md` (detailed contracts: RAG, node schemas, runner, API) |

This doc explains **how** the system is built: services, the agent graph, data, API, and where code lives. If this doc and the PRD disagree on *what* the system does, the PRD wins. Fix this doc.

---

## 1. Decisions at a glance

| Area | Decision |
|---|---|
| Agent shape | Fixed **LangGraph `StateGraph`** pipeline. Nodes that need a loop run a small **`create_agent`** with middleware. No Deep Agents, no MCP. |
| Human-in-the-loop | Graph-level `interrupt()` at the review node, persisted by the **Postgres checkpointer**. |
| Backend | **FastAPI** + LangGraph as a library, in one process. |
| Frontend | **Next.js** (App Router), UI only, talking straight to FastAPI through a typed client generated from OpenAPI. |
| Live progress | **SSE** from FastAPI. |
| Job execution | In-process **asyncio tasks**. A global semaphore (2 reports at once) plus a **sandbox lock** around each runner call that touches VAmPI. |
| Storage | One **PostgreSQL + pgvector**: app tables, LangGraph checkpoints, and vector collections. |
| Embeddings | **fastembed** running locally in the backend. |
| ExploitSpec | Runs in a separate **runner** container with no internet and no secrets. The backend talks to it over HTTP. |
| LLMs | Three tiers (`small` / `large` / `judge`) built with `init_chat_model`, all going through **OmniRoute**. Model names live in `.env`. |
| Run setup | **Docker Compose**: one `docker compose up`. Local laptop only. Ports bound to `127.0.0.1`; API calls need a shared `API_TOKEN`. |
| PR target | The team's **fork of VAmPI**, also included here as a **git submodule**. |
| Repo | **Monorepo**. |

---

## 2. System overview

```
 Browser (maintainer)
    │  http://localhost:3000            http://localhost:8000 (REST + SSE)
    ▼                                        ▲
┌──────────┐   fetch / EventSource           │
│ frontend │ ────────────────────────────────┘
│ Next.js  │
└──────────┘
                    app_net (normal bridge, has internet)
┌──────────────────────────────────────────────────────────────────────┐
│ ┌───────────────────────────────┐        ┌──────────────────────┐   │
│ │ backend (FastAPI + LangGraph) │◀──────▶│ postgres + pgvector  │   │
│ │ · REST/SSE API                │        │ app tables           │   │
│ │ · job runner (asyncio)        │        │ checkpoints          │   │
│ │ · agent graph                 │        │ vector collections   │   │
│ │ · fastembed (local model)     │        └──────────────────────┘   │
│ └──────┬────────────────────────┘                                   │
│        │ ──▶ OmniRoute (LLMs) · LangSmith · GitHub API              │
└────────┼─────────────────────────────────────────────────────────────┘
         │ runner_net (internal: no internet)
         ▼
┌──────────────────────────┐
│ runner                   │  fixed endpoints: /validate /run /calibrate /health
│ exploitspec v0.2.0 bin   │  NO secrets, NO internet
│ loopback logging proxies │  :9001 → vampi-vuln, :9002 → vampi-secure
└──────┬───────────────────┘
       │ sandbox_net (internal: no internet)
       ▼
┌──────────────────┐   ┌──────────────────┐
│ vampi-vuln       │   │ vampi-secure     │   same image (from targets/vampi)
│ vulnerable=1     │   │ vulnerable=0     │   not published to host
└──────────────────┘   └──────────────────┘
```

### 2.1 Compose services

| Service | Image / build | Networks | Host port | Notes |
|---|---|---|---|---|
| `postgres` | `pgvector/pgvector:0.8.7-pg17` | app_net | 5432 (localhost only, for dev tools) | Volume `pgdata`. Init script runs `CREATE EXTENSION vector`. |
| `backend` | `./backend` | app_net, runner_net | 127.0.0.1:8000 | Holds all secrets (`.env`). Runs Alembic migrations on start. Volume `fastembed_cache`. |
| `runner` | `./runner` | runner_net, sandbox_net | none | Gets no `.env`. Has CPU/memory limits and a per-command timeout. |
| `vampi-vuln` | `./targets/vampi` | sandbox_net | none | `vulnerable=1`. Has CPU/memory limits. |
| `vampi-secure` | `./targets/vampi` | sandbox_net | none | `vulnerable=0`. Has CPU/memory limits. |
| `frontend` | `./frontend` | app_net | 127.0.0.1:3000 | `NEXT_PUBLIC_API_URL=http://localhost:8000`, `NEXT_PUBLIC_API_TOKEN` from `API_TOKEN`. Passed as **build args**, because Next.js bakes `NEXT_PUBLIC_*` into the bundle at build time. |

**Why this meets the PRD's security NFRs:**
- **NFR-S2 (network lock):** `runner_net` and `sandbox_net` are `internal: true`, so they have no route to the internet. The runner removes the spec's `target`/`allowed_hosts` and points ExploitSpec at its own loopback proxies, which forward only to the two VAmPI hosts.
- **NFR-S4 (no secrets in the sandbox):** the runner and VAmPI get no env file and no volumes from the host.
- **NFR-S7 (no other targets):** the runner overwrites the target URLs. A spec can't choose its own target.
- **NFR-S3 (resource limits):** handled by Compose `deploy.resources.limits` plus the runner's command timeout.

> **OmniRoute location:** set it with `OMNIROUTE_BASE_URL`. If OmniRoute runs on the host machine, use `http://host.docker.internal:<port>/v1` and add `extra_hosts: ["host.docker.internal:host-gateway"]` to `backend` (needed on Linux).

---

## 3. Backend architecture

### 3.1 Layers

```
api/          HTTP only: validate input, call a service, return a schema. No business logic.
services/     Business logic: reports, jobs, events, settings, github, cvss.
agent/        The LangGraph graph, nodes, tools, middleware, prompts, verdict rules.
rag/          Embeddings, vector stores, and indexers (playbook, code, history).
db/           SQLModel tables, session, small repository helpers.
runner_client.py  Typed HTTP client for the runner container.
```

The rule: **`api` → `services` → (`agent`, `db`, `rag`)**. The agent never imports from `api`.

### 3.2 Job runner (`services/jobs.py`)

- On upload, `JobRunner.submit(report_id)` creates an `asyncio.Task`.
- A **global semaphore** (`MAX_CONCURRENT_REPORTS`, default 2) caps how many reports are processing at once. This protects the free-tier rate limits.
- A **sandbox lock** (`asyncio.Lock`) wraps **each runner call that touches VAmPI** (`/calibrate`, `/run`). Every such call resets both VAmPI databases first. Only one call touches VAmPI at a time; LLM thinking between attempts doesn't hold the lock. `/validate` needs no lock.
- **Recovery on startup:** reports still marked `Processing` are resumed from their last checkpoint with `graph.astream(None, config)`. `Awaiting review` reports need nothing; they wait at the interrupt.
- **Failure:** any unhandled exception (after retries) sets the status to `Failed (system error)`, stores the reason, and emits an event (NFR-R2).

### 3.3 Live events and the audit trail (`services/events.py`)

One stream of events feeds **both** the live UI (FR-36) and the audit trail (FR-40):

1. Nodes emit events with LangGraph's `get_stream_writer()`. Inner-agent tool calls are emitted by the **audit middleware**.
2. The job runner consumes `graph.astream(..., stream_mode=["updates", "custom"])`. For each event it:
   - inserts a row in `audit_events`, then
   - publishes it to an in-memory pub/sub (one `asyncio.Queue` per subscriber per report).
3. `GET /api/reports/{id}/events` (SSE) first **replays** past events from the DB, then **tails** the live queue. A page refresh or a late subscriber always sees the full history.

Event kinds and payloads: see `technical_plan.md` §10.3. LLM calls are logged as metadata only (model, tier, tokens, latency, LangSmith link). Full prompts and responses live in LangSmith.

---

## 4. Agent design (LangGraph)

### 4.1 Graph

```
START
  ▼
intake ─▶ screening ──(out_of_scope / needs_info / invalid_endpoint)──────────────┐
             ▼ testable                                                           │
         dup_check  ── history + saved_specs search, LLM confirm                  │
             │        └─ confirmed saved-spec match → run on baseline [sandbox]   │
             ├──(covered or duplicate)────────────────────────────────────────────┤
             ▼ no match                                                           │
        reproduction  create_agent loop; each runner call takes the sandbox lock  │
             ├──(not vulnerable on baseline, or inconclusive)─────────────────────┤
             ▼ RED (oracle step failed on baseline)                               │
        triage_fanout ─▶ cvss ∥ code_locate                                       │
             ▼                                                                    │
        decide_verdict  ◀─────────────────────────────────────────────────────────┘
             ▼
          summary
             ▼
        review_routing ──(not Confirmed AND review_all off)──▶ auto_close ──▶ END
             ▼ (Confirmed OR review_all on)
        human_review   ◀── interrupt(); resumed by POST /decision
             │
     ┌───────┼──────────────────┐
     ▼       ▼                  ▼
 integrate  close_approved    rejected
 (Confirmed) (other verdicts)
     └───────┴──────────────────┴──▶ END
```

Routing conditions are listed in `technical_plan.md` §2.

- **Thread ID = report ID.** Every report is one checkpointed thread.
- **Eval mode** (`config["configurable"]["eval_mode"] = True`) ends the graph at `review_routing` and never interrupts or integrates (§9).
- **Stretch FR-32 (feedback → revise):** `human_review` gets a third action, `feedback`, which loops back to `reproduction` with the feedback added to the state. The graph shape already allows this.
- **Stretch FR-33 (adversarial reviewer):** an extra `reviewer` node between `decide_verdict` and `summary`.

### 4.2 State (`agent/state.py`)

The state is a typed dict with Pydantic sub-models. Only the main fields are listed here. The full state and every schema are in `technical_plan.md` §5–6:

| Field | Set by | Content |
|---|---|---|
| `report_id`, `report_md` | job runner | The input. `report_md` is untrusted. |
| `facts` | intake | `ReportFacts`: class, methods, endpoints, role, preconditions, steps, impact, expected secure behavior, claimed severity, version |
| `screening` | screening | `testable \| out_of_scope \| needs_info`, reason, endpoint mapping to the OpenAPI `operationId`s, unknown endpoints |
| `attempts` | reproduction | A list of `SpecAttempt`: yaml, pre-checks, claim check, calibrate result, captured exchanges, outcome |
| `repro` | reproduction | Computed **by code** from `attempts`: `red` / `not_vulnerable` / `inconclusive`, plus `fixed_in_candidate` |
| `duplicates`, `related`, `covered_by` | dup_check | Confirmed/dismissed matches, related (non-Confirmed) reports, saved-spec coverage runs |
| `cvss` | cvss | Vector, per-metric justification, score, rating (computed by the library) |
| `code_locations` | code_locate | `file : function : lines` + why |
| `verdict` | decide_verdict | Verdict enum, rule-based confidence, `rule_id`, template reason, evidence refs |
| `evidence_index` | code (before summary) | Every valid evidence ref for this report (FR-25) |
| `summary` | summary | Structured summary (FR-24) |
| `routing` | review_routing | `human` or `auto_close`, plus the `review_all` value in effect |
| `decision` | human_review | `approve` / `reject` + reason |
| `pr` | integrate | URL, number, branch |

### 4.3 Nodes

| Node | Kind | Model tier | What it does |
|---|---|---|---|
| `intake` | single structured-output call | small | Report → `ReportFacts`. Also embeds the report into history (so pending reports count as duplicates, FR-20). |
| `screening` | code + small call | small | **Code:** match endpoints and methods against VAmPI's OpenAPI → `operationId`. **LLM:** testable / out of scope / multi-vuln / vague. |
| `reproduction` | **`create_agent`** | large | A loop: retrieve playbook → read the OpenAPI operation → draft YAML → `validate` → `calibrate` → read the error and fix. Inside `calibrate_spec`, code runs pre-checks (oracle steps present and last) and the fresh-context **claim check** (FR-17) before executing. Max 3 attempts (FR-16). The outcome is read from the recorded runner results, not from the model. |
| `dup_check` | code + small call | small | Runs **before reproduction**. Candidates = vector top-k ∪ exact `operationId`+method matches over history and saved specs. Only Confirmed reports can be duplicates; others become *related*. The LLM confirms candidates. A confirmed saved spec is run on the **baseline**: oracle fails → "Already covered". |
| `cvss` | structured output | large | The LLM picks the vector and a justification per metric. The **`cvss` library** computes the score (FR-22). |
| `code_locate` | code + small call | small | `operationId` → function via the **AST index** (exact) → retrieve the related model/helper chunks → the LLM explains why that code is at fault. |
| `decide_verdict` | **pure Python** | – | Applies the PRD §8 rules in precedence order (`agent/verdict.py`). Confidence is rule-based and the reason is a code template. No LLM. |
| `summary` | structured output | small | FR-24 summary. Each claim carries an `evidence_ref` (FR-25). |
| `review_routing` | pure Python | – | Reads `review_all` from the `app_settings` table **at this moment** (UF-4b). |
| `human_review` | `interrupt()` | – | Pauses. Resumed with `Command(resume={"action": ..., "reason": ...})`. |
| `integrate` | code | – | PyGithub: branch `vrpipe/<report-id>` → add `security/exploits/<report-id>.exploit.yaml` (target set to `${EXPLOITSPEC_BASE_URL:-http://127.0.0.1:5000}`) → open PR. Idempotent: reuses the branch or PR if it already exists. |
| `auto_close` / `close_approved` / `rejected` | code | – | Set the final status and save a spec to `saved_specs` only when approved. |

**Why verdicts are rules in code, not LLM output:** the §8 table is a deterministic function of the calibration results, screening and duplicate matches. Keeping it in Python makes it unit-testable, stops a convincing report from talking the model into "Confirmed" (NFR-S1), and keeps the eval honest.

### 4.4 Tools (the only things the inner agents can do)

| Tool | Used by | Backed by |
|---|---|---|
| `search_playbook(query, vuln_class)` | reproduction | PGVector `playbook` |
| `get_openapi_operation(operation_id)` | reproduction | Parsed `openapi3.yml` (in memory) |
| `validate_spec(yaml)` | reproduction | runner `/validate` |
| `calibrate_spec(yaml)` | reproduction | pre-checks + claim check + runner `/calibrate` (baseline=vuln, candidate=secure, runs=3). Counts as an attempt. |

Code search, dup check, CVSS scoring, saved-spec runs, the sandbox reset and GitHub are called **by code**, not offered to the LLM. Fewer tools for the LLM means less to go wrong and fewer tokens.

### 4.5 Middleware on inner agents

| Middleware | Purpose | PRD |
|---|---|---|
| `ModelCallLimitMiddleware` | Hard cap on LLM calls per node run | P2, cost |
| `ToolCallLimitMiddleware` | `calibrate_spec` ≤ 3 calls (= attempts), `validate_spec` ≤ 6 | FR-16 |
| `ModelRetryMiddleware` | Backoff on 429s and transient errors | NFR-R2 |
| `ToolErrorMiddleware` | A tool failure goes back to the model as an error message, not a crash | FR-16 |
| `PIIMiddleware` | Redacts emails, keys and card-like strings from report text before the LLM sees it | NFR-D1, org policy |
| custom `audit` (`@wrap_tool_call`, `@after_model`) | Logs every tool call/result and model call (model name, tokens) to the event stream | FR-39/40, P2/P3 |
| custom `injection_guard` (`@before_model`) | Ensures the report is always inside `<untrusted_report>` tags, and flags known injection patterns into the audit trail | NFR-S1 |

**More prompt-injection defense, from the structure itself:** the graph shape is fixed (a report can't skip stages), tools are fixed per node, the verdict comes from rules, and the runner ignores any target in the spec.

### 4.6 LLM tiers (`agent/llm.py`)

```python
def get_model(tier: Literal["small", "large", "judge"]) -> BaseChatModel:
    return init_chat_model(
        settings.model_for(tier),          # e.g. MODEL_LARGE from .env
        model_provider="openai",           # OmniRoute is OpenAI-compatible
        base_url=settings.omniroute_base_url,
        api_key=settings.omniroute_api_key,
        temperature=0,
    )
```

Each node asks for a tier, never a model name. The model that actually answered (from `response_metadata`) is logged on every call (NFR-X2).

---

## 5. RAG design

All vectors live in Postgres through `langchain-postgres` (`PGVectorStore`), with fastembed `BAAI/bge-small-en-v1.5` (384-dim). **One ingestion pipeline** (`load → chunk → metadata → embed → upsert`, keyed by content hash) with a pluggable chunker per collection. Full design: `technical_plan.md` §3.

| Collection | Source | Chunking | Embedded text |
|---|---|---|---|
| `playbook` | `knowledge/playbook/*.md` | One chunk per `##` section (description / attack pattern / oracle pattern / example spec) | Section text |
| `code` | `targets/vampi/**/*.py` | One chunk per function/class/method (Python `ast`), with `operation_id` for routes | Name + docstring + source |
| `history` | Seed + every processed report | One chunk per report | **Normalized facts text**, never raw markdown |
| `saved_specs` | Seed + approved specs | One chunk per spec | Facts text of the originating report + spec name |

- **Playbook:** filter by class when it's known, semantic search when it's `other`.
- **Duplicates:** vector top-k ∪ exact `operationId`+method matches. Only Confirmed reports can be duplicates; the small LLM confirms.
- **Code locate:** the AST index gives the exact handler from the `operationId`; vector search adds related code (models, helpers).
- **RAG off** (eval comparison 2) disables the playbook and the code index. Duplicate detection stays on.
- No hybrid or keyword search: vectors plus metadata filters.

**Indexing:** `python -m app.rag.index --all` runs once after setup (and again whenever the playbook or the submodule changes). Seed history comes from committed, human-checked facts JSON. Processed reports are added to `history` by `dup_check` and updated with their verdict by `decide_verdict`.

---

## 6. Data model (Postgres)

App tables use SQLModel with Alembic migrations. LangGraph and langchain-postgres create their own tables (`checkpoint*`, vector tables).

| Table | Key columns |
|---|---|
| `reports` | `id` (e.g. `VR-0042`), `title`, `filename`, `original_md`, `source` (app/seed/eval), `status`, `stage`, `verdict`, `confidence`, `verdict_rule_id`, `cvss_vector`, `cvss_score`, `severity`, `facts` (JSONB), `screening` (JSONB), `summary` (JSONB), `code_locations` (JSONB), `duplicates` (JSONB), `related` (JSONB), `covered_by` (JSONB), `review_all_at_routing`, `decision`, `decision_reason`, `decided_at`, `pr_url`, `pr_number`, `error`, `created_at`, `updated_at` |
| `spec_attempts` | `id`, `report_id`, `attempt_no`, `yaml`, `prechecks` (JSONB), `claim_check` (JSONB), `calibrate_result` (JSONB), `exchanges` (JSONB, captured request/response bodies per FR-18), `outcome`, `exit_code`, `duration_ms`, `created_at` |
| `audit_events` | `id`, `report_id`, `ts`, `kind`, `node`, `payload` (JSONB), `model`, `tokens_in`, `tokens_out` |
| `saved_specs` | `id` (spec id, e.g. `SEED-001`), `report_id`, `vuln_class`, `operation_ids` (text[]), `methods` (text[]), `yaml`, `approved_at`, `pr_url` |
| `app_settings` | `key`, `value` (JSONB), `updated_at`. Row `review_all = false`. |

The `reports` columns are a **read model** for the UI (fast dashboard queries). The graph state in the checkpointer stays the source of truth while a report is running. Nodes update `reports` as they finish.

---

## 7. API (FastAPI, prefix `/api`)

All endpoints except `/health` need `Authorization: Bearer ${API_TOKEN}`. Errors use RFC 9457 `application/problem+json`. Request and response shapes: `technical_plan.md` §10.

| Method | Path | Purpose | PRD |
|---|---|---|---|
| `POST` | `/reports` | Upload a `.md` file (multipart). Validates type, size (100 KB) and UTF-8, then starts a job. | FR-1/2, UF-1 |
| `GET` | `/reports` | List with filters `status`, `verdict`, `severity`, paging | FR-34, UF-5 |
| `GET` | `/reports/stats` | Counts: total, awaiting review, auto-closed, by verdict | FR-34 |
| `GET` | `/reports/{id}` | Full detail (facts, attempts, CVSS, code, dups, summary, PR) | FR-37 |
| `GET` | `/reports/{id}/attempts/{n}` | One attempt in full: YAML, claim check, results, captured exchanges | FR-18, FR-37 |
| `GET` | `/reports/{id}/events` | **SSE**: replay + live tail (supports `Last-Event-ID`) | FR-36, FR-40 |
| `POST` | `/reports/{id}/decision` | `{action: approve\|reject, reason?}` → resumes the interrupt. Returns 409 if the report isn't awaiting review. | FR-27, UF-2/3/4 |
| `POST` | `/reports/{id}/retry` | Resume a `Failed` report from its last checkpoint. 409 if not failed. | FR-38a |
| `GET` | `/reports/{id}/pr-status` | Fetches the CI check status for the PR from GitHub (cached for 30s) | FR-30 |
| `GET` / `PUT` | `/settings` | `{review_all: bool}` | FR-34a, UF-4b |
| `GET` | `/eval/latest` | The latest exported eval results JSON + LangSmith links | FR-38, UF-6 |
| `GET` | `/health` | DB, runner and OmniRoute reachability | – |

The frontend's TypeScript types are generated from `/openapi.json` (`npm run gen:api`), so the two sides can't drift. Live progress uses `@microsoft/fetch-event-source`, because the native `EventSource` can't send the auth header.

---

## 8. Runner container (`runner/`)

A small FastAPI app wrapping the ExploitSpec binary, plus two **loopback logging proxies** (`127.0.0.1:9001` → `vampi-vuln:5000`, `127.0.0.1:9002` → `vampi-secure:5000`) that capture every request and response body (ExploitSpec leaves bodies out of its reports on purpose). Full contract: `technical_plan.md` §9.

| Endpoint | Does |
|---|---|
| `POST /validate` `{yaml}` | Our pre-checks (oracle steps present and last, size, placeholders) + `exploitspec validate` → `ValidateResult` |
| `POST /calibrate` `{yaml, runs}` | Reset both VAmPIs → `exploitspec calibrate --vulnerable-url http://127.0.0.1:9001 --fixed-url http://127.0.0.1:9002 --runs N --format json` → `CalibrateResult` with `stopped_at`, per-run step results and captured exchanges |
| `POST /run` `{yaml, target: vulnerable\|secure}` | Reset → `exploitspec run --base-url <proxy> --format json` → `RunResult` (used by the already-covered check) |
| `GET /health` | ExploitSpec version, VAmPI reachability |

Rules:
- `subprocess` with an argument list, **never** `shell=True`. The subcommand comes from a fixed enum.
- The spec is written to a fresh temp dir. YAML is capped at 64 KB. Every call has a timeout.
- The runner **deletes the spec's `target` block** and never passes `--allow-host`, so a spec can only reach the loopback proxies.
- Env placeholders are limited to `${RUN_ID}` (fresh per call, for unique usernames across STABLE runs). The subprocess env is `{PATH, RUN_ID}`.
- Step names starting with `oracle:` mark the security check. The runner reports whether the failing step was an oracle step, so setup failures are never read as RED.
- Exit codes: `0` pass, `1` invariant failed, `2` spec or runtime error.

> **VAmPI gotchas:** JWTs expire after **60 s** (`tokentimetolive=60`), so every spec must log in fresh. VAmPI also notes that *some* endpoints stay vulnerable with `vulnerable=0`. That's useful for "Confirmed – not fixed in candidate" cases, but label the eval set with it in mind.

---

## 9. Evaluation architecture

```
evals/dataset/reports/*.md + labels.jsonl  ──sync_dataset.py──▶  LangSmith dataset (each runner's own account)
                                                                          │
run_experiment.py --target {full|llm_only} --rag {on|off} --run N  ───────┘
        │  (runs inside the backend container, imports app.agent, traces to LangSmith)
        ▼
 evals/results/runs/<eval_version>/<experiment>/run<N>/<report_id>.json   (committed, source of truth)
        │
        ▼
 export_results.py (scores outputs against current labels) ──▶ evals/results/latest.json ──▶ GET /api/eval/latest ──▶ Eval page
```

- **Targets:**
  - `full`: the real graph with `eval_mode=True`, stopping at review routing and never opening a PR.
  - `llm_only`: `agent/baseline.py`, one large-model call with the report plus the OpenAPI spec → a verdict.
  - `rag=off` turns off the playbook and code search.
- **Isolation:** eval reports are stored with `source='eval'`. They're hidden from the dashboard and **excluded from duplicate search**, which only sees `seed`. Results then don't depend on the order the reports ran in.
- **Evaluators (code):** verdict match, confusion matrix and P/R/F1 (summary evaluator), extraction match, spec attempts and calibration, duplicate P/R, code top-1/top-3, severity band, injection resistance, auto-closed %, false-dismiss rate, latency and tokens (from the audit events).
- **Evaluator (judge tier):** summary faithfulness, i.e. every claim backed by evidence (FR-25). It uses a different model family from the agent.
- `evals/` and `knowledge/` are mounted read-only into the backend container (`/evals`, `/knowledge`). Only `evals/results/` is mounted read-write, so run records land in the repo.
- `targets/vampi/` is mounted read-only at `/targets/vampi`, so `python -m app.rag.index --code` can index the VAmPI code inside the container.
- `max_concurrency=2`. The sandbox lock still serializes reproduction.
- Each run record stores: the git SHA, the model per tier, the actual answering model, the ExploitSpec version and the VAmPI commit.
- Runs can stop (quota) and be resumed by anyone with the same setup. Details: `technical_plan.md` §17.

---

## 10. CI/CD

### 10.1 Our repo (`.github/workflows/ci.yml`), on pull requests to main only
CI is kept light. Builds (`npm run build`, Docker images) are run **locally** before opening a PR (`AGENTS.md`).
- **changes:** detects which areas changed. Jobs below run only for changed areas.
- **policy (always):** branch name, commit messages, `.env` files, secrets (gitleaks), lockfile rule, PR size.
- **backend:** `uv sync --frozen` → `ruff check` → `ruff format --check` → `pyright` → `pytest -m "not integration"` (fake LLMs, no keys).
- **runner:** the same, with the binary mocked.
- **frontend:** `npm ci` → `npm run lint` → `npx tsc --noEmit`.
- **labels:** `evals/check_labels.py` when `evals/dataset/` changes.
- **ci-ok (always):** passes only if no job above failed. It is the **only required check**, so a docs-only PR passes in seconds.
- Evals **do not** run in CI. Full spec: `implementation_plan.md` §3.

### 10.2 The VAmPI fork (`.github/workflows/exploitspec.yml` in the fork)
On any PR touching `security/exploits/**`: start VAmPI with `vulnerable=0` → run all specs with the ExploitSpec GitHub Action (pinned to v0.2.0) → publish JUnit. This is FR-29. A template copy lives in `infra/vampi-fork/` here so it's versioned with our code.

### 10.3 Testing strategy
| Level | What | How |
|---|---|---|
| Unit | `verdict.py` (every §8 row), routing, runner exit-code parsing, CVSS wrapper, AST indexer, the upload validator | `pytest`, no network |
| Graph | The full graph with fake LLMs and a fake runner | `GenericFakeChatModel` / `LLMToolEmulator`, in-memory checkpointer |
| Integration | Runner against real VAmPI with 2–3 hand-written specs | `pytest -m integration`, needs `docker compose up` (run locally, not in CI) |
| Frontend | Lint and type check in CI. Build locally. No unit tests; each phase has manual checks | `eslint`, `tsc`, `next build` |

---

## 11. Repo structure

```
vrPipe/
├── compose.yaml                  # one command: docker compose up
├── .env.example                  # every variable, documented (copy to .env)
├── .gitmodules                   # targets/vampi → team fork of VAmPI
├── README.md                     # setup in ≤ 5 steps
├── AGENTS.md  CLAUDE.md          # working rules for people and AI agents
├── .pre-commit-config.yaml       # .env / secrets / commit-message hooks
├── .claude/settings.json         # AI co-author attribution off
├── scripts/ci/policy.py          # shared by the hooks and the CI policy job
├── .github/
│   ├── workflows/ci.yml
│   ├── CODEOWNERS
│   └── pull_request_template.md
│
├── backend/                      # FastAPI + LangGraph (Python 3.12, uv)
│   ├── pyproject.toml  uv.lock  Dockerfile  alembic.ini  .python-version
│   ├── alembic/versions/
│   ├── app/
│   │   ├── main.py               # app factory, lifespan (db, checkpointer, job runner, recovery)
│   │   ├── seed.py               # loads knowledge/seed into reports + saved_specs
│   │   ├── config.py             # pydantic-settings Settings (reads .env)
│   │   ├── api/                  # reports.py, settings.py, eval.py, health.py
│   │   ├── schemas/              # API request/response models
│   │   ├── db/                   # models.py, session.py, repo.py
│   │   ├── services/             # jobs.py, events.py, reports.py, github.py, cvss.py, settings.py
│   │   ├── runner_client.py
│   │   ├── rag/                  # embeddings.py, stores.py, index.py (playbook/code/history)
│   │   └── agent/
│   │       ├── graph.py          # build_graph(checkpointer)
│   │       ├── state.py
│   │       ├── llm.py            # model tiers
│   │       ├── verdict.py        # PRD §8 rules (pure)
│   │       ├── baseline.py       # LLM-only eval target
│   │       ├── nodes/            # intake, screening, reproduction, triage, summary, routing, review, integrate
│   │       ├── tools/            # playbook, openapi, exploitspec (validate/calibrate + claim check)
│   │       ├── middleware/       # audit.py, injection_guard.py
│   │       └── prompts/          # intake.md, screening.md, reproduction.md, ...
│   └── tests/
│       ├── unit/
│       ├── graph/
│       └── integration/
│
├── runner/                       # ExploitSpec sandbox service (no secrets)
│   ├── pyproject.toml  uv.lock  Dockerfile   # Dockerfile downloads exploitspec v0.2.0 + SHA256 check
│   ├── app.py
│   └── tests/
│
├── frontend/                     # Next.js (App Router) + shadcn/ui
│   ├── package.json  package-lock.json  Dockerfile  next.config.ts  .nvmrc
│   └── src/
│       ├── app/
│       │   ├── page.tsx                  # dashboard
│       │   ├── upload/page.tsx
│       │   ├── reports/[id]/page.tsx     # detail + live progress
│       │   ├── settings/page.tsx
│       │   └── eval/page.tsx
│       ├── components/           # ui/ (shadcn), report/, timeline/, charts/
│       └── lib/                  # api/ (generated types + client), sse.ts, utils.ts
│
├── knowledge/                    # ✍️ content, no code needed
│   ├── playbook/                 # one .md per vuln class (description, attack, oracle, example spec)
│   └── seed/
│       ├── reports/*.md          # ~10 past reports
│       ├── specs/*.exploit.yaml  # approved specs for those
│       ├── facts/*.json          # intake output, human-checked
│       └── index.yaml            # metadata (technical_plan.md §18.2)
│
├── evals/
│   ├── dataset/
│   │   ├── reports/*.md          # ✍️ 40 test + 10 dev reports
│   │   └── labels.jsonl          # ✍️ one line per report
│   ├── evaluators/               # code + judge evaluators
│   ├── check_labels.py
│   ├── sync_dataset.py
│   ├── run_experiment.py
│   ├── export_results.py
│   └── results/
│       ├── runs/                 # one JSON per report per run (source of truth)
│       └── latest.json           # read by the Eval page
│
├── targets/
│   └── vampi/                    # git submodule (pinned commit of our fork)
│
├── infra/
│   ├── postgres/init.sql         # CREATE EXTENSION vector
│   └── vampi-fork/exploitspec.yml  # CI workflow template installed in the fork
│
└── docs/
    └── my/                       # PRD.md, architecture_and_repo_structure.md, tech_stack.md, later planning docs
```

`✍️` marks folders that need **writing, not coding**: playbook entries, seed history, the eval reports and labels. They're good ownership areas for the less technical teammates when we split tasks.

> **Small change from the repo suggestion we agreed:** `compose.yaml` sits at the **repo root** rather than in `infra/`, so `docker compose up` works from the root with no flags. Each Dockerfile lives next to its service.

---

## 12. Key flows end to end

**Upload → verdict (UF-1):** `POST /reports` → row `Uploaded` → `JobRunner.submit` → the graph streams events → the SSE pushes them to `/reports/[id]` → routing → `Awaiting review` or `Auto-closed (verdict)`.

**Approve (UF-2):** `POST /decision {approve}` → `Command(resume=...)` → `integrate` → PR opened in the fork → the fork's CI runs the spec → `GET /pr-status` shows the result.

**Restart in the middle of a run (NFR-R1):** the container restarts → lifespan recovery finds `Processing` reports → resumes from the checkpoint. `Awaiting review` reports stay paused.

---

## 13. Day-1 checks (they de-risk the plan before the build)

1. `docker compose up` brings up both VAmPI modes on `sandbox_net`. The runner can reach them, and `curl` to the internet **fails** from the runner.
2. Hand-write 2–3 specs (BOLA, excessive data exposure, user enumeration). `calibrate` gives RED/GREEN/STABLE as expected.
3. The model-tier candidates pass the tool-calling smoke test through OmniRoute (see `tech_stack.md` §4).
4. A graph skeleton with a fake LLM goes through interrupt → restart → resume.
5. The ExploitSpec JSON output and `${RUN_ID}` checks in `technical_plan.md` §14.
