## Summary
- Describe the change and why it improves reliability, safety, or supply-chain analytics.

## Verification Checklist
- [ ] `ruff check src tests scripts` passes with zero warnings.
- [ ] `PYTHONPATH=src python -m pytest -q` passes locally.
- [ ] `PYTHONPATH=src python -m supply_chain_agent_os.evals --strict` passes with updated `docs/eval-results.json`.
- [ ] All synthetic data and illustrative freight factors remain clearly labelled.
- [ ] No secrets, API keys, or personal data included in code, logs, or tests.
- [ ] Guardrails (SQL read-only, injection screening, tool allow-list, single-use human approval) remain enforced.
