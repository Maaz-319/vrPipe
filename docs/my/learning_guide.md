# Learning guide

Things worth looking up while building vrPipe. 
For each topic, learn:
* what problem it solves
* how it solves it
* where we use it
 
The bold name is the search term. ⭐ marks the core ideas of this project: start with those.

## 1. Agents and LLM engineering

| Topic | Problem it solves and how | Where in vrPipe |
|---|---|---|
| ⭐ **LangGraph `StateGraph`** | A plain chain of LLM calls can't branch, loop, pause or resume. A graph of nodes that share a typed state can: each node reads the state and returns updates. | The whole pipeline (`agent/graph.py`) |
| **Graph reducers / state channels** | When two nodes write the same key, a reducer decides how the values merge (for example, append to a list instead of overwriting it). | Graph state, event lists |
| ⭐ **Checkpointing (LangGraph Postgres checkpointer)** | A long run shouldn't be lost if the server restarts. The graph's state is saved after each step, keyed by `thread_id`. | `build_graph(checkpointer)`, restart recovery |
| ⭐ **Human-in-the-loop: `interrupt()` and `Command(resume=...)`** | Some decisions need a person. The graph stops and saves its state, then continues days later when the person decides. | `human_review` node, `POST /decision` |
| **Deterministic workflow vs autonomous agent** | Fully autonomous agents are hard to predict, test and pay for. Use a fixed pipeline and give the LLM a small loop only where one is really needed. | The design choice: fixed graph, with `create_agent` only inside some nodes |
| **ReAct / tool-calling agent loop (`create_agent`)** | The LLM picks a tool, sees the result, and decides again. | Reproduction loop (writing and fixing specs) |
| **Agent middleware** | Hooks around model and tool calls for limits, retries, auditing and guards, so that logic stays out of every node. | `injection_guard`, `audit`, call limits (architecture §4.5) |
| ⭐ **Structured output (`with_structured_output`, JSON schema, Pydantic)** | Free text can't be parsed reliably. The model is forced to return JSON that matches a schema, and the result is checked. | The `structured()` helper and the `*Out` models |
| **LLM output vs domain model vs API DTO** | Changing a prompt shouldn't break the API. Each layer gets its own models, with mapping between them. | `schemas/llm.py`, `domain.py`, `app/schemas/` |
| **Prompt engineering: system vs human message, static prompts** | Fixed instructions go in the system prompt and changing data goes in tagged human messages. This makes prompts easier to cache, diff and protect. | `prompts/<node>.md` (technical_plan §18.6) |
| **Model tiering / routing** | Big models are slow and expensive. Easy tasks go to a small tier and hard ones to a large tier. | OmniRoute tiers per node |
| **OpenAI-compatible APIs and LLM gateways** | One client works with many providers, and the gateway handles keys, fallback and quota. | OmniRoute + `init_chat_model(model_provider="openai")` |
| **Retry with exponential backoff and jitter; rate limits / 429** | Free tiers hit their quotas. Retrying smartly helps; hammering the API doesn't. | LLM calls, the eval `infra_error` handling |
| **"LLM decides, code computes"** | LLMs are bad at arithmetic and their final rulings are unreliable. The LLM picks inputs and deterministic code produces the result. | Verdict in pure Python, CVSS score from a library |
| **Fake / stub LLMs for testing** | Tests that use real LLMs are slow, cost money and give different results each run. Fake models return scripted outputs. | `GenericFakeChatModel` in unit tests |

## 2. RAG and search

| Topic | Problem it solves and how | Where in vrPipe |
|---|---|---|
| ⭐ **RAG (Retrieval-Augmented Generation)** | The LLM doesn't know your private knowledge. Fetch relevant text and put it in the prompt. | Playbook, code, history and saved-spec collections |
| ⭐ **Embeddings and vector similarity (cosine)** | Keyword search misses meaning. Text becomes vectors, and texts with close meanings get close vectors. | fastembed `bge-small-en-v1.5`, 384 dimensions |
| **pgvector and ANN indexes (HNSW vs IVFFlat)** | Store vectors in Postgres you already run, instead of adding a vector DB. An approximate nearest-neighbor index makes search fast. | `PGVectorStore` collections |
| **Chunking strategies** | Whole documents are too big and too blurry to embed. Split them by structure: markdown sections for docs, functions for code. | Playbook and code chunkers |
| **Ingestion pipeline and idempotent upsert (content hash)** | Re-running ingestion shouldn't create duplicates. Each chunk is keyed by a hash of its content, so a re-run updates instead of inserting. | `load → chunk → metadata → embed → upsert` |
| **Metadata filtering** | Search only the slice that matters (for example, same endpoint or same collection). | History and saved-spec search |
| **Hybrid retrieval (semantic + exact match)** | Vectors miss exact facts and exact matching misses paraphrases. Run both and merge the results. | Duplicate check: `semantic ∪ exact − self` |
| **AST parsing for code indexing** | Find the exact function behind an endpoint by parsing the code structure, without guessing from text. | Code locate: `operationId` → handler |
| **Threshold tuning, precision vs recall trade-off** | A similarity cutoff decides what counts as a match. Tune it on dev data for the error you care about most. | Dup thresholds tuned for recall (technical_plan §17.9) |
| **CPU-bound work in async code (`asyncio.to_thread`)** | Running heavy CPU work directly in async code freezes the event loop. Move it to a thread. | fastembed wrapper |

