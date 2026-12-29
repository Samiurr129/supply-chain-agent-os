# Security Policy

## Supported versions

Security fixes are applied to the latest code on the `main` branch. Older tags and branches are not maintained separately.

## Safety boundaries by design

Supply Chain Agent OS enforces defence in depth across the CLI, FastAPI, Web UI and MCP server:

1. **Read-only SQL execution:** queries pass `validate_sql()` (single `SELECT`/`WITH`, no DDL/DML, no comments, no catalogue probing) and run through SQLite read-only mode with a monotonic wall-clock timeout and row cap.
2. **Prompt-injection screening:** input is NFKC-normalised, stripped of zero-width characters, checked for embedded base64 payloads and screened before planning. Retrieved RAG chunks are screened for indirect prompt injection before answer synthesis.
3. **PII redaction:** emails, UK mobile numbers, card numbers, NI numbers, UK postcodes and GB IBANs are redacted before processing and logging.
4. **Strict tool allow-list:** MCP `tools/call` rejects tools outside `guardrails.ALLOWED_TOOLS`.
5. **Single-use human approval:** external actions (`write_report`, `send_email`, `place_order`) halt at `pending_approval`. Decisions are atomic, cannot be replayed and approved actions are simulated locally; nothing is transmitted externally.
6. **Secret hygiene:** API keys belong in environment variables or a local `.env` file, never in source code, issues, logs or pull requests. `.env` is git-ignored and `.env.example` contains placeholders only.
7. **Supply-chain monitoring:** Dependabot monitors Python packages, GitHub Actions and Docker. GitHub CodeQL default setup analyses the code (no duplicate advanced-setup workflow is committed). Workflows use least-privilege permissions.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub Security Advisories:
https://github.com/Samiurr129/supply-chain-agent-os/security/advisories/new

Do not post exploit payloads, credentials or personal data in a public issue. Include the affected file or endpoint, reproduction steps using synthetic data, expected behaviour and actual behaviour.
