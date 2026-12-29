# Supply Chain Agent OS

**[Live 3D demo](https://samiurr129.github.io/supply-chain-agent-os/demo/)**

[![3D demo preview](docs/demo/preview.png)](https://samiurr129.github.io/supply-chain-agent-os/demo/)


[![CI](https://github.com/Samiurr129/supply-chain-agent-os/actions/workflows/ci.yml/badge.svg)](https://github.com/Samiurr129/supply-chain-agent-os/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-green.svg)](LICENSE)
[![Eval Gate: 64/64](https://img.shields.io/badge/evals-64%2F64%20passed-brightgreen.svg)](docs/eval-results.json)
[![Coverage: 90%](https://img.shields.io/badge/coverage-90%25-brightgreen.svg)](.github/workflows/ci.yml)

A production-style multi-agent system for supply chain and SME freight research: hybrid RAG with synonym expansion and citations, parameterised read-only text-to-SQL with a real wall-clock timeout, operations-research optimisers, a full MCP server (tools, resources & prompts), hardened guardrails, a persistent SQLite human-approval gate, a zero-dependency interactive Web Dashboard with live SSE streaming, and a **64-case golden eval harness**.

It runs **locally with no API key ($0.00)** by default — deterministic agents behind typed contracts, with an optional pluggable OpenAI-compatible / Ollama LLM adapter — so every metric below is reproducible from a clean clone.

![Architecture](docs/architecture.png)

## 3D moving demo

**[Open the interactive 3D demo](https://samiurr129.github.io/supply-chain-agent-os/demo/)** after GitHub Pages is enabled, or open [`docs/demo/index.html`](docs/demo/index.html) locally.

The self-contained demo animates a port, container ship, cranes, warehouse, depot, city customers and moving trucks in 3D. Switch between normal operations, coastal flood, port blockade and heatwave scenarios; drag to orbit, scroll to zoom, change simulation speed, watch service, delay, cost and carbon metrics move, follow the planner → researcher → analyst → optimiser → critic → human approval flow, then approve the reroute. Synthetic data only, no API key, no tracking and no external calls.

## Why this exists

Most agent demos are thin chat wrappers with no evals, no guardrails, and invented metrics. This repository demonstrates the production engineering layers instead:

1. **Software core & UX** — FastAPI, SSE step streaming, built-in Web Dashboard (`/`), Pydantic v2 schemas, persistent SQLite audit/approval store, Ruff linting, pytest with coverage, Docker, and multi-Python GitHub Actions CI.
2. **Production RAG** — Hybrid BM25 + TF-IDF cosine behind a swappable `VectorBackend` protocol, reciprocal-rank fusion, domain synonym expansion (`BEV`, `H2`/`FCEV`, `ROP`, `EOQ`, `intermodal`, `reefer`), section-aware overlapping chunking, indirect-injection chunk filtering, citations, calibrated refusal, and IR metrics (`Recall@3`, `MRR@3`, `nDCG@3`).
3. **Multi-agent orchestration + Full MCP** — Planner, Researcher, SQL Analyst, Inventory/ABC/Route/Freight Optimisers, Grounding Critic, persistent single-use Human Approval Gate, optional `LLMProvider`, and an MCP JSON-RPC 2.0 server exposing **8 allow-listed tools, 12 resources, and 3 prompt templates**.
4. **Evals & LLMOps** — 64-case golden regression suite across 7 categories, numeric faithfulness verification, per-step latency (`p50`/`p95`) and cost tracing, and automated CI regression gates.

## Features

- **Multi-agent orchestration:** planner, researcher, SQL analyst, inventory/ABC/route/freight optimisers, grounding critic and persistent human approval.
- **Hybrid RAG:** BM25 plus TF-IDF vector search, reciprocal-rank fusion, domain synonym expansion, section-aware chunking, citations, indirect-injection filtering and refusal on weak evidence.
- **Safe analytics:** parameterised read-only text-to-SQL, single-statement validation, catalogue blocking, row cap and wall-clock timeout.
- **Operations research:** EOQ and safety-stock sensitivity, Pareto ABC classification, nearest-neighbour plus 2-opt routing, and freight cost/carbon/transit Pareto comparison.
- **Full MCP server:** 8 allow-listed tools, 12 resources and 3 prompt templates over stdio JSON-RPC 2.0.
- **FastAPI and Web Dashboard:** REST endpoints, SSE step streaming, approval queue, SQL explorer, optimiser visualisers and eval dashboard.
- **Guardrails:** prompt-injection and obfuscation screening, embedded-payload checks, UK PII redaction, tool allow-list and atomic single-use approvals.
- **Evals and tracing:** 64 golden cases across 7 categories, strict CI regression gate, faithfulness checks, latency and cost tracing.
- **Local-first:** deterministic $0.00 default with no API key, synthetic labelled data, Docker support and optional OpenAI-compatible or Ollama provider behind the same safety controls.
- **Repository security:** Dependabot updates, least-privilege workflow permissions, CodeQL analysis and a private vulnerability reporting policy in [SECURITY.md](SECURITY.md).
- **3D moving demo:** interactive port-to-city disruption stress test in [`docs/demo/index.html`](docs/demo/index.html), ready for GitHub Pages, with natural and anthropogenic scenarios, live metrics and the full agent approval flow.

## Measured results (local run, 29 Dec 2026)

| Metric | Result |
|---|---|
| Golden eval harness (`--strict`) | **64/64 passed** (100%) |
| Retrieval (top-3 doc hit) | 14/14 (`Recall@3 = 1.000`, `MRR@3 = 1.000`, `nDCG@3 = 1.000`) |
| Parameterised Text-to-SQL | 14/14 |
| Multi-agent routing & grounding | 8/8 (`Faithfulness avg = 1.000`) |
| Guardrails (direct, obfuscated, base64, indirect, PII) | 10/10 |
| Optimiser checks (EOQ, sensitivity, ABC, 2-opt, freight Pareto) | 8/8 |
| Refusal on weak evidence | 5/5 |
| Persistent approval gate & MCP compliance | 5/5 |
| Eval latency `p50` / `p95` | 0.371 ms / 3.219 ms |
| Cost per run (default deterministic mode) | **$0.00** (no API calls) |
| Unit & integration tests | **32 passed** (90% line coverage) |
| Linter (`ruff check src tests scripts`) | 0 warnings / 0 errors |

![Eval results](docs/eval-results.png)

Full per-case results: [docs/eval-results.json](docs/eval-results.json). Reproduce locally with `make eval` and `make charts`.

## Quickstart

### 1. Local setup, tests & evals

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate

pip install -r requirements-dev.txt
ruff check src tests scripts
PYTHONPATH=src python -m pytest -q --cov=supply_chain_agent_os
PYTHONPATH=src python -m supply_chain_agent_os.evals --strict
```

### 2. CLI demo

```bash
PYTHONPATH=src python -m supply_chain_agent_os.cli "What makes hydrogen trucks ready for SME fleets, and how many shipments by mode?"
PYTHONPATH=src python -m supply_chain_agent_os.cli ask "Compare freight modes for 650 km and 14 tonnes at £90 per tonne"
PYTHONPATH=src python -m supply_chain_agent_os.cli schema
```

### 3. Interactive Web Dashboard & FastAPI API

```bash
PYTHONPATH=src uvicorn supply_chain_agent_os.api:app --port 8000
```

- Open **Web Dashboard**: `http://localhost:8000/` (Agent Console with live SSE trace, Human Approval Queue, SQL Explorer, Pareto Freight / EOQ / 2-Opt Route visualisers, and Eval Dashboard)
- Open **OpenAPI Docs**: `http://localhost:8000/docs`

```bash
curl -X POST http://localhost:8000/agents/run -H "Content-Type: application/json" \
  -d '{"question": "Late shipments by supplier in North"}'
```

### 4. Docker

```bash
docker compose up --build
```

Then open `http://localhost:8000/` or `http://localhost:8000/docs`.

### 5. MCP server (stdio JSON-RPC 2.0)

Exposes `initialize`, `ping`, `tools/list`, `tools/call` (8 allow-listed tools), `resources/list`, `resources/read`, `prompts/list`, and `prompts/get`:

```bash
PYTHONPATH=src python -m supply_chain_agent_os.mcp_server
```

### 6. Optional LLM mode (OpenAI-compatible or local Ollama)

Default mode is deterministic (`$0.00`). To plug in an LLM behind the **exact same guardrails, read-only SQL validator, grounding critic, and human approval gate**, set environment variables from `.env.example`:

```bash
# Local Ollama (no API key)
LLM_PROVIDER=ollama LLM_MODEL=llama3.1 PYTHONPATH=src uvicorn supply_chain_agent_os.api:app --port 8000

# OpenAI-compatible endpoint
LLM_PROVIDER=openai_compatible LLM_BASE_URL=https://api.openai.com/v1 LLM_API_KEY=... LLM_MODEL=gpt-4o-mini ...
```

## Architecture & Project Structure

```text
src/supply_chain_agent_os/
  agents.py        planner/researcher/analyst/optimisers/critic state machine + SSE stream
  audit_store.py   isolated SQLite store for run traces & atomic single-use human approvals
  retrieval.py     BM25 + swappable TF-IDF vector backend, RRF, synonyms, indirect-injection guard
  sql_agent.py     parameterised text-to-SQL templates + read-only executor with real timeout
  optimiser.py     EOQ/safety stock + sensitivity, Pareto ABC, 2-opt routing, freight Pareto + CO2 price
  guardrails.py    NFKC/zero-width/base64 injection screen, chunk filter, UK PII redaction, SQL guard
  llm.py           pluggable LLMProvider contract (DeterministicProvider default + OpenAI/Ollama)
  mcp_server.py    full MCP stdio server (8 tools, resources, prompts)
  api.py           FastAPI REST + SSE streaming + telemetry middleware + dashboard mount
  static/          zero-dependency interactive Web Dashboard (index.html)
  cli.py           CLI supporting direct questions and subcommands (ask, schema, eval)
  evals.py         64-case golden eval harness with IR metrics, faithfulness & --strict CI gate
  tracing.py       per-step latency (p50/p95), token estimate, provider & cost tracing
  data.py          deterministic synthetic SQLite database builder (seed=42, 4 tables)
data/sample/       10 synthetic supply-chain & freight documents (all labelled synthetic)
data/eval_cases.json
scripts/generate_charts.py
tests/             32 pytest unit & integration tests (90% coverage)
docs/              architecture diagram, measured eval report & audit checklist
.github/           multi-Python CI matrix, release workflow, Dependabot, issue & PR templates
```

## Honest limits

- All 10 documents and all 4 database tables (`shipments`, `inventory`, `orders`, `suppliers`) are **synthetic sample data** (seed `42`), generated strictly for demonstration. Freight mode factors are illustrative, not market quotes.
- Default agents are deterministic (rule/template based) for reproducibility and `$0.00` local execution; the optional `LLMProvider` is off unless configured.
- Template text-to-SQL covers the analytical patterns in `sql_agent.py`; unmapped questions explicitly decline rather than guessing a query (in LLM mode, generated SQL still passes `validate_sql` and read-only execution).
- Retrieval uses TF-IDF cosine vectors + domain synonym expansion rather than dense neural embeddings; the `VectorBackend` Protocol allows swapping in pgvector or sentence-transformers without changing the retriever, API, or evals.
- Approved external actions (`write_report`, `send_email`, `place_order`) are simulated locally and recorded in `audit.db`; nothing is sent externally.

## Security

External actions stop for human approval and are simulated locally. SQL is read-only and validated, retrieved text is screened for indirect prompt injection, PII is redacted, and MCP tools are allow-listed. Dependencies and GitHub Actions are monitored by Dependabot, Python code is analysed by CodeQL, and workflows use least-privilege permissions. Report vulnerabilities privately through GitHub Security Advisories. See [SECURITY.md](SECURITY.md).

## Licence

MIT. See [LICENSE](LICENSE).
