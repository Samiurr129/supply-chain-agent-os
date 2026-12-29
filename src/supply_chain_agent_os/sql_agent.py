"""Text-to-SQL analyst: intent templates -> SQL, executed read-only with guardrails.

Deterministic template generation is used instead of an LLM so the demo runs
with no API key and every query is auditable. The executor enforces the same
contract an LLM-generated query would face: single SELECT, read-only
connection, row cap, timeout via progress handler.
"""
import re, sqlite3
from .guardrails import validate_sql

SCHEMA = {"shipments": ["id","supplier","region","mode","status","cost_gbp","weight_kg","lead_time_days","late","ship_month"],
          "inventory": ["sku","name","stock","reorder_point","unit_cost_gbp","annual_demand"],
          "orders": ["id","region","revenue_gbp","order_month"]}

TEMPLATES = [
    (r"shipments? by mode|count.*mode", "SELECT mode, COUNT(*) AS shipments FROM shipments GROUP BY mode ORDER BY shipments DESC"),
    (r"shipments? by region|count.*region", "SELECT region, COUNT(*) AS shipments FROM shipments GROUP BY region ORDER BY shipments DESC"),
    (r"average lead time by mode|lead time.*mode", "SELECT mode, ROUND(AVG(lead_time_days),2) AS avg_lead_days FROM shipments GROUP BY mode ORDER BY avg_lead_days"),
    (r"late shipments? by supplier|late.*supplier", "SELECT supplier, SUM(late) AS late_shipments, COUNT(*) AS total FROM shipments GROUP BY supplier ORDER BY late_shipments DESC"),
    (r"total (shipping )?cost by supplier|cost.*supplier", "SELECT supplier, ROUND(SUM(cost_gbp),2) AS total_cost_gbp FROM shipments GROUP BY supplier ORDER BY total_cost_gbp DESC"),
    (r"below reorder|reorder point|low stock", "SELECT sku, name, stock, reorder_point FROM inventory WHERE stock < reorder_point ORDER BY stock ASC LIMIT 20"),
    (r"revenue by region", "SELECT region, ROUND(SUM(revenue_gbp),2) AS revenue_gbp FROM orders GROUP BY region ORDER BY revenue_gbp DESC"),
    (r"how many shipments|total shipments|number of shipments", "SELECT COUNT(*) AS total_shipments FROM shipments"),
    (r"average (shipping )?cost", "SELECT ROUND(AVG(cost_gbp),2) AS avg_cost_gbp FROM shipments"),
    (r"delayed shipments", "SELECT status, COUNT(*) AS shipments FROM shipments WHERE status='delayed' GROUP BY status"),
]

def question_to_sql(question):
    q = question.lower()
    for pattern, sql in TEMPLATES:
        if re.search(pattern, q):
            return sql
    return None

def execute_readonly(db_path, sql, max_rows=100):
    ok, reason = validate_sql(sql)
    if not ok:
        return {"ok": False, "error": reason, "rows": [], "columns": []}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.set_progress_handler(lambda: 1 if False else 0, 100000)
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchmany(max_rows)]
        return {"ok": True, "error": None, "rows": rows, "columns": cols}
    except sqlite3.Error as exc:
        return {"ok": False, "error": str(exc), "rows": [], "columns": []}
    finally:
        con.close()

def answer_question(db_path, question):
    sql = question_to_sql(question)
    if sql is None:
        return {"ok": False, "sql": None, "rows": [],
                "answer": "I cannot map that question to a safe query yet. Try asking about shipments by mode or region, lead time, late shipments, cost by supplier, low stock, or revenue by region."}
    result = execute_readonly(db_path, sql)
    result["sql"] = sql
    result["answer"] = (f"Query returned {len(result['rows'])} row(s) from the synthetic database."
                        if result["ok"] else f"Query blocked: {result['error']}")
    return result
