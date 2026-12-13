# Repo structure

This file shows where things live in the repo, with one line per folder or file.

```
vrPipe/
├── backend/                  FastAPI app, agent graph, RAG and DB (Python, uv)
│   ├── app/
│   │   ├── main.py           Builds the app: DB pools, checkpointer, RAG store, routers
│   │   ├── config.py         The only place that reads env vars
│   │   ├── seed.py           `python -m app.seed`: loads the seed history and specs
│   │   ├── runner_client.py  HTTP client for the runner
│   │   ├── api/              Routes under /api, auth, problem+json errors
│   │   ├── services/         Jobs, events (SSE), reports, uploads, GitHub, settings, health
│   │   ├── schemas/          API DTOs (request and response models)
│   │   ├── db/               SQLModel tables (models.py) and queries (repo.py)
│   │   ├── agent/            Everything the graph runs (see below)
│   │   └── rag/              Loaders, chunkers, embeddings, vector store, indexing
│   ├── alembic/              Database migrations
│   └── tests/                unit/ and integration/
├── runner/                   ExploitSpec runner service (FastAPI + the CLI)
│   ├── app.py                /health, /validate, /run, /calibrate
│   ├── spec.py               Spec rules and rewriting
│   ├── proxy.py              Recording proxies in front of each VAmPI
│   ├── executor.py           Runs the CLI, resets VAmPI
│   ├── mapping.py            Turns CLI output into our result models
│   └── tests/                Integration tests against both VAmPIs
├── frontend/                 Next.js app
│   └── src/
│       ├── app/              Pages: dashboard, upload, reports/[id], settings, eval
│       ├── components/       UI per area (report, dashboard, eval, upload, settings, ui)
│       └── lib/              Generated API client (api/), SSE, formatting helpers
├── knowledge/                Content the system reads (mounted read-only)
│   ├── playbook/             One markdown file per vulnerability class
│   └── seed/                 index.yaml, past reports, their facts and saved specs
├── evals/                    Eval scripts and data
│   ├── dataset/              Eval reports and labels.jsonl
│   ├── evaluators/           metrics.py, the faithfulness judge and its prompt
│   ├── results/              Run records and latest.json
│   ├── run_experiment.py     Runs one experiment
│   ├── export_results.py     Scores the records into latest.json
│   ├── push_experiments.py   Uploads runs to LangSmith as experiments
│   ├── sync_dataset.py       Pushes the dataset to LangSmith
│   ├── check_labels.py       Checks labels.jsonl
│   └── versioning.py         Computes eval_version
├── targets/vampi/            Our VAmPI fork (git submodule)
├── infra/
│   ├── postgres/init.sql     Turns on pgvector
│   └── vampi-fork/           exploitspec.yml, the CI workflow for the fork
├── scripts/
│   ├── run_eval.sh           Starts an eval run in the backend container
│   └── ci/                   PR and commit policy checks
├── docs/                     These docs, plus docs/my/ (design decisions)
├── .github/                  CI workflow, PR and issue templates, CODEOWNERS
├── compose.yaml              All services, networks and volumes
├── .env.example              Every config key, with safe defaults
├── .pre-commit-config.yaml   gitleaks and policy hooks
├── AGENTS.md                 Team rules for branches, commits, PRs and code
└── README.md                 Project intro, setup and daily commands
```

## Inside `backend/app/agent/`

```
agent/
├── graph.py            Builds the StateGraph and its edges
├── state.py            VrState, the shared graph state
├── routing.py          Pure routing functions between nodes
├── verdict.py          The verdict rules (pure Python)
├── llm.py              get_model() and structured(): every LLM call goes through here
├── stages.py, events.py  Stage and event emitting for the live view
├── nodes/              One file per node: intake, screening, dup_check, reproduction,
│                       triage (cvss + code_locate), verdict, summary, routing, review, integrate
├── tools/              Agent tools: exploitspec (validate, calibrate, claim check),
│                       openapi, playbook
├── middleware/         injection_guard.py and audit.py
├── prompts/            One .md prompt per node (Role, Task, Rules, Output)
├── schemas/            enums.py, llm.py (*Out models), domain.py, runner.py
├── cvss.py             Builds the vector and score with the cvss library
├── code_locate.py      AST helpers for code_locate
├── openapi_index.py    Maps claimed endpoints to VAmPI operations
├── saved_specs.py      Saves approved specs
├── baseline.py         The llm_only eval baseline
└── sandbox.py, github_runtime.py  Get the runner and GitHub clients from the graph config
```

## Where to put new things

| New thing | Goes in |
|---|---|
| An enum | `backend/app/agent/schemas/enums.py` |
| An LLM output model | `backend/app/agent/schemas/llm.py` |
| A domain model | `backend/app/agent/schemas/domain.py` |
| An API request or response | `backend/app/schemas/` |
| A prompt | `backend/app/agent/prompts/<node>.md` |
| A playbook class | `knowledge/playbook/<vuln_class>.md` |
| A frontend API type | Run `npm run gen:api`. Never write one by hand. |

For the full rules, see [AGENTS.md](../AGENTS.md).
