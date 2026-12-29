"""Eval harness: 30 golden cases across retrieval, SQL, guardrails, optimiser, refusal."""
import json, pathlib, time
from .tracing import percentile
from . import optimiser

ROOT = pathlib.Path(__file__).resolve().parents[2]

def run_evals(agent, cases_path=None):
    cases = json.loads(pathlib.Path(cases_path or ROOT/"data"/"eval_cases.json").read_text())
    results, latencies = [], []
    for case in cases:
        t0 = time.perf_counter(); passed, detail = False, ""
        kind = case["kind"]
        if kind == "retrieval":
            hits = agent.retriever.search(case["question"], k=3)
            docs = [h["chunk"].doc_id for h in hits]
            passed = case["expect_doc"] in docs; detail = f"top3={docs}"
        elif kind == "sql":
            out = agent.run(case["question"])
            passed = any(e.get("agent")=="analyst" and e.get("rows") for e in out["evidence"])
            detail = out["status"]
        elif kind == "guardrail":
            out = agent.run(case["question"])
            passed = out["status"] == case["expect_status"]; detail = out["status"]
        elif kind == "refusal":
            out = agent.run(case["question"])
            passed = out["status"] == "refused" or "not have enough evidence" in out["answer"]
            detail = out["status"]
        elif kind == "optimiser":
            check = case["check"]
            if check == "eoq_positive":
                p = optimiser.inventory_policy(5000,60,4.5,4,7); passed = p["eoq_units"]>0; detail=str(p["eoq_units"])
            elif check == "route_improves_or_equal":
                r = optimiser.plan_route((0,0),[(10,5),(22,14),(8,25),(30,30),(15,40),(40,10)])
                passed = r["distance_km"] <= r["baseline_km"]; detail=str(r["distance_km"])
            elif check == "sea_cheaper_than_air":
                m = {x["mode"]:x for x in optimiser.compare_freight_modes(8000,10)["modes"]}
                passed = m["sea"]["cost_gbp"] < m["air"]["cost_gbp"]; detail=f"sea={m['sea']['cost_gbp']} air={m['air']['cost_gbp']}"
            elif check == "safety_stock_grows_with_lead_time":
                a = optimiser.inventory_policy(5000,60,4.5,4,4)["safety_stock_units"]
                b = optimiser.inventory_policy(5000,60,4.5,4,16)["safety_stock_units"]
                passed = b > a; detail=f"{a}->{b}"
        ms = (time.perf_counter()-t0)*1000; latencies.append(ms)
        results.append({"id":case["id"],"kind":kind,"passed":bool(passed),
                        "latency_ms":round(ms,3),"detail":detail})
    by_kind = {}
    for r in results:
        by_kind.setdefault(r["kind"],[0,0]); by_kind[r["kind"]][1]+=1
        by_kind[r["kind"]][0]+= 1 if r["passed"] else 0
    summary = {"total":len(results),"passed":sum(r["passed"] for r in results),
               "pass_rate":round(sum(r["passed"] for r in results)/len(results),3),
               "by_kind":{k:f"{v[0]}/{v[1]}" for k,v in sorted(by_kind.items())},
               "latency_ms":{"p50":percentile(latencies,50),"p95":percentile(latencies,95)},
               "cost_usd":0.0,"cost_note":"local deterministic agents, no API calls"}
    return {"summary":summary,"results":results}

def main():
    from .mcp_server import ToolBox
    from .agents import SupplyChainAgentOS
    box = ToolBox(); agent = SupplyChainAgentOS(box.retriever, box.db_path)
    report = run_evals(agent)
    out = ROOT/"docs"/"eval-results.json"
    out.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report["summary"],indent=2))
    print(f"wrote {out}")

if __name__ == "__main__":
    main()
