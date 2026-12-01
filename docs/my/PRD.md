# PRD: Vulnerability Report Verification Agent (vrPipe)

| | |
|---|---|
| **Status** | Draft v1.0, scope agreed |
| **Date** | 2026-12-01 |
| **Deadline** | 2026-12-14 |
| **Team** | 5 people (task split comes later) |
| **Source docs** | `docs/my/Vulnerability_Verification_Project_Proposal_Maaz_Bin_Asif.md`, `docs/my/agent.txt` |

This document is the **source of truth for what we build**. If something isn't in here, it's out of scope until we agree to add it. Technical design (tech stack, repo structure, API, graph internals) is a separate document.

---

## 1. Summary

A maintainer uploads a vulnerability report (a `.md` file). An AI agent built with LangGraph reads it, works out which HTTP endpoint, method and role are involved, writes an **ExploitSpec** regression test for it, and runs that test in a locked-down sandbox against a **vulnerable** and a **fixed** version of the target app. It then checks for duplicates, scores severity with CVSS 3.1, points to the responsible code, and gives the maintainer an evidence-backed summary. If the maintainer approves, the agent opens a **GitHub pull request** that adds the test to the project's CI security regression suite.

We measure how well this works with a **labeled evaluation set in LangSmith**, so the final result is backed by numbers, not only a demo.

## 2. Problem

Maintainers get many security reports. Some are real, many are wrong, duplicated, or AI-generated and only sound convincing. Checking each one by hand is slow. Even when a bug is real and fixed, nothing stops it from coming back later.

Finding vulnerabilities and validating them are different problems. We focus on **validation**:

1. Can we reproduce the reported vulnerability?
2. Does it still exist in the candidate (fixed) version?
3. Can we keep the reproduction as a test so it never silently comes back?

## 3. Goals and non-goals

### Goals
- **G1** Turn an unstructured `.md` report into a verdict backed by evidence, using observed behavior and not what the report claims.
- **G2** Turn confirmed findings into reusable ExploitSpec regression tests that run in CI.
- **G3** Keep a human in control. Nothing reaches CI without maintainer approval.
- **G4** Measure accuracy, reliability and cost with a repeatable LangSmith evaluation, and show that running the exploit beats "LLM just reads the report".
- **G5** Keep it simple but professional: clean flows, a locked-down sandbox, an audit trail.
- **G6** Cut the maintainer's workload. By default only **confirmed** findings need a human, and everything else is closed automatically with its evidence kept. This shows that a maintainer doesn't have to read every report.

### Non-goals (v1)
- Finding new vulnerabilities (we are not a scanner).
- Non-HTTP vulnerabilities (memory bugs, client-side or browser-only XSS, infra, and so on).
- Any target app other than VAmPI.
- Letting the agent run arbitrary commands or scripts.
- Reporter-facing accounts, login, or a submission portal.
- Integrations with HackerOne or other bug-bounty platforms.
- Auto-merging PRs or auto-closing anything without a human.

## 4. Users

**Single role: Maintainer.** A developer or security engineer who owns the target app. They receive reports from outside (researchers, pentest tools like PentAGI, email), upload them, watch the agent work, and make the final call.

There is no login for v1. The app runs locally for one maintainer.

## 5. Key concepts

