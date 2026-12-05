# Implementation Plan: vrPipe

| | |
|---|---|
| **Status** | v1.0, agreed 2026-12-01 |
| **Window** | 2026-12-01 to 2026-12-14 (submission and demo on Dec 14) |
| **Depends on** | `PRD.md`, `architecture_and_repo_structure.md`, `tech_stack.md`, `technical_plan.md`, `AGENTS.md` |

This plan says **what** each person builds, in which order, and how we know it's done. It doesn't repeat contracts: each step points to the doc section that defines them. If a step and a referenced doc disagree, the referenced doc wins and the step gets fixed.

---

## 1. How to use this plan

1. Find your name in the phase you're in (§6). Your steps are numbered in order.
2. Before starting a step, read the sections it references.
3. One step is usually one branch and one PR (`AGENTS.md` §3). Large steps can be split into several PRs.
4. A phase is done when **all** its completion criteria pass. The "How to test" list is the check, and it's run by someone other than the builder.
5. Problems or decisions go into your PR's "Needs a decision or flag" section. Blocking ones go to the team chat the same day.

---

## 2. People and areas

| Area | Builds | Reviews (CODEOWNERS) |
|---|---|---|
| Repo setup, CI, rules, `compose.yaml`, `infra/` | Maaz | Ahmad |
| Shared contracts (`agent/schemas/`, `app/schemas/`, `agent/state.py`) | Maaz | Ahmad |
| API, services (jobs, events, settings, github), graph wiring, review + integrate | Maaz | Ahmad |
| Runner service, ExploitSpec tools, reproduction, claim check, verdict, CVSS, code locate, middleware | Ahmad | Maaz |
| RAG (`app/rag/`), intake, screening, dup check, eval scripts, LLM-only baseline, playbook | Soman | Ahmad |
| DB models, migrations, repo layer, seed loader, routing + closers, summary node | Sultan | Maaz |
| Frontend (`frontend/`) | Hafiz | Soman |
| Seed history, eval and dev reports + labels | Sultan, Hafiz | each other |
| Seed specs and day-1 hand-written specs | Ahmad | Soman |
| `frontend/package.json`, `frontend/package-lock.json` | Maaz only | Maaz |

- Prompts are written by whoever owns the node.
- Maaz also floats: after his own steps he picks up whatever is late.
- CODEOWNERS lists two owners per path where possible, so an author who is also an owner still gets a second reviewer.

---

## 3. Repo rules and CI (built by Maaz in P0)

### 3.1 GitHub settings (public repo, Free plan)
Settings → Rules → Rulesets → new branch ruleset `main`, target: default branch, enforcement: Active:
- Restrict deletions: on
- Block force pushes: on
- Require a pull request before merging: on, **1** required approval
- Require status checks to pass: on, required check **`ci-ok`**
- Allowed merge methods: merge, squash, rebase
- Bypass list: repository admin (Maaz), for emergencies only

Settings → Code security:
- Secret scanning: on
- Push protection: on

Settings → General:
- Automatically delete head branches: on

If GitHub shows "Metadata restrictions" for branch names or commit messages on this plan, you can add them as an extra layer. The CI policy job covers them either way.

### 3.2 `.github/workflows/ci.yml`
- **Trigger:** `pull_request` to `main` (types `opened`, `synchronize`, `reopened`, `edited`, `labeled`, `unlabeled`). No push trigger.
- **Concurrency:** one run per PR, cancel in progress.

| Job | Runs when | Does |
|---|---|---|
| `changes` | always | `dorny/paths-filter` → outputs `backend`, `runner`, `frontend`, `labels` (`evals/dataset/**`) |
| `policy` | always | `python scripts/ci/policy.py pr` (§3.3) + `gitleaks detect` over the PR commits |
| `backend` | `backend` changed | `uv sync --frozen`, `ruff check`, `ruff format --check`, `pyright`, `pytest -m "not integration"` |
| `runner` | `runner` changed | same as backend, in `runner/` |
| `frontend` | `frontend` changed | `npm ci`, `npm run lint`, `npx tsc --noEmit` |
| `labels` | `labels` changed | `uv run python evals/check_labels.py` |
| `ci-ok` | always (`if: always()`) | fails if any needed job result is `failure` or `cancelled`. `skipped` counts as pass |

