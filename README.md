# vrPipe

vrPipe turns vulnerability reports into verified ExploitSpec tests against VAmPI.

## What it is and why

Open-source maintainers get more and more vulnerability reports, and many of them are vague, duplicated or simply made up. Checking each one by hand takes hours.

vrPipe does that first check for you:
1. It reads a report.
2. It writes an **ExploitSpec** test for the claim.
3. It runs the test against two copies of VAmPI: a vulnerable one (**baseline**) and a fixed one (**candidate**).
4. A bug counts as confirmed only when the test really fails on baseline and passes on candidate.
5. Code turns the results into a **verdict**, and a human approves before a PR with the test is opened.

## Main features

- **Report intake**: upload a `.md` report and the facts are pulled out automatically (class, endpoints, role, impact)
- **Screening**: reports that are out of scope, too vague or about endpoints that don't exist are closed early
- **Duplicate and "already covered" check**: vector search plus exact endpoint matching against past reports and saved specs
- **Reproduction agent**: writes the ExploitSpec, validates it and calibrates it (RED, GREEN, STABLE), up to 3 attempts
- **Claim checker**: a fresh model checks that the spec really tests the reported claim
- **Severity and code**: a CVSS 3.1 score and the VAmPI function at fault
- **Verdict in code**: fixed rules with rule ids, never decided by a model
- **Evidence-backed summary**: every claim cites evidence, and claims without evidence are marked
- **Human review**: Confirmed reports wait for approve or reject, then a PR with the spec is opened in the VAmPI fork
- **Live view and audit trail**: every step, tool call and model call is streamed and saved
- **Safety**: untrusted report text, an injection guard, and a sandbox with no internet and no secrets
- **Evals**: test and dev datasets, three experiments, metrics, an LLM judge and LangSmith experiments

## Docs

| File | What it covers |
|---|---|
| [docs/architecture.md](docs/architecture.md) | The main parts of the system, how they connect, and the Docker services |
| [docs/flows.md](docs/flows.md) | Step-by-step flows: upload to verdict, duplicates, reproduction, review and PR, and more |
| [docs/agentic_design.md](docs/agentic_design.md) | The LangGraph graph, the state, the reproduction agent, every node and the verdict rules |
| [docs/rag.md](docs/rag.md) | The four vector collections, indexing and how each node searches |
| [docs/database.md](docs/database.md) | The Postgres tables, the report status lifecycle and migrations |
| [docs/exploitspec.md](docs/exploitspec.md) | The ExploitSpec format, the runner and calibration |
| [docs/security.md](docs/security.md) | How untrusted reports, the sandbox and secrets are handled |
| [docs/api.md](docs/api.md) | The API endpoints, live events and error format |
| [docs/evals.md](docs/evals.md) | Datasets, experiments, metrics, the judge and where to see results |
| [docs/tech_stack.md](docs/tech_stack.md) | The tools we use and why, plus the model tiers |
| [docs/repo_structure.md](docs/repo_structure.md) | Where everything lives in the repo |
| [docs/my/](docs/my/) | The design decisions: PRD, architecture, tech stack, technical and implementation plans |
| [AGENTS.md](AGENTS.md) | Team rules for branches, commits, PRs and code |

Project decisions live in `docs/my/`. Team rules for branches, commits, PRs and code are in `AGENTS.md`. Read it before your first change.

## Local setup

Follow these steps in order on a fresh machine. At the end, the app is running, the knowledge is loaded and one report has gone through end to end.

### What you need

