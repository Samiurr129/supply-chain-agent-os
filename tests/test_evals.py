from supply_chain_agent_os.evals import run_evals

def test_eval_harness_30_cases(agent):
    report = run_evals(agent)
    assert report["summary"]["total"] == 30
    assert report["summary"]["passed"] >= 27, report["results"]