## 3. Security (the domain)

| Topic | Problem it solves and how | Where in vrPipe |
|---|---|---|
| ⭐ **OWASP API Security Top 10** | The standard list of API bug classes. | All eval reports and seed content |
| **BOLA / IDOR** | Changing an ID in a URL gets you another user's data. | Real eval reports (group C) |
| **Mass assignment** | The API accepts fields it shouldn't, such as `admin: true`. | Group C |
| **SQL injection** | User input runs as SQL. | Group C |
| **Excessive data exposure, user enumeration** | APIs leak too much data, or reveal which users exist. | Groups A and B (covered, duplicate) |
| **JWT structure, signing, weak keys, expiry** | How token auth works and how it breaks. | VAmPI auth, fresh login per spec, the out-of-scope weak-key decision |
| **ReDoS, rate limiting** | Denial-of-service bug classes. | Out-of-scope reports |
| ⭐ **CVSS 3.1 vectors and base score** | A standard way to rate how severe a bug is. The vector's metrics feed a fixed formula. | `cvss` node and the `cvss` library |
| **Bug bounty triage and "AI slop" reports** | Maintainers drown in fake reports. Real triage means reproduce, deduplicate and rate. | The whole product idea, slop eval reports |
| **Regression tests for security bugs / exploit-as-test** | A fixed bug must stay fixed. The proof of the bug becomes a test that runs forever after. | ExploitSpec specs, the PR to the VAmPI fork |
| ⭐ **Test oracles; RED/GREEN calibration; flaky tests** | How do you know a test actually detects the bug? It must fail on the vulnerable version, pass on the fixed one, and give the same result on repeat runs. | Runner calibration: RED/GREEN/STABLE |
| ⭐ **Prompt injection (direct and indirect)** | Untrusted text can give the LLM orders. Wrap it as data, guard it, and keep the LLM's power small. | Report text handling, `injection_guard` |
| **Canary tokens** | Detect whether the model obeyed hidden instructions: if a planted string shows up in the output, it obeyed. | Injection eval (technical_plan §17.7) |
| **Least privilege for agents (few tools)** | An LLM can't misuse a tool it was never given. | Code calls search, CVSS and GitHub; the LLM doesn't |
| **Sandboxing and network isolation (Docker networks)** | Running exploit code must not reach the internet or your machine. | `sandbox_net`, ports bound to 127.0.0.1 |
| **Secret management and secret scanning** | Leaked keys get abused within minutes on public repos. Keep keys in env files, scan for them, and block pushes that contain them. | `.env` rules, gitleaks, GitHub push protection |
| **XSS and escaping untrusted content** | Report text shown as HTML could run scripts in the reviewer's browser. | Frontend renders report text escaped |

## 4. Backend and data

| Topic | Problem it solves and how | Where in vrPipe |
|---|---|---|
| **FastAPI, dependency injection, lifespan events** | A typed Python API. Lifespan sets up the DB, checkpointer and job runner once at startup. | `main.py` |
| **Pydantic v2 validation and settings (`pydantic-settings`)** | Bad data is rejected at the edges, and all config is read in one place. | Every schema, `app/config.py` |
| ⭐ **Python asyncio: tasks, `Lock`, `Semaphore`** | Do many things at once in one process, while limiting how many run (2 reports) and making sure only one touches VAmPI. | Job runner, sandbox lock |
| **In-process jobs vs task queues (Celery/Redis)** | When a queue system is worth adding and when it's overkill. | The decision to skip Celery |
| ⭐ **Server-Sent Events (SSE) vs WebSockets vs polling** | Push live progress from server to browser. SSE is one-way and simple. | `GET /api/reports/{id}/events` |
| **Event replay + live tail (event sourcing lite)** | Someone who joins late or refreshes still sees full history: send the stored events first, then the live ones. | SSE endpoint design |
| **Audit trail** | Record who did what, and why. | Audit middleware and the events table |
| **PostgreSQL basics, upsert (`ON CONFLICT`)** | Insert-or-update in one statement. | History upsert |
| **Alembic migrations** | Change the database schema safely, with version history. | DB setup |
| **Repository pattern** | Keep SQL in one layer so the logic layer doesn't care how data is stored. | Repo layer |
| **Idempotency** | Running the same thing twice is safe. | Upserts, eval resume, re-ingestion |
| **OpenAPI and type generation for clients** | Frontend types that can't drift from the backend, because they're generated from the API's schema. | `npm run gen:api` |
| **Git submodules** | Pin another repo at an exact commit inside yours. | VAmPI in the repo, part of `eval_version` |
| **GitHub REST API: creating PRs from code** | Automate "approve → open PR". | PR to the VAmPI fork on approval |