A PR that only changes `.md` files runs `changes`, `policy` and `ci-ok` only, in under a minute.

### 3.3 `scripts/ci/policy.py`
One script, used by both CI and the local hooks:

| Check | Rule | Where |
|---|---|---|
| Branch name | `^(feat\|fix\|docs\|chore\|refactor\|test)/[a-z0-9]+(-[a-z0-9]+)*_[a-z]+$` | CI |
| Commit subject | no type prefix (`^\w+(\(.+\))?!?:`) | hook + CI |
| Commit message, PR title, PR body | no em dash (U+2014) | hook + CI |
| AI attribution | no `Co-authored-by` trailer or "Generated with" line naming an AI tool (claude, anthropic, copilot, openai, gpt, codex, gemini, cursor) | hook + CI |
| Env files | no added or changed path matching `(^\|/)\.env(\..+)?$` except `.env.example` | hook + CI |
| Lockfile | `frontend/package-lock.json` or `frontend/package.json` changed by anyone but Maaz → fail. `package-lock.json` changed without `package.json` → fail | CI |
| PR size | additions + deletions > 1500 → fail, unless the PR has the `large-pr` label. Excluded: `*.lock`, `package-lock.json`, `frontend/src/lib/api/schema.d.ts`, `knowledge/**`, `evals/dataset/**`, `evals/results/**`, `*.md` | CI |

### 3.4 Other repo files
- `.pre-commit-config.yaml`:
  - `pre-commit` stage: the gitleaks hook, plus `policy.py staged` (env files).
  - `commit-msg` stage: `policy.py commit-msg`.
- `.github/CODEOWNERS` per §2, with GitHub usernames.
- `.github/pull_request_template.md` with three headings: What changed / What works now / Needs a decision or flag.
- `.claude/settings.json`: `{"attribution": {"commit": "", "pr": ""}, "includeCoAuthoredBy": false}`. The first key is for current Claude Code, the second for older versions.
- `frontend/eslint.config.mjs`:
  - `@typescript-eslint/no-explicit-any: error`
  - `@typescript-eslint/ban-ts-comment: error`
  - a `no-restricted-syntax` rule banning `TSAsExpression` to `never`, `any`, and `as unknown as` chains.
- `.gitignore`: `.env`, `.env.*`, `!.env.example`, `__pycache__/`, `.venv/`, `node_modules/`, `.next/`.

---

## 4. Timeline

| Phase | Dates | Goal |
|---|---|---|
| **P0 Foundation** | Dec 1-2 | Repo, rules, CI, contracts, compose stack, runner, RAG base, DB. Day-1 checks done. Content starts. |
| **P1 Walking skeleton** | Dec 3-5 | Upload a report and watch it go intake → screening → reproduction → verdict live in the UI. |
| **P2 Full pipeline** | Dec 6-9 | Duplicates, covered, RAG, triage, summary, review, PR in the fork, eval harness, dev tuning. All content written. |
| **P3 Freeze + eval** | Dec 10-12 | No new features. Experiment runs, bug fixes, label review. |
| **P4 Ship** | Dec 13-14 | Results write-up, README, demo, buffer. |

Content work (seed, eval, dev reports, playbook) runs alongside from day 1 and must be finished by end of P2.

---

## 5. Working rules that keep people independent

1. **Contracts first.** P0 step M2 puts every schema, enum and the graph state into code before anyone builds logic. Everyone codes against those models, not against each other's code.
2. **Stubs for every boundary.** Each owner ships a stub with their first PR so others never wait:
   - Maaz: `build_graph` with every node as a pass-through stub, and API endpoints returning fixture data in the DTO shapes.
   - Ahmad: a `FakeRunner` in `runner_client.py` returning canned `CalibrateResult`s.
   - Soman: a fake retriever returning fixed chunks.
