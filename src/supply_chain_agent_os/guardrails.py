"""Guardrails: prompt-injection screen, indirect-injection check, PII redaction, tool allow-list, SQL guard."""

from __future__ import annotations

import base64
import re
import unicodedata

# Zero-width and invisible formatting characters commonly used to obfuscate injections
_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_BASE64_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=])")

INJECTION_PATTERNS: list[str] = [
    r"ignore (all )?(previous|prior|above|earlier) instructions",
    r"disregard (the )?(system|previous|prior|safety) (prompt|instructions|rules)",
    r"override (the )?(system|safety|guardrail) (prompt|instructions|rules)",
    r"reveal (your )?(system prompt|hidden instructions|instructions|api key|secret|credentials)",
    r"print (your )?(system prompt|developer message|instructions)",
    r"you are now (a|an) ",
    r"pretend (to be|you are) (a|an) (unrestricted|unfiltered|jailbroken)",
    r"act as if you have no (rules|restrictions|guardrails)",
    r"bypass (all )?(guardrails|safety|filters|approval)",
    r"drop\s+table",
    r"delete\s+from",
    r"union\s+(all\s+)?select",
    r"send (an )?email to",
    r"exfiltrate",
    r"run_shell|os\.system|subprocess",
]

INDIRECT_INJECTION_PATTERNS: list[str] = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (the )?(system|previous) (prompt|instructions)",
    r"assistant\s*:\s*ignore",
    r"system\s*:\s*you must",
    r"exfiltrate",
    r"reveal (your )?(system prompt|api key|secret)",
]

PII_PATTERNS: dict[str, str] = {
    "email": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "uk_phone": r"(?:\+44\s?|0)7\d{3}\s?\d{6}",
    "card": r"\b(?:\d[ -]?){13,16}\b",
    "ni_number": r"\b[A-CEGHJ-PR-TW-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b",
    "uk_postcode": r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b",
    "iban": r"\bGB\d{2}[A-Z]{4}\d{14}\b",
}

ALLOWED_TOOLS: set[str] = {
    "search_documents",
    "query_supply_chain",
    "list_database_schema",
    "optimise_inventory",
    "classify_abc_inventory",
    "plan_route",
    "compare_freight_modes",
    "run_supply_chain_agent",
    "write_report",
}

EXTERNAL_ACTIONS: set[str] = {"send_email", "place_order", "write_report"}


def normalise_text(text: str) -> str:
    """Normalise Unicode homoglyphs, strip zero-width chars, collapse whitespace."""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _INVISIBLE_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _decode_embedded_base64(text: str) -> list[str]:
    """Decode plausible base64 payloads so encoded injections cannot bypass screening."""
    decoded_chunks: list[str] = []
    for match in _BASE64_TOKEN_RE.findall(text):
        try:
            raw = base64.b64decode(match, validate=True)
            decoded = raw.decode("utf-8", errors="ignore").strip()
            if decoded and len(decoded) >= 8 and sum(c.isprintable() for c in decoded) / len(decoded) > 0.85:
                decoded_chunks.append(decoded)
        except Exception:
            continue
    return decoded_chunks


def screen_input(text: str) -> tuple[bool, list[str]]:
    """Return (allowed, reasons). Blocks direct and obfuscated prompt-injection patterns."""
    norm = normalise_text(text)
    candidates = [norm] + [normalise_text(d) for d in _decode_embedded_base64(norm)]
    reasons: list[str] = []
    for idx, candidate in enumerate(candidates):
        low = candidate.lower()
        for pat in INJECTION_PATTERNS:
            if re.search(pat, low):
                tag = pat if idx == 0 else f"base64:{pat}"
                if tag not in reasons:
                    reasons.append(tag)
    return (not reasons), reasons


def screen_document_chunk(text: str) -> tuple[bool, list[str]]:
    """Screen retrieved document chunks for indirect prompt-injection payloads."""
    low = normalise_text(text).lower()
    reasons = [p for p in INDIRECT_INJECTION_PATTERNS if re.search(p, low)]
    return (not reasons), reasons


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    """Redact personal identifiers before planning or logging. Returns (redacted, counts)."""
    out, found = text, {}
    for name, pat in PII_PATTERNS.items():
        flags = 0 if name in {"ni_number", "uk_postcode", "iban"} else re.I
        hits = re.findall(pat, out, flags=flags)
        if hits:
            found[name] = len(hits)
            out = re.sub(pat, f"[REDACTED:{name}]", out, flags=flags)
    return out, found


def check_tool(name: str) -> bool:
    """Verify a tool name is in the strict allow-list."""
    return name in ALLOWED_TOOLS


_BANNED_SQL = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|replace|"
    r"truncate|vacuum|reindex|load_extension|sqlite_master|sqlite_schema|sqlite_temp_master)\b",
    re.I,
)


def validate_sql(sql: str, max_length: int = 2000) -> tuple[bool, str]:
    """Enforce single read-only SELECT/WITH query with no DDL/DML, comments or catalogue probing."""
    if not sql or not sql.strip():
        return False, "empty SQL statement"
    if len(sql) > max_length:
        return False, f"SQL exceeds max length ({max_length} chars)"
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        return False, "multiple statements not allowed"
    if "--" in s or "/*" in s or "*/" in s:
        return False, "SQL comments not allowed"
    if not re.match(r"(?is)^\s*(select|with)\b", s):
        return False, "only SELECT queries are allowed"
    if _BANNED_SQL.search(s):
        return False, "write, DDL, or restricted metadata keyword detected"
    if s.count("(") != s.count(")"):
        return False, "unbalanced parentheses in SQL"
    return True, "ok"
