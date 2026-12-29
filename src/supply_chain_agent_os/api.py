"""FastAPI layer. Run: uvicorn supply_chain_agent_os.api:app --port 8000"""
import pathlib
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from .agents import SupplyChainAgentOS
from .mcp_server import ToolBox, TOOLS
from .guardrails import screen_input

ROOT = pathlib.Path(__file__).resolve().parents[2]
box = ToolBox()
agent = SupplyChainAgentOS(box.retriever, box.db_path)
app = FastAPI(title="Supply Chain Agent OS", version="0.1.0",
              description="Multi-agent supply-chain system. Synthetic sample data only.")

class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    requested_action: str = ""
class Approve(BaseModel):
    run_id: str; approved: bool = True
class Inventory(BaseModel):
    annual_demand: float; order_cost: float; holding_cost_per_unit: float
    daily_demand_std: float; lead_time_days: float
class Freight(BaseModel):
    distance_km: float; weight_tonnes: float

@app.get("/health")
def health(): return {"status":"ok","data":"synthetic sample","tools":[t["name"] for t in TOOLS]}

@app.post("/agents/run")
def run_agent(body: Ask):
    return agent.run(body.question, requested_action=body.requested_action)

@app.post("/agents/approve")
def approve(body: Approve):
    out = agent.approve(body.run_id, body.approved)
    if not out.get("ok"): raise HTTPException(404, out["error"])
    return out

@app.get("/search")
def search(q: str, k: int = 3):
    allowed, _ = screen_input(q)
    if not allowed: raise HTTPException(400, "blocked by guardrails")
    return box.call("search_documents", {"query":q,"k":k})

@app.get("/sql")
def sql(q: str): return box.call("query_supply_chain", {"question":q})

@app.post("/optimise/inventory")
def inventory(body: Inventory):
    try: return box.call("optimise_inventory", body.model_dump())
    except ValueError as exc: raise HTTPException(422, str(exc))

@app.post("/freight/compare")
def freight(body: Freight):
    try: return box.call("compare_freight_modes", body.model_dump())
    except ValueError as exc: raise HTTPException(422, str(exc))
