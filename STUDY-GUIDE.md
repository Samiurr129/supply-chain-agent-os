# Study guide: Supply Chain Agent OS

Shortest path to explain this repo in an interview. Project first, then theory.

## One-sentence story

"A multi-agent supply-chain system where a planner routes questions to a RAG researcher, a read-only SQL analyst and an optimiser, a critic checks grounding, a human approves external actions, and 30 golden evals prove it works — all local, no API key, $0 per run."

## The four layers (memorise)

1. **Software core** — FastAPI, Pydantic schemas, pytest, Docker, GitHub Actions CI.
2. **Production RAG** — hybrid BM25 + TF-IDF, rank fusion, rerank, citations, refusal.
3. **Agents + MCP** — planner/researcher/analyst/optimiser/critic state machine, human approval, 5 MCP tools.
4. **Evals + LLMOps** — 30 golden cases, guardrail tests, tracing, latency p50/p95, cost.

## Key formulas by hand

- BM25 term score: `IDF x f(k1+1) / (f + k1(1-b+b x doclen/avglen))`, k1=1.5, b=0.75.
- TF-IDF weight: `(1+ln tf) x IDF`, cosine similarity between query and document vectors.
- Reciprocal rank fusion: `score += 1/(60+rank)` from each retriever.
- EOQ: `sqrt(2 x annual demand x order cost / holding cost)`. Example: sqrt(2x5000x60/4.5)=365.1 units.
- Safety stock: `z x daily demand std x sqrt(lead time)`. Reorder point: `daily demand x lead time + safety stock`.
- 2-opt: reverse a route segment if total distance falls; repeat until no improvement.

## Safety story (interviewers probe this)

- SQL: single SELECT only, write keywords banned, comments banned, read-only DB connection, row cap. A prompt cannot delete data.
- Injection: known patterns blocked before planning; PII redacted.
- Tools: allow-list; the MCP server rejects unlisted tools.
- External actions: human approval gate; approval cannot be replayed twice.
- Grounding: critic traces answer numbers back to evidence; weak evidence means refusal.

## Where it fails (say this before they find it)

- Deterministic agents, not LLM reasoning; template SQL covers listed intents only.
- TF-IDF misses synonyms that neural embeddings catch.
- Synthetic data; freight factors illustrative.
- Eval set is 30 cases, a regression gate, not a benchmark claim.

## Practice tasks

1. Add a SQL template and an eval case for it. Run `make eval`.
2. Change the refusal threshold and watch refusal/retrieval cases trade off.
3. Add an MCP tool with allow-list entry and a test.
4. Break the critic on purpose; see which test catches it.
