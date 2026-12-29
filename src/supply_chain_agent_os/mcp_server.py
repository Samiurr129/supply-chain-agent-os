"""MCP server: Model Context Protocol tools over stdio JSON-RPC 2.0.

Minimal dependency-free implementation of the MCP handshake
(initialize, tools/list, tools/call) so any MCP client can call the same
typed tools the agents use. Run: python -m supply_chain_agent_os.mcp_server
"""
import json, sys, pathlib
from .data import build_database, load_documents
from .retrieval import HybridRetriever, chunk_document
from .guardrails import check_tool
from . import sql_agent, optimiser

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOLS = [
    {"name":"search_documents","description":"Hybrid BM25+TF-IDF search over sample supply-chain documents, returns cited chunks",
     "inputSchema":{"type":"object","properties":{"query":{"type":"string"},"k":{"type":"integer"}},"required":["query"]}},
    {"name":"query_supply_chain","description":"Natural-language question to safe read-only SQL over the synthetic database",
     "inputSchema":{"type":"object","properties":{"question":{"type":"string"}},"required":["question"]}},
    {"name":"optimise_inventory","description":"EOQ, safety stock and reorder point",
     "inputSchema":{"type":"object","properties":{"annual_demand":{"type":"number"},"order_cost":{"type":"number"},
        "holding_cost_per_unit":{"type":"number"},"daily_demand_std":{"type":"number"},"lead_time_days":{"type":"number"}},
        "required":["annual_demand","order_cost","holding_cost_per_unit","daily_demand_std","lead_time_days"]}},
    {"name":"plan_route","description":"Nearest-neighbour + 2-opt route plan, coordinates in km",
     "inputSchema":{"type":"object","properties":{"depot":{"type":"array"},"stops":{"type":"array"}},"required":["depot","stops"]}},
    {"name":"compare_freight_modes","description":"Cost, CO2e and transit time by freight mode (illustrative synthetic factors)",
     "inputSchema":{"type":"object","properties":{"distance_km":{"type":"number"},"weight_tonnes":{"type":"number"}},
        "required":["distance_km","weight_tonnes"]}},
]

class ToolBox:
    def __init__(self, sample_dir=None, db_path=None):
        sample_dir = sample_dir or ROOT/"data"/"sample"
        chunks = []
        for doc_id, title, text in load_documents(sample_dir):
            chunks += chunk_document(doc_id, title, text)
        self.retriever = HybridRetriever(chunks)
        self.db_path = db_path or build_database(ROOT/"data"/"sample"/"supply_chain.db")
    def call(self, name, args):
        if not check_tool(name):
            raise ValueError(f"tool not in allow-list: {name}")
        if name == "search_documents":
            return self.retriever.answer(args["query"], k=int(args.get("k",3)))
        if name == "query_supply_chain":
            return sql_agent.answer_question(self.db_path, args["question"])
        if name == "optimise_inventory":
            return optimiser.inventory_policy(**{k:float(v) for k,v in args.items()})
        if name == "plan_route":
            return optimiser.plan_route(tuple(args["depot"]), [tuple(s) for s in args["stops"]])
        if name == "compare_freight_modes":
            return optimiser.compare_freight_modes(float(args["distance_km"]), float(args["weight_tonnes"]))
        raise ValueError(f"unknown tool {name}")

def handle(box, msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"jsonrpc":"2.0","id":mid,"result":{"protocolVersion":"2024-11-05",
                "capabilities":{"tools":{}},"serverInfo":{"name":"supply-chain-agent-os","version":"0.1.0"}}}
    if method == "tools/list":
        return {"jsonrpc":"2.0","id":mid,"result":{"tools":TOOLS}}
    if method == "tools/call":
        params = msg.get("params",{})
        try:
            out = box.call(params.get("name",""), params.get("arguments",{}))
            return {"jsonrpc":"2.0","id":mid,"result":{"content":[{"type":"text","text":json.dumps(out,default=str)}],"isError":False}}
        except Exception as exc:
            return {"jsonrpc":"2.0","id":mid,"result":{"content":[{"type":"text","text":str(exc)}],"isError":True}}
    if mid is None:
        return None
    return {"jsonrpc":"2.0","id":mid,"error":{"code":-32601,"message":f"method not found: {method}"}}

def main():
    box = ToolBox()
    for line in sys.stdin:
        if not line.strip(): continue
        resp = handle(box, json.loads(line))
        if resp is not None:
            sys.stdout.write(json.dumps(resp)+"\n"); sys.stdout.flush()

if __name__ == "__main__":
    main()
