# Changelog

All notable changes to Supply Chain Agent OS are documented in this file.

## [0.2.0] - 2026-12-29

### Added
- **Interactive Web Dashboard (`/`)**: Zero-dependency responsive UI served directly by FastAPI with live SSE step-trace streaming, human approval queue, SQL explorer & schema viewer, Pareto freight/inventory/2-opt route visualisers, and eval dashboard.
- **Persistent Audit & Human Approval Store (`audit_store.py`)**: Isolated SQLite store persisting run traces, faithfulness scores, approval queues, expiry TTLs, and atomic single-use human decisions across restarts.
- **Pluggable LLM Provider Contract (`llm.py`)**: Retains `DeterministicProvider` ($0.00, zero API key) as default while supporting OpenAI-compatible and Ollama endpoints behind identical guardrails and eval gates.
- **Upgraded Hybrid RAG (`retrieval.py`)**: Swappable `VectorBackend` Protocol, domain synonym & acronym expansion (BEV, H2/FCEV, ROP, EOQ, CO2e, TCO, VRP, intermodal, reefer), section-aware overlapping chunking, indirect prompt-injection chunk screening, and Recall@3 / MRR@3 / nDCG@3 metrics.
- **Parameterised Safe Text-to-SQL (`sql_agent.py`)**: Real monotonic-clock SQLite timeout handler (fixing v0.1.0 no-op stub), parameterised filter extraction (region, mode, supplier, month, top-N), `suppliers` risk table, schema introspection, and expanded analytical templates.
- **Expanded Supply Chain Optimisers (`optimiser.py`)**: Freight mode Pareto optimality + carbon-price sensitivity + multi-objective scoring (wired into the agent planner), Pareto ABC inventory classification, and service-level sensitivity analysis.
- **Full MCP Server (`mcp_server.py`)**: Expanded from 5 to 8 allow-listed tools plus MCP `resources/list`, `resources/read`, `prompts/list`, and `prompts/get`.
- **Hardened Guardrails (`guardrails.py`)**: Unicode NFKC + zero-width normalisation, embedded base64 injection decoding, indirect chunk screening, expanded UK PII redaction (postcodes, IBAN), and SQLite catalogue probing blocks.
- **64-Case Golden Eval Harness (`evals.py`)**: Expanded from 30 to 64 cases across 7 categories with IR metrics, faithfulness reporting, `--strict` CI regression gate, and reproducible chart generation (`scripts/generate_charts.py`).
- **GitHub Engineering Features**: Multi-Python CI matrix (3.11–3.13) with Ruff, pytest coverage, eval gate, and Docker build check; tag-triggered Release workflow; Dependabot; Issue & PR templates; `SECURITY.md` and `CONTRIBUTING.md`.

### Fixed
- Replaced no-op SQLite progress handler (`if False`) with a real wall-clock timeout.
- Wired `compare_freight_modes` into the agent planner (`optimiser_freight` node).
- Enforced input screening and PII redaction on `GET /sql`.
- Eliminated hardcoded critic exception constants by storing cited excerpts directly in researcher evidence.

## [0.1.0] - 2026-12-27

- Initial release with hybrid BM25+TF-IDF retrieval, read-only SQLite text-to-SQL, EOQ/2-opt/freight optimisers, 5-tool MCP server, FastAPI API, guardrails, in-memory human approval gate, and 30-case golden eval harness.
