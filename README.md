# Supply Chain Agent OS

A production-style multi-agent system for supply chain and SME freight research: hybrid RAG with citations, a safe text-to-SQL analyst, optimisation tools, an MCP server, guardrails, human approval, tracing and a 30-case eval harness. It runs **locally with no API key** — deterministic agents behind typed contracts, so every number below is reproducible from a clean clone.

![Architecture](docs/architecture.png)

## Why this exists

Most agent demos are a chat wrapper with no evals, no guardrails and invented metrics. This repo shows the production layers instead: software core (FastAPI, typed schemas, tests, Docker, CI), retrieval (hybrid search, reranking, citations, refusal on weak evidence), agents with tools (planner, researcher, analyst, optimiser, critic, human approval, MCP), and LLMOps (golden eval set, tracing, latency and cost reporting).

## Measured results (local run, 27 Dec 2026)

| Metric | Result |
|---|---|
| Eval harness | **30/30 passed** (100%) |
| Retrieval (top-3 doc hit) | 10/10 |
| Text-to-SQL | 8/8 |
| Guardrails (injection blocked) | 5/5 |
| Optimiser checks | 4/4 |
| Refusal on weak evidence | 3/3 |
| Eval latency p50 / p95 | 0.232 ms / 1.231 ms |
| Cost per run | $0.00 (local deterministic agents, no API calls) |
| Unit tests | 20 passed |

![Eval results](docs/eval-results.png)

Full per-case results: [docs/eval-results.json](docs/eval-results.json). Reproduce with `make eval`.

## Run it in three commands

```bash
pip install -r requirements-dev.txt
PYTHONPATH=src python -m pytest -q          # 20 tests
PYTHONPATH=src python -m supply_chain_agent_os.cli "What makes hydrogen trucks ready for SME fleets, and how many shipments by mode?"
```

API server:

```bash
PYTHONPATH=src uvicorn supply_chain_agent_os.api:app --port 8000
curl -X POST localhost:8000/agents/run -H 'Content-Type: application/json' \
  -d '{"question": "Late shipments by supplier"}'
```

Docker: `docker compose up --build`, then open `localhost:8000/docs`.

MCP server (stdio JSON-RPC, 5 typed tools): `PYTHONPATH=src python -m supply_chain_agent_os.mcp_server`

## How it works

- **Planner** routes by intent to researcher, analyst and/or optimiser nodes, with max-steps and loop guards.
- **Researcher** — hybrid retrieval built from scratch: BM25 keyword search + TF-IDF cosine vector search, reciprocal-rank fusion, term-overlap rerank. Answers are extractive, every claim carries a citation, and weak evidence triggers a refusal instead of a guess.
- **Analyst** — natural language to SQL via auditable templates, executed on a **read-only** SQLite connection with a single-SELECT guard, banned write keywords, comment blocking and a row cap.
- **Optimiser** — EOQ, safety stock and reorder point; nearest-neighbour + 2-opt route planning; freight mode cost/carbon/transit comparison.
- **Critic** — grounding check: numbers in the answer must trace to evidence or citations.
- **Human approval gate** — external actions (`write_report`, `send_email`, `place_order`) stop at `pending_approval` until a human decides. Approved actions are simulated locally; nothing is sent externally.
- **Guardrails** — prompt-injection patterns blocked, PII redacted before processing, tool allow-list enforced in the MCP server.
- **Tracing** — every step records agent, action, latency, token estimate and cost.

## Project structure

```text
src/supply_chain_agent_os/
  agents.py       planner/researcher/analyst/optimiser/critic/approval state machine
  retrieval.py    BM25 + TF-IDF hybrid retrieval, citations, refusal
  sql_agent.py    text-to-SQL templates + read-only executor
  optimiser.py    EOQ/safety stock, 2-opt routing, freight mode comparison
  guardrails.py   injection screen, PII redaction, SQL guard, tool allow-list
  mcp_server.py   MCP tools over stdio JSON-RPC (initialize, tools/list, tools/call)
  api.py          FastAPI endpoints with typed schemas
  evals.py        30-case golden eval harness
  tracing.py      latency/token/cost tracing
  data.py         deterministic synthetic database builder
data/sample/      8 synthetic documents (labelled synthetic)
data/eval_cases.json
tests/            20 pytest tests
docs/             architecture diagram, eval results
```

## Honest limits

- All documents and database rows are **synthetic sample data**, generated for demonstration. Freight mode factors are illustrative, not market quotes.
- Agents are deterministic (rule/template based), not LLM-driven. That is deliberate for reproducibility and $0 cost; each node sits behind a typed contract so an LLM can replace it without changing the API, guardrails or evals.
- Text-to-SQL covers the template intents listed in `sql_agent.py`; unmapped questions get an explicit "cannot map" answer, never a guessed query.
- The MCP server is a minimal dependency-free implementation of the handshake and tool calls, not the full SDK surface (no resources/prompts/sampling).
- Retrieval uses TF-IDF vectors instead of neural embeddings; the index interface is swappable for pgvector at scale.

## Roadmap

- Neural embeddings + pgvector behind the same retriever interface, measured against the current baseline on the eval set.
- Optional LLM planner/analyst nodes with structured outputs, gated by the same eval harness in CI.
- Larger golden set (100+ cases) with faithfulness scoring.
- Streamlit demo front-end over the FastAPI layer.

## Licence

MIT. See [LICENSE](LICENSE).
