import pytest

from supply_chain_agent_os import optimiser


def test_eoq_known_value_and_service_level():
    # EOQ = sqrt(2*5000*60/4.5) = sqrt(133333.3) = 365.1
    p = optimiser.inventory_policy(5000, 60, 4.5, 4, 7)
    assert abs(p["eoq_units"] - 365.1) < 0.2
    assert p["reorder_point_units"] > p["safety_stock_units"] > 0

    p99 = optimiser.inventory_policy(5000, 60, 4.5, 4, 7, service_level=0.99)
    p90 = optimiser.inventory_policy(5000, 60, 4.5, 4, 7, service_level=0.90)
    assert p99["safety_stock_units"] > p90["safety_stock_units"]


def test_service_level_sensitivity_monotonic():
    rows = optimiser.service_level_sensitivity(5000, 60, 4.5, 4, 7)
    assert len(rows) == 4
    ss = [r["safety_stock_units"] for r in rows]
    assert ss == sorted(ss) and ss[-1] > ss[0]


def test_abc_classification_pareto():
    items = [
        {"sku": "A1", "annual_demand": 5000, "unit_cost_gbp": 100},
        {"sku": "B1", "annual_demand": 1000, "unit_cost_gbp": 40},
        {"sku": "C1", "annual_demand": 200, "unit_cost_gbp": 5},
    ]
    res = optimiser.abc_classification(items)
    assert res["total_skus"] == 3
    assert res["items"][0]["sku"] == "A1" and res["items"][0]["abc_class"] == "A"


def test_inventory_validation():
    with pytest.raises(ValueError):
        optimiser.inventory_policy(0, 60, 4.5, 4, 7)
    with pytest.raises(ValueError):
        optimiser.inventory_policy(5000, 60, 4.5, 4, 7, service_level=0.85)


def test_route_2opt_not_worse():
    r = optimiser.plan_route((0, 0), [(10, 5), (22, 14), (8, 25), (30, 30), (15, 40), (40, 10)])
    assert r["distance_km"] <= r["baseline_km"] and sorted(r["order"]) == list(range(6))
    assert len(r["ordered_coordinates"]) == 8


def test_freight_modes_pareto_carbon_price_and_labelled():
    out = optimiser.compare_freight_modes(8000, 10, carbon_price_gbp_per_tonne=120.0)
    costs = [m["cost_gbp"] for m in out["modes"]]
    assert costs == sorted(costs) and "synthetic" in out["note"]
    assert out["recommended_mode"] in {m["mode"] for m in out["modes"]}
    assert any(m["pareto_optimal"] for m in out["modes"])
