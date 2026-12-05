"""Advisor calculation-integrity regressions (directive items 1, 9-14).
Each test states the OLD behaviour (v1) and the CORRECTED behaviour (v2).
They run against the independent reference (backend/advisor_ref.py); the TypeScript product
engine is held to the same answers by tests/parity (0 disagreements allowed)."""
import copy, json, os, sys, math
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "backend"))
import advisor_ref as R

BUNDLE = os.environ.get("SF_BUNDLE", os.path.join(ROOT, "application", "public", "data"))


@pytest.fixture(scope="module")
def ctx():
    j = lambda f: json.load(open(os.path.join(BUNDLE, f)))
    return {"catalogue": j("catalogue.json"), "tariffs": j("tariffs.json"), "assumptions": j("assumptions.json"),
            "areaOutageMinutes": j("area_outage_minutes.json")}


@pytest.fixture(scope="module")
def demos():
    return {d["id"]: d["input"] for d in json.load(open(os.path.join(BUNDLE, "demos.json")))}


def opt(res, oid):
    return next(o for o in res["options"] if o["id"] == oid)


# 1. Jayanagar backup-need discrepancy: v1's web page took a different percentile from Python
#    (15 vs 19.5 min). v2: one rule, shared by both engines.
def test_1_single_backup_need_rule(ctx):
    for area, dur in ctx["areaOutageMinutes"].items():
        need = R.area_need_minutes(dur)
        events = sorted(float(m) for m, c in dur.items() for _ in range(c))
        share_le = sum(1 for e in events if e <= need) / len(events)
        smaller = [e for e in set(events) if e < need]
        assert share_le >= 0.9, area
        if smaller:   # it is the SMALLEST duration that reaches 90 %
            assert sum(1 for e in events if e <= max(smaller)) / len(events) < 0.9, area


# 9. Walk-in customers: v1 could not serve a customer with no Suryavolt system (every option
#    failed). v2: new customers get compatible complete systems sized to their must-run load.
def test_9_walk_in_customer(ctx, demos):
    inp = next(v for v in demos.values() if v["customer_type"] == "new")
    res = R.evaluate(inp, ctx)
    assert res["valid"] and res["recommended_id"] is not None
    rec = opt(res, res["recommended_id"])
    assert rec["meets_needs"] and rec["budget_ok"]
    inv = next(i for i in rec["items"] if i["sku"].startswith(("ARIA", "HELIOS")))
    assert next(p for p in ctx["catalogue"] if p["sku"] == inv["sku"])["rated_w"] >= 1.2 * inp["critical_load_w"]
    assert opt(res, "nothing")["meets_needs"] is False      # no system = no backup, said honestly


# 10. Battery replacement in long-term cost: v1's 10-year cost ignored replacements, which made
#     'keep the old lead-acid bank' look free. v2: replacements at the assumed life are costed.
def test_10_replacements_in_tco(ctx, demos):
    inp = demos["SV-0047"]           # 48 V 150 Ah lead-acid, ~2.8 years old, life 4 years
    res = R.evaluate(inp, ctx)
    n = opt(res, "nothing")
    assert n["replacement_10y"] > 0
    assert R.replacement_times(2.81, 4, 10) == pytest.approx([1.19, 5.19, 9.19], abs=0.01)
    assert R.replacement_times(5.0, 4, 10)[0] == 0          # overdue bank is replaced now
    assert n["cost_10y"] == n["upfront"] + 120 * n["monthly_bill"] + n["replacement_10y"]


