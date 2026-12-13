# Flows

This file walks through the main flows in vrPipe, one at a time. For what each node does inside, see [agentic_design.md](agentic_design.md).

## 1. Upload to verdict

```mermaid
sequenceDiagram
  autonumber
  actor M as Maintainer
  participant UI as Frontend
  participant API as Backend API
  participant J as Job runner
  participant G as Agent graph
  participant DB as Postgres

  M->>UI: Upload report.md
  UI->>API: POST /api/reports
  API->>API: Check file (.md, max 100 KB, UTF-8, not empty)
  API->>DB: Insert report VR-xxxx, status uploaded
  API->>J: submit(VR-xxxx)
  J->>DB: status processing
  API-->>UI: 201 with the report id
  UI->>API: GET /api/reports/VR-xxxx/events (SSE)
  J->>G: Run graph, thread id = report id
  G->>G: intake, screening, dup_check, reproduction, ...
  G->>DB: Each node's result is copied to the report row
  G-->>UI: Live events through SSE
  G->>G: decide_verdict, summary, review_routing
```

- The report id comes from a database sequence: `VR-0001`, `VR-0002`, and so on.
- After each node, the job runner copies the node's output into the `reports` row, so the report page can show it.
- The whole run has a time limit of `REPORT_TIMEOUT_SECONDS` (20 minutes).
- If a step fails, the report goes to `failed`. **Retry** (`POST /api/reports/{id}/retry`) continues from the last checkpoint. It doesn't start over.

## 2. Duplicate, already covered, related

This happens in `dup_check`, before any spec is written.

```mermaid
flowchart TD
  F["Report facts as short text<br/>(class, operations, role, impact)"] --> H["Search history<br/>vector top 5 + exact operation and method match"]
  F --> S["Search saved_specs<br/>vector top 3 + exact operation and method match"]
  H --> C{"Past report verdict<br/>is Confirmed?"}
  C -- "yes" --> J["Small model:<br/>same bug or not?"]
  C -- "no" --> R["related<br/>(shown only, no effect on verdict)"]
  S --> J
  J -- "same bug, history" --> D["duplicate"]
  J -- "same bug, saved spec" --> RUN["Run saved spec on baseline"]
  RUN -- "oracle fails" --> COV["already covered"]
  RUN -- "otherwise" --> N["not covered"]
  J -- "not same" --> REP["go to reproduction"]
```

- **duplicate**: the same bug as an earlier Confirmed report. Reproduction is skipped.
- **already covered**: a saved spec already tests this bug, and it still fails on vulnerable VAmPI. Reproduction is skipped.
- **related**: similar to a past report that wasn't Confirmed. It is listed for the maintainer, but it doesn't change the verdict.
- At most 3 saved specs are re-run.
- At the end, the report is added to the `history` collection, so later reports can match it.

If you upload the same report twice, the second copy finds the first one. If the first one was approved, its spec is a saved spec, so the second copy becomes **already covered**.

## 3. Reproduction and calibration

```mermaid
sequenceDiagram
  autonumber
  participant G as reproduction node
  participant A as Agent (large model)
  participant T as Tools
  participant C as Claim checker
  participant R as Runner + 2 VAmPIs

  G->>A: facts, screening, operation ids, untrusted report
  A->>T: get_openapi_operation / search_playbook
  T-->>A: endpoint details, attack and oracle patterns
  A->>T: validate_spec(yaml)
  T->>R: /validate
  R-->>A: ok or errors to fix
  A->>T: calibrate_spec()
  T->>T: Pre-checks: valid spec, oracle hits a screened endpoint
  T->>C: Does this spec test the claim?
  C-->>T: pass or fail + reason
  T->>R: /calibrate (reset both DBs, run on vulnerable and secure)
  R-->>T: runs, failed steps, HTTP exchanges
  T-->>A: outcome + why
  alt not done and attempts left (max 3)
    A->>T: fix the spec and try again
  end
  G->>G: Code computes red / not_vulnerable / inconclusive
```

Each `calibrate_spec` call is one **attempt**. Its outcome is set by code (`classify` in `agent/tools/exploitspec.py`):