- Git
- Docker with Compose v2
- [uv](https://docs.astral.sh/uv/). It installs Python 3.12 when needed.
- Node.js and npm, only if you work on `frontend/`
- An OmniRoute instance running on your machine, for LLM calls
- Internet on the first run. The backend downloads the embedding model (`BAAI/bge-small-en-v1.5`) once and caches it.

### 1. Clone with the VAmPI submodule

```bash
git clone --recurse-submodules https://github.com/Maaz-319/vrPipe.git
cd vrPipe
```

`targets/vampi` is our VAmPI fork. Both sandbox targets are built from it, and its code is indexed for RAG. If you cloned without submodules, or after any `git pull`, run:

```bash
git submodule update --init
```

### 2. Set up OmniRoute

vrPipe calls every model through OmniRoute's OpenAI-compatible API.

1. Start OmniRoute and connect the provider accounts for the models below.
2. Use **direct model IDs**, not combo or fallback routes (`docs/my/PRD.md` NFR-X2). Everyone on the team uses the same three IDs, otherwise eval runs can't be compared.
3. Check that it answers from your host: `curl http://localhost:20128/v1/models -H "Authorization: Bearer <your key>"`.

The pinned IDs are in `.env.example` and in `docs/my/tech_stack.md` §8:

| Key | Model | Used by |
|---|---|---|
| `MODEL_SMALL` | `groq/openai/gpt-oss-20b` | intake, screening, duplicate check, code explanation, summary |
| `MODEL_LARGE` | `groq/openai/gpt-oss-120b` | reproduction, CVSS |
| `MODEL_JUDGE` | `gemini/gemini-3-flash-preview` | the summary judge, in evals only |

### 3. Create your `.env`

```bash
cp .env.example .env
```

Fill in your own values:

| Key | What to put |
|---|---|
| `OMNIROUTE_BASE_URL` | Your OmniRoute URL. The default reaches OmniRoute on your host from inside Docker. |
| `OMNIROUTE_API_KEY` | Your OmniRoute key |
| `API_TOKEN` | Any long random string, for example from `openssl rand -hex 32`. Without it, every API call returns 401. |
| `LANGSMITH_API_KEY` | Your own free LangSmith key. Tracing is off by default, and evals turn it on. |
| `GITHUB_REPO` | Your fork of VAmPI, as `<you>/VAmPI` (see below) |
| `GITHUB_TOKEN` | A fine-grained token for that fork only (see below) |

Leave the other values as they are unless you know you need a change. Never commit `.env`. The repo is public.

You only need the GitHub values to approve reports and open PRs. Everything else works without them. To set them up:

1. Fork [`Maaz-319/VAmPI`](https://github.com/Maaz-319/VAmPI), not the upstream VAmPI. This fork has the `exploitspec.yml` workflow that runs specs on each PR.
2. In your fork's **Actions** tab, enable workflows. GitHub turns them off on new forks.
3. Create a [fine-grained token](https://github.com/settings/personal-access-tokens/new) with **Only select repositories** set to your fork. Give it **Contents: Read and write** and **Pull requests: Read and write**, and nothing else. That way it can't merge or change settings (`docs/my/PRD.md` NFR-S5).

`API_TOKEN`, `GITHUB_REPO` and `GITHUB_BASE_BRANCH` are baked into the frontend when its image is built. If you change them later, rebuild the frontend: `docker compose build frontend && docker compose up -d`.

### 4. Build and start the stack

```bash
docker compose up --build -d
docker compose logs -f backend
```

The first build takes a few minutes. Wait until the backend log shows `Application startup complete`, then press Ctrl+C to stop following the log. The stack keeps running.

| Service | Where |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 (docs at `/docs`) |
| Postgres | `localhost:5432`. User, password and database are all `vrpipe`. |
| Runner, VAmPI vuln and secure | internal Docker networks only |

The backend runs the database migrations when it starts.

### 5. Load the seed history and saved specs

```bash
docker compose exec backend python -m app.seed
```

This loads the 10 past reports in `knowledge/seed/` (`SEED-001` to `SEED-010`) and their saved specs. They go into the database and into the `history` and `saved_specs` collections. The duplicate and "already covered" checks compare new reports against them.

- The first run prints how many it added. A second run prints `added 0, updated 0`, so it's safe to run again.
- If the folder has a bad entry, it stops with `Seed load failed, nothing was written` and lists the problems.

### 6. Index the playbooks and the VAmPI code

```bash
docker compose exec backend python -m app.rag.index --all
```

This embeds the vulnerability playbooks in `knowledge/playbook/` and the VAmPI code in `targets/vampi/`. There is one playbook file per class, for example BOLA, SQLi and mass assignment. Reproduction and code location search them.

- It prints one line per collection with counts for `added`, `updated`, `unchanged` and `deleted`. On the first run, everything is `added`. If you run it again, everything should be `unchanged`.
- `--playbook` or `--code` indexes only one of the two. `--rebuild` drops them and embeds everything again. It never touches the seed collections.

### 7. Check it works

```bash
curl http://localhost:8000/api/health
```

You want `"status":"ok"`, and every part should be `ok`. If a part isn't, here's the fix:

| Part shows | Fix |
|---|---|
| `omniroute: error` | OmniRoute isn't running, or Docker can't reach it at `OMNIROUTE_BASE_URL` |
| `runner: error` | Check `docker compose ps` and `docker compose logs runner` |
| `rag: stale` | The stored embeddings came from a different model. Run `docker compose exec backend python -m app.rag.index --all --rebuild`, then step 5 again. |

Then run one report end to end:

1. Open http://localhost:3000. The top bar should show the system as healthy.
2. On the **Upload** page, upload a dev report, for example `evals/dataset/reports/D-001.md`. You can also drop the file anywhere on the dashboard.
3. Watch it run on its report page. It goes through intake, screening, the duplicate check and reproduction against both VAmPI targets, then gets its verdict. A real report takes about 10 minutes, and most of that is reproduction.
4. If it ends up **Awaiting review**, try approving it (see the next section). That needs the GitHub values from step 3.

### Keeping your setup up to date

After you pull new changes from `main`, run:

```bash
git pull
git submodule update --init
docker compose up --build -d
docker compose exec backend python -m app.seed
docker compose exec backend python -m app.rag.index --all
```

The last two commands only change something when `knowledge/` or the VAmPI code changed. Otherwise they finish quickly. If you work on the frontend and the pull changed `frontend/package-lock.json`, also run `npm ci` in `frontend/`.

### Starting over

```bash
docker compose down -v
```

This deletes the database, all reports and the embedding cache. After that, run steps 4 to 7 again.

## Review and PR

By default only Confirmed reports wait for a human. Every other verdict is closed on its own. In **Settings**, turn on **Send all reports to human review** to review every report.

1. Open a report that is **Awaiting review** from the dashboard. Its page shows the verdict, the summary, the evidence, every spec attempt, the severity and the affected code.
2. Press **Reject** and give a reason to close it, or press **Approve**.
3. On approve, vrPipe opens a PR in your fork (`GITHUB_REPO`):
   - branch `vrpipe/VR-xxxx`;
   - the spec at `security/exploits/VR-xxxx.exploit.yaml`;
   - a body with the summary, verdict, severity, affected code, reproduction and evidence (`docs/my/technical_plan.md` §18.5).
4. The report page links to the PR and shows its CI status. The fork's `exploitspec.yml` workflow runs the spec on the PR.

## Day-to-day commands

### Before your first commit

Install the git hooks. They check for secrets, `.env` files and the commit message rules:

```bash
uvx pre-commit install --hook-type pre-commit --hook-type commit-msg
```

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

Backend code is baked into the image, so rebuild `backend` after pulling backend changes. `knowledge/` and `targets/vampi/` are mounted, so content changes there only need setup steps 5 and 6 again.

### Stop

```bash
docker compose down
```

Add `-v` to also delete the database and the embedding cache. After that, run setup steps 4 to 7 again.

## Evals

The eval contract is `docs/my/technical_plan.md` §17: experiments in §17.3, records and resume in §17.5, metrics in §17.6. Every person runs on their own machine against their own VAmPI and runner.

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
- `--judge` (full experiments only) asks the judge model (`MODEL_JUDGE`) whether each summary claim is backed by the evidence it cites, and stores the answers in the record's `judge` field. Reports that already have an `ok` record are skipped, so use a fresh `--run` number to get judge data.
- `--explain` saves the raw duplicate candidate scores in each report's audit trail. Use it on the dev split to tune the `history` and `saved_specs` thresholds (§17.9).
- Don't process reports through the UI while an eval runs on the same machine: the sandbox lock only works inside one process.

Score the records and write `evals/results/latest.json`, which the Eval page reads:

```bash
PYTHONPATH=backend:evals uv run --project backend python evals/export_results.py
```

Add `--split dev` to score the dev split instead. Then open http://localhost:3000/eval to see the metrics per experiment, the confusion matrix and the per-report results. Commit records through a `chore/eval-run<N>_<name>` PR.

### Seeing results in LangSmith

Your eval traces land in the `vrpipe-eval` project of your own account. To see everyone's runs scored in one place, the repo owner uploads the merged records into their account as LangSmith experiments:

```bash
docker compose exec -e PYTHONPATH=/app backend uv run python /evals/push_experiments.py
```

- Run `sync_dataset.py` first, so the dataset exists.
- Each run folder of the current `eval_version` becomes one experiment, for example `full_rag_on run1 test 3fa9c01b2e`, linked to `vrpipe-eval-v1`.
- Every report row gets scores like `verdict_correct`, `false_confirm`, `extraction_match` and `injection_pass`. The run totals (accuracy, Confirmed precision, recall and F1) sit in the experiment metadata.
- Open the dataset's **Experiments** tab, tick 2 or more experiments and click **Compare** to see them report by report. Each row links to the original trace in `trace_url`.
- Running it again replaces experiments with the same name. Add `--split dev` for the dev split.
