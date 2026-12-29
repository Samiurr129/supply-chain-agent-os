# External audit checklist

For an independent reviewer (human or AI) auditing this repo before publication.

## Claims to verify
- [ ] README metrics match `docs/eval-results.json` and a fresh `make eval` run.
- [ ] Test count in README matches `pytest -q` output.
- [ ] No invented users, clients, accuracy or cost claims anywhere.
- [ ] Synthetic data labelled in README, `data/sample/README.md` and freight outputs.

## Code checks
- [ ] SQL executor is genuinely read-only (try a write; expect failure).
- [ ] Guardrail patterns block the 5 eval injection cases without blocking normal questions.
- [ ] Approval gate cannot be bypassed or decided twice.
- [ ] MCP server rejects tools outside the allow-list.
- [ ] No secrets, API keys or personal data in any file or filename.
- [ ] No third-party branding or assistant names in code, docs or comments.

## Run checks
- [ ] Clean clone: install, tests, eval, CLI demo, API `/health`, Docker build.
- [ ] CI workflow passes on a fresh push.
- [ ] README commands work exactly as written.

## Known limits (already disclosed in README)
Deterministic agents, template SQL scope, TF-IDF not neural embeddings,
minimal MCP surface, synthetic data, 30-case eval set.