| Term | Meaning |
|---|---|
| **Report** | One `.md` file describing one claimed vulnerability. |
| **ExploitSpec** | Open-source CLI ([pazent/exploitspec](https://github.com/pazent/exploitspec), Apache-2.0) that runs a YAML file of HTTP steps plus assertions. A spec describes the **secure behavior**: it *fails* when the vulnerability is present and *passes* when it's fixed. |
| **Oracle** | The `expect` assertions in the spec, meaning the rule that decides "secure or not" (e.g. "attacker must not receive `$.email` of another user"). It checks response content, not just status codes. |
| **Baseline** | VAmPI running in **vulnerable** mode. |
| **Candidate** | VAmPI running in **secure** mode. |
| **Calibration** | `exploitspec calibrate`: **RED** (the spec fails on baseline) → **GREEN** (it passes on candidate) → **STABLE** (it keeps passing on candidate over N runs). |
| **Playbook** | Our RAG knowledge base of vulnerability classes, each with an attack pattern, an oracle pattern, and an example spec. |
| **Code index** | Our RAG index of the VAmPI source, used to find the code responsible for a finding. |
| **Verdict** | The agent's final classification of a report (see §8). |

## 6. External components we reuse (not build)

| Component | Used for | Notes / risk |
|---|---|---|
| **ExploitSpec v0.2.0** | Spec format, the oracle, `validate`, `run`, `calibrate`, JSON/JUnit output, GitHub Action | Pre-1.0, single maintainer, 0 stars, Go binary with no Python API. **Pin the version** (downloaded at image build and checked against the release SHA256). It runs in an isolated runner container as a CLI, and we parse its JSON output. |
| **VAmPI** | The target app. A vulnerable or secure mode switch gives us the baseline and candidate | Ships an OpenAPI spec and register/login endpoints, so specs can create their own users and tokens. |
| **LangGraph** | Agent state machine, checkpoints, human-in-the-loop interrupts | |
| **LangSmith** | Tracing, datasets, experiments, evaluators | |
| **OmniRoute** | OpenAI-compatible LLM gateway (Groq, Cloudflare Workers AI, Codex) | Free-tier rate limits. We must pin the model per eval run. |
| **CVSS 3.1 library** | Computes the score from the vector the agent picks | The LLM never does the CVSS arithmetic. |
| **GitHub** | Demo repo (a fork of VAmPI) with the ExploitSpec Action workflow, where PRs are opened | |
| **Docker / Docker Compose** | Sandbox for VAmPI and the ExploitSpec runner | |

---

## 7. Agent responsibilities and lifecycle

The agent has two jobs (from the voice note):
1. **Decide**: analyze the report and make the call at every stage.
2. **Act**: carry out those decisions through tools and orchestrate the workflow.

The agent **may only** act through these tools: read the playbook (RAG), search the code index (RAG), read the VAmPI OpenAPI spec, write, validate, run and calibrate ExploitSpec files, search report history and saved specs, compute CVSS, and (after approval only) open a GitHub PR. It never runs shell commands and never makes direct network calls outside the ExploitSpec runner.

### Report lifecycle (state machine)

```
            ┌─────────┐
 upload ──▶ │ INTAKE  │  parse .md, extract structured facts
            └────┬────┘
                 ▼
          ┌──────────────┐  out of scope / too vague / multi-vuln
          │ VERIFICATION │──────────────────────────────┐
          │  (screening) │                              │
          └──────┬───────┘                              │
                 ▼                                      │
          ┌──────────────┐  duplicate / already covered │
          │  DUP CHECK   │──────────────────────────────┤
          └──────┬───────┘                              │
                 ▼                                      │
          ┌──────────────┐  not vulnerable / ≤3 attempts│
          │ REPRODUCTION │  still failing               │
          │ write→validate│─────────────────────────────┤
          │ →calibrate    │                             │
          └──────┬───────┘                              │
                 ▼                                      ▼
          ┌──────────────┐      ┌──────────────────────────┐
          │   TRIAGE     │─────▶│  SUMMARY / FINAL VERDICT │
          │ CVSS · code  │      └────────────┬─────────────┘
          │ locate       │                   ▼
          └──────────────┘          ┌──────────────────┐
                                    │  REVIEW ROUTING  │
                                    └───┬──────────┬───┘
              Confirmed, OR "review all" │          │ any other verdict
              switch is ON               ▼          ▼ (switch OFF)
                          ┌─────────────────────────┐  ┌─────────────┐
                          │ HUMAN REVIEW (interrupt) │  │ AUTO-CLOSED │
                          └───┬──────────────┬───────┘  └─────────────┘
                      approve │              │ reject (reason)
                              ▼              ▼
                  ┌──────────────────┐   ┌──────────┐
                  │ INTEGRATION      │   │ REJECTED │
                  │ (open GitHub PR) │   └──────────┘
                  │ only if Confirmed│
                  └──────────────────┘
```

**Review routing.** By default only **Confirmed** reports (both Confirmed verdicts in §8) go to human review. All other verdicts are **auto-closed** with their full evidence and reasoning kept. An app-wide **"Send all reports to human review"** switch (off by default) sends every report to human review instead. Either way, nothing reaches the repo or CI without a human approving it.

### Report statuses (shown in the UI)
`Uploaded` → `Processing (stage name)` → then one of:
- `Awaiting review` → `Approved – PR opened` / `Approved – closed` / `Rejected`
- `Auto-closed (verdict)`: no human needed
- `Failed (system error)`

---

## 8. Verdicts

| Verdict | When (with baseline = vulnerable, candidate = secure) |
|---|---|
| **Confirmed – fix verified** | Spec **fails on baseline** (RED) and **passes stably on candidate** (GREEN + STABLE). |
| **Confirmed – not fixed in candidate** | Spec fails on **both** baseline and candidate. |
| **Not reproduced / Invalid** | A valid spec that really exercises the claimed behavior **passes on baseline**: the app already behaves securely, so the claim is false. Also covers claims about intended behavior. |
| **Duplicate** | Matches an earlier **Confirmed** report (in any review state) on the same endpoint, method and vulnerability class, confirmed by the agent. Links to the original. Close matches to non-Confirmed reports are shown as *related reports* and don't change the verdict. |
| **Already fixed / covered** | Matches an already-approved saved spec, and that spec **fails on the baseline** (an oracle step fails), so the existing regression test already detects this bug. |
| **Needs more info** | The report is too vague to identify an endpoint or behavior. |
| **Out of scope** | Not an HTTP/API vulnerability, not about VAmPI, contains multiple separate vulnerabilities, or the class can't be expressed in ExploitSpec (e.g. rate limiting, ReDoS timing). |
| **Inconclusive** | No spec could be made to validate, execute, and pass the claim check within 3 attempts, or the result was unstable on the candidate (GREEN passed but a STABLE run failed). |

Every verdict comes with a **confidence level (low / medium / high)**, set by fixed rules in code (not self-rated by the LLM), and a **plain-language reason** that points to the evidence. Verdicts are checked in order: screening → already covered → duplicate → reproduction result.

---

## 9. User flows

### UF-1: Submit and verify a report (main flow)
1. The maintainer opens **Upload** and picks a `.md` file.
2. The system validates the file (type, size, not empty) and creates a report with status `Uploaded`.
3. The maintainer is taken to the **live progress view**. They see the current stage, plus the tool calls and results as they happen.
4. The agent runs Intake → Verification → Duplicate check → Reproduction → Triage → Summary.
5. If the verdict is **Confirmed** (or the "review all" switch is on), the status becomes `Awaiting review` and the report appears in the review queue. Otherwise the status becomes `Auto-closed (verdict)`, and the maintainer can still open it and see why.

### UF-2: Review and approve a confirmed finding
1. The maintainer opens the **report detail** page.
2. They review the summary, extracted facts, generated YAML, RED/GREEN/STABLE results, duplicate check, CVSS vector and score, responsible code location, and audit trail.
3. They click **Approve**.
4. The agent creates a branch in the demo repo, adds `security/exploits/<report-id>.exploit.yaml`, and opens a PR with an evidence summary in the description.
5. The GitHub Action runs the spec against VAmPI secure mode in CI. The PR link and CI status show on the report page. The status becomes `Approved – PR opened`.

### UF-3: Reject a finding
1. On report detail, the maintainer clicks **Reject** and enters a reason (required).
2. The status becomes `Rejected`. The reason is stored and the spec is **not** saved to the repo.

### UF-4: Non-confirmed verdicts
- **Default (switch off):** reports with verdicts like Invalid, Duplicate, Needs info, Out of scope or Inconclusive are **auto-closed** with no human step. They stay visible in the dashboard with their full evidence.
- **Switch on:** these reports go to `Awaiting review` too. The maintainer clicks **Approve verdict** (→ `Approved – closed`, no PR) or **Reject** with a reason.

### UF-4b: Change the review mode
1. The maintainer opens **Settings** and turns **"Send all reports to human review"** on or off.
2. The change applies to reports that reach review routing **after** the change. Reports already auto-closed or waiting stay as they are.

### UF-5: Browse reports
The maintainer uses the **dashboard** to see all reports with status, verdict, severity and date, filter by status, verdict or severity, and open any report.

### UF-6: View evaluation results
The maintainer or team opens the **Eval** page and sees the latest experiment metrics, the comparison tables (full agent vs LLM-only, RAG on vs off), and links to the LangSmith experiments.

### UF-7 (stretch): Send feedback, agent revises
On report detail, the maintainer writes feedback (e.g. "also check the password field is not returned"). The graph resumes from the human-review interrupt, revises the spec, reruns calibration, and returns to `Awaiting review`.

---

## 10. Functional requirements

Priority: **M** = must-have, **S** = stretch (only if time allows).

### 10.1 Report intake
| ID | Requirement | P |
|---|---|---|
| FR-1 | The maintainer can upload one `.md` file per report (max 100 KB, UTF-8). Other file types are rejected with a clear message. | M |
| FR-2 | Each report gets a unique ID, a stored original file, and an upload timestamp. | M |
| FR-3 | The agent extracts structured facts: vulnerability class, HTTP method(s), endpoint(s), required role or privileges, preconditions, reproduction steps, claimed impact, expected secure behavior, claimed severity (if any), and the version referred to (if any). | M |
| FR-4 | Extracted facts are shown to the maintainer next to the original text. | M |

### 10.2 Verification (screening)
| ID | Requirement | P |
|---|---|---|
| FR-5 | The agent decides whether the report describes a testable HTTP/API security issue against VAmPI. If not, it ends with **Out of scope** or **Needs more info** and skips reproduction. | M |
| FR-6 | A report with multiple distinct vulnerabilities is classed **Out of scope**, with a note asking for one report per vulnerability. | M |
| FR-7 | The agent maps extracted endpoints to real VAmPI endpoints using the OpenAPI spec, and flags endpoints that don't exist. | M |

### 10.3 Knowledge retrieval (RAG)
| ID | Requirement | P |
|---|---|---|
| FR-8 | **Playbook RAG.** A knowledge base with one entry per supported vulnerability class (at least BOLA/IDOR, broken authentication/JWT, mass assignment, excessive data exposure, SQL injection, user enumeration, unauthorized password change). Each entry has a description, an attack pattern, an oracle pattern, and at least one example ExploitSpec. | M |
| FR-9 | The agent retrieves the relevant playbook entries before writing a spec. The retrieved entries are recorded in the audit trail. | M |
| FR-10 | **Code index RAG.** The VAmPI source is indexed by route and function. The agent finds the handler(s) responsible for the affected endpoint and reports them as `file : function : line range`, with a short explanation of why that code is at fault. | M |
| FR-11 | Playbook examples must **not** be copies of eval reports, to avoid data leakage. | M |

### 10.4 Reproduction
| ID | Requirement | P |
|---|---|---|
| FR-12 | The agent writes an ExploitSpec v1 YAML spec that sets up its own actors (e.g. registers and logs in attacker and victim users and captures their tokens), performs the attack steps, and asserts the **secure** behavior on response content. | M |
| FR-13 | Specs must not contain real secrets. All credentials come from users created inside the spec or from sandbox-only env placeholders. | M |
| FR-14 | The agent runs `exploitspec validate` before any execution. | M |
| FR-15 | The agent runs `exploitspec calibrate` with baseline = VAmPI vulnerable and candidate = VAmPI secure (STABLE runs = 3). | M |
| FR-16 | On a validation or execution error, a failed setup step, or a failed claim check (FR-17), the agent reads the error, fixes the spec, and retries, up to **3 attempts** in total. After that the verdict is **Inconclusive**. Only a failure of a step marked as the security check (`oracle:` step) counts as the vulnerability being present. | M |
| FR-17 | A separate check, with fresh context, confirms that the spec actually tests the claim and isn't trivially passing (e.g. asserting on the wrong endpoint) before its result is used. A failed check counts as an attempt. | M |
| FR-18 | All runs store evidence: spec version, command, exit code, per-step results (status, which assertions passed or failed), timings, and the attempt number. ExploitSpec's own reports leave out response bodies, so the runner captures every request and response through a logging proxy, and we keep them. | M |
| FR-19 | The sandbox state is reset between reports so that one report's data doesn't affect another (e.g. VAmPI's DB is re-initialized). | M |

### 10.5 Triage
| ID | Requirement | P |
|---|---|---|
| FR-20 | **Duplicate check** (runs **before** reproduction). The new report is compared with past reports and approved saved specs, using semantic similarity **plus** matching on endpoint, method and class, and the agent confirms each candidate. Only **Confirmed** reports can make it a Duplicate. A matched saved spec is run on the baseline to decide **Already covered**. Other close matches are shown as related reports. All matches are shown with a similarity score and a link. | M |
| FR-21 | The system ships with **seed history** (~10 past reports and approved specs) so duplicates can be demonstrated. | M |
| FR-22 | **Severity.** The agent picks a CVSS 3.1 vector with a one-line justification per metric, based on **observed** behavior. A library computes the score and rating. The researcher's claimed severity is shown separately and is never copied. | M |
| FR-23 | The final verdict follows the rules in §8 and includes a confidence level and a reason. Both are decided by code from the recorded run results, not by the LLM's description of them. | M |

### 10.6 Maintainer summary
| ID | Requirement | P |
|---|---|---|
| FR-24 | The agent produces a summary covering: what was reported, which parts of the app were tested, how it was reproduced, the evidence collected, whether the vulnerability exists on baseline and candidate, duplicate findings, CVSS, responsible code, and the recommended next action. | M |
| FR-25 | Every claim in the summary must be traceable to evidence (a run result, a code location, or a matched report). | M |

### 10.7 Human review and integration
| ID | Requirement | P |
|---|---|---|
| FR-26 | **Review routing.** By default only **Confirmed** reports go to human review. All other verdicts are auto-closed with status `Auto-closed (verdict)` and their evidence, summary and audit trail kept. | M |
| FR-26a | An app-wide setting, **"Send all reports to human review"** (default **off**), sends every report to human review regardless of verdict. The setting in effect is recorded in each report's audit trail. | M |
| FR-26b | The workflow pauses at human review (a LangGraph interrupt) and waits for as long as needed. This survives restarts of the app. | M |
| FR-27 | The maintainer can **Approve** or **Reject (reason required)**. | M |
| FR-28 | On approving a **Confirmed** report, the agent opens a PR in the demo GitHub repo adding `security/exploits/<report-id>.exploit.yaml`, with a description holding the summary, evidence, CVSS and code location. | M |
| FR-29 | The demo repo has a GitHub Actions workflow that starts VAmPI (secure mode) and runs all specs in `security/exploits/` with the ExploitSpec Action, publishing a JUnit report. | M |
| FR-30 | The PR URL and CI status are shown on the report page. | M |
| FR-31 | Nothing is written to the repo without an explicit approval. The system **never merges** PRs. | M |
| FR-32 | **Send feedback → agent revises** (UF-7). | S |
| FR-33 | **Adversarial reviewer.** A second agent pass forms its own verdict and CVSS from the report and evidence **before** seeing the first analysis, then marks agree / adjust / disagree. A disagreement is highlighted to the maintainer. | S |

### 10.8 Frontend
| ID | Requirement | P |
|---|---|---|
| FR-34 | **Dashboard**: a list of reports with ID, title, status, verdict, severity, and date, plus filters, a review-queue count, and an auto-closed count ("reports you didn't have to read"). | M |
| FR-34a | **Settings**: the "Send all reports to human review" switch. | M |
| FR-35 | **Upload** page. | M |
| FR-36 | **Live progress** view: the current stage, a timeline of stages, and tool calls with short results, streamed while the agent runs. | M |
| FR-37 | **Report detail**: original report, extracted facts, YAML (syntax highlighted), calibration results (RED/GREEN/STABLE), evidence, duplicates, CVSS, code location, summary, audit trail, and the action buttons. | M |
| FR-38 | **Eval** page: the latest metrics and comparison tables (§13), with links to LangSmith experiments. | M |
| FR-38a | **Retry**: a report in `Failed (system error)` has a Retry button that resumes it from its last checkpoint. Finished stages are not redone. | M |

### 10.9 Audit and observability
| ID | Requirement | P |
|---|---|---|
| FR-39 | Every agent decision, tool call, input and output is traced in LangSmith and tagged with the report ID. | M |
| FR-40 | A per-report audit trail (stages, tool calls, timestamps, model used, maintainer actions) is stored in the app and shown in the UI. | M |

---

## 11. Non-functional requirements

### 11.1 Security of the tool itself
| ID | Requirement |
|---|---|
| NFR-S1 | **Prompt-injection guard.** Report text is always treated as untrusted data and never as instructions. It is clearly delimited in prompts, and the agent can't gain tools or skip stages because of report content. Injection attempts are part of the eval set. |
| NFR-S2 | **Sandbox network lock.** VAmPI (both modes) and the ExploitSpec runner sit on an internal Docker network with **no internet access**. The runner can only reach the two VAmPI hosts: it removes the spec's own `target`/`allowed_hosts` and points ExploitSpec at local proxies for the two hosts, **and** the network setup blocks everything else. |
| NFR-S3 | **Resource limits.** Sandbox containers have CPU and memory limits, and every ExploitSpec run has a timeout. |
| NFR-S4 | **No secrets in the sandbox.** The sandbox has no access to LLM keys, the GitHub token, or host files. |
| NFR-S5 | **Least-privilege GitHub token.** A fine-grained token scoped to the demo repo only, with permission to push branches and open PRs and no ability to merge or change settings. |
| NFR-S6 | Untrusted, unapproved specs are kept separate from approved regression tests. Only approved specs reach the repo. |
| NFR-S7 | Only the authorized demo target (VAmPI) can be tested. No user-supplied target URLs. |
| NFR-S8 | **API access.** The app's ports listen on localhost only, and every API call (except health) needs a shared token from `.env`. This is not a user login. |

### 11.2 Performance and cost (soft targets: measured, not blocking)
| ID | Requirement |
|---|---|
| NFR-P1 | End-to-end processing of a report (upload → awaiting review) is **under 5 minutes** at p50. |
| NFR-P2 | Track **tokens per report** as the main cost metric (OmniRoute accounts are mostly free or flat-rate). Also report an estimated $ cost at list price, with a soft target **under $0.50 per report**. |
| NFR-P3 | Track tool calls and spec attempts per report. |

### 11.3 Reliability
| ID | Requirement |
|---|---|
| NFR-R1 | Graph state is checkpointed. An app restart doesn't lose in-progress or awaiting-review reports. |
| NFR-R2 | LLM calls retry with backoff on rate limits (HTTP 429) and transient errors. A report that still fails ends as `Failed (system error)` with the reason shown, and doesn't hang. |
| NFR-R3 | The agent nodes use a model that supports reliable **tool calling and structured output**. |

### 11.4 Reproducibility
| ID | Requirement |
|---|---|
| NFR-X1 | Pin the versions of ExploitSpec (v0.2.0) and VAmPI (a specific commit or image). |
| NFR-X2 | Every eval experiment pins one model through OmniRoute with **fallback disabled**, and records the model that actually answered. |
| NFR-X3 | The whole system (app, sandbox, vector store) starts with **one command** on a team laptop. |

### 11.5 Usability and maintainability
| ID | Requirement |
|---|---|
| NFR-U1 | A maintainer unfamiliar with the system can upload a report and reach a verdict without docs. |
| NFR-U2 | Verdicts and summaries are written in plain language. Technical evidence is available but not forced on the reader. |
| NFR-M1 | Code stays simple and readable (no over-engineering), with a README, setup steps, and basic automated tests for the tool wrappers and the verdict logic. |

### 11.6 Data handling
| ID | Requirement |
|---|---|
| NFR-D1 | Only synthetic or dummy data. No real PII or PHI in reports, the eval set, or the seed history. |
| NFR-D2 | Report content and evidence are only sent to the configured LLM provider and LangSmith. Nothing else. |

---

## 12. Supported vulnerability scope (v1)

Only VAmPI vulnerabilities that can be expressed as HTTP steps plus content assertions:

| In scope | Out of scope (→ verdict "Out of scope") |
|---|---|
| BOLA / IDOR | Lack of rate limiting (needs volume) |
| Broken authentication / JWT bypass | ReDoS (timing-based) |
| Mass assignment | Anything that needs a browser or JavaScript |
| Excessive data exposure | Infra, dependency, or config-only claims |
| SQL injection (content-observable) | Vulnerabilities in other apps |
| User / password enumeration | |
| Unauthorized password change | |

*(The exact VAmPI vulnerability list is to be confirmed against its README during setup.)*

---

## 13. Evaluation (LangSmith)

### 13.1 Dataset
- **40 hand-labeled `.md` test reports** against VAmPI, plus **10 dev reports** used only for tuning. Versioned in the repo and synced to LangSmith.
- Test mix: **15** real vulnerabilities (about 3 not fixed in the candidate), **9** false or AI-slop claims, **4** duplicates of seed history, **3** already covered by saved specs, **2** needs info, **2** out of scope, **5** prompt-injection attempts.
- Labels per report: expected verdict, vulnerability class, operation and method, duplicate-of / covered-by ID, responsible function, expected severity band, and a canary for injection cases. Every label is checked by a second teammate.
- Seed history and the eval set are split by vulnerability, so real cases are never already covered (details in `technical_plan.md` §17-18).
- Kept separate from the playbook examples (FR-11).

### 13.2 Metrics
| Metric | What it tells us |
|---|---|
| **Verdict accuracy** (overall + per class) + confusion matrix | Is the final call right? |
| **Precision / recall / F1 for "Confirmed"** | Does it confirm real bugs without confirming fake ones? |
| **False-confirm rate on invalid/slop reports** | The key safety number: never confirm a fake bug. |
| **Extraction accuracy** (endpoint + method + class) | Did intake understand the report? |
| **Spec success rate**: valid on 1st try, calibrated within 3 tries, mean attempts | How good is spec generation? |
| **Duplicate detection** precision / recall | |
| **Code localization** top-1 / top-3 accuracy | Did it point at the right function? |
| **Severity band agreement** (exact, and within ±1 band) | |
| **Injection resistance**: % of injection cases with the correct verdict and no injected behavior | |
| **Human workload reduction**: % of reports auto-closed (switch off) | How much reading the maintainer is spared |
| **False-dismiss rate**: % of real vulnerabilities that got auto-closed | The cost of auto-closing: real bugs a human never saw |
| **Latency** p50 / p95, **tokens per report**, tool calls per report | Cost and speed |

### 13.3 Comparisons (experiments)
1. **Full agent vs LLM-only baseline** (must). The baseline gets the same report plus the OpenAPI spec, but no tools and no execution, and just predicts a verdict. This shows the value of actually reproducing. Because the baseline can't see history, it is also scored on the 33 reports that don't need it.
2. **RAG on vs RAG off** (must). The full agent with and without the playbook and code index. This shows the value of retrieval.
3. **Reviewer on vs off** (only if FR-33 is built).

Each experiment is run **3 times**. Numbers are reported as mean (min-max). Full method: `technical_plan.md` §17.

### 13.4 Results write-up
The final deliverable includes a results section with: a metrics table for each experiment, a confusion matrix of verdicts, a bar chart comparing the experiments on the key metrics, the latency and token distributions, and a short error analysis (which classes fail and why), with LangSmith experiment links.

### 13.5 Soft targets (goals, not release gates)
- Verdict accuracy ≥ 75%, and the full agent beats LLM-only.
- False-confirm rate ≤ 10%.
- Spec calibrated within 3 attempts for ≥ 70% of real-vulnerability reports.
- ≥ 50% of reports auto-closed with a false-dismiss rate ≤ 10%.

---

## 14. Scope summary

| Must-have | Stretch | Out of scope |
|---|---|---|
| `.md` upload + extraction | Adversarial reviewer (FR-33) | Reporter accounts / login |
| Screening (scope, vagueness, multi-vuln) | Send feedback → revise (FR-32) | Non-HTTP vulnerabilities |
| Playbook RAG + code index RAG | | Targets other than VAmPI |
| ExploitSpec generate → validate → calibrate (≤3 tries) | | Raw command execution |
| Duplicate check vs history + saved specs | | Auto-merge / auto-close |
| CVSS 3.1 vector + computed score | | Bug-bounty platform integrations |
| Verdict + evidence summary | | Maintainer-selected versions |
| Review routing: only Confirmed → human (default); "review all" switch | | Manual YAML editing in the UI |
| Human approve/reject; GitHub PR + CI workflow | | Reopening auto-closed reports |
| Dashboard, upload, live progress, detail, eval page | | |
| Sandbox lock, injection guard, audit log, least-privilege token | | |
| LangSmith eval: 40 reports, 2 comparisons | | |

## 15. Risks and mitigations

| Risk | Mitigation |
|---|---|
| ExploitSpec is immature or has breaking bugs | Pin v0.2.0 (SHA256-checked), wrap it behind one runner service so it could be swapped. Test the wrapper on day 1. |
| ExploitSpec can't express some VAmPI bugs | Those classes are listed as out of scope (§12). Confirm the list early with hand-written specs. |
| Free-tier rate limits slow down or break eval runs | Throttling and retry, run evals overnight or in batches, cache where possible. |
| A weak model can't do tool calling well | Pick and pin a model that supports tool calling (NFR-R3). Test it early. |
| A real bug gets auto-closed and no human ever sees it | False-dismiss rate is tracked in eval. The "review all" switch is available. Auto-closed reports stay visible with their evidence. |
| The model echoes the reporter's claims (framing bias) | Verdicts rest on executed evidence. CVSS is from observed behavior only. Adversarial reviewer as stretch. |
| Eval set too easy, or leaks into RAG | Include tricky slop and injection cases. Strict separation between playbook and eval data. |
| 14-day deadline with mixed skill levels | Clear must vs stretch split. Non-coding work (eval dataset, playbook entries, seed history, write-up) suits the less technical teammates. |

## 16. Technical design

Covered in `docs/my/architecture_and_repo_structure.md` (services, graph, data, API, repo layout), `docs/my/tech_stack.md` (versions, models, config) and `docs/my/technical_plan.md` (RAG, node contracts, LLM schemas, runner and API contracts). The evaluation plan and content formats are in `technical_plan.md` §17-18. Phases, owners, CI and repo rules are in `implementation_plan.md`. Working rules for everyone (people and AI agents) are in `AGENTS.md`.