| Attempt outcome | Meaning |
|---|---|
| `precheck_failed` | The spec is invalid, or its oracle doesn't hit a screened endpoint |
| `claim_check_failed` | The claim checker said the spec doesn't test the claim |
| `spec_error` | The ExploitSpec CLI crashed or timed out |
| `setup_failed` | A setup step failed, not the oracle |
| `not_vulnerable` | The spec passed on baseline, so no bug was seen |
| `red_fix_verified` | RED on baseline, GREEN on candidate, stable over every run |
| `red_not_fixed` | RED on baseline and RED on candidate |
| `unstable` | The candidate passed once, then failed on a later run |

The last attempt decides the reproduction outcome. More about specs in [exploitspec.md](exploitspec.md).

## 4. Human review and PR

```mermaid
sequenceDiagram
  autonumber
  actor M as Maintainer
  participant UI as Frontend
  participant API as Backend API
  participant G as Agent graph
  participant GH as GitHub fork

  G->>G: human_review calls interrupt()
  G-->>UI: status awaiting_review
  M->>UI: Approve (or Reject with a reason)
  UI->>API: POST /api/reports/{id}/decision
  API->>G: Resume from checkpoint with the decision
  alt approve + Confirmed
    G->>G: Save spec to saved_specs
    G->>GH: Branch vrpipe/VR-xxxx, spec file, PR
    GH-->>G: PR url
    G-->>UI: pr_opened, status approved_pr_opened
    GH->>GH: exploitspec.yml runs the spec on the PR
  else approve + other verdict
    G-->>UI: status approved_closed
  else reject
    G-->>UI: status rejected
  end
```

- A reject needs a reason.
- The spec goes to `security/exploits/VR-xxxx.exploit.yaml`. Its target URL is rewritten for the fork's CI.
- The PR body is built only from structured data (verdict, summary, severity, code, evidence). The raw report text never goes in.
- Opening the PR is safe to run again. It reuses the branch and the PR if they already exist.
- The report page reads the PR's CI status through `GET /api/reports/{id}/pr-status`.

## 5. The "send all to review" switch

```mermaid
flowchart LR
  V["verdict"] --> Q{"Confirmed?"}
  Q -- yes --> H["human_review"]
  Q -- no --> S{"review_all<br/>switch on?"}
  S -- yes --> H
  S -- no --> A["auto_close"]
```

- The switch is on the **Settings** page and is stored in the `app_settings` table (`review_all`).
- `review_routing` reads it fresh for every report, so a change works from the next report on. No restart is needed.
- The value used is saved on the report (`review_all_at_routing`).

## 6. Live events

```mermaid
sequenceDiagram
  participant N as Node / middleware
  participant B as Event bus
  participant DB as audit_events
  participant UI as Frontend

  N->>B: emit(kind, payload)
  B->>DB: Insert row (gets an id)
  B-->>UI: Push to every open SSE stream for this report
  UI->>B: Reconnect with Last-Event-ID
  B-->>UI: Replay missed events, then continue live
```

- Every event is saved first, then sent. The saved events are the audit trail.
- A stream ends after a final status (for example `auto_closed` or `approved_pr_opened`).

## 7. Seed load and RAG indexing

```mermaid
flowchart LR
  subgraph seed["python -m app.seed"]
    K["knowledge/seed/<br/>index.yaml, reports, facts, specs"] --> V1["Check all entries"]
    V1 --> DBS["reports + saved_specs tables"]
    V1 --> VH["history + saved_specs collections"]
  end
  subgraph index["python -m app.rag.index --all"]
    P["knowledge/playbook/*.md"] --> VP["playbook collection"]
    C["targets/vampi/**/*.py"] --> VC["code collection"]
  end
```

- Seeding checks every entry first. If any entry is bad, nothing is written.
- Both commands are safe to run again. A chunk whose text and embedding model didn't change isn't embedded again.
- Details are in [rag.md](rag.md).

## 8. An eval run

```mermaid
flowchart LR
  SH["scripts/run_eval.sh"] --> CHK["Refuse if backend/, knowledge/<br/>or targets/vampi has uncommitted changes"]
  CHK --> VER["Compute eval_version"]
  VER --> EXP["run_experiment.py in the backend container"]
  EXP --> REC["One JSON record per report<br/>evals/results/runs/..."]
  REC --> EXPORT["export_results.py<br/>latest.json"]
  EXPORT --> PAGE["Eval page"]
  REC --> PUSH["push_experiments.py<br/>LangSmith experiments"]
```

- Eval reports run the same graph, but it stops after `review_routing`, so no human is needed.
- Details and metrics are in [evals.md](evals.md). The commands are in the [README](../README.md#evals).
