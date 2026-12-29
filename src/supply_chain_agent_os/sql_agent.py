"""Text-to-SQL analyst: parameterised intent templates (+ optional LLM) -> read-only SQLite with real timeout.

Deterministic template generation is the default ($0, zero API key, fully auditable).
Every query — template or optional LLM — passes through validate_sql() and executes on
a URI read-only connection (?mode=ro) with a real monotonic wall-clock timeout and row cap.
"""

from __future__ import annotations

import re
import sqlite3
import time
from typing import Any

from .data import MODES, REGIONS, SUPPLIERS
from .guardrails import validate_sql
from .llm import LLMProvider

SCHEMA: dict[str, list[str]] = {
    "shipments": [
        "id",
        "supplier",
        "region",
        "mode",
        "status",
        "cost_gbp",
        "weight_kg",
        "lead_time_days",
        "late",
        "ship_month",
    ],
    "inventory": ["sku", "name", "stock", "reorder_point", "unit_cost_gbp", "annual_demand"],
    "orders": ["id", "region", "revenue_gbp", "order_month"],
    "suppliers": ["supplier", "region", "tier", "risk_score", "on_time_target_pct"],
}


def _extract_filters(question: str) -> dict[str, Any]:
    q = question.lower()
    filters: dict[str, Any] = {}
    for region in REGIONS:
        if re.search(rf"\b{re.escape(region.lower())}\b", q):
            filters["region"] = region
            break
    for mode in MODES:
        if re.search(rf"\b{re.escape(mode)}\b", q):
            filters["mode"] = mode
            break
    for supplier in SUPPLIERS:
        if supplier.lower() in q:
            filters["supplier"] = supplier
            break
    month_m = re.search(r"\b(2026-(?:0[1-9]|1[0-2]))\b", q)
    if month_m:
        filters["month"] = month_m.group(1)
    top_m = re.search(r"\btop\s+(\d{1,2})\b", q)
    if top_m:
        filters["limit"] = max(1, min(int(top_m.group(1)), 50))
    return filters


def _build_where(clauses: list[tuple[str, Any]]) -> tuple[str, list[Any]]:
    active = [(expr, val) for expr, val in clauses if val is not None]
    if not active:
        return "", []
    sql = " WHERE " + " AND ".join(expr for expr, _ in active)
    params = [val for _, val in active]
    return sql, params


