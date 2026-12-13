# RAG

This file explains how vrPipe stores knowledge as vectors and finds it again when a node needs it.

## What RAG means here

RAG (retrieval-augmented generation) means we look up useful text first, then give it to the model together with the task. vrPipe uses RAG for four things:

1. how to test a vulnerability class (the playbook)
2. which VAmPI code handles an endpoint (the code)
3. which past reports look like this one (the history)
4. which saved specs may already test this bug (the saved specs)

The code is in `backend/app/rag/`.

## Building blocks

| Part | What we use |
|---|---|
| Embedding model | `BAAI/bge-small-en-v1.5` through FastEmbed. It runs inside the backend, with 384 dimensions. |
| Vector store | `langchain-postgres` `PGVectorStore` on Postgres with pgvector. Each collection has its own table, `rag_<name>`. |
| Similarity | Cosine. Score = 1 minus the cosine distance, so higher is more similar. |
| Exact lookups | Plain SQL filters on metadata columns, for example "`operation_ids` overlaps these ids". |

A chunk also stores a content hash and the embedding model name. If neither changed, the chunk isn't embedded again. If the stored model doesn't match the configured one, `/api/health` shows `rag: stale`.

## The four collections

| Collection | Source | One chunk is | k | min score | Filled by |
|---|---|---|---|---|---|
| `playbook` | `knowledge/playbook/*.md` | One section of a class file (Description, Attack pattern, Oracle pattern, Example spec) | 4 | 0.30 | `app.rag.index` |
| `code` | `targets/vampi/**/*.py` | One function, class or method, found with Python AST. Handlers get their OpenAPI `operation_id`. | 5 | 0.30 | `app.rag.index` |
| `history` | Seed reports and every processed report | One whole report, as its short facts text | 5 | 0.55 | `app.seed` and `dup_check` |
| `saved_specs` | Seed specs and approved specs | One spec: the facts text of its report plus the spec name. The YAML is kept as the payload. | 3 | 0.55 | `app.seed` and approval |

**k** is how many results a search returns at most. **min score** is the lowest similarity we accept.

The playbook and code collections mirror files on disk, so a file you delete is removed from the index too. History and saved specs are never pruned like that.

### Facts text

Reports are compared through a short, fixed text built by `rag/facts_text.py`, not the full report:

```
class: bola
operations: GET api_views.books.get_by_title
role: user
impact: read another user's book secret
secure behavior: only the owner can read the secret
```

This keeps the comparison focused on the bug and stops long or tricky report text from changing the match.

## Indexing

```mermaid
flowchart LR
  F["Files or records"] --> L["Loader"]
  L --> C["Chunker<br/>markdown sections / Python AST / whole doc"]
  C --> H{"Same hash and<br/>same model?"}
  H -- yes --> K["Keep, update metadata only"]
  H -- no --> E["Embed with FastEmbed"]
  E --> T[("rag_&lt;collection&gt; table")]
  K --> T
```

- `python -m app.rag.index --all` indexes the playbook and the code. `--playbook` or `--code` indexes just one. `--rebuild` clears them and embeds everything again.
- `python -m app.seed` loads the seed history and seed specs.
- During a run, `dup_check` adds the report to `history`. An approved Confirmed spec is added to `saved_specs`.

## Retrieval: who searches what

```mermaid
flowchart LR
  DC["dup_check"] -->|"vector + exact"| HI["history"]
  DC -->|"vector + exact"| SS["saved_specs"]
  RP["reproduction<br/>search_playbook tool"] -->|"by class, or vector"| PB["playbook"]
  CL["code_locate"] -->|"by operation_id + vector"| CO["code"]
```

| Who | How it searches |
|---|---|
| `dup_check` | Vector search with the facts text, plus an exact match on operation id **and** method. An exact match scores 0 and ranks after the vector matches. A new app report is compared with seed and app reports. The report never matches itself. |
| `search_playbook` | A known class reads all 4 sections of that class by filter, in order. The class `other`, or no class, uses vector search with the agent's query. |
| `code_locate` | First, the handler chunks for the mapped operations (exact filter on `operation_id`). Then a vector search for related code, using the facts plus the handler source. The small model ranks the results. |

## RAG on and RAG off

The `RAG_ENABLED` setting (default on) and the eval experiments can turn RAG off. With RAG off:

- `dup_check` skips the vector search. The exact operation and method match still runs.
- The agent doesn't get the `search_playbook` tool.
- `code_locate` gets only a list of file names, and code finds the lines with Python AST.

This lets the evals measure what RAG adds. See [evals.md](evals.md).

## Untrusted text

Text that comes from a report is untrusted, and that includes the history payloads. Before it goes to a model, it is wrapped in tags like `<untrusted_report>` or `<untrusted_history>`. Playbook text is ours, so it goes in `<reference>` tags. See [security.md](security.md).
