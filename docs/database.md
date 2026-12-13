# Database

This file lists what vrPipe stores in Postgres and what each table is for.

## One database, three kinds of data

vrPipe uses one Postgres 17 database (`vrpipe`) with the pgvector extension. It holds three kinds of data:

| Kind | Tables | Managed by |
|---|---|---|
| App data | `reports`, `spec_attempts`, `audit_events`, `saved_specs`, `app_settings` | SQLModel models in `backend/app/db/models.py`, with Alembic migrations |
| Graph checkpoints | LangGraph's own tables (`checkpoints`, `checkpoint_writes`, `checkpoint_blobs`, ...) | `AsyncPostgresSaver`, which creates them at startup |
| Vectors | `rag_playbook`, `rag_code`, `rag_history`, `rag_saved_specs` | `PGVectorStore`, created at startup. See [rag.md](rag.md). |

The app tables are a **read model**. The graph state in the checkpoints is the working copy. After every node, the job runner copies the node's output into the `reports` row, so the API can read one row instead of rebuilding the graph state.

## App tables

```mermaid
erDiagram
  reports ||--o{ spec_attempts : "has"
  reports ||--o{ audit_events : "has"
  reports ||--o{ saved_specs : "approved into"
  reports {
    string id PK "VR-0001 or SEED-001"
    string status
    string stage
    string verdict
    string confidence
    jsonb facts
    jsonb summary
  }
  spec_attempts {
    int id PK
    string report_id FK
    int attempt_no
    string yaml
    string outcome
    jsonb calibrate_result
  }
  audit_events {
    bigint id PK
    string report_id FK
    string kind
    string node
    jsonb payload
  }
  saved_specs {
    string id PK
    string report_id FK
    string vuln_class
    string[] operation_ids
    string yaml
  }
  app_settings {
    string key PK
    jsonb value
  }
```

All foreign keys use `ON DELETE CASCADE`. If a report is deleted, its rows in the other tables go with it.

### `reports`

One row per report, uploaded or seeded.

| Column(s) | What it holds |
|---|---|
| `id` | `VR-0001` style for uploads, from the `report_id_seq` sequence. `SEED-001` style for seeds. |
| `title`, `filename`, `original_md` | The uploaded file and its text |
| `source` | `app`, `seed` or `eval` |
| `status`, `stage` | Where the report is now (lifecycle below) and the current graph step |
| `facts`, `screening` | Intake and screening results (JSON) |
| `duplicates`, `related`, `covered_by` | dup_check results (JSON lists) |
| `verdict`, `confidence`, `verdict_rule_id` | The verdict and the rule that gave it, for example `V8.6` |
| `cvss_vector`, `cvss_score`, `severity` | CVSS 3.1 result |
| `code_locations`, `summary` | code_locate and summary results (JSON) |
| `review_all_at_routing` | The value of the "send all to review" switch when this report was routed |
| `decision`, `decision_reason`, `decided_at` | The maintainer's approve or reject |
| `pr_url`, `pr_number` | The PR in the VAmPI fork |
| `error` | Why the report failed, if it did |
| `created_at`, `updated_at` | Timestamps |

There are indexes on `status` and `created_at` for the dashboard list.

### `spec_attempts`

One row per `calibrate_spec` call. `(report_id, attempt_no)` is unique.

| Column(s) | What it holds |
|---|---|
| `attempt_no` | 1, 2 or 3 |
| `yaml` | The ExploitSpec that was tried |
| `prechecks` | Validation result and whether the oracle hits a screened endpoint |
| `claim_check` | The claim checker's answer and reason |
| `calibrate_result` | Every run on baseline and candidate, with step results |
| `exchanges` | The recorded HTTP requests and responses |
| `outcome` | For example `red_fix_verified` or `setup_failed` (see [flows.md](flows.md#3-reproduction-and-calibration)) |
| `exit_code`, `duration_ms` | From the ExploitSpec CLI |

### `audit_events`

Every event emitted while a report runs, in order. This table is the audit trail, and the SSE stream replays from it.

| Column(s) | What it holds |
|---|---|
| `id` | Grows by one with each event. It is the SSE event id. |
| `kind` | `stage_started`, `llm_call`, `tool_call`, `verdict`, `status_changed`, ... |
| `node` | Which node emitted it |
| `payload` | Event details (JSON) |
| `model`, `tokens_in`, `tokens_out` | Filled for `llm_call` events |
| `ts` | When it happened |

### `saved_specs`

Specs from approved Confirmed reports, and the seed specs. They power the "already covered" check.

| Column(s) | What it holds |
|---|---|
| `id` | The spec id, the same as the report id it came from |
| `report_id` | The report it came from |
| `vuln_class`, `operation_ids`, `methods` | What it tests, used for exact matching |
| `yaml` | The spec |
| `approved_at`, `pr_url` | When it was approved and its PR |

The same spec is also indexed in the `saved_specs` vector collection.

### `app_settings`

Simple key and JSON value pairs. Right now there is one key, `review_all` (the "send all to review" switch). A migration seeds it.

## Report status lifecycle

```mermaid
stateDiagram-v2
  [*] --> uploaded
  uploaded --> processing
  processing --> awaiting_review: Confirmed, or review_all on
  processing --> auto_closed: no review needed
  processing --> failed: error or timeout
  failed --> processing: retry
  awaiting_review --> processing: approve or reject
  processing --> approved_pr_opened: approved + Confirmed
  processing --> approved_closed: approved, other verdict
  processing --> rejected: rejected
  approved_pr_opened --> [*]
  approved_closed --> [*]
  rejected --> [*]
  auto_closed --> [*]
```

Only `services/reports.py::set_status` changes a status, and every change emits a `status_changed` event.

## Migrations

- Alembic files are in `backend/alembic/versions/`.
- The backend runs `alembic upgrade head` when it starts.
- To add a migration after a model change: `docker compose exec backend alembic revision --autogenerate -m "Describe the change"`.
- `infra/postgres/init.sql` only turns on the `vector` extension when the database is first created.
- `docker compose down -v` deletes the `pgdata` volume, which wipes everything.
