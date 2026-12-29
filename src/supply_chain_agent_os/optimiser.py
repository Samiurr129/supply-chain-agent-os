"""Optimiser tools: EOQ/safety stock + sensitivity, ABC Pareto, 2-opt route heuristic, multi-objective freight comparison."""

from __future__ import annotations

import itertools
import math
from typing import Any

SERVICE_LEVEL_Z: dict[float, float] = {
    0.90: 1.2816,
    0.95: 1.6449,
    0.975: 1.96,
    0.99: 2.3263,
}


def inventory_policy(
    annual_demand: float,
    order_cost: float,
    holding_cost_per_unit: float,
    daily_demand_std: float,
    lead_time_days: float,
    service_z: float = 1.65,
    service_level: float | None = None,
) -> dict[str, Any]:
    """EOQ + safety stock + reorder point. All inputs validated."""
    for name, v in [
        ("annual_demand", annual_demand),
        ("order_cost", order_cost),
        ("holding_cost_per_unit", holding_cost_per_unit),
        ("lead_time_days", lead_time_days),
    ]:
        if v <= 0:
            raise ValueError(f"{name} must be positive")
    if daily_demand_std < 0:
        raise ValueError("daily_demand_std must be non-negative")

    if service_level is not None:
        if service_level not in SERVICE_LEVEL_Z:
            raise ValueError(f"service_level must be one of {sorted(SERVICE_LEVEL_Z)}")
        service_z = SERVICE_LEVEL_Z[service_level]
    if service_z < 0:
        raise ValueError("service_z must be non-negative")

    eoq = math.sqrt(2.0 * annual_demand * order_cost / holding_cost_per_unit)
    safety = service_z * daily_demand_std * math.sqrt(lead_time_days)
    daily = annual_demand / 365.0
    rop = daily * lead_time_days + safety
    ordering_cost = (annual_demand / eoq) * order_cost
    holding_cost = (eoq / 2.0 + safety) * holding_cost_per_unit
    annual_cost = ordering_cost + holding_cost
    return {
        "eoq_units": round(eoq, 1),
        "safety_stock_units": round(safety, 1),
        "reorder_point_units": round(rop, 1),
        "orders_per_year": round(annual_demand / eoq, 2),
        "ordering_cost_gbp": round(ordering_cost, 2),
        "holding_cost_gbp": round(holding_cost, 2),
        "annual_cost_gbp": round(annual_cost, 2),
        "service_z": round(service_z, 4),
    }


def service_level_sensitivity(
    annual_demand: float,
    order_cost: float,
    holding_cost_per_unit: float,
    daily_demand_std: float,
    lead_time_days: float,
) -> list[dict[str, Any]]:
    """Compare safety stock, reorder point and annual cost across standard service levels."""
    rows: list[dict[str, Any]] = []
    for sl, z in sorted(SERVICE_LEVEL_Z.items()):
        pol = inventory_policy(
            annual_demand,
            order_cost,
            holding_cost_per_unit,
            daily_demand_std,
            lead_time_days,
            service_z=z,
        )
        rows.append(
            {
                "service_level_pct": round(sl * 100, 1),
                "service_z": round(z, 3),
                "safety_stock_units": pol["safety_stock_units"],
                "reorder_point_units": pol["reorder_point_units"],
                "annual_cost_gbp": pol["annual_cost_gbp"],
            }
        )
    return rows