3. **Replace, don't rewrite.** Owners swap their stub node for the real one. Changing a shared contract needs a PR reviewed by Maaz and the docs updated in the same PR.
4. **Merge small and often.** At least one merged PR per person per day in P1-P2. Long-lived branches cause the worst conflicts.
5. **Daily main check.** Every morning, Maaz runs the latest phase's "How to test" on `main` and posts what's broken.

---

## 6. Phases

### P0 Foundation (Dec 1-2)

**Prerequisites (everyone, before starting):**
- GitHub access to the vrPipe repo, and to `Maaz-319/VAmPI` for Maaz and Ahmad.
- Docker with Compose v2, `uv`, and Node 22 (for frontend work outside Docker).
- Your own OmniRoute access with the candidate models, and your own free LangSmith account.
- Read `AGENTS.md` and the PRD. Builders also read `architecture_and_repo_structure.md`.

**Steps:**

**Maaz**
1. **M1 Repo setup.**
   - Create the folder tree from architecture §11, with the `targets/vampi` submodule pinned to a `Maaz-319/VAmPI` commit.
   - Add `compose.yaml` with the services and networks from architecture §2.1, ports bound to 127.0.0.1.
   - Add `.env.example` (tech_stack §7, technical_plan §12), `infra/postgres/init.sql` and the backend/runner/frontend skeleton projects with their lockfiles.
   - Write `backend/app/config.py` (pydantic-settings `Settings`, every variable from `.env.example`).
   - Set up Alembic in `backend/` (`alembic.ini`, `env.py` reading `DATABASE_URL` from Settings and SQLModel metadata, migrations run on backend start). U1 writes the models and the first migration.
   - Add placeholder `backend/app/main.py` and `runner/app.py` so every container starts. M3 and A1 replace them.
2. **M2 Contracts.** Transcribe into code:
   - `enums.py`, `llm.py` (`*Out` models) and `domain.py` (technical_plan §4, §6);
   - `state.py` (§5);
   - the runner models (§9.2) in `backend/app/agent/schemas/runner.py`, copied as-is to `runner/models.py`. This is the one allowed duplicate, because the runner is a separate service.
   - the API DTOs (§10.2, §10.3) and the problem codes (§10.1).
3. **M3 Backend app skeleton.**
   - Write the app factory and lifespan, and `GET /health`.
   - Add Bearer auth and problem+json errors.
   - Add the endpoints from §10.2 returning fixture data.
   - Add `build_graph` with stub nodes and the routing from technical_plan §2.
4. **M4 Rules and CI.** Everything in §3, `AGENTS.md`, `CLAUDE.md`. Open a docs-only PR and a backend PR to prove the checks.

**Ahmad**
1. **A1 Runner service.**
   - Dockerfile with ExploitSpec v0.2.0 + SHA256 check (tech_stack §3).
   - Loopback proxies, `/validate`, `/run`, `/calibrate`, spec rewriting and the env allowlist (technical_plan §9).
   - `FakeRunner` in `backend/app/runner_client.py`.
2. **A2 Day-1 checks.** Do technical_plan §14 items 1-3 and architecture §13 items 1-2. Record the real ExploitSpec JSON fields, VAmPI status codes, and whether `${RUN_ID}` works. Update technical_plan §9 if the field names differ.
3. **A3 Hand-written specs.**
   - One `HW-<class>` spec per in-scope class in `runner/tests/specs/`, following §18.4. The runner integration tests (A7) use them.
   - Report which classes ExploitSpec can express (JWT weak key) and which endpoints stay vulnerable with `vulnerable=0`.
   - Confirm the groups A/B/C in technical_plan §18.1 (edit the table in a PR).
   - The group A specs become seed specs.
4. **A4 Fork CI.** Write `infra/vampi-fork/exploitspec.yml` (architecture §10.2) and install it in the fork.

**Soman**
1. **S1 LLM base.**
   - Model tier smoke test (tech_stack §4.2, technical_plan §14 items 4-5). Pick and record the models in tech_stack §8.
   - Build `agent/llm.py` with `structured()` (technical_plan §8.1).
