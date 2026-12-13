# API

This file is a short map of the backend API. For every field and schema, open http://localhost:8000/docs while the stack runs.

## Basics

- Base URL: `http://localhost:8000`. Every route is under `/api`.
- **Auth**: every route except `/api/health` needs `Authorization: Bearer <API_TOKEN>`. If `API_TOKEN` is empty, every call returns 401.
- **CORS**: only `FRONTEND_ORIGIN` (default `http://localhost:3000`) is allowed.
- The frontend doesn't hand-write API types. It generates them from the OpenAPI schema with `npm run gen:api` into `frontend/src/lib/api/`.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/health` | Health of the database, OmniRoute, the runner and RAG. No token needed. |
| `POST` | `/api/reports` | Upload a `.md` report (multipart). It starts processing at once. Returns `201` with the new id. |
| `GET` | `/api/reports` | List reports. Filters: `status`, `verdict`, `severity`, `q`. Paging: `limit` (max 100), `offset`. Sort: `sort` (default `-created_at`). |
| `GET` | `/api/reports/stats` | Counts by status and by verdict, for the dashboard |
| `GET` | `/api/reports/{id}` | Full report: facts, screening, matches, attempts, verdict, CVSS, code, summary, evidence |
| `GET` | `/api/reports/{id}/attempts/{n}` | One spec attempt with its runs and HTTP exchanges |
| `GET` | `/api/reports/{id}/events` | Live event stream (SSE). See below. |
| `POST` | `/api/reports/{id}/decision` | Approve or reject a report that is awaiting review. Body: `{"action": "approve" \| "reject", "reason": "..."}`. Returns `202`. |
| `POST` | `/api/reports/{id}/retry` | Continue a `failed` report from its last checkpoint. Returns `202`. |
| `GET` | `/api/reports/{id}/pr-status` | State and CI checks of the report's PR in the fork |
| `GET` | `/api/settings` | Read the `review_all` switch |
| `PUT` | `/api/settings` | Change the `review_all` switch. Body: `{"review_all": true}` |
| `GET` | `/api/eval/latest` | The exported eval results (`evals/results/latest.json`) |

Try it:

```bash
curl -H "Authorization: Bearer $API_TOKEN" \
  -F "file=@evals/dataset/reports/D-001.md;type=text/markdown" \
  http://localhost:8000/api/reports
```

## Live events (SSE)

`GET /api/reports/{id}/events` sends one Server-Sent Event per audit event. Each event looks like this:

```json
{
  "id": 42,
  "report_id": "VR-0007",
  "ts": "2026-12-14T10:00:00Z",
  "node": "reproduction",
  "kind": "tool_call",
  "payload": { "tool": "calibrate_spec", "args_preview": "..." }
}
```

| `kind` | When |
|---|---|
| `stage_started`, `stage_finished` | A node starts or ends |
| `llm_call` | A model answered (tier, model, tokens) |
| `tool_call`, `tool_result` | The agent used a tool, and what came back |
| `retrieval` | A RAG search ran (collection, chunk ids, scores) |
| `attempt_recorded` | A spec attempt finished |
| `injection_flag` | A known prompt-injection pattern was found in the report |
| `verdict`, `routing` | The verdict, and where the report goes next |
| `status_changed` | The report status changed |
| `human_action` | The maintainer approved or rejected |
| `pr_opened` | The PR was opened |
| `error` | Something failed |

- To pick up where you left off, send `Last-Event-ID` (or `?after=<id>`). Older events are replayed first, then live ones follow.
- The stream closes after a final status: `approved_pr_opened`, `approved_closed`, `rejected`, `auto_closed` or `failed`.

## Errors

Errors use `application/problem+json`:

```json
{
  "type": "https://vrpipe.local/problems/not_awaiting_review",
  "title": "Report is not awaiting review",
  "status": 409,
  "detail": "Report VR-0007 is processing, not awaiting review",
  "code": "not_awaiting_review",
  "report_id": "VR-0007"
}
```

The common codes are:
- `unauthorized`
- `report_not_found`
- `unsupported_file_type`, `file_too_large`, `invalid_encoding`, `empty_file`
- `validation_error`
- `not_awaiting_review`, `reason_required`, `not_failed`
- `github_unavailable`
- `eval_not_found`
