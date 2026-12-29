import pytest
from supply_chain_agent_os import optimiser

def test_eoq_known_value():
    # EOQ = sqrt(2*5000*60/4.5) = sqrt(133333.3) = 365.1
    p = optimiser.inventory_policy(5000, 60, 4.5, 4, 7)
    assert abs(p["eoq_units"] - 365.1) < 0.2
    assert p["reorder_point_units"] > p["safety_stock_units"] > 0

def test_inventory_validation():
    with pytest.raises(ValueError):
        optimiser.inventory_policy(0, 60, 4.5, 4, 7)

def test_route_2opt_not_worse():
    r = optimiser.plan_route((0,0), [(10,5),(22,14),(8,25),(30,30),(15,40),(40,10)])
    assert r["distance_km"] <= r["baseline_km"] and sorted(r["order"]) == list(range(6))

def test_freight_modes_sorted_and_labelled():
    out = optimiser.compare_freight_modes(8000, 10)
    costs = [m["cost_gbp"] for m in out["modes"]]
    assert costs == sorted(costs) and "synthetic" in out["note"]
