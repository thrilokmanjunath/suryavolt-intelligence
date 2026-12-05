"""Generate >= 600 advisor scenarios (seeded) and their expected results from the independent
Python reference (backend/advisor_ref.py). Output: tests/fixtures/advisor_golden.json.

Context (catalogue, tariffs, assumptions, area outage durations) is read from the product's
data bundle (application/public/data/) so both implementations see exactly the same inputs.
Usage: python3 tests/parity/make_golden.py [bundle_dir]
"""
import json, os, random, sys, math
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "backend"))
import advisor_ref as R

bundle = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "application", "public", "data")


def load_ctx():
    j = lambda f: json.load(open(os.path.join(bundle, f)))
    return {"catalogue": j("catalogue.json"), "tariffs": j("tariffs.json"), "assumptions": j("assumptions.json"),
            "areaOutageMinutes": j("area_outage_minutes.json")}


def scenario(rng: random.Random, ctx, i):
    areas = list(ctx["areaOutageMinutes"])
    systems = [p for p in ctx["catalogue"] if p["category"] in ("home_ups", "solar_hybrid", "grid_tie_solar")]
    ctype = rng.choice(["existing", "existing", "new"])
    crit = rng.choice([150, 300, 400, 600, 800, 1000, 1200, 1500, 2000, 2500, 3000, 4500, 6000]) + rng.randint(0, 99)
    area = rng.choice(areas)
    inp = {
        "customer_type": ctype, "area": area,
        "appliances": [{"id": "a1", "name": "Must-run", "watts": crit, "qty": 1, "must_run": True},
                       {"id": "a2", "name": "AC", "watts": 1500, "qty": rng.randint(0, 2), "must_run": False}],
        "critical_load_w": crit,
        "backup_minutes_needed": rng.choice([0, 15, 20, 30, 45, 60, 80, 120, 180, R.area_need_minutes(ctx["areaOutageMinutes"][area])]),
        "monthly_units": rng.choice([0, 50, 90, 120, 150, 199, 200, 201, 250, 380, 500, 800]) + rng.random() * rng.choice([0, 0, 30]),
        "sanctioned_kw": rng.randint(1, 10), "gj_entitlement": rng.choice([0, 0, 0, 60, 127, 180, 200]),
        "roof_kwp": rng.choice([0, 1, 2, 3, 4, 6]), "budget_rs": rng.choice([0, 600, 15000, 30000, 50000, 60000, 90000, 120000, 300000]),
        "subsidy_confirmed": rng.random() < 0.3, "install_quote_rs": rng.choice([None, None, 0, 5000, 15000]),
        "existing": None, "measured": None,
    }
    if ctype == "existing":
        p = rng.choice(systems)
        chem = "none" if p["category"] == "grid_tie_solar" else ("lfp" if p["category"] == "solar_hybrid" else "lead_acid")
        v = p["system_voltage_v"] or None
        pv = 0 if p["category"] == "home_ups" else rng.choice([0, 500, 1000, 1500, 2000, 3000])
        pv = min(pv, p["max_pv_wp"]) if p["max_pv_wp"] else pv
        inp["existing"] = {"sku": p["sku"], "system_type": p["category"], "rated_w": p["rated_w"], "system_voltage_v": v,
                           "battery_chemistry": chem, "battery_capacity_ah": None if chem == "none" else rng.choice([50, 100, 150, 200]),
                           "battery_age_years": None if chem == "none" else rng.choice([None, 0, 1.5, 2.8, 3.9, 4.0, 6.5]),
                           "soh_pct": (rng.choice([None, 86.0, 92.5, 99.0]) if chem == "lfp" else None),
                           "pv_capacity_wp": pv, "max_pv_wp": p["max_pv_wp"] or None,
                           "charger_priority": rng.choice([None, "solar_only", "solar_and_utility"]) if chem == "lfp" else None}
        if rng.random() < 0.8:
            inp["measured"] = {"device_id": f"SIM-{i}", "circuit_kwh_month": rng.choice([None, 80, 150, 300, 600]),
                               "daytime_load_share": rng.choice([None, 0.2, 0.45, 0.77]),
                               "peak_load_w": rng.choice([None, crit * 0.5, crit * 1.2, crit * 3, 4100]),
                               "outage_shutdown_share": rng.choice([None, 0.0, 0.037, 0.05, 0.146]),
                               "soc_at_outage_median": rng.choice([None, 17.8, 65.0, 100.0]),
                               "soc_at_outage_p10": rng.choice([None, 5.0, 14.0, 80.0]),
                               "pv_kwh_month": rng.choice([None, 0.0, 1.4, 150.0, 320.0]),
                               "solar_fault": rng.choice([None, False, True]) if p["category"] != "home_ups" else None}
    # ~12 % deliberately invalid or incomplete
    r = rng.random()
    if r < 0.02: inp["monthly_units"] = -5
    elif r < 0.04: inp["area"] = "Atlantis"
    elif r < 0.05: inp["critical_load_w"] = 0
    elif r < 0.07 and ctype == "existing": inp["existing"] = None
    elif r < 0.08: inp["sanctioned_kw"] = None
    elif r < 0.09: inp["appliances"][0]["qty"] = 1.5
    elif r < 0.10 and inp["existing"] and inp["existing"]["battery_chemistry"] == "lfp": inp["existing"]["soh_pct"] = 0
    elif r < 0.11: inp["backup_minutes_needed"] = 2000
    elif r < 0.12: inp["budget_rs"] = float("nan")
    return inp


def clean(x):
    """JSON cannot carry NaN; encode it as a marker the TS test converts back."""
    if isinstance(x, float) and math.isnan(x):
        return "__NaN__"
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    return x


if __name__ == "__main__":
    ctx = load_ctx()
    rng = random.Random(20261205)
    cases = []
    for i in range(640):
        inp = scenario(rng, ctx, i)
        out = R.evaluate(inp, ctx)
        cases.append({"input": clean(inp), "expected": out})
    # the product's own demo scenarios are golden cases too
    demos = json.load(open(os.path.join(bundle, "demos.json")))
    for d in demos:
        cases.append({"input": d["input"], "expected": R.evaluate(d["input"], ctx), "demo": d["id"]})
    out = {"engine_version": R.ENGINE_VERSION, "ctx": ctx, "cases": cases,
           "tolerances": {"money_rs": 1, "hours": 0.1, "coverage": 0.002, "payback_months": 0.1}}
    os.makedirs(os.path.join(ROOT, "tests", "fixtures"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "tests", "fixtures", "advisor_golden.json"), "w"))
    valid = sum(c["expected"]["valid"] for c in cases)
    recs = {}
    for c in cases:
        k = (c["expected"]["recommended_id"] or "none").split("-")[0]
        recs[k] = recs.get(k, 0) + 1
    print(f"{len(cases)} cases ({valid} valid, {len(cases) - valid} invalid); recommendations by kind: {recs}")
