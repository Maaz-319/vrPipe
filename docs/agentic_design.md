# Agentic design

This file explains the LangGraph graph, its state, the one agent inside it, and what each node does.

## The idea in short

- **The graph controls the flow.** It is a fixed LangGraph `StateGraph` (`backend/app/agent/graph.py`). Code picks the next node, not the model.
- **The model gets freedom in one place only.** That place is the **reproduction** node, an agent loop that writes and tests the ExploitSpec.
- **Code makes every decision that matters.** The verdict, the routing and the reproduction outcome are pure Python.
- **A human gives the last word.** Confirmed reports stop at `human_review` until a maintainer approves or rejects them.

## The graph

```mermaid
flowchart TD
  S((START)) --> intake
  intake --> screening
  screening -- "testable" --> dup_check
  screening -- "out_of_scope / needs_info /<br/>invalid_endpoint" --> decide_verdict
  dup_check -- "no match" --> reproduction
  dup_check -- "duplicate or covered" --> decide_verdict
  reproduction -- "RED on vulnerable" --> triage_fanout
  reproduction -- "not vulnerable /<br/>inconclusive" --> decide_verdict
  triage_fanout --> cvss
  triage_fanout --> code_locate
  cvss --> decide_verdict
  code_locate --> decide_verdict
  decide_verdict --> summary
  summary --> review_routing
  review_routing -- "confirmed or review_all" --> human_review
  review_routing -- "anything else" --> auto_close
  human_review -- "approve + confirmed" --> integrate
  human_review -- "approve + other" --> close_approved
  human_review -- "reject" --> rejected
  integrate --> E((END))
  close_approved --> E
  rejected --> E
  auto_close --> E

  classDef llm fill:#e8f0fe,stroke:#4a6fd8;
  classDef code fill:#eef7ee,stroke:#4a9a4a;
  classDef agent fill:#fff4e0,stroke:#d89a2a,stroke-width:2px;
  classDef hitl fill:#fde8e8,stroke:#c94a4a,stroke-width:2px;
  class intake,screening,dup_check,cvss,code_locate,summary llm;
  class decide_verdict,review_routing,triage_fanout,auto_close,close_approved,rejected,integrate code;
  class reproduction agent;
  class human_review hitl;
```

Colors: blue = one LLM call (sometimes with code first), green = code only, orange = agent loop, red = waits for a human.

Routing lives in `backend/app/agent/routing.py`. In eval runs the graph stops after `review_routing`, so no human is needed.

## The state

All nodes share one `VrState` (`backend/app/agent/state.py`). Each node reads what it needs and writes its own keys.

| Key | Written by | What it holds |
|---|---|---|
| `report_md`, `report_id`, `source` | job runner | The raw report and its id |
| `facts` | intake | Structured facts: class, endpoints, role, impact, claimed severity |
| `screening` | screening | Testable or not, plus each endpoint mapped to a VAmPI operation |
| `duplicates`, `related`, `covered_by` | dup_check | Matches with past reports and saved specs |
| `attempts` | reproduction | Every spec attempt (attempts are only added, never replaced) |
| `repro` | reproduction | The outcome in code: `red`, `not_vulnerable` or `inconclusive` |
| `cvss` | cvss | CVSS 3.1 vector, score and severity |
| `code_locations` | code_locate | VAmPI functions at fault |
| `verdict` | decide_verdict | Verdict, confidence, rule id, reason |
| `summary`, `evidence_index` | summary | Maintainer summary with evidence refs |
| `routing` | review_routing | Human or auto close, and the `review_all` value used |
| `decision` | human_review | Approve or reject, with a reason |
| `pr` | integrate | PR url and number |

The state is saved after every node by the Postgres checkpointer, so a report can pause for a human or survive a restart.

## Agents used

**Reproduction agent.** This is the only agent loop. It is built with LangChain `create_agent` on the large tier. It gets the report facts, the screening result, the list of VAmPI operation ids and the report (wrapped as untrusted). Then it decides on its own which tools to call and in what order.

| Tool | What it does |
|---|---|
| `get_openapi_operation` | Gives the path, method, parameters and responses of one VAmPI operation |
| `search_playbook` | Finds attack and oracle patterns for a vulnerability class (only when RAG is on) |
| `validate_spec` | Checks the spec YAML in the runner without running it. Doesn't count as an attempt. |
| `calibrate_spec` | Runs the spec on both VAmPIs. Counts as an attempt. |

Limits come from config:
- at most 3 `calibrate_spec` calls (`MAX_SPEC_ATTEMPTS`)
- at most 6 `validate_spec` calls (`MAX_VALIDATE_CALLS`)
- at most 20 model calls (`MAX_AGENT_MODEL_CALLS`)

