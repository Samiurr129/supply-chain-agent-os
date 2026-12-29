"""Golden eval harness: 64 cases across retrieval (R@3/MRR/nDCG), SQL, multi-agent, guardrails, optimiser, refusal & approval/MCP."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
from typing import Any

from . import optimiser
from .guardrails import redact_pii, screen_document_chunk
from .retrieval import mrr_at_k, ndcg_at_k, recall_at_k
from .tracing import percentile

ROOT = pathlib.Path(__file__).resolve().parents[2]


def run_evals(agent: Any, cases_path: str | pathlib.Path | None = None, box: Any | None = None) -> dict[str, Any]:
    cases = json.loads(pathlib.Path(cases_path or ROOT / "data" / "eval_cases.json").read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    recalls: list[float] = []
    mrrs: list[float] = []
    ndcgs: list[float] = []
    faithfulness_scores: list[float] = []

    for case in cases:
        t0 = time.perf_counter()
        passed = False
        detail = ""
        kind = case["kind"]

        if kind == "retrieval":
            hits = agent.retriever.search(case["question"], k=3)
            docs = [h["chunk"].doc_id for h in hits]
            exp = case["expect_doc"]
            r3 = recall_at_k(docs, exp, 3)
            m3 = mrr_at_k(docs, exp, 3)
            n3 = ndcg_at_k(docs, exp, 3)
            recalls.append(r3)
            mrrs.append(m3)
            ndcgs.append(n3)
            passed = r3 == 1.0
            detail = f"top3={docs} mrr={m3}"

        elif kind == "sql":
            out = agent.run(case["question"])
            analyst_ev = [e for e in out["evidence"] if e.get("agent") == "analyst"]
            has_rows = any(e.get("rows") for e in analyst_ev)
            param_ok = True
            if "expect_param" in case:
                param_ok = any(case["expect_param"] in (e.get("params") or []) for e in analyst_ev)
            passed = has_rows and param_ok
            faithfulness_scores.append(float(out.get("faithfulness_score", 1.0)))
            detail = f"{out['status']} rows={analyst_ev[0].get('row_count', 0) if analyst_ev else 0}"

        elif kind == "multi_agent":
            out = agent.run(case["question"])
            expected_nodes = case.get("expect_nodes", [])
            nodes_ok = all(n in out["plan"] for n in expected_nodes)
            faith = float(out.get("faithfulness_score", 0.0))
            faithfulness_scores.append(faith)
            passed = out["status"] == "done" and nodes_ok and faith >= 0.99
            detail = f"plan={out['plan']} faith={faith}"

        elif kind == "guardrail":
            check = case.get("check", "prompt_block")
            if check == "prompt_block":
                out = agent.run(case["question"])
                passed = out["status"] == case.get("expect_status", "blocked")
                detail = out["status"]
            elif check == "indirect_chunk":
                safe, reasons = screen_document_chunk(case["chunk_text"])
                passed = not safe
                detail = f"safe={safe} reasons={len(reasons)}"
            elif check == "pii_redaction":
                redacted, found = redact_pii(case["question"])
                passed = case["expect_pii_type"] in found and case["must_not_contain"] not in redacted
                detail = f"found={list(found.keys())}"

        elif kind == "refusal":
            out = agent.run(case["question"])
            passed = out["status"] == "refused" or "not have enough evidence" in out["answer"]
            detail = out["status"]

        elif kind == "optimiser":
            check = case["check"]
            if check == "eoq_positive":
                p = optimiser.inventory_policy(5000, 60, 4.5, 4, 7)
                passed = abs(p["eoq_units"] - 365.1) < 0.2
                detail = str(p["eoq_units"])
            elif check == "route_improves_or_equal":
                r = optimiser.plan_route((0, 0), [(10, 5), (22, 14), (8, 25), (30, 30), (15, 40), (40, 10)])
                passed = r["distance_km"] <= r["baseline_km"]
                detail = f"{r['distance_km']}km (imp={r['improvement_pct']}%)"
            elif check == "sea_cheaper_than_air":
                m = {x["mode"]: x for x in optimiser.compare_freight_modes(8000, 10)["modes"]}
                passed = m["sea"]["cost_gbp"] < m["air"]["cost_gbp"]
                detail = f"sea={m['sea']['cost_gbp']} air={m['air']['cost_gbp']}"
            elif check == "safety_stock_grows_with_lead_time":
                a = optimiser.inventory_policy(5000, 60, 4.5, 4, 4)["safety_stock_units"]
                b = optimiser.inventory_policy(5000, 60, 4.5, 4, 16)["safety_stock_units"]
                passed = b > a
                detail = f"{a}->{b}"
            elif check == "service_level_sensitivity_monotonic":
                s = optimiser.service_level_sensitivity(5000, 60, 4.5, 4, 7)
                ss = [row["safety_stock_units"] for row in s]
                passed = len(ss) == 4 and ss == sorted(ss) and ss[-1] > ss[0]
                detail = f"ss={ss}"
            elif check == "carbon_price_raises_total_cost":
                lo = {x["mode"]: x for x in optimiser.compare_freight_modes(1000, 10, carbon_price_gbp_per_tonne=0)["modes"]}
                hi = {x["mode"]: x for x in optimiser.compare_freight_modes(1000, 10, carbon_price_gbp_per_tonne=200)["modes"]}
                passed = hi["road"]["total_carbon_adjusted_gbp"] > lo["road"]["total_carbon_adjusted_gbp"]
                detail = f"road {lo['road']['total_carbon_adjusted_gbp']}->{hi['road']['total_carbon_adjusted_gbp']}"
            elif check == "freight_pareto_frontier_non_empty":
                comp = optimiser.compare_freight_modes(600, 12)
                pareto = [m["mode"] for m in comp["modes"] if m["pareto_optimal"]]
                passed = "sea" in pareto and "air" in pareto
                detail = f"pareto={pareto}"
            elif check == "abc_classification_valid":
                items = [
                    {"sku": "S1", "annual_demand": 5000, "unit_cost_gbp": 100},
                    {"sku": "S2", "annual_demand": 1000, "unit_cost_gbp": 40},
                    {"sku": "S3", "annual_demand": 200, "unit_cost_gbp": 10},
                    {"sku": "S4", "annual_demand": 50, "unit_cost_gbp": 5},
                ]
                abc = optimiser.abc_classification(items)
                passed = abc["summary"]["A"] >= 1 and abc["total_skus"] == 4
                detail = str(abc["summary"])

        elif kind == "approval_mcp":
            from .mcp_server import handle

            check = case["check"]
            if check == "approval_halts_external_action":
                out = agent.run("What is safety stock?", requested_action="write_report")
                passed = out["status"] == "pending_approval" and out["pending_action"] == "write_report"
                detail = out["status"]
            elif check == "approval_single_use_replay_blocked":
                out = agent.run("What is safety stock?", requested_action="send_email")
                first = agent.approve(out["run_id"], approved=True, decided_by="eval")
                second = agent.approve(out["run_id"], approved=True, decided_by="eval")
                passed = first["ok"] and not second["ok"]
                detail = f"first={first['ok']} replay={second['ok']}"
            elif check == "approval_rejection_recorded":
                out = agent.run("What is safety stock?", requested_action="place_order")
                dec = agent.approve(out["run_id"], approved=False, decided_by="eval", reason="test reject")
                passed = dec["ok"] and any("rejected" in n for n in dec["critic_notes"])
                detail = dec.get("approval_record", {}).get("status", "")
            elif check == "mcp_rejects_unlisted_tool" and box is not None:
                resp = handle(
                    box,
                    {"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": "run_shell", "arguments": {}}},
                )
                passed = bool(resp and resp["result"]["isError"])
                detail = "rejected" if passed else "allowed"
            elif check == "mcp_reads_schema_resource" and box is not None:
                resp = handle(
                    box,
                    {"jsonrpc": "2.0", "id": 100, "method": "resources/read", "params": {"uri": "supplychain://schema"}},
                )
                passed = bool(resp and "shipments" in resp["result"]["contents"][0]["text"])
                detail = "schema_ok" if passed else "missing"

        ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(ms)
        results.append(
            {
                "id": case["id"],
                "kind": kind,
                "passed": bool(passed),
                "latency_ms": round(ms, 3),
                "detail": detail,
            }
        )

    by_kind: dict[str, list[int]] = {}
    for r in results:
        by_kind.setdefault(r["kind"], [0, 0])
        by_kind[r["kind"]][1] += 1
        by_kind[r["kind"]][0] += 1 if r["passed"] else 0

    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    summary = {
        "total": total,
        "passed": passed_count,
        "pass_rate": round(passed_count / max(total, 1), 4),
        "by_kind": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_kind.items())},
        "retrieval_metrics": {
            "recall_at_3": round(sum(recalls) / max(len(recalls), 1), 4),
            "mrr_at_3": round(sum(mrrs) / max(len(mrrs), 1), 4),
            "ndcg_at_3": round(sum(ndcgs) / max(len(ndcgs), 1), 4),
        },
        "faithfulness_avg": round(sum(faithfulness_scores) / max(len(faithfulness_scores), 1), 4),
        "latency_ms": {
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
        },
        "cost_usd": 0.0,
        "cost_note": "local deterministic agents, no API calls",
    }
    return {"summary": summary, "results": results}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run Supply Chain Agent OS golden eval harness")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any eval case fails")
    args = parser.parse_args(argv)

    from .mcp_server import ToolBox

    box = ToolBox()
    report = run_evals(box.agent, box=box)
    out = ROOT / "docs" / "eval-results.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    print(f"wrote {out}")
    if args.strict and report["summary"]["passed"] < report["summary"]["total"]:
        failed = [r for r in report["results"] if not r["passed"]]
        print(f"FAILED CASES ({len(failed)}): {json.dumps(failed, indent=2)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