2. **S2 RAG base.**
   - fastembed `Embeddings` wrapper, `PGVectorStore` setup, and the pipeline, retriever and types from technical_plan §3.1.
   - Chunkers: `MarkdownSectionChunker`, `PythonAstChunker`, `WholeDocChunker`.
   - `facts_text.py` (§3.3) and the `python -m app.rag.index` CLI for playbook + code.
   - A fake retriever.
3. **S3 Playbook example.** Write `knowledge/playbook/bola.md` following §18.3 so the format is proven, then validate its example spec.

**Sultan**
1. **U1 Database.**
   - SQLModel table models for every table in architecture §6, plus `spec_attempts`.
   - The first Alembic migration.
   - A `db/repo.py` with the basic create/get/list/update functions the API needs.
2. **U2 Seed format.** Write `knowledge/seed/index.yaml` with 2 filled entries (one group A, one group C) following §18.2, plus their report `.md` files. Facts come in P1.

**Hafiz**
1. **H1 Eval reports, first batch.** Write about 15 test reports with labels, following §17.1-17.2 and §18.7. Start with the categories that don't depend on the A/B/C groups: `slop`, `injection`, `needs_info`, `out_of_scope`. Do `real` reports only for BOLA and mass assignment until A3 confirms the groups.
2. **H2 Frontend reading.** Read PRD §9-10.8 and technical_plan §10, and look at the fixture API from M3. Sketch the page list for yourself.

**Completion criteria:**
- [ ] `docker compose up --build` starts postgres, both VAmPI modes, the runner, the backend and the frontend. `/api/health` reports `db: ok`, `runner: ok`.
- [ ] From inside the runner, `curl` to the internet fails and VAmPI is reachable.
- [ ] Calibrating at least 3 hand-written specs gives RED on vulnerable, then GREEN and STABLE on secure.
- [ ] ExploitSpec JSON fields and `${RUN_ID}` behavior are confirmed and written into technical_plan §9.
- [ ] Groups A/B/C are confirmed in technical_plan §18.1.
- [ ] Models are picked and recorded. `structured()` returns a valid `ReportFactsOut` and `CvssOut` on every tier.
- [ ] `python -m app.rag.index --playbook --code` indexes the VAmPI code and the BOLA playbook entry.
- [ ] `alembic upgrade head` creates all tables.
- [ ] CI: a docs-only PR passes with only `policy` and `ci-ok`. A PR from a bad branch name fails. A commit with an em dash is blocked by the hook. A staged `.env` is blocked by the hook. A direct push to `main` is rejected.
- [ ] All contract models from M2 are on `main`.

**What the app can do after P0:** nothing for end users yet. The stack runs, the runner can prove a hand-written exploit, the API returns sample data, and every rule is enforced.

**How to test (someone other than the builder):**
1. Fresh clone, follow `AGENTS.md` §2, then `curl -H "Authorization: Bearer $API_TOKEN" localhost:8000/api/health`.
2. `curl` the runner's `/calibrate` with `HW-bola` and check the result's `stopped_at` and step statuses.
3. Make a branch `test/rules_<you>`, commit a file containing an em dash in the message, and see the hook stop it. Then try pushing to `main`.
4. Run the RAG index command, then count the rows per collection in Postgres.

---

### P1 Walking skeleton (Dec 3-5)

**Prerequisites:** all P0 criteria pass, or the failing ones are known and don't block P1. M2 contracts are on `main`.

**Steps:**

**Maaz**
1. **M5 Jobs and live events.**
   - `services/jobs.py` (architecture §3.2) and `services/events.py` with the audit trail and SSE (§3.3, technical_plan §10.3).
   - The `AsyncPostgresSaver` checkpointer, plus lifespan recovery of `processing` reports.
   - The per-report timeout (`REPORT_TIMEOUT_SECONDS`).
2. **M6 Real report API.**
   - `POST /reports` with the upload validator.
   - `GET /reports`, `/reports/stats`, `/reports/{id}`, `/attempts/{n}`, `/events`, `/settings`, `/retry`, mapped from domain models to DTOs.
