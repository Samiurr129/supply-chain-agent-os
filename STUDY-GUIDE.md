# Study guide: Supply Chain Agent OS (v0.2.0)

Shortest path to explain this repository in a technical interview or design review. Project first, then theory.

## One-sentence story

"A production-style multi-agent supply-chain system where a planner routes questions across hybrid RAG, parameterised read-only SQL, and inventory/route/freight optimisers, a critic scores numeric faithfulness, external actions halt at a persistent SQLite human-approval gate, and a 64-case golden eval harness with CI regression gates proves it works — running locally at $0.00 with an optional pluggable LLM adapter."

## The four layers

1. **Software core & UX** — FastAPI, SSE step streaming, built-in interactive Web Dashboard (`/`), Pydantic v2 schemas, persistent SQLite audit store, pytest + coverage, Ruff, Docker, GitHub Actions matrix CI (Python 3.11–3.13).
2. **Production RAG** — Hybrid BM25 + TF-IDF cosine behind a swappable `VectorBackend` protocol, reciprocal-rank fusion (RRF), domain synonym expansion (BEV, H2/FCEV, ROP, EOQ, intermodal, reefer), section-aware overlapping chunking, indirect-injection chunk screening, citations, calibrated refusal, and Recall@3 / MRR@3 / nDCG@3 metrics.
3. **Agents + Full MCP** — Typed planner/researcher/analyst/optimiser/critic state machine, persistent single-use human approval gate, optional `LLMProvider` adapter, and a zero-dependency MCP JSON-RPC 2.0 server exposing 8 allow-listed tools, resources (`schema`, `eval-report`, docs), and prompt templates.
4. **Evals & LLMOps** — 64 golden cases across 7 categories, numeric faithfulness scoring, per-step latency p50/p95 tracing, cost reporting, and reproducible chart generation.

## Key formulas by hand

- **BM25 term score**: `IDF * f*(k1+1) / (f + k1*(1 - b + b * doclen/avglen))`, `k1=1.5`, `b=0.75`.
- **TF-IDF weight**: `(1 + ln tf) * IDF`, L2-normalised cosine similarity.
- **Reciprocal Rank Fusion (RRF)**: `score += 1 / (60 + rank)` across BM25 and vector rankings.
- **IR quality**: `MRR@k = 1 / rank`, `nDCG@k = 1 / log2(rank + 1)` for single-relevant-doc ranking.
- **EOQ**: `sqrt(2 * annual_demand * order_cost / holding_cost)`. Example: `sqrt(2*5000*60/4.5) = 365.1` units.
- **Safety stock & ROP**: `SS = z * daily_std * sqrt(lead_time)`, `ROP = daily_demand * lead_time + SS`.
- **ABC Pareto**: sort SKUs by `annual_demand * unit_cost`; A ≤ 80% cumulative value, B ≤ 95%, C > 95%.
- **2-opt routing**: iteratively reverse tour segments whenever Euclidean distance decreases until local optimum.
- **Carbon-adjusted freight cost**: `direct_cost + (co2e_kg / 1000) * carbon_price_gbp_per_tonne`, plus Pareto frontier check across `(cost, CO2e, transit_days)`.

## Safety & governance story (what interviewers probe)

- **SQL**: single `SELECT`/`WITH` only, DDL/DML/PRAGMA/catalogue tables blocked, comments blocked, parameterised `?` bindings, SQLite `?mode=ro` read-only URI, row cap, and a **real monotonic wall-clock timeout** in `set_progress_handler`.
- **Prompt & indirect injection**: NFKC normalisation, zero-width stripping, embedded base64 payload decoding, plus chunk-level screening before RAG synthesis.
- **PII redaction**: emails, UK mobile numbers, cards, NI numbers, UK postcodes, and GB IBANs redacted prior to planning and logging.
- **Tools**: strict allow-list enforced by MCP `tools/call`.
- **External actions**: halt at `pending_approval` in an isolated SQLite `audit.db` with TTL and atomic `UPDATE ... WHERE status = 'pending'` replay protection.
- **Grounding**: critic verifies numeric claims trace directly to evidence excerpts and computes `faithfulness_score`.

## Honest limits (state proactively)

- Default agents are deterministic (optional OpenAI-compatible/Ollama LLM adapter is disabled unless configured).
- Template SQL covers listed analytical intents; unmapped queries explicitly decline rather than guessing (unless an LLM provider is configured, in which case output still passes `validate_sql` and read-only execution).
- TF-IDF + synonym expansion handles domain abbreviations cleanly but is not a dense neural embedding model (swap behind `VectorBackend` when scaling).
- All documents, SQLite rows, and freight mode factors are synthetic sample data.
- 64 golden cases act as a fast deterministic regression gate, not a real-world benchmark.