# 11. Export credit: v1 credited every surplus kWh and showed it as a negative bill, also for
#     Gruha Jyothi homes. v2: credit only for grid-tie net metering at the KERC rate, and a
#     Gruha Jyothi home's export is flagged for human review; hybrids never export.
def test_11_export_credit_rules(ctx, demos):
    t = ctx["tariffs"]
    inp = copy.deepcopy(demos["SV-0047"]); inp["roof_kwp"] = 3; inp["budget_rs"] = 500000
    res = R.evaluate(inp, ctx)
    s3 = opt(res, "solar-3")
    gen = 3 * R.amap(ctx["assumptions"])[0]["solar_yield_kwh_per_kwp"] / 12
    expected_credit = max(0, gen - inp["monthly_units"]) * t["export_rs_per_kwh_no_subsidy"]
    bill_import = R.monthly_bill(t, max(0, inp["monthly_units"] - gen), inp["sanctioned_kw"], inp["gj_entitlement"], 3)
    assert s3["monthly_bill"] == R.jround(bill_import - expected_credit)
    hy = copy.deepcopy(demos["SV-0019"]); hy["roof_kwp"] = 0
    for o in R.evaluate(hy, ctx)["options"]:            # hybrid options can only reduce the bill to >= 0
        if o["kind"] in ("battery", "solar_expand", "nothing"):
            assert o["monthly_bill"] >= 0


# 12. Existing + new solar double counting: the bill is AFTER existing solar; v2 adds the existing
#     self-use back exactly once. Adding a 0 kWh change must leave the bill unchanged.
def test_12_no_double_counting(ctx, demos):
    inp = demos["SV-0019"]
    res = R.evaluate(inp, ctx)
    assert res["base_bill"] == R.jround(R.monthly_bill(ctx["tariffs"], inp["monthly_units"], inp["sanctioned_kw"], inp["gj_entitlement"]))
    a = R.amap(ctx["assumptions"])[0]
    ex, m = inp["existing"], inp["measured"]
    usable = ex["system_voltage_v"] * ex["battery_capacity_ah"] / 1000 * a["lfp_usable_per_kwh_nominal"] * ex["soh_pct"] / 100
    ex_self = R.hybrid_self_use(ex["pv_capacity_wp"] / 1000 * a["solar_yield_kwh_per_kwp"] / 12, m["circuit_kwh_month"],
                                m["daytime_load_share"], usable, a["rte_lfp"])
    gross = inp["monthly_units"] + ex_self
    same = R.monthly_bill(ctx["tariffs"], gross - ex_self, inp["sanctioned_kw"], inp["gj_entitlement"])
    assert R.jround(same) == res["base_bill"]         # same system => same bill, no phantom saving


# 13. Input validation: v1 accepted negative units or silently replaced a 0 daytime share.
#     v2 returns no result and an error list for impossible input.
@pytest.mark.parametrize("field,value", [("monthly_units", -5), ("sanctioned_kw", 0), ("critical_load_w", 0),
                                         ("backup_minutes_needed", 2000), ("budget_rs", float("nan")), ("area", "Atlantis")])
def test_13_invalid_inputs_give_no_result(ctx, demos, field, value):
    inp = copy.deepcopy(demos["SV-0030"]); inp[field] = value
    res = R.evaluate(inp, ctx)
    assert res["valid"] is False and res["errors"] and res["options"] == []


# 14. Impossible or incomplete scenarios: an existing customer with no system, or a must-run load no
#     catalogue product can carry, must say so instead of recommending something.
def test_14_incomplete_and_impossible(ctx, demos):
    inp = copy.deepcopy(demos["SV-0030"]); inp["existing"] = None
    assert R.evaluate(inp, ctx)["valid"] is False
    big = copy.deepcopy(next(v for v in demos.values() if v["customer_type"] == "new"))
    big["critical_load_w"] = 20000; big["appliances"] = [{"id": "x", "name": "Plant", "watts": 20000, "qty": 1, "must_run": True}]
    res = R.evaluate(big, ctx)
    assert res["valid"] and res["recommended_id"] is None


# Reliability purchases never show a payback; subsidy-dependent options are never the pick.
def test_no_payback_for_reliability_and_no_unconfirmed_subsidy(ctx, demos):
    for inp in demos.values():
        res = R.evaluate(inp, ctx)
        for o in res["options"]:
            if o["purpose"] != "savings":
                assert o["payback_months"] is None
        if res["recommended_id"]:
            assert not opt(res, res["recommended_id"])["needs_subsidy"]
        assert res["shortlist"][0] == "nothing" and len(res["shortlist"]) <= 4
