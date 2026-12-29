"""Optimiser tools: EOQ/safety stock, route heuristic, freight mode comparison."""
import math, itertools

def inventory_policy(annual_demand, order_cost, holding_cost_per_unit,
                     daily_demand_std, lead_time_days, service_z=1.65):
    """EOQ + safety stock + reorder point. All inputs validated."""
    for name, v in [("annual_demand",annual_demand),("order_cost",order_cost),
                    ("holding_cost_per_unit",holding_cost_per_unit),("lead_time_days",lead_time_days)]:
        if v <= 0: raise ValueError(f"{name} must be positive")
    eoq = math.sqrt(2*annual_demand*order_cost/holding_cost_per_unit)
    safety = service_z * daily_demand_std * math.sqrt(lead_time_days)
    daily = annual_demand/365
    rop = daily*lead_time_days + safety
    annual_cost = (annual_demand/eoq)*order_cost + (eoq/2 + safety)*holding_cost_per_unit
    return {"eoq_units": round(eoq,1), "safety_stock_units": round(safety,1),
            "reorder_point_units": round(rop,1), "orders_per_year": round(annual_demand/eoq,2),
            "annual_cost_gbp": round(annual_cost,2)}

def _dist(a,b): return math.hypot(a[0]-b[0], a[1]-b[1])
def route_length(depot, stops, order):
    pts = [depot] + [stops[i] for i in order] + [depot]
    return sum(_dist(pts[i], pts[i+1]) for i in range(len(pts)-1))

def plan_route(depot, stops):
    """Nearest-neighbour construction + 2-opt improvement. Coordinates in km."""
    if not stops: return {"order": [], "distance_km": 0.0, "baseline_km": 0.0, "improvement_pct": 0.0}
    remaining, order, cur = set(range(len(stops))), [], depot
    while remaining:
        nxt = min(remaining, key=lambda i: _dist(cur, stops[i]))
        order.append(nxt); remaining.remove(nxt); cur = stops[nxt]
    baseline = route_length(depot, stops, order)
    improved = True
    while improved:
        improved = False
        for i, j in itertools.combinations(range(len(order)), 2):
            cand = order[:i] + order[i:j+1][::-1] + order[j+1:]
            if route_length(depot, stops, cand) < route_length(depot, stops, order) - 1e-9:
                order, improved = cand, True
    dist = route_length(depot, stops, order)
    return {"order": order, "distance_km": round(dist,2), "baseline_km": round(baseline,2),
            "improvement_pct": round(100*(baseline-dist)/baseline,2) if baseline else 0.0}

# Illustrative synthetic factors, labelled as such in every output.
MODE_FACTORS = {  # gbp per tonne-km, kg CO2e per tonne-km, typical speed km/day
    "road": (0.11, 0.062, 600), "rail": (0.04, 0.022, 500),
    "sea": (0.015, 0.008, 700), "air": (0.85, 0.602, 6000),
    "electric_road": (0.09, 0.018, 550), "hydrogen_road": (0.16, 0.012, 600),
}
def compare_freight_modes(distance_km, weight_tonnes):
    if distance_km <= 0 or weight_tonnes <= 0:
        raise ValueError("distance and weight must be positive")
    tkm = distance_km * weight_tonnes
    rows = []
    for mode,(rate, co2, speed) in MODE_FACTORS.items():
        rows.append({"mode": mode, "cost_gbp": round(tkm*rate,2),
                     "co2e_kg": round(tkm*co2,2), "transit_days": round(distance_km/speed,2)})
    rows.sort(key=lambda r: r["cost_gbp"])
    return {"tonne_km": tkm, "modes": rows,
            "note": "Illustrative synthetic factors for demonstration, not market quotes."}