def abc_classification(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Pareto ABC inventory classification by annual consumption value (annual_demand * unit_cost_gbp)."""
    if not items:
        return {"items": [], "summary": {"A": 0, "B": 0, "C": 0}, "total_annual_value_gbp": 0.0}
    enriched = []
    for it in items:
        val = float(it["annual_demand"]) * float(it["unit_cost_gbp"])
        enriched.append(
            {
                "sku": it["sku"],
                "name": it.get("name", it["sku"]),
                "annual_value_gbp": round(val, 2),
                "stock": it.get("stock"),
                "reorder_point": it.get("reorder_point"),
            }
        )
    enriched.sort(key=lambda x: -x["annual_value_gbp"])
    total = sum(x["annual_value_gbp"] for x in enriched) or 1.0
    cum = 0.0
    counts = {"A": 0, "B": 0, "C": 0}
    for row in enriched:
        cum += row["annual_value_gbp"]
        share = cum / total
        if share <= 0.80 or counts["A"] == 0:
            cls = "A"
        elif share <= 0.95:
            cls = "B"
        else:
            cls = "C"
        row["cumulative_pct"] = round(share * 100, 1)
        row["abc_class"] = cls
        counts[cls] += 1
    return {
        "total_skus": len(enriched),
        "total_annual_value_gbp": round(total, 2),
        "summary": counts,
        "top_a_items": [r for r in enriched if r["abc_class"] == "A"][:10],
        "items": enriched,
    }


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def route_length(
    depot: tuple[float, float],
    stops: list[tuple[float, float]],
    order: list[int],
) -> float:
    pts = [depot] + [stops[i] for i in order] + [depot]
    return sum(_dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def plan_route(depot: tuple[float, float], stops: list[tuple[float, float]]) -> dict[str, Any]:
    """Nearest-neighbour construction + 2-opt improvement. Coordinates in km."""
    if not stops:
        return {
            "order": [],
            "distance_km": 0.0,
            "baseline_km": 0.0,
            "improvement_pct": 0.0,
            "ordered_coordinates": [list(depot), list(depot)],
        }
    remaining, order, cur = set(range(len(stops))), [], depot
    while remaining:
        nxt = min(remaining, key=lambda i: _dist(cur, stops[i]))
        order.append(nxt)
        remaining.remove(nxt)
        cur = stops[nxt]
    baseline = route_length(depot, stops, order)
    improved = True
    while improved:
        improved = False
        for i, j in itertools.combinations(range(len(order)), 2):
            cand = order[:i] + order[i : j + 1][::-1] + order[j + 1 :]
            if route_length(depot, stops, cand) < route_length(depot, stops, order) - 1e-9:
                order, improved = cand, True
    dist = route_length(depot, stops, order)
    coords = [list(depot)] + [list(stops[i]) for i in order] + [list(depot)]
    return {
        "order": order,
        "distance_km": round(dist, 2),
        "baseline_km": round(baseline, 2),
        "improvement_pct": round(100.0 * (baseline - dist) / baseline, 2) if baseline else 0.0,
        "ordered_coordinates": coords,
    }


# Illustrative synthetic factors, labelled as such in every output.
MODE_FACTORS: dict[str, tuple[float, float, float]] = {
    # gbp per tonne-km, kg CO2e per tonne-km, typical speed km/day
    "road": (0.11, 0.062, 600.0),
    "rail": (0.04, 0.022, 500.0),
    "sea": (0.015, 0.008, 700.0),
    "air": (0.85, 0.602, 6000.0),
    "electric_road": (0.09, 0.018, 550.0),
    "hydrogen_road": (0.16, 0.012, 600.0),
}


def compare_freight_modes(
    distance_km: float,
    weight_tonnes: float,
    carbon_price_gbp_per_tonne: float = 80.0,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compare freight modes on cost, CO2e, carbon-adjusted cost, transit time and Pareto optimality."""
    if distance_km <= 0 or weight_tonnes <= 0:
        raise ValueError("distance and weight must be positive")
    if carbon_price_gbp_per_tonne < 0:
        raise ValueError("carbon_price_gbp_per_tonne must be non-negative")

    w = weights or {"cost": 0.45, "carbon": 0.35, "speed": 0.20}
    w_sum = sum(w.values()) or 1.0
    wn = {k: v / w_sum for k, v in w.items()}

    tkm = distance_km * weight_tonnes
    rows: list[dict[str, Any]] = []
    for mode, (rate, co2, speed) in MODE_FACTORS.items():
        cost = tkm * rate
        co2_kg = tkm * co2
        carbon_cost = (co2_kg / 1000.0) * carbon_price_gbp_per_tonne
        transit = distance_km / speed
        rows.append(
            {
                "mode": mode,
                "cost_gbp": round(cost, 2),
                "co2e_kg": round(co2_kg, 2),
                "carbon_cost_gbp": round(carbon_cost, 2),
                "total_carbon_adjusted_gbp": round(cost + carbon_cost, 2),
                "transit_days": round(transit, 2),
            }
        )

    # Normalised multi-objective score (higher is better, 0-100)
    min_cost = min(r["cost_gbp"] for r in rows)
    max_cost = max(r["cost_gbp"] for r in rows)
    min_co2 = min(r["co2e_kg"] for r in rows)
    max_co2 = max(r["co2e_kg"] for r in rows)
    min_tr = min(r["transit_days"] for r in rows)
    max_tr = max(r["transit_days"] for r in rows)

    def _inv_norm(val: float, lo: float, hi: float) -> float:
        return 1.0 if hi == lo else (hi - val) / (hi - lo)

    for r in rows:
        score = (
            wn.get("cost", 0.45) * _inv_norm(r["cost_gbp"], min_cost, max_cost)
            + wn.get("carbon", 0.35) * _inv_norm(r["co2e_kg"], min_co2, max_co2)
            + wn.get("speed", 0.20) * _inv_norm(r["transit_days"], min_tr, max_tr)
        )
        r["composite_score"] = round(score * 100.0, 1)

    # Pareto optimality across (cost_gbp, co2e_kg, transit_days) — lower is better on all 3
    for i, a in enumerate(rows):
        dominated = False
        for j, b in enumerate(rows):
            if i == j:
                continue
            if (
                b["cost_gbp"] <= a["cost_gbp"]
                and b["co2e_kg"] <= a["co2e_kg"]
                and b["transit_days"] <= a["transit_days"]
                and (
                    b["cost_gbp"] < a["cost_gbp"]
                    or b["co2e_kg"] < a["co2e_kg"]
                    or b["transit_days"] < a["transit_days"]
                )
            ):
                dominated = True
                break
        a["pareto_optimal"] = not dominated

    rows.sort(key=lambda r: r["cost_gbp"])
    recommended = max(rows, key=lambda r: r["composite_score"])["mode"]
    return {
        "distance_km": distance_km,
        "weight_tonnes": weight_tonnes,
        "tonne_km": round(tkm, 2),
        "carbon_price_gbp_per_tonne": carbon_price_gbp_per_tonne,
        "recommended_mode": recommended,
        "modes": rows,
        "note": "Illustrative synthetic factors for demonstration, not market quotes.",
    }
