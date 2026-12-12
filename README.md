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
| `GITHUB_REPO` | Your fork of VAmPI, as `<you>/VAmPI` (see below) |
| `GITHUB_TOKEN` | A fine-grained token for that fork only (see below) |
| `API_TOKEN` | Any long random string, for example `openssl rand -hex 32` |

Leave the other values as they are unless you know you need a change. Never commit `.env`. The repo is public.

The GitHub values are only needed to approve reports and open PRs. Everything else works without them.

1. Fork [`Maaz-319/VAmPI`](https://github.com/Maaz-319/VAmPI), not the upstream VAmPI. This fork has the `exploitspec.yml` workflow that runs specs on each PR.
2. In your fork's **Actions** tab, enable workflows. GitHub turns them off on new forks.
3. Create a [fine-grained token](https://github.com/settings/personal-access-tokens/new) with **Only select repositories** set to your fork. Give it **Contents: Read and write** and **Pull requests: Read and write**, and nothing else. It can't merge or change settings (`docs/my/PRD.md` NFR-S5).

### 3. Start the stack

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

### 4. Load the knowledge

In a second terminal:

```bash
docker compose exec backend python -m app.seed
docker compose exec backend python -m app.rag.index --all
```

- `app.seed` loads the 10 past reports from `knowledge/seed/` (`SEED-001` to `SEED-010`) and their saved specs. Duplicate and "already covered" checks match new reports against them. It is safe to run again, and a second run prints `added 0, updated 0`. If the folder has a bad entry, it stops with `Seed load failed, nothing was written` and lists the problems.
- `app.rag.index --all` embeds the playbook and the VAmPI code. Add `--rebuild` to drop and re-embed them. It doesn't touch the seed collections.

Run `app.seed` again after you change `knowledge/seed/`, and `app.rag.index --all` again after `knowledge/playbook/` or the VAmPI code changes. After `docker compose down -v`, run both. Details are in `docs/my/technical_plan.md` §3 and §18.2.

### 5. Check it works

```bash
curl http://localhost:8000/api/health
```

Every part should report `ok`. If `omniroute` shows `error`, OmniRoute isn't running or isn't reachable at `OMNIROUTE_BASE_URL`. If `rag` shows `stale`, run step 4 again.

Then open http://localhost:3000, upload a report on the **Upload** page, and watch it run on its report page.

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

Backend code is baked into the image, so rebuild `backend` after pulling backend changes. `knowledge/` and `targets/vampi/` are mounted, so content changes there only need step 4 again.

### Stop

```bash
docker compose down
```

Add `-v` to also delete the database and the embedding cache. After that, run setup step 4 again.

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
- `--explain` saves the raw duplicate candidate scores in each report's audit trail. Use it on the dev split to tune the `history` and `saved_specs` thresholds (§17.9).
- Don't process reports through the UI while an eval runs on the same machine: the sandbox lock only works inside one process.

Score the records and write `evals/results/latest.json`, which the Eval page reads:

```bash
PYTHONPATH=backend:evals uv run --project backend python evals/export_results.py
```

Add `--split dev` to score the dev split instead. Then open http://localhost:3000/eval to see the metrics per experiment, the confusion matrix and the per-report results. Commit records through a `chore/eval-run<N>_<name>` PR.