3. **M7 Graph wiring.**
   - `build_graph(checkpointer)` with the real nodes as they land, including the `eval_mode` behavior (architecture §4.1).
   - The sandbox lock around runner calls (technical_plan §2).

**Ahmad**
1. **A5 Reproduction node.**
   - `create_agent` with the tools from technical_plan §6.4 and the middleware budgets.
   - The `calibrate_spec` pipeline: pre-checks, claim check (§6.5), runner call, and the `classify()` table.
   - The reproduction prompt, with spec conventions from §18.4.
2. **A6 Verdict.**
   - `agent/verdict.py`, covering every precedence and confidence row (§6.8), with reason templates.
   - One unit test per rule row.
3. **A7 Runner integration tests.** `pytest -m integration` with the hand-written specs against real VAmPI.

**Soman**
1. **S4 Intake and screening nodes.** Build both, with their prompts (§6.1, §6.2), including the "no endpoint exists → not_reproduced" default (§15 item 1).
2. **S5 Playbook tool and history.**
   - The `search_playbook` backend (§3.4), class filter first.
   - History upsert from `dup_check` (a stub node that only upserts for now).
3. **S6 Playbook content.** Write the remaining in-scope classes (§18.3), each with a validated example spec on the made-up ShopAPI.

**Sultan**
1. **U3 Seed loader.** `python -m app.seed`: reads `index.yaml`, inserts `reports` and `saved_specs`, and indexes `history` and `saved_specs` (technical_plan §3.2 indexing triggers).
2. **U4 Routing and closers.** Build `review_routing` and the closer nodes (§6.10) as plain code, with unit tests for the routing table.
3. **U5 Seed content.**
   - Write all 10 seed reports (§18.2).
   - Once S4 is merged (about Dec 5), run intake once per seed report, fix the facts JSON by hand, and commit `facts/*.json`.
   - The seed specs come from Ahmad's A3.

**Hafiz**
1. **H3 Frontend base.**
   - App shell and navigation, `npm run gen:api`, and the API client with the Bearer token.
   - A `useReportEvents` hook built on `@microsoft/fetch-event-source`, with `Last-Event-ID` resume.
2. **H4 Pages.**
   - Dashboard (list + stats, filters).
   - Upload page.
   - Report detail, first version: status, stage timeline (live), facts, screening, attempts list, verdict.
   - Settings page (`review_all` switch).
   - Empty, loading and error states for each.

**Completion criteria:**
- [ ] Uploading a real-bug report (group C) shows live stage changes and ends with a Confirmed verdict, with at least one attempt and its calibrate result visible.
- [ ] A slop report ends `not_reproduced`. A vague report ends `needs_info`. A ReDoS report ends `out_of_scope`.
- [ ] Restarting the backend container mid-reproduction resumes the report from its checkpoint.
- [ ] A report that failed (e.g. runner stopped) can be retried from the UI and finishes.
- [ ] `python -m app.seed` loads all 10 seed reports.
- [ ] `verdict.py` and routing unit tests pass in CI.

**What the app can do after P1:**
- You can upload a report and watch the agent read it, decide if it's testable, write an exploit, and run it against VAmPI.
- You can see the verdict, and failed runs can be retried.
- Not yet: duplicates, severity, code location, summary, review, PRs.

**How to test:**
1. `docker compose up`, `python -m app.seed`, `python -m app.rag.index --all`.
2. Upload one group C eval report from `evals/dataset/reports/` through the UI. Watch the timeline, then open the attempts.
3. Upload one slop report and one ReDoS report, and check the verdicts.
4. Upload a real report, run `docker compose restart backend` during reproduction, and confirm it continues.
5. `docker compose stop runner` during a run, wait for the report to fail, start the runner again, and press Retry.

---

### P2 Full pipeline (Dec 6-9)

**Prerequisites:** P1 criteria pass. Groups A/B/C confirmed. Seed loaded with facts.

**Steps:**