def question_to_sql(question: str) -> tuple[str | None, list[Any]]:
    """Map natural-language supply-chain question to a safe parameterised SQL SELECT query."""
    q = question.lower()
    f = _extract_filters(question)

    # Supplier risk & profiles
    if re.search(r"supplier risk|risk score|highest risk|tier.*supplier|supplier tier", q):
        where, params = _build_where([("region = ?", f.get("region"))])
        return (
            f"SELECT supplier, region, tier, risk_score, on_time_target_pct FROM suppliers{where} ORDER BY risk_score DESC",
            params,
        )

    # Late rate / late shipments by supplier
    if re.search(r"late shipments? by supplier|late.*supplier|supplier.*late|on[- ]time.*supplier", q):
        where, params = _build_where(
            [("region = ?", f.get("region")), ("mode = ?", f.get("mode")), ("ship_month = ?", f.get("month"))]
        )
        return (
            "SELECT supplier, SUM(late) AS late_shipments, COUNT(*) AS total, "
            f"ROUND(100.0 * SUM(late) / COUNT(*), 1) AS late_pct FROM shipments{where} "
            "GROUP BY supplier ORDER BY late_shipments DESC",
            params,
        )

    # Late shipments by mode or region
    if re.search(r"late shipments? by mode|late.*mode", q):
        where, params = _build_where([("region = ?", f.get("region"))])
        return (
            "SELECT mode, SUM(late) AS late_shipments, COUNT(*) AS total, "
            f"ROUND(100.0 * SUM(late) / COUNT(*), 1) AS late_pct FROM shipments{where} "
            "GROUP BY mode ORDER BY late_pct DESC",
            params,
        )

    if re.search(r"late shipments? by region|late.*region", q):
        where, params = _build_where([("mode = ?", f.get("mode"))])
        return (
            "SELECT region, SUM(late) AS late_shipments, COUNT(*) AS total, "
            f"ROUND(100.0 * SUM(late) / COUNT(*), 1) AS late_pct FROM shipments{where} "
            "GROUP BY region ORDER BY late_pct DESC",
            params,
        )

    # Shipments by mode
    if re.search(r"shipments? by mode|count.*mode", q):
        where, params = _build_where(
            [("region = ?", f.get("region")), ("supplier = ?", f.get("supplier")), ("ship_month = ?", f.get("month"))]
        )
        return (
            f"SELECT mode, COUNT(*) AS shipments FROM shipments{where} GROUP BY mode ORDER BY shipments DESC",
            params,
        )

    # Shipments by region
    if re.search(r"shipments? by region|count.*region", q):
        where, params = _build_where(
            [("mode = ?", f.get("mode")), ("supplier = ?", f.get("supplier")), ("ship_month = ?", f.get("month"))]
        )
        return (
            f"SELECT region, COUNT(*) AS shipments FROM shipments{where} GROUP BY region ORDER BY shipments DESC",
            params,
        )

    # Shipments by month / monthly shipments
    if re.search(r"shipments? by month|monthly shipments?", q):
        where, params = _build_where([("region = ?", f.get("region")), ("mode = ?", f.get("mode"))])
        return (
            f"SELECT ship_month, COUNT(*) AS shipments, ROUND(SUM(cost_gbp), 2) AS total_cost_gbp "
            f"FROM shipments{where} GROUP BY ship_month ORDER BY ship_month ASC",
            params,
        )

    # Shipments by status
    if re.search(r"shipments? by status|status breakdown", q):
        where, params = _build_where([("region = ?", f.get("region")), ("mode = ?", f.get("mode"))])
        return (
            f"SELECT status, COUNT(*) AS shipments FROM shipments{where} GROUP BY status ORDER BY shipments DESC",
            params,
        )

    # Average lead time by mode / supplier
    if re.search(r"average lead time by mode|lead time.*mode", q):
        where, params = _build_where([("region = ?", f.get("region"))])
        return (
            f"SELECT mode, ROUND(AVG(lead_time_days), 2) AS avg_lead_days FROM shipments{where} "
            "GROUP BY mode ORDER BY avg_lead_days ASC",
            params,
        )

    if re.search(r"lead time.*supplier|supplier.*lead time", q):
        where, params = _build_where([("mode = ?", f.get("mode"))])
        return (
            f"SELECT supplier, ROUND(AVG(lead_time_days), 2) AS avg_lead_days, COUNT(*) AS shipments "
            f"FROM shipments{where} GROUP BY supplier ORDER BY avg_lead_days DESC",
            params,
        )

    # Shipping cost by supplier / mode / region
    if re.search(r"(total |shipping )?cost by supplier|spend.*supplier|cost.*supplier", q):
        where, params = _build_where(
            [("region = ?", f.get("region")), ("mode = ?", f.get("mode")), ("ship_month = ?", f.get("month"))]
        )
        return (
            f"SELECT supplier, ROUND(SUM(cost_gbp), 2) AS total_cost_gbp, COUNT(*) AS shipments "
            f"FROM shipments{where} GROUP BY supplier ORDER BY total_cost_gbp DESC",
            params,
        )

    if re.search(r"(total |shipping )?cost by mode|spend.*mode", q):
        where, params = _build_where([("region = ?", f.get("region"))])
        return (
            f"SELECT mode, ROUND(SUM(cost_gbp), 2) AS total_cost_gbp, ROUND(AVG(cost_gbp), 2) AS avg_cost_gbp "
            f"FROM shipments{where} GROUP BY mode ORDER BY total_cost_gbp DESC",
            params,
        )

    # Inventory queries
    if re.search(r"below reorder|reorder point|low stock|stockout", q):
        limit = f.get("limit", 20)
        return (
            "SELECT sku, name, stock, reorder_point, (reorder_point - stock) AS deficit "
            "FROM inventory WHERE stock < reorder_point ORDER BY deficit DESC LIMIT ?",
            [limit],
        )

    if re.search(r"inventory value|stock value|highest value sku|top.*skus?|annual demand", q):
        limit = f.get("limit", 10)
        return (
            "SELECT sku, name, stock, unit_cost_gbp, annual_demand, "
            "ROUND(stock * unit_cost_gbp, 2) AS stock_value_gbp, "
            "ROUND(annual_demand * unit_cost_gbp, 2) AS annual_usage_value_gbp "
            "FROM inventory ORDER BY annual_usage_value_gbp DESC LIMIT ?",
            [limit],
        )

    # Revenue / orders
    if re.search(r"monthly revenue|revenue by month|orders? by month", q):
        where, params = _build_where([("region = ?", f.get("region"))])
        return (
            f"SELECT order_month, COUNT(*) AS orders, ROUND(SUM(revenue_gbp), 2) AS revenue_gbp "
            f"FROM orders{where} GROUP BY order_month ORDER BY order_month ASC",
            params,
        )

    if re.search(r"revenue by region|orders? by region|average order value", q):
        where, params = _build_where([("order_month = ?", f.get("month"))])
        return (
            f"SELECT region, COUNT(*) AS orders, ROUND(SUM(revenue_gbp), 2) AS revenue_gbp, "
            f"ROUND(AVG(revenue_gbp), 2) AS avg_order_gbp FROM orders{where} GROUP BY region ORDER BY revenue_gbp DESC",
            params,
        )

    # Delayed / total / average shipment aggregates
    if re.search(r"delayed shipments?", q):
        where, params = _build_where([("region = ?", f.get("region")), ("mode = ?", f.get("mode"))])
        extra = " AND status = 'delayed'" if where else " WHERE status = 'delayed'"
        return f"SELECT status, COUNT(*) AS shipments FROM shipments{where}{extra} GROUP BY status", params

    if re.search(r"how many shipments|total shipments|number of shipments", q):
        where, params = _build_where(
            [("region = ?", f.get("region")), ("mode = ?", f.get("mode")), ("supplier = ?", f.get("supplier")), ("ship_month = ?", f.get("month"))]
        )
        return f"SELECT COUNT(*) AS total_shipments FROM shipments{where}", params

    if re.search(r"average (shipping )?cost", q):
        where, params = _build_where([("region = ?", f.get("region")), ("mode = ?", f.get("mode"))])
        return f"SELECT ROUND(AVG(cost_gbp), 2) AS avg_cost_gbp FROM shipments{where}", params

    if re.search(r"total revenue|how many orders|number of orders", q):
        where, params = _build_where([("region = ?", f.get("region")), ("order_month = ?", f.get("month"))])
        return (
            f"SELECT COUNT(*) AS total_orders, ROUND(SUM(revenue_gbp), 2) AS total_revenue_gbp FROM orders{where}",
            params,
        )

    return None, []


