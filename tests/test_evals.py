from supply_chain_agent_os.evals import run_evals


def test_eval_harness_64_cases(agent, box):
    report = run_evals(agent, box=box)
    assert report["summary"]["total"] == 64
    assert report["summary"]["passed"] == 64, [r for r in report["results"] if not r["passed"]]
    assert report["summary"]["retrieval_metrics"]["recall_at_3"] == 1.0
    assert report["summary"]["faithfulness_avg"] >= 0.99