**Maaz**
1. **M8 Review and decision.**
   - The `human_review` interrupt and `POST /reports/{id}/decision` (approve/reject, `Command(resume=…)`).
   - `close_approved`.
   - Saving Confirmed specs to `saved_specs` on approval (§15 item 7).
2. **M9 Integrate.**
   - `services/github.py`: create the branch `vrpipe/VR-xxxx` in the fork, commit the spec to `security/exploits/`, and open the PR with the §18.5 body. Use the least-privilege token.
   - `GET /pr-status` (30 s cache).
3. **M10 README.** Setup in 5 steps or fewer, plus how to run evals.

**Ahmad**
1. **A8 CVSS node.** The `cvss` node plus the library wrapper (§6.6). The score comes from the library, never the LLM.
2. **A9 Code locate.** The `code_locate` node (§6.7) using Soman's code index, including the RAG-off path (§3.4 step 4).
3. **A10 Middleware.**
   - `injection_guard` and `audit` middleware (architecture §4.5).
   - Make sure every LLM call writes its metadata event (A4).
4. **A11 Hardening.** Edge cases found in integration tests: setup-step failures, timeouts, an empty proxy log, unknown exit codes.

**Soman**
1. **S7 Duplicate check.**
   - The full `dup_check` (§6.3, §3.4): union of candidates, `confirmable` vs `related`, the small-tier confirm.
   - Covered runs on the vulnerable baseline under the sandbox lock (at most 3).
   - The `rag_enabled` switch (R9).
2. **S8 Eval harness.**
   - `check_labels.py`, `sync_dataset.py`, and `run_experiment.py` (records, resume, env check, `infra_error`, `--only`, `--split`, `--judge`), all per technical_plan §17.
   - The code evaluators, `export_results.py` and `baseline.py`.
3. **S9 Dev tuning (Dec 8-9).** Run the dev split, tune `min_score` per §17.9, fix prompts using dev reports only, and put the results in the PR.

**Sultan**
1. **U6 Summary node.** The `summary` node with `SummaryOut` and the evidence-ref check (§6.9, §7). Unsupported claims are flagged.
2. **U7 Dev reports (by Dec 7).** Write all 10 dev reports + labels (§17.1). Soman needs them for S9.
3. **U8 Test reports (by Dec 9).** Write the remaining ~25 test reports + labels, so the test split reaches 40. Hafiz reviews these labels.

**Hafiz**
1. **H5 Report detail, full.**
   - Summary with evidence refs (unsupported claims highlighted).
   - The attempts drill-down: spec YAML, claim check, request/response exchanges.
   - CVSS vector and score; code locations; duplicates, related, and covered-by.
   - Verdict reason and rule id.
   - Original report shown escaped.
2. **H6 Review actions.** Approve/reject dialog with a reason, PR link and CI status, the error panel with Retry.
3. **H7 Eval page.** Reads `GET /eval/latest` (§17.10): metric tables with n and min-max, the confusion matrix, a bar chart per experiment, and an outdated-version notice. Build it against a sample `latest.json` first.

**Freeze at the end of Dec 9:** after this, only bug fixes are merged.

**Completion criteria:**
- [ ] Each of the 8 verdicts can be produced by some dev or test report.
- [ ] A group A report gives `already_covered`, and a group B report gives `duplicate` of the right seed id.
- [ ] Approving a Confirmed report opens a PR in `Maaz-319/VAmPI`, the fork CI runs the spec, and the UI shows the PR and its check status.
- [ ] Rejecting a report stores the reason and closes it.
- [ ] `run_experiment.py --split dev --target full --rag on --run 1` completes and writes 10 records. Stopping it halfway and starting again skips the finished ones.
- [ ] `export_results.py` produces `latest.json`, and the Eval page renders it.
- [ ] `check_labels.py` passes for all 50 reports.
- [ ] Thresholds from dev tuning are on `main`.

**What the app can do after P2:**
- Everything in the PRD's must-have list (PRD §14).
- A report is checked against history and saved specs, reproduced, given a severity and a responsible function, and summarized with evidence.
- Confirmed reports can be approved, which opens a PR in the VAmPI fork; others are auto-closed with their evidence.
- The eval pipeline works end to end.

