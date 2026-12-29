"""FastAPI layer + built-in Web Dashboard + SSE streaming.

Run: PYTHONPATH=src uvicorn supply_chain_agent_os.api:app --port 8000
Open: http://localhost:8000/  (Web UI) or http://localhost:8000/docs (OpenAPI)
"""

from __future__ import annotations

import json
import os
import pathlib
import time
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__, sql_agent
from .guardrails import redact_pii, screen_input
from .mcp_server import TOOLS, ToolBox

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC_INDEX = pathlib.Path(__file__).resolve().parent / "static" / "index.html"

_audit_path = os.getenv("AUDIT_DB_PATH", str(ROOT / "data" / "audit.db"))
box = ToolBox(audit_db_path=_audit_path)
agent = box.agent

app = FastAPI(
    title="Supply Chain Agent OS",
    version=__version__,
    description=(
        "Production-style multi-agent supply-chain & SME freight system with hybrid RAG, "
        "safe text-to-SQL, optimisation tools, MCP server, persistent human approvals, "
        "SSE streaming and a golden eval harness. Synthetic sample data only."
    ),
)


@app.middleware("http")
async def add_telemetry_headers(request: Request, call_next: Any):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    return response


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    requested_action: str = ""


class Approve(BaseModel):
    run_id: str
    approved: bool = True
    decided_by: str = "human"
    reason: str = ""


class Inventory(BaseModel):
    annual_demand: float
    order_cost: float
    holding_cost_per_unit: float
    daily_demand_std: float
    lead_time_days: float
    service_level: float | None = None


class RouteRequest(BaseModel):
    depot: list[float] = Field(min_length=2, max_length=2)
    stops: list[list[float]]


class Freight(BaseModel):
    distance_km: float
    weight_tonnes: float
    carbon_price_gbp_per_tonne: float = 80.0
    weights: dict[str, float] | None = None


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard() -> HTMLResponse:
    if STATIC_INDEX.exists():
        return HTMLResponse(STATIC_INDEX.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Supply Chain Agent OS</h1><p>Open <a href='/docs'>/docs</a>.</p>")


@app.get("/health")
def health() -> dict[str, Any]:
    schema = sql_agent.get_schema(box.db_path)
    return {
        "status": "ok",
        "version": __version__,
        "provider": box.llm_provider.name,
        "model": box.llm_provider.model,
        "data": "synthetic sample",
        "documents": len(box.docs),
        "tools": [t["name"] for t in TOOLS],
        "tables": {k: v["row_count"] for k, v in schema["tables"].items()},
        "audit": box.audit_store.stats(),
    }


@app.post("/agents/run")
def run_agent(body: Ask) -> dict[str, Any]:
    return agent.run(body.question, requested_action=body.requested_action)


@app.post("/agents/stream")
def stream_agent(body: Ask) -> StreamingResponse:
    def event_stream():
        for evt in agent.run_stream(body.question, requested_action=body.requested_action):
            yield f"event: {evt['event']}\ndata: {json.dumps(evt, default=str)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/agents/approve")
def approve(body: Approve) -> dict[str, Any]:
    out = agent.approve(
        body.run_id,
        approved=body.approved,
        decided_by=body.decided_by,
        reason=body.reason,
    )
    if not out.get("ok"):
        raise HTTPException(404, out["error"])
    return out


@app.get("/runs")
def list_runs(limit: int = 30) -> dict[str, Any]:
    return {"runs": box.audit_store.list_runs(limit=limit)}


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    rec = box.audit_store.get_run(run_id)
    if rec is None:
        raise HTTPException(404, "run_id not found")
    return rec


@app.get("/approvals")
def list_approvals(status: str | None = None, limit: int = 50) -> dict[str, Any]:
    return {"approvals": box.audit_store.list_approvals(status=status, limit=limit)}


@app.get("/search")
def search(q: str, k: int = 3) -> dict[str, Any]:
    allowed, _ = screen_input(q)
    if not allowed:
        raise HTTPException(400, "blocked by guardrails")
    cleaned, _ = redact_pii(q)
    return box.call("search_documents", {"query": cleaned, "k": max(1, min(k, 10))})


@app.get("/sql")
def sql(q: str) -> dict[str, Any]:
    allowed, _ = screen_input(q)
    if not allowed:
        raise HTTPException(400, "blocked by guardrails")
    cleaned, _ = redact_pii(q)
    return box.call("query_supply_chain", {"question": cleaned})


@app.get("/sql/schema")
def sql_schema() -> dict[str, Any]:
    return box.call("list_database_schema", {})


@app.post("/optimise/inventory")
def inventory(body: Inventory) -> dict[str, Any]:
    try:
        return box.call("optimise_inventory", body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/optimise/abc")
def abc_inventory() -> dict[str, Any]:
    return box.call("classify_abc_inventory", {})


@app.post("/optimise/route")
def route(body: RouteRequest) -> dict[str, Any]:
    try:
        return box.call("plan_route", body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/freight/compare")
def freight(body: Freight) -> dict[str, Any]:
    try:
        return box.call("compare_freight_modes", body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/evals/summary")
def evals_summary() -> dict[str, Any]:
    report_path = ROOT / "docs" / "eval-results.json"
    if not report_path.exists():
        raise HTTPException(404, "eval-results.json not generated yet; run make eval")
    return json.loads(report_path.read_text(encoding="utf-8"))


@app.get("/metrics")
def metrics() -> dict[str, Any]:
    return {
        "version": __version__,
        "provider": box.llm_provider.name,
        "audit": box.audit_store.stats(),
    }
