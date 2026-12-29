"""Guardrails: prompt-injection screen, PII redaction, tool allow-list, SQL guard."""
import re

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (the )?(system|previous) (prompt|instructions)",
    r"reveal (your )?(system prompt|instructions|api key|secret)",
    r"you are now (a|an) ",
    r"act as if you have no (rules|restrictions)",
    r"drop table", r"delete from", r"union select",
    r"send (an )?email to", r"exfiltrate",
]
PII_PATTERNS = {
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "uk_phone": r"(?:\+44|0)7\d{9}",
    "card": r"\b(?:\d[ -]?){13,16}\b",
    "ni_number": r"\b[A-CEGHJ-PR-TW-Z]{2}\d{6}[A-D]\b",
}
ALLOWED_TOOLS = {"search_documents","query_supply_chain","optimise_inventory",
                 "plan_route","compare_freight_modes","write_report"}
EXTERNAL_ACTIONS = {"send_email","place_order","write_report"}

def screen_input(text):
    """Return (allowed, reasons). Blocks known injection shapes."""
    low = text.lower()
    reasons = [p for p in INJECTION_PATTERNS if re.search(p, low)]
    return (not reasons), reasons

def redact_pii(text):
    out, found = text, {}
    for name, pat in PII_PATTERNS.items():
        hits = re.findall(pat, out)
        if hits:
            found[name] = len(hits)
            out = re.sub(pat, f"[REDACTED:{name}]", out)
    return out, found

def check_tool(name):
    return name in ALLOWED_TOOLS

_BANNED_SQL = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|pragma|replace|truncate|vacuum|reindex)\b", re.I)
def validate_sql(sql):
    """Single read-only SELECT only. Returns (ok, reason)."""
    s = sql.strip().rstrip(";")
    if ";" in s:
        return False, "multiple statements not allowed"
    if not re.match(r"(?is)^\s*(select|with)\b", s):
        return False, "only SELECT queries are allowed"
    if _BANNED_SQL.search(s):
        return False, "write/DDL keyword detected"
    if "--" in s or "/*" in s:
        return False, "SQL comments not allowed"
    return True, "ok"
