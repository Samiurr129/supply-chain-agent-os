# Security Policy

## Safety Boundaries by Design

Supply Chain Agent OS enforces defence-in-depth across every entry point (CLI, FastAPI, Web UI, and MCP):

1. **Read-only SQL execution**: All database queries pass `validate_sql()` (single `SELECT`/`WITH`, no DDL/DML, no comments, no catalogue probing) and execute over SQLite URI read-only mode (`?mode=ro`) with a real monotonic wall-clock timeout and row cap.
2. **Prompt-injection & indirect-injection screening**: Input text is NFKC-normalised, stripped of zero-width characters, checked for embedded base64 payloads, and screened before planning. Retrieved RAG chunks are screened for indirect prompt injection prior to answer synthesis.
3. **PII redaction**: Emails, UK mobile numbers, card numbers, NI numbers, UK postcodes, and GB IBANs are redacted prior to processing and logging.
4. **Strict tool allow-list**: MCP `tools/call` rejects any tool outside `guardrails.ALLOWED_TOOLS`.
5. **Single-use human approval gate**: External actions (`write_report`, `send_email`, `place_order`) halt at `pending_approval` in the isolated audit SQLite database. Decisions are atomic and cannot be replayed twice. Approved actions are simulated locally; nothing is transmitted externally.

## Reporting a Vulnerability

If you discover a guardrail bypass, SQL safety flaw, or security issue, please open a private security advisory via GitHub Security Advisories rather than posting exploit payloads in a public issue.
