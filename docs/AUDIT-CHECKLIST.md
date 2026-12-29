# External audit checklist (v0.2.0)

For an independent reviewer (human or AI) auditing this repo before publication or release.

## Claims to verify
- [ ] README metrics match `docs/eval-results.json` and a fresh `make eval` run.
- [ ] Test count and coverage in README match `pytest -q --cov=supply_chain_agent_os` output.
- [ ] No invented users, clients, accuracy, or cost claims anywhere.
- [ ] Synthetic data labelled in `README.md`, `data/sample/README.md`, API `/health`, and freight outputs.

## Code & safety checks
- [ ] SQL executor is genuinely read-only (`?mode=ro`) and aborts runaway queries via its real monotonic wall-clock timeout.
- [ ] Guardrail patterns block direct, zero-width obfuscated, and base64-encoded injections without blocking normal supply-chain questions.
- [ ] Indirect prompt-injection filter removes poisoned RAG chunks before answer synthesis.
- [ ] PII redaction strips emails, UK phone numbers, cards, NI numbers, UK postcodes, and GB IBANs.
- [ ] Persistent SQLite approval gate cannot be bypassed or decided twice (even across restarts).
- [ ] MCP server enforces `ALLOWED_TOOLS`, rejects unlisted tools, and exposes `resources` and `prompts`.
- [ ] `GET /sql` and `GET /search` enforce input guardrails and PII redaction.
- [ ] No secrets, API keys, or personal data in any file or filename.
- [ ] No third-party assistant branding in code, docs, or comments.

## Run checks
- [ ] Clean clone: `pip install -r requirements-dev.txt`, `ruff check src tests scripts`, `pytest`, `make eval`, CLI demo, API `/` & `/health`, Docker build.
- [ ] CI matrix workflow (Python 3.11, 3.12, 3.13 + Docker build) passes on a fresh push.
- [ ] README commands work exactly as written.

## Known limits (disclosed in README)
Deterministic default agents (optional LLM provider off by default), template SQL scope, TF-IDF vector backend behind swappable `VectorBackend` protocol, synthetic data & illustrative freight factors, 64-case golden eval regression gate.