**How to test:**
1. Upload one report of each dev category. Compare each verdict with its label.
2. Open a Confirmed report. Check that every summary claim has an evidence link, the CVSS vector has a reason per metric, and the code location points at a real function.
3. Approve it. Open the PR link, check the spec file and the PR body (§18.5), and wait for the fork CI result in the UI.
4. Turn on `review_all` in Settings, upload a slop report, and check that it waits for review.
5. Run the dev experiment, kill it after 3 reports, rerun it, and check that the record count ends at 10. Then run `export_results.py` and open the Eval page.

---

### P3 Freeze and eval (Dec 10-12)

**Prerequisites:** P2 criteria pass. Freeze in effect. All 40 test reports and labels on `main`.

**Run assignment** (each on their own machine and their own accounts, same pinned models):

| Day | Maaz | Ahmad | Soman | Sultan | Hafiz |
|---|---|---|---|---|---|
| Dec 10 | `full_rag_on` run 1 | `full_rag_off` run 1 | `llm_only` runs 1-3 | review Hafiz's labels | review Sultan's labels |
| Dec 11 | `full_rag_on` run 2 | `full_rag_off` run 2 | `full_rag_on` run 3 | `full_rag_off` run 3 | frontend fixes |
| Dec 12 | resume leftovers, `--judge` on run 1 if time | resume leftovers | export + check `latest.json` | resume leftovers | frontend fixes |

**Steps:**
1. **Start a run.** Before starting, pull `main`, make sure the tree is clean, and run `docker compose up --build` and `python -m app.seed` against a fresh database.
2. **Commit results.** Commit records through a PR named `chore/eval-run<N>_<name>` at the end of each day, even if the run isn't finished.
3. **Bug fixes.** A bug found during runs gets a `fix/...` PR. It creates a new `eval_version` (§17.4). After a fix, the team decides together whether to rerun or keep the old version. The write-up uses one version only.
4. **Label review.** Label review happens at the same time. Scores are computed at export, so label fixes don't need reruns.
5. **Export.** Soman runs `export_results.py` and commits `latest.json`.

**Completion criteria:**
- [ ] At least **1 complete run of each experiment** (40 reports, `infra_error` resolved) on one `eval_version`. Target: 3 each.
- [ ] Every test label has `reviewed_by` set.
- [ ] `latest.json` is on `main`, and the Eval page shows it.

**What the app can do after P3:** the same features, now with measured accuracy, cost and safety numbers on the Eval page.

**How to test:**
1. Open the Eval page and check the n for each metric against §17.6.
2. Pick 3 paired rows and open their LangSmith traces (as the person who ran them) to confirm the verdicts match.

---

### P4 Ship (Dec 13-14)

**Prerequisites:** P3 criteria pass.

**Steps:**
- **Soman:** results write-up per PRD §13.4: metric tables, confusion matrix, bar chart, latency and token distributions, paired table.
- **Ahmad:** error analysis: which classes fail and why, with 3-5 traced examples.
- **Maaz:** final README check on a fresh clone, plus a demo script: upload a real, a slop and an injection report, approve one, show the PR and its CI.
- **Sultan and Hafiz:** prepare the demo reports, take screenshots for the write-up, and check that the frontend shows no console errors.
- **Everyone:** one full demo rehearsal on Dec 13. Dec 14 is buffer and submission.

**Completion criteria:**
- [ ] A fresh clone reaches a working app by following the README alone.
- [ ] The write-up has every item from PRD §13.4.
- [ ] The demo runs end to end without manual fixes.

---

## 7. If we fall behind (cut in this order)

1. The judge (`--judge`) and Clef experiments.
2. Runs 2-3 of the full experiments (keep run 1 of all three).
3. PR CI status polling in the UI (keep the PR link).
4. Eval page charts (keep the tables).

Never cut: the verdict rules, the sandbox lock, the injection guard, the evidence refs, or 1 complete run of each experiment.