## 5. Frontend

| Topic | Problem it solves and how | Where in vrPipe |
|---|---|---|
| **Next.js App Router, server vs client components** | Routing, rendering, and where code runs (server or browser). | Dashboard, report detail, eval page |
| **`EventSource` / consuming SSE in React** | Showing live progress, and cleaning up on unmount. | Report progress view |
| **shadcn/ui + Tailwind** | Components you copy into your code and own, not a heavy UI library. | All UI |
| **TypeScript strictness, why `as any` is banned** | Casts switch off the type checker exactly where bugs hide. | ESLint rules |

## 6. Evaluation (ML engineering)

| Topic | Problem it solves and how | Where in vrPipe |
|---|---|---|
| ⭐ **Precision, recall, F1, confusion matrix** | "Accuracy" hides which errors you make. | Verdict scoring |
| ⭐ **Dev/test split and data leakage** | Tuning on the test set gives you a fake score. Tune on dev and report on test. | 10 dev + 40 test reports, seed vs eval split by vulnerability |
| **Baselines and ablations** | Prove each part helps by removing it and comparing. | `llm_only`, `rag_on` vs `rag_off` |
| **Run-to-run variance (mean, min-max)** | LLMs give different answers each run, so one run proves little. | 3 runs per experiment |
| **LLM-as-a-judge and its biases** | Scoring open-ended text with an LLM is useful but biased. | `--judge` flag |
| **Faithfulness / groundedness** | Is every claim backed by evidence? | Summary claims must link to evidence |
| **Labeling and inter-annotator review** | One person's labels contain mistakes, so a second person checks them. | Second-person review, `check_labels.py` |
| **Reproducible experiments: content-addressed versions** | Know exactly which code produced a result: hash the code itself. | `eval_version` from tree hashes |
| **LLM tracing and observability** | See every prompt, response, token count and time. | LangSmith |

## 7. Engineering process and DevOps

| Topic | Problem it solves and how | Where in vrPipe |
|---|---|---|
| **Docker Compose, multi-service local environments** | The whole stack starts with one command and is the same for everyone. | `compose.yaml` |
| **GitHub Actions: path filters, required checks, aggregator job** | Run only the checks that matter, while keeping one required gate. | `dorny/paths-filter`, the `ci-ok` job |
| **GitHub rulesets / branch protection, CODEOWNERS** | Nobody pushes straight to main, and the right person reviews each area. | P0 repo setup |
| **pre-commit hooks** | Catch problems before they leave your laptop. | gitleaks, env check, commit-msg hook |
| **uv, ruff, pyright** | Fast Python packaging, linting, formatting and type checking. | Backend and runner |
| **Lockfiles and reproducible installs (`npm ci` vs `npm install`)** | Everyone installs exactly the same versions. | Owner-only lockfile rule |
| ⭐ **Contract-first development and stubs** | Five people can build in parallel: agree the interfaces first and fake what isn't built yet. | implementation_plan §5 |
| **Test pyramid; unit vs integration; mocks with `spec`** | What's worth testing, and fakes that can't lie about the real interface. | AGENTS.md test rules |
| **Atomic commits, PR size, code review** | Small changes are easy to review and to revert. | AGENTS.md git rules |

## Suggested order

1. **Intro:**
   - OWASP API Top 10 (BOLA, mass assignment);
   - what RAG and embeddings are;
   - LangGraph basics;
   - prompt injection;
   - precision/recall;
   - Git, PR and pre-commit basics.
2. **Then by area:**
   - runner and security work: test oracles, sandboxing, JWT, CVSS;
   - RAG and eval work: chunking, pgvector, hybrid retrieval, data leakage, baselines;
   - DB and content work: Postgres upsert, Alembic, repository pattern, prompt structure, writing bug reports;
   - frontend: Next.js, SSE in React, OpenAPI codegen;
   - API and graph wiring: asyncio locks and semaphores, SSE replay, checkpointer + `interrupt()`.
3. **Near the end:** LLzM-as-judge, run variance, observability, so the write-up can explain why the results can be trusted.

**Habit:** for each ⭐ topic, the person who builds it gives a 10-minute explanation to the others after their phase.