**Claim checker.** Inside `calibrate_spec`, before the spec runs, a fresh large-tier call reads only the facts and the spec. It answers one question: "Does this spec really test the reported claim?" It has no memory of the agent's chat, so the agent can't talk it into a yes. If it says no, the attempt ends as `claim_check_failed` and nothing runs.

Every other LLM step is a single structured call, not an agent.

### Middleware on the agent

| Middleware | Why |
|---|---|
| `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware` | Enforce the limits above |
| `ModelRetryMiddleware` | Retries network errors and bad tool calls from the provider |
| `ToolErrorMiddleware` | Turns a tool crash into a message the model can fix. A runner outage stops the run instead. |
| `PIIMiddleware` | Redacts email addresses before the model sees them |
| `AuditMiddleware` | Emits `tool_call`, `tool_result` and `llm_call` events for the live view |
| `InjectionGuardMiddleware` | Keeps the report inside `<untrusted_report>` tags and flags injection patterns |

## The nodes

Tiers: **small** = `MODEL_SMALL`, **large** = `MODEL_LARGE`. Every LLM call goes through `structured()` in `agent/llm.py`, which asks for a Pydantic schema and retries up to 2 times when the answer doesn't fit it. Prompts are in `backend/app/agent/prompts/<node>.md`.

| Node | Type | What it does | Writes |
|---|---|---|---|
| `intake` | small | Reads the untrusted report and pulls out structured facts. It also flags injection patterns. | `facts` |
| `screening` | code, then small | Maps each claimed endpoint to a VAmPI operation. Code rules come first: more than one vulnerability means `out_of_scope`, no endpoint means `needs_info`, no endpoint that exists means `invalid_endpoint`. If no rule fires, the small model decides if the report is testable. | `screening` |
| `dup_check` | code + small + runner | Finds past reports and saved specs that look similar (vector search plus an exact operation and method match). The small model confirms which ones are the same bug. Confirmed saved specs are re-run on baseline to check "already covered". At the end, the report is added to history. | `duplicates`, `related`, `covered_by` |
| `reproduction` | agent, large | The agent loop above. When it ends, code computes the outcome from the last attempt. | `attempts`, `repro` |
| `triage_fanout` | code | Empty node that starts `cvss` and `code_locate` in parallel | nothing |
| `cvss` | large + code | The model picks the 8 CVSS 3.1 metrics from what the run showed. It never sees the claimed severity. The `cvss` library computes the score. | `cvss` |
| `code_locate` | code + small | RAG on: takes the handler code for the mapped operations plus similar code, and the model ranks them. RAG off: the model picks from a file list, and code finds the lines with Python AST. | `code_locations` |
| `decide_verdict` | code | Applies the verdict rules in `agent/verdict.py` (table below) | `verdict` |
| `summary` | small | Writes the maintainer summary in 7 sections. Each claim must cite evidence refs. Refs that don't exist are dropped, and a claim with no refs left is marked unsupported. | `summary`, `evidence_index` |
| `review_routing` | code | Reads the `review_all` setting from the database. Confirmed reports, or all reports when the switch is on, go to a human. | `routing` |
| `human_review` | human | Calls `interrupt()` and waits. The API resumes it with the maintainer's decision. | `decision` |
| `integrate` | code | Saves the spec, then opens a PR in the VAmPI fork | `pr` |
| `close_approved`, `rejected`, `auto_close` | code | Set the final status. `close_approved` also saves a Confirmed spec. | nothing |

## Verdict rules

The rules are checked in this order. The first one that fits wins (`backend/app/agent/verdict.py`).

| Rule | When | Verdict |
|---|---|---|
| V8.1 | Screening says out of scope | `out_of_scope` |
| V8.2 | Screening says more info is needed | `needs_info` |
| V8.3 | Screening says the endpoint doesn't exist, or the behavior is intended | `not_reproduced` |
| V8.4 | A saved spec covers it and still fails on baseline | `already_covered` |
| V8.5 | The small model confirmed a duplicate of a Confirmed report | `duplicate` |
| V8.6 | Spec fails on baseline (RED) and passes on candidate (GREEN), stably | `confirmed_fix_verified` |
| V8.7 | Spec fails on baseline and on candidate | `confirmed_not_fixed` |
| V8.8 | Spec passes on baseline, so the bug isn't there | `not_reproduced` |
| V8.9 | Nothing clear within the limits | `inconclusive` |

Each verdict also gets a confidence (`low`, `medium`, `high`) from clear checks. For example, V8.6 is `high` only when the claim check passed and every endpoint was mapped.

## Live events

Each node is wrapped by `with_stage_events` (`agent/stages.py`), which emits `stage_started` and `stage_finished`. Nodes and middleware emit more events, such as `llm_call`, `tool_call`, `retrieval`, `attempt_recorded`, `injection_flag` and `verdict`. They are saved in `audit_events` and streamed to the UI. See [flows.md](flows.md#6-live-events).
