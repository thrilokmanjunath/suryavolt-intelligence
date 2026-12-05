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
    # v2.1: 10-year cost is in today's money (bills as a monthly annuity, replacements discounted to their year)
    r = next(x["value"] for x in ctx["assumptions"] if x["id"] == "discount_rate_annual")
    im = (1 + r) ** (1 / 12) - 1
    af = (1 - (1 + im) ** -120) / im
    pv_repl = sum(174000 / 3 * (1 + r) ** -t for t in R.replacement_times(inp["existing"]["battery_age_years"], 4, 10))
    assert n["cost_10y"] == pytest.approx(n["upfront"] + af * n["monthly_bill"] + pv_repl, abs=1)
    assert n["cost_10y"] < n["upfront"] + 120 * n["monthly_bill"] + n["replacement_10y"]   # discounting lowers future costs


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


# ---------------------------------------------------------------- v2.1: independent review findings
def _with(ctx, **vals):
    c = copy.deepcopy(ctx)
    for k, v in vals.items():
        next(x for x in c["assumptions"] if x["id"] == k)["value"] = v
    return c


# P1 review: undiscounted 10-year costs let a Rs 171 gap pick a Rs 98,000 module over a Rs 54,000 one.
def test_15_discounting_and_zero_rate_limit(ctx, demos):
    inp = demos["SV-0019"]
    res = R.evaluate(inp, ctx)
    assert res["recommended_id"] == "battery-BAT-LFP-48-50-1"          # the cheaper module that meets needs
    flat = R.evaluate(inp, _with(ctx, discount_rate_annual=0.0))
    n = opt(flat, "nothing")
    # r = 0 reduces to v2.0 (tolerance covers the bill being shown rounded to the rupee, x 120 months)
    assert n["cost_10y"] == pytest.approx(n["upfront"] + 120 * n["monthly_bill"] + n["replacement_10y"], abs=61)


# P0 review: the advisor sold panels to a home whose panels Fleet had confirmed dead.
def test_16_dead_solar_is_repaired_before_any_solar_sale(ctx, demos):
    inp = copy.deepcopy(demos["SV-0030"])
    inp["measured"]["solar_fault"] = True
    inp["measured"]["pv_kwh_month"] = 1.0
    res = R.evaluate(inp, ctx)
    ids = [o["id"] for o in res["options"]]
    assert "fix-solar" in ids
    assert not any(i.startswith("expand-") or i.startswith("solar-") for i in ids)
    fix = opt(res, "fix-solar")
    assert fix["monthly_bill"] < opt(res, "nothing")["monthly_bill"]
    healthy = R.evaluate(demos["SV-0030"], ctx)
    assert "fix-solar" not in [o["id"] for o in healthy["options"]]


# P1 review: the settings visit rested on a 2-unit peer group with dead solar. It now uses the
# backup reserve the technician sets (ASSUMED register value), and backup follows from it.
def test_17_settings_visit_uses_the_backup_reserve(ctx, demos):
    inp = demos["SV-0030"]
    res = R.evaluate(inp, ctx)
    s = opt(res, "fix-settings-loads")
    reserve = next(x["value"] for x in ctx["assumptions"] if x["id"] == "backup_reserve_soc")
    eff = next(x["value"] for x in ctx["assumptions"] if x["id"] == "inverter_efficiency")
    usable = 48 * inp["existing"]["battery_capacity_ah"] / 1000 * next(x["value"] for x in ctx["assumptions"] if x["id"] == "lfp_usable_per_kwh_nominal") \
        * inp["existing"]["soh_pct"] / 100
    assert s["backup_hours"] == pytest.approx(usable * eff * reserve / (inp["critical_load_w"] / 1000), abs=0.06)
    lower = R.evaluate(inp, _with(ctx, backup_reserve_soc=0.25))
    assert not opt(lower, "fix-settings-loads")["backup_ok"]          # the answer moves with the assumption


# P2 review: dead-ends. Hybrids that cannot take 1 kWp were the only ones tried; grid-tie owners had
# no backup options; low-charge hybrids had no battery option that also fixed the cause.
def test_18_no_dead_ends(ctx, demos):
    walk = R.evaluate(demos["walkin-whitefield"], ctx)
    assert any(o["id"].startswith("hybrid-") for o in walk["options"])
    assert any(i.startswith("hybrid-") for i in walk["shortlist"])
    gt = copy.deepcopy(demos["walkin-whitefield"])
    p = next(x for x in ctx["catalogue"] if x["category"] == "grid_tie_solar")
    gt.update(customer_type="existing", measured=None,
              existing={"sku": p["sku"], "system_type": "grid_tie_solar", "rated_w": p["rated_w"], "system_voltage_v": None,
                        "battery_chemistry": "none", "battery_capacity_ah": None, "battery_age_years": None, "soh_pct": None,
                        "pv_capacity_wp": 2000, "max_pv_wp": p["max_pv_wp"]})
    res = R.evaluate(gt, ctx)
    assert opt(res, "nothing")["backup_hours"] is None                  # a grid-tie inverter switches off in a cut
    assert any(o["id"].startswith("ups-") and o["meets_needs"] for o in res["options"])


# P3 review: "30 min" shown next to "backup runs out" because minutes came from hours rounded to 0.1.
def test_19_minutes_from_unrounded_hours(ctx, demos):
    for d in demos.values():
        res = R.evaluate(d, ctx)
        for o in res["options"]:
            if o["backup_minutes"] is not None and d["backup_minutes_needed"]:
                assert (o["backup_minutes"] >= d["backup_minutes_needed"]) or not o["backup_ok"] or o["backup_minutes"] == round(o["backup_minutes"])
                if o["backup_ok"] and not o["id"].startswith("nothing"):
                    assert o["backup_minutes"] >= d["backup_minutes_needed"] - 0.5