def get_schema(db_path: str) -> dict[str, Any]:
    """Return declared schema and live row counts from the read-only SQLite database."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables: dict[str, dict[str, Any]] = {}
        for table, cols in SCHEMA.items():
            count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            tables[table] = {"columns": cols, "row_count": int(count)}
        return {"database": "synthetic sample SQLite (read-only)", "tables": tables}
    finally:
        con.close()


def execute_readonly(
    db_path: str,
    sql: str,
    params: list[Any] | tuple[Any, ...] = (),
    max_rows: int = 100,
    timeout_ms: int = 2000,
) -> dict[str, Any]:
    """Execute a validated single SELECT query on a read-only SQLite connection with real wall-clock timeout."""
    ok, reason = validate_sql(sql)
    if not ok:
        return {"ok": False, "error": reason, "rows": [], "columns": []}

    deadline = time.monotonic() + (timeout_ms / 1000.0)
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)
    try:
        cur = con.execute(sql, tuple(params))
        cols = [d[0] for d in (cur.description or [])]
        rows = [dict(zip(cols, r, strict=False)) for r in cur.fetchmany(max_rows)]
        return {"ok": True, "error": None, "rows": rows, "columns": cols}
    except sqlite3.OperationalError as exc:
        msg = "query timed out" if "interrupted" in str(exc).lower() else str(exc)
        return {"ok": False, "error": msg, "rows": [], "columns": []}
    except sqlite3.Error as exc:
        return {"ok": False, "error": str(exc), "rows": [], "columns": []}
    finally:
        con.close()


def answer_question(
    db_path: str,
    question: str,
    llm_provider: LLMProvider | None = None,
) -> dict[str, Any]:
    """Translate a question to safe read-only SQL (template first, optional LLM fallback) and run it."""
    sql, params = question_to_sql(question)
    source = "template"

    if sql is None and llm_provider is not None:
        resp = llm_provider.complete(
            system_prompt=(
                "Write a single SQLite SELECT query for the schema: "
                f"{SCHEMA}. Return ONLY raw SQL, no markdown or explanation."
            ),
            user_prompt=question,
            max_tokens=180,
        )
        if resp and resp.text:
            candidate = resp.text.strip().strip("`").removeprefix("sql").strip()
            sql, params, source = candidate, [], f"llm:{resp.model}"

    if sql is None:
        return {
            "ok": False,
            "sql": None,
            "params": [],
            "source": "unmapped",
            "rows": [],
            "columns": [],
            "answer": (
                "I cannot map that question to a safe query yet. Try asking about shipments by mode, "
                "region or month, lead time, late shipments, supplier risk, cost by supplier, "
                "low stock, inventory value, or revenue by region/month."
            ),
        }

    result = execute_readonly(db_path, sql, params=params)
    result["sql"] = sql
    result["params"] = params
    result["source"] = source
    result["answer"] = (
        f"Query returned {len(result['rows'])} row(s) from the synthetic database."
        if result["ok"]
        else f"Query blocked: {result['error']}"
    )
    return result
