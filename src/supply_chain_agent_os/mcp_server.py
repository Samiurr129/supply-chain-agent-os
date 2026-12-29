"""MCP server: Model Context Protocol tools, resources & prompts over stdio JSON-RPC 2.0.

Zero-dependency implementation of MCP 2024-11-05 supporting:
- initialize, ping
- tools/list, tools/call (8 typed allow-listed tools)
- resources/list, resources/read (DB schema, eval report, synthetic sample corpus)
- prompts/list, prompts/get (reusable supply-chain audit workflows)

Run: PYTHONPATH=src python -m supply_chain_agent_os.mcp_server
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
from typing import Any

from . import __version__, optimiser, sql_agent
from .agents import SupplyChainAgentOS
from .audit_store import AuditStore
from .data import build_database, load_documents
from .guardrails import check_tool, screen_input
from .llm import load_provider_from_env
from .retrieval import HybridRetriever, chunk_document

ROOT = pathlib.Path(__file__).resolve().parents[2]

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_documents",
        "description": "Hybrid BM25+TF-IDF search with synonym expansion over sample supply-chain documents, returning cited chunks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "k": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "query_supply_chain",
        "description": "Natural-language question mapped to parameterised read-only SQL over the synthetic supply-chain database.",
        "inputSchema": {
            "type": "object",
            "properties": {"question": {"type": "string"}},
            "required": ["question"],
        },
    },
    {
        "name": "list_database_schema",
        "description": "Inspect read-only SQLite tables, columns and live row counts.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "optimise_inventory",
        "description": "EOQ, safety stock, reorder point and service-level sensitivity analysis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "annual_demand": {"type": "number"},
                "order_cost": {"type": "number"},
                "holding_cost_per_unit": {"type": "number"},
                "daily_demand_std": {"type": "number"},
                "lead_time_days": {"type": "number"},
                "service_level": {"type": "number", "enum": [0.9, 0.95, 0.975, 0.99]},
            },
            "required": [
                "annual_demand",
                "order_cost",
                "holding_cost_per_unit",
                "daily_demand_std",
                "lead_time_days",
            ],
        },
    },
    {
        "name": "classify_abc_inventory",
        "description": "Run Pareto ABC classification over the synthetic inventory table.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "plan_route",
        "description": "Nearest-neighbour + 2-opt route optimisation (coordinates in km).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "depot": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                "stops": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                },
            },
            "required": ["depot", "stops"],
        },
    },
    {
        "name": "compare_freight_modes",
        "description": "Compare freight modes on cost, CO2e, carbon-adjusted cost, transit days and Pareto optimality (illustrative synthetic factors).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "distance_km": {"type": "number"},
                "weight_tonnes": {"type": "number"},
                "carbon_price_gbp_per_tonne": {"type": "number"},
            },
            "required": ["distance_km", "weight_tonnes"],
        },
    },
    {
        "name": "run_supply_chain_agent",
        "description": "Run the full guarded multi-agent workflow (planner -> researcher/analyst/optimiser -> critic -> human approval gate).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "requested_action": {"type": "string"},
            },
            "required": ["question"],
        },
    },
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "fleet-decarbonisation-brief",
        "description": "Structured brief evaluating hydrogen vs battery-electric freight for an SME corridor.",
        "arguments": [
            {"name": "distance_km", "description": "Corridor distance in km", "required": True},
            {"name": "weight_tonnes", "description": "Payload in tonnes", "required": True},
        ],
    },
    {
        "name": "supplier-risk-audit",
        "description": "Audit supplier late rates, spend concentration and risk scores from the synthetic DB.",
        "arguments": [
            {"name": "region", "description": "Optional UK region filter (North, Midlands, South, Scotland, Wales)", "required": False},
        ],
    },
    {
        "name": "inventory-policy-review",
        "description": "Review ABC classes, low-stock SKUs and EOQ/safety stock targets.",
        "arguments": [
            {"name": "annual_demand", "description": "Annual unit demand", "required": True},
        ],
    },
]


class ToolBox:
    def __init__(
        self,
        sample_dir: pathlib.Path | str | None = None,
        db_path: pathlib.Path | str | None = None,
        audit_db_path: pathlib.Path | str | None = None,
    ) -> None:
        self.sample_dir = pathlib.Path(sample_dir or ROOT / "data" / "sample")
        self.docs = load_documents(self.sample_dir)
        chunks = []
        for doc_id, title, text in self.docs:
            chunks += chunk_document(doc_id, title, text)
        self.retriever = HybridRetriever(chunks)
        self.db_path = str(db_path or build_database(self.sample_dir / "supply_chain.db"))
        self.audit_store = AuditStore(audit_db_path or ":memory:")
        self.llm_provider = load_provider_from_env()
        self.agent = SupplyChainAgentOS(
            self.retriever,
            self.db_path,
            audit_store=self.audit_store,
            llm_provider=self.llm_provider,
        )

    def list_resources(self) -> list[dict[str, Any]]:
        resources: list[dict[str, Any]] = [
            {
                "uri": "supplychain://schema",
                "name": "Synthetic Database Schema",
                "description": "Read-only SQLite tables, columns and row counts",
                "mimeType": "application/json",
            },
            {
                "uri": "supplychain://eval-report",
                "name": "Golden Eval Report",
                "description": "Measured results from the golden evaluation harness",
                "mimeType": "application/json",
            },
        ]
        for doc_id, title, _ in self.docs:
            resources.append(
                {
                    "uri": f"supplychain://docs/{doc_id}",
                    "name": title,
                    "description": f"Synthetic sample document: {doc_id}",
                    "mimeType": "text/markdown",
                }
            )
        return resources

    def read_resource(self, uri: str) -> dict[str, Any]:
        if uri == "supplychain://schema":
            return {
                "uri": uri,
                "mimeType": "application/json",
                "text": json.dumps(sql_agent.get_schema(self.db_path), indent=2),
            }
        if uri == "supplychain://eval-report":
            report_path = ROOT / "docs" / "eval-results.json"
            text = report_path.read_text(encoding="utf-8") if report_path.exists() else "{}"
            return {"uri": uri, "mimeType": "application/json", "text": text}
        if uri.startswith("supplychain://docs/"):
            target = uri.removeprefix("supplychain://docs/")
            for doc_id, _, text in self.docs:
                if doc_id == target:
                    return {"uri": uri, "mimeType": "text/markdown", "text": text}
            raise ValueError(f"unknown document resource: {uri}")
        raise ValueError(f"unknown resource uri: {uri}")

    def get_prompt(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "fleet-decarbonisation-brief":
            dist = args.get("distance_km", 500)
            wt = args.get("weight_tonnes", 12)
            return {
                "description": "Fleet decarbonisation corridor brief",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": (
                                f"Compare freight modes for {dist} km and {wt} tonnes, and explain hydrogen truck "
                                "vs battery electric van readiness with citations from the sample corpus."
                            ),
                        },
                    }
                ],
            }
        if name == "supplier-risk-audit":
            region = args.get("region", "")
            scope = f" in {region}" if region else ""
            return {
                "description": "Supplier risk and late-delivery audit",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": (
                                f"Show supplier risk scores and late shipments by supplier{scope}, "
                                "and summarise dual-sourcing resilience controls with citations."
                            ),
                        },
                    }
                ],
            }
        if name == "inventory-policy-review":
            demand = args.get("annual_demand", 5000)
            return {
                "description": "Inventory ABC and EOQ policy review",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": (
                                f"Run ABC classification on synthetic inventory, list SKUs below reorder point, "
                                f"and calculate EOQ and safety stock for annual demand {demand}."
                            ),
                        },
                    }
                ],
            }
        raise ValueError(f"unknown prompt: {name}")

    def call(self, name: str, args: dict[str, Any]) -> Any:
        if not check_tool(name):
            raise ValueError(f"tool not in allow-list: {name}")
        if name == "search_documents":
            allowed, _ = screen_input(str(args.get("query", "")))
            if not allowed:
                raise ValueError("query blocked by guardrails")
            return self.retriever.answer(args["query"], k=int(args.get("k", 3)))
        if name == "query_supply_chain":
            allowed, _ = screen_input(str(args.get("question", "")))
            if not allowed:
                raise ValueError("question blocked by guardrails")
            return sql_agent.answer_question(
                self.db_path, args["question"], llm_provider=self.llm_provider
            )
        if name == "list_database_schema":
            return sql_agent.get_schema(self.db_path)
        if name == "optimise_inventory":
            numeric_keys = {
                "annual_demand",
                "order_cost",
                "holding_cost_per_unit",
                "daily_demand_std",
                "lead_time_days",
                "service_z",
                "service_level",
            }
            kwargs = {k: float(v) for k, v in args.items() if k in numeric_keys and v is not None}
            policy = optimiser.inventory_policy(**kwargs)
            sens = optimiser.service_level_sensitivity(
                kwargs["annual_demand"],
                kwargs["order_cost"],
                kwargs["holding_cost_per_unit"],
                kwargs["daily_demand_std"],
                kwargs["lead_time_days"],
            )
            return {**policy, "service_level_sensitivity": sens}
        if name == "classify_abc_inventory":
            con = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
            try:
                rows = con.execute(
                    "SELECT sku, name, stock, reorder_point, unit_cost_gbp, annual_demand FROM inventory"
                ).fetchall()
            finally:
                con.close()
            items = [
                {
                    "sku": r[0],
                    "name": r[1],
                    "stock": r[2],
                    "reorder_point": r[3],
                    "unit_cost_gbp": r[4],
                    "annual_demand": r[5],
                }
                for r in rows
            ]
            return optimiser.abc_classification(items)
        if name == "plan_route":
            return optimiser.plan_route(
                (float(args["depot"][0]), float(args["depot"][1])),
                [(float(s[0]), float(s[1])) for s in args["stops"]],
            )
        if name == "compare_freight_modes":
            return optimiser.compare_freight_modes(
                float(args["distance_km"]),
                float(args["weight_tonnes"]),
                carbon_price_gbp_per_tonne=float(args.get("carbon_price_gbp_per_tonne", 80.0)),
                weights=args.get("weights"),
            )
        if name == "run_supply_chain_agent":
            return self.agent.run(
                args["question"],
                requested_action=str(args.get("requested_action", "")),
            )
        raise ValueError(f"unknown tool {name}")


def handle(box: ToolBox, msg: dict[str, Any]) -> dict[str, Any] | None:
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                "serverInfo": {"name": "supply-chain-agent-os", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params", {})
        try:
            out = box.call(params.get("name", ""), params.get("arguments", {}))
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, default=str)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            }
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"resources": box.list_resources()}}
    if method == "resources/read":
        params = msg.get("params", {})
        try:
            res = box.read_resource(params.get("uri", ""))
            return {"jsonrpc": "2.0", "id": mid, "result": {"contents": [res]}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": str(exc)}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"prompts": PROMPTS}}
    if method == "prompts/get":
        params = msg.get("params", {})
        try:
            prompt = box.get_prompt(params.get("name", ""), params.get("arguments", {}))
            return {"jsonrpc": "2.0", "id": mid, "result": prompt}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": str(exc)}}
    if mid is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": mid,
        "error": {"code": -32601, "message": f"method not found: {method}"},
    }


def main() -> None:
    box = ToolBox()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        else:
            resp = handle(box, msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
