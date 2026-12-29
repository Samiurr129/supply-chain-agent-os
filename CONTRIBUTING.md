# Contributing

Contributions that strengthen reliability, evaluation coverage, safety guardrails, or supply-chain optimisation models are welcome.

## Local Setup

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements-dev.txt
```

## Verification Before Opening a PR

Every pull request must pass all four local checks:

```bash
ruff check src tests scripts
PYTHONPATH=src python -m pytest -q --cov=supply_chain_agent_os
PYTHONPATH=src python -m supply_chain_agent_os.evals --strict
```

## Standards

- Keep the default mode **deterministic, offline, and $0.00** (no mandatory API keys).
- Any optional LLM integration must sit behind `llm.LLMProvider` and pass through the exact same guardrails, read-only SQL validator, critic, and human approval gate.
- Label all synthetic datasets and illustrative freight factors transparently.
- Add unit tests and golden eval cases (`data/eval_cases.json`) for every new capability.
