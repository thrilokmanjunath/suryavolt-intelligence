"""Independent Python reference implementation of the advisor calculation spec
(documentation/calculation_spec.md). It exists to CHECK the product's TypeScript engine
(application/src/engine/index.ts): tests/fixtures/advisor_golden.json is produced from this
module, and the TypeScript parity test must reproduce it within explicit tolerances.

Rounding mirrors JavaScript's Math.round (half rounds toward +infinity), not Python's
banker's rounding, so that both implementations round identical doubles identically.
"""
from __future__ import annotations
import math
from typing import Any

ENGINE_VERSION = "2.0.0"
REQUIRED = ["inverter_efficiency", "rte_lead_acid", "rte_lfp", "life_lead_acid_years", "life_lfp_years",
            "inverter_headroom", "max_payback_months", "max_shutdown_share", "min_saving_share_10y",
            "daytime_load_share_default", "solar_yield_kwh_per_kwp", "lead_usable_per_kwh_nominal",
            "lfp_usable_per_kwh_nominal"]


def jround(x: float) -> int:
    return math.floor(x + 0.5)


def r1(x: float) -> float:
    return jround(x * 10) / 10


def r3(x: float) -> float:
    return jround(x * 1000) / 1000


def is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def amap(lst):
    a, missing = {}, []
    for k in REQUIRED:
        hit = next((x for x in lst if x["id"] == k), None)
        try:
            v = float(hit["value"]) if hit is not None else float("nan")
        except (TypeError, ValueError):
            v = float("nan")
        if not math.isfinite(v):
            missing.append(k)
        else:
            a[k] = v
    return a, missing


def validate(inp: dict, ctx: dict):
    errors, warnings = [], []

    def rng(v, lo, hi, label):
        if not is_num(v):
            errors.append(f"{label} is missing.")
        elif v < lo or v > hi:
            errors.append(f"{label} must be between {lo} and {hi}.")

    if not isinstance(inp, dict):
        return ["No input."], warnings
    if inp.get("customer_type") not in ("existing", "new"):
        errors.append("Choose existing or new customer.")
    if not inp.get("area") or inp["area"] not in ctx["areaOutageMinutes"]:
        errors.append("Choose an area we have outage data for.")
    rng(inp.get("monthly_units"), 0, 10000, "Units on the bill")
    rng(inp.get("sanctioned_kw"), 1, 50, "Sanctioned load (kW)")
    rng(inp.get("gj_entitlement"), 0, 200, "Gruha Jyothi free units")
    rng(inp.get("roof_kwp"), 0, 50, "Free roof (kWp)")
    rng(inp.get("budget_rs"), 0, 10_000_000, "Budget")
    rng(inp.get("critical_load_w"), 1, 50_000, "Must-run load (W)")
    rng(inp.get("backup_minutes_needed"), 0, 1440, "Backup needed (minutes)")
    if inp.get("install_quote_rs") is not None:
        rng(inp.get("install_quote_rs"), 0, 1_000_000, "Installation quote")
    aps = inp.get("appliances")
    if not isinstance(aps, list):
        errors.append("Appliance list is missing.")
    else:
        for ap in aps:
            w, q = ap.get("watts"), ap.get("qty")
            if not is_num(w) or w <= 0 or w > 20000:
                errors.append("appliance watts")
            if not is_num(q) or q < 0 or q > 50 or math.floor(q) != q:
                errors.append("appliance qty")
        if all(is_num(x.get("watts")) and is_num(x.get("qty")) for x in aps):
            mr = sum(x["watts"] * x["qty"] for x in aps if x.get("must_run"))
            if aps and is_num(inp.get("critical_load_w")) and abs(mr - inp["critical_load_w"]) > 1:
                warnings.append("must-run edited")
    if inp.get("customer_type") == "existing":
        ex = inp.get("existing")
        if not ex:
            errors.append("An existing customer needs their current system.")
        else:
            if not any(p["sku"] == ex.get("sku") for p in ctx["catalogue"]):
                errors.append("unknown sku")
            rng(ex.get("rated_w"), 100, 20000, "Current inverter rating (W)")
            if ex.get("battery_chemistry") != "none":
                rng(ex.get("system_voltage_v"), 12, 48, "Battery voltage")
                rng(ex.get("battery_capacity_ah"), 10, 1000, "Battery capacity (Ah)")
            if ex.get("soh_pct") is not None:
                rng(ex.get("soh_pct"), 1, 100, "Battery health (%)")
            if ex.get("battery_age_years") is not None:
                rng(ex.get("battery_age_years"), 0, 30, "Battery age (years)")
            elif ex.get("battery_chemistry") != "none":
                warnings.append("battery age unknown")
    elif inp.get("existing"):
        warnings.append("existing ignored")
    m = inp.get("measured")
    if m:
        for k, lo, hi in [("daytime_load_share", 0, 1), ("outage_shutdown_share", 0, 1),
                          ("soc_at_outage_median", 0, 100), ("soc_at_outage_p10", 0, 100)]:
            if m.get(k) is not None:
                rng(m.get(k), lo, hi, k)
    t = ctx["tariffs"]
    if is_num(inp.get("gj_entitlement")) and inp["gj_entitlement"] > 0 and is_num(inp.get("monthly_units")) \
            and inp["monthly_units"] > t["gruha_jyothi_cap_units"]:
        warnings.append("gj cap")
    _, missing = amap(ctx["assumptions"])
    if missing:
        errors.append("assumptions missing")
    if not any(p["sku"] == "PV-KIT-1KW" for p in ctx["catalogue"]):
        errors.append("no solar kit")
    return errors, warnings


def monthly_bill(t, units, kw, gj, solar_kw=0.0):
    rate = t["energy_rs_per_kwh"] + t["surcharge_rs_per_kwh"]
    u = max(0.0, units)
    if gj > 0 and u <= t["gruha_jyothi_cap_units"]:
        return max(0.0, u - gj) * rate
    fixed = t["fixed_rs_per_kw_month"] * kw
    rebate = t["solar_fixed_rebate_rs_per_kw"] * min(solar_kw, 10)
    return u * rate + max(0.0, fixed - rebate)


def export_rate(t, kwp, sub):
    if not sub:
        return t["export_rs_per_kwh_no_subsidy"]
    for upto, r in t["export_rs_per_kwh_subsidy"]:
        if kwp <= upto:
            return r
    return t["export_rs_per_kwh_subsidy"][-1][1]


def pm_surya_ghar(t, kwp):
    s = t["subsidy"]["per_kw_first2"] * min(kwp, 2) + t["subsidy"]["per_kw_third"] * max(0, min(kwp, 3) - 2)
    return min(s, t["subsidy"]["cap"])


def hybrid_self_use(gen_month, load_month, day_share, batt_kwh, rte):
    g, l = gen_month / 30, load_month / 30
    direct = min(g, l * day_share)
    surplus = g - direct
    stored = min(surplus, batt_kwh, (l * (1 - day_share)) / rte)
    return (direct + stored * rte) * 30


def outage_coverage(hours, dur):
    tot = ok = 0
    for m, c in dur.items():
        tot += c
        if float(m) <= hours * 60:
            ok += c
    return ok / tot if tot else 1.0


def area_need_minutes(dur, q=0.9):
    keys = sorted(float(k) for k in dur)
    tot = sum(dur.values())
    if not tot:
        return 0
    cum = 0
    for k in keys:
        cum += dur[_key(dur, k)]
        if cum / tot >= q:
            return k
    return keys[-1]


def _key(dur, k):
    for s in dur:
        if float(s) == k:
            return s
    raise KeyError(k)


def bank_configs(cat, voltage, chem):
    out = []
    for p in cat:
        if p["category"] != "battery" or not p["system_voltage_v"] or p.get("chemistry") != chem:
            continue
        if chem == "lead_acid" and voltage % p["system_voltage_v"] == 0:
            n = int(voltage // p["system_voltage_v"])
            out.append({"skus": [p["sku"]] * n, "price": n * p["price_inr"], "usable": n * p["usable_kwh"]})
        if chem == "lfp" and p["system_voltage_v"] == voltage:
            out.append({"skus": [p["sku"]], "price": p["price_inr"], "usable": p["usable_kwh"]})
    return sorted(out, key=lambda b: (b["price"], b["usable"]))


def replacement_price(cat, voltage, ah, chem, lead_f, lfp_f):
    nominal = (voltage * ah) / 1000
    cands = bank_configs(cat, voltage, chem)
    if not cands:
        return 0
    f = (lambda b: b["usable"] / lead_f) if chem == "lead_acid" else (lambda b: b["usable"] / lfp_f)
    ok = [b for b in cands if f(b) >= nominal - 1e-9]
    return (ok[0] if ok else cands[-1])["price"]


def replacement_times(age, life, horizon):
    t = []
    nxt = 0 if age >= life else life - age
    while nxt < horizon:
        t.append(nxt)
        nxt += life
    return t


def evaluate(inp: dict, ctx: dict) -> dict:
    errors, warnings = validate(inp, ctx)
    if errors:
        return {"engine_version": ENGINE_VERSION, "valid": False, "errors": errors, "warnings": warnings,
                "base_bill": 0, "options": [], "shortlist": [], "recommended_id": None}
    a, _ = amap(ctx["assumptions"])
    T, cat = ctx["tariffs"], ctx["catalogue"]
    by = {p["sku"]: p for p in cat}
    dur = ctx["areaOutageMinutes"][inp["area"]]
    need, crit = inp["backup_minutes_needed"], inp["critical_load_w"]
    units, kw, gj = inp["monthly_units"], inp["sanctioned_kw"], inp["gj_entitlement"]
    ex = inp.get("existing") if inp["customer_type"] == "existing" else None
    m = inp.get("measured") if inp["customer_type"] == "existing" else None
    install = inp.get("install_quote_rs")
    Y = a["solar_yield_kwh_per_kwp"]; gpk = Y / 12
    rte_of = lambda c: a["rte_lead_acid"] if c == "lead_acid" else a["rte_lfp"]
    life_of = lambda c: a["life_lead_acid_years"] if c == "lead_acid" else a["life_lfp_years"]

    def usable_of(v, ah, c, soh):
        if not v or not ah or c == "none":
            return 0
        f = a["lead_usable_per_kwh_nominal"] if c == "lead_acid" else a["lfp_usable_per_kwh_nominal"]
        return ((v * ah) / 1000) * f * (soh / 100 if soh else 1)

    def mget(k):
        return m[k] if m and is_num(m.get(k)) else None

    load_month = mget("circuit_kwh_month") if mget("circuit_kwh_month") is not None else units
    day_share = mget("daytime_load_share") if mget("daytime_load_share") is not None else a["daytime_load_share_default"]
    peak = max(crit, mget("peak_load_w") if mget("peak_load_w") is not None else 0)
    shut = mget("outage_shutdown_share") if mget("outage_shutdown_share") is not None else 0
    soc_typ = mget("soc_at_outage_median") / 100 if mget("soc_at_outage_median") is not None else 1
    soc_worst = mget("soc_at_outage_p10") / 100 if mget("soc_at_outage_p10") is not None else None

    ex_usable = usable_of(ex["system_voltage_v"], ex["battery_capacity_ah"], ex["battery_chemistry"], ex.get("soh_pct")) if ex else 0
    ex_pv = (ex.get("pv_capacity_wp") or 0) / 1000 if ex else 0
    is_hy = bool(ex) and ex["system_type"] == "solar_hybrid"
    ex_rte = rte_of(ex["battery_chemistry"]) if ex else 1
    ex_self = hybrid_self_use(ex_pv * gpk, load_month, day_share, ex_usable, ex_rte) if is_hy else 0
    gross = units + ex_self
    base_bill = monthly_bill(T, units, kw, gj)
    if ex and ex["battery_chemistry"] != "none" and ex["system_voltage_v"] and ex["battery_capacity_ah"]:
        ex_repl = {"times": replacement_times(ex.get("battery_age_years") or 0 if ex.get("battery_age_years") is not None else 0,
                                              life_of(ex["battery_chemistry"]), 10),
                   "price": replacement_price(cat, ex["system_voltage_v"], ex["battery_capacity_ah"], ex["battery_chemistry"],
                                              a["lead_usable_per_kwh_nominal"], a["lfp_usable_per_kwh_nominal"])}
    else:
        ex_repl = {"times": [], "price": 0}

    opts = []
    state = {"n10": 0, "n5": 0}

    def add(id, kind, hardware, subsidy, new_bill, rated_w, load_w, usable, soc_t, soc_w, same_battery, repl,
            purpose, needs_install, needs_subsidy, items):
        install_cost = install if needs_install and is_num(install) else 0
        upfront = hardware - subsidy + install_cost
        r10 = sum(len([t for t in r["times"] if t < 10]) * r["price"] for r in repl)
        r5 = sum(len([t for t in r["times"] if t < 5]) * r["price"] for r in repl)
        cost10 = upfront + 120 * new_bill + r10
        cost5 = upfront + 60 * new_bill + r5
        hrs = (usable * a["inverter_efficiency"] * soc_t) / (crit / 1000) if rated_w else 0
        hrs_w = (usable * a["inverter_efficiency"] * soc_w) / (crit / 1000) if rated_w and soc_w is not None else None
        change = new_bill - base_bill
        required = need > 0
        backup_ok = (not required) or (bool(rated_w) and hrs * 60 >= need)
        if required and same_battery and shut > a["max_shutdown_share"]:
            backup_ok = False
        power_ok = (not required) or (bool(rated_w) and rated_w >= load_w)
        saving = -change
        payback = r1(upfront / saving) if purpose == "savings" and saving > 0 and upfront > 0 else None
        if kind == "nothing":
            state["n10"], state["n5"] = cost10, cost5
        opts.append({"id": id, "kind": kind, "items": items, "upfront": jround(upfront),
                     "install_known": (not needs_install) or is_num(install),
                     "monthly_bill": jround(new_bill), "monthly_change": jround(change), "purpose": purpose,
                     "payback_months": payback, "cost_5y": jround(cost5), "cost_10y": jround(cost10),
                     "replacement_10y": jround(r10), "extra_10y_vs_nothing": 0,
                     "backup_hours": r1(hrs) if rated_w else None,
                     "backup_hours_worst": None if hrs_w is None else r1(hrs_w),
                     "outage_coverage": r3(outage_coverage(hrs, dur)) if rated_w else None,
                     "power_ok": power_ok, "backup_ok": backup_ok, "budget_ok": upfront <= inp["budget_rs"],
                     "meets_needs": power_ok and backup_ok, "needs_subsidy": needs_subsidy})

    def group(skus):
        c = {}
        for s in skus:
            c[s] = c.get(s, 0) + 1
        return [{"sku": s, "qty": q} for s, q in c.items()]

    # 1 nothing
    if ex:
        add("nothing", "nothing", 0, 0, base_bill, ex["rated_w"], peak, ex_usable, soc_typ, soc_worst, True, [ex_repl], "none", False, False, [])
    else:
        add("nothing", "nothing", 0, 0, base_bill, 0, crit, 0, 1, None, False, [], "none", False, False, [])
    # 2 fix
    if ex and peak > ex["rated_w"] >= crit and "SVC-CONFIG" in by:
        add("fix-loads", "fix", by["SVC-CONFIG"]["price_inr"], 0, base_bill, ex["rated_w"], crit, ex_usable, soc_typ, soc_worst,
            True, [ex_repl], "reliability", False, False, group(["SVC-CONFIG"]))
    # 2b settings: grid top-up
    def opt_a(k):
        hit = next((x for x in ctx["assumptions"] if x["id"] == k), None)
        try:
            v = float(hit["value"]) if hit is not None else float("nan")
        except (TypeError, ValueError):
            v = float("nan")
        return v if math.isfinite(v) else None
    top_t, top_w = opt_a("hybrid_gridfirst_soc_median"), opt_a("hybrid_gridfirst_soc_p10")
    ex_hrs = (ex_usable * a["inverter_efficiency"] * soc_typ) / (crit / 1000) if ex else 0
    if ex and is_hy and m and top_t is not None and top_t / 100 > soc_typ and ex_hrs * 60 < need \
            and ex.get("charger_priority") != "solar_and_utility" and "SVC-CONFIG" in by:
        also = peak > ex["rated_w"] >= crit
        direct = hybrid_self_use(ex_pv * gpk, load_month, day_share, 0, ex_rte)
        add("fix-settings-loads" if also else "fix-settings", "fix", by["SVC-CONFIG"]["price_inr"], 0,
            monthly_bill(T, gross - direct, kw, gj), ex["rated_w"], crit if also else peak, ex_usable, top_t / 100,
            None if top_w is None else top_w / 100, False, [ex_repl], "reliability", False, False, group(["SVC-CONFIG"]))
    # 3 battery
    if ex and ex["battery_chemistry"] != "none" and ex["system_voltage_v"]:
        for b in bank_configs(cat, ex["system_voltage_v"], ex["battery_chemistry"]):
            lfp = ex["battery_chemistry"] == "lfp"
            usable = ex_usable + b["usable"] if lfp else b["usable"]
            if not lfp and usable <= ex_usable + 1e-9:
                continue
            self_ = hybrid_self_use(ex_pv * gpk, load_month, day_share, usable, ex_rte) if is_hy else 0
            nb = monthly_bill(T, gross - self_, kw, gj) if is_hy else base_bill
            repl = ([ex_repl, {"times": replacement_times(0, life_of("lfp"), 10), "price": b["price"]}] if lfp
                    else [{"times": replacement_times(0, life_of("lead_acid"), 10), "price": b["price"]}])
            add(f"battery-{b['skus'][0]}-{len(b['skus'])}", "battery", b["price"], 0, nb, ex["rated_w"], peak, usable, soc_typ,
                soc_worst, False, repl, "both" if (is_hy and nb < base_bill) else "reliability", True, False, group(b["skus"]))
    # 4 inverter upgrade
    fam = "solar_hybrid" if is_hy else "home_ups"
    if ex and ex["system_type"] != "grid_tie_solar" and ex["rated_w"] < a["inverter_headroom"] * crit:
        invs = [p for p in cat if p["category"] == fam and p["residential"] and p["rated_w"] > ex["rated_w"]
                and p["rated_w"] >= a["inverter_headroom"] * crit and (not is_hy or p["max_pv_wp"] >= (ex.get("pv_capacity_wp") or 0))]
        invs = sorted(invs, key=lambda p: p["price_inr"])
        if invs:
            inv = invs[0]
            price, usable, skus, repl = inv["price_inr"], ex_usable, [inv["sku"]], [ex_repl]
            if inv["system_voltage_v"] != ex["system_voltage_v"] and ex["battery_chemistry"] != "none":
                bcs = bank_configs(cat, inv["system_voltage_v"], ex["battery_chemistry"])
                b = next((x for x in bcs if (x["usable"] * a["inverter_efficiency"]) / (crit / 1000) * 60 >= need), bcs[-1] if bcs else None)
                if b:
                    price += b["price"]; usable = b["usable"]; skus = skus + b["skus"]
                    repl = [{"times": replacement_times(0, life_of(ex["battery_chemistry"]), 10), "price": b["price"]}]
            self_ = hybrid_self_use(ex_pv * gpk, load_month, day_share, usable, ex_rte) if is_hy else 0
            add(f"inverter-{inv['sku']}", "inverter", price, 0, monthly_bill(T, gross - self_, kw, gj) if is_hy else base_bill,
                inv["rated_w"], crit, usable, soc_typ, soc_worst, usable == ex_usable, repl, "reliability", True, False, group(skus))
    # 5 right-size
    if ex and ex["system_type"] == "home_ups" and peak < 0.25 * ex["rated_w"]:
        ex_wave = by.get(ex["sku"], {}).get("wave_type")
        ups = sorted([p for p in cat if p["category"] == "home_ups" and p["residential"] and p["rated_w"] >= a["inverter_headroom"] * peak
                      and p["rated_w"] < ex["rated_w"] and (ex_wave != "pure_sine" or p.get("wave_type") == "pure_sine")],
                     key=lambda p: p["price_inr"])
        if ups:
            u = ups[0]
            bcs = bank_configs(cat, u["system_voltage_v"], "lead_acid")
            b = next((x for x in bcs if (x["usable"] * a["inverter_efficiency"]) / (crit / 1000) * 60 >= need), bcs[-1] if bcs else None)
            if b:
                add(f"rightsize-{u['sku']}", "system", u["price_inr"] + b["price"], 0, base_bill, u["rated_w"], peak, b["usable"],
                    soc_typ, soc_worst, False, [{"times": replacement_times(0, life_of("lead_acid"), 10), "price": b["price"]}],
                    "savings", True, False, group([u["sku"]] + b["skus"]))
    # 6 new customers: UPS
    if not ex:
        ups = sorted([p for p in cat if p["category"] == "home_ups" and p["residential"] and p["rated_w"] >= a["inverter_headroom"] * crit],
                     key=lambda p: p["price_inr"])[:2]
        for u in ups:
            bcs = bank_configs(cat, u["system_voltage_v"], "lead_acid")
            b = next((x for x in bcs if (x["usable"] * a["inverter_efficiency"]) / (crit / 1000) * 60 >= need), bcs[-1] if bcs else None)
            if not b:
                continue
            add(f"ups-{u['sku']}", "system", u["price_inr"] + b["price"], 0, base_bill, u["rated_w"], crit, b["usable"], 1, None,
                False, [{"times": replacement_times(0, life_of("lead_acid"), 10), "price": b["price"]}], "reliability", True, False,
                group([u["sku"]] + b["skus"]))
    # 7 hybrid system
    if not ex or ex["system_type"] == "home_ups":
        hys = sorted([p for p in cat if p["category"] == "solar_hybrid" and p["residential"]
                      and p["rated_w"] >= a["inverter_headroom"] * max(crit, peak if ex else crit)], key=lambda p: p["price_inr"])
        if hys:
            hy = hys[0]
            bcs = bank_configs(cat, hy["system_voltage_v"], "lfp")
            kwp = math.floor(min(inp["roof_kwp"], hy["max_pv_wp"] / 1000))
            if bcs and kwp >= 1:
                b = bcs[0]
                self_ = hybrid_self_use(kwp * gpk, load_month, day_share, b["usable"], a["rte_lfp"])
                add(f"hybrid-{hy['sku']}-{kwp}", "system", hy["price_inr"] + b["price"] + kwp * by["PV-KIT-1KW"]["price_inr"], 0,
                    monthly_bill(T, gross - self_, kw, gj), hy["rated_w"], peak if ex else crit, b["usable"], 1, None, False,
                    [{"times": replacement_times(0, life_of("lfp"), 10), "price": b["price"]}], "both", True, False,
                    group([hy["sku"], b["skus"][0]] + ["PV-KIT-1KW"] * kwp))
    # 8 grid-tie solar
    pv_price = by["PV-KIT-1KW"]["price_inr"]
    for k in range(1, math.floor(min(inp["roof_kwp"], kw, 5)) + 1):
        invs = sorted([p for p in cat if p["category"] == "grid_tie_solar" and p["max_pv_wp"] >= k * 1000], key=lambda p: p["price_inr"])
        if not invs:
            continue
        inv = invs[0]
        for sub in (False, True):
            gen = k * gpk
            net = units - gen
            exp = max(0.0, -net)
            credit = exp * export_rate(T, k, sub)
            nb = monthly_bill(T, max(0.0, net), kw, gj, k) - credit
            add(f"solar-{k}{'-sub' if sub else ''}", "solar", k * pv_price + inv["price_inr"], pm_surya_ghar(T, k) if sub else 0, nb,
                (0 if ex["system_type"] == "grid_tie_solar" else ex["rated_w"]) if ex else 0, peak if ex else crit,
                ex_usable, soc_typ, soc_worst, bool(ex), [ex_repl] if ex else [], "savings", False, sub,
                group([inv["sku"]] + ["PV-KIT-1KW"] * k))
    # 9 expand hybrid
    if is_hy and ex and ex.get("max_pv_wp"):
        room = math.floor((ex["max_pv_wp"] - ex["pv_capacity_wp"]) / 1000)
        for k in range(1, min(room, math.floor(inp["roof_kwp"])) + 1):
            self_ = hybrid_self_use((ex_pv + k) * gpk, load_month, day_share, ex_usable, ex_rte)
            add(f"expand-{k}", "solar_expand", k * pv_price, 0, monthly_bill(T, gross - self_, kw, gj), ex["rated_w"], peak,
                ex_usable, soc_typ, soc_worst, True, [ex_repl], "savings", False, False, group(["PV-KIT-1KW"] * k))

    # decision
    for o in opts:
        o["extra_10y_vs_nothing"] = jround(o["cost_10y"] - state["n10"])
    nothing = opts[0]
    allowed = lambda o: o["meets_needs"] and o["budget_ok"] and (inp["subsidy_confirmed"] or not o["needs_subsidy"])

    def worth(o):
        return o["kind"] == "fix" or (o["cost_10y"] <= (1 - a["min_saving_share_10y"]) * state["n10"] and (
            (o["payback_months"] is not None and o["payback_months"] <= a["max_payback_months"]) or o["cost_5y"] <= state["n5"]))

    def pick(lst):
        lo = min(o["cost_10y"] for o in lst)
        flt = [o for o in lst if o["cost_10y"] <= lo * 1.02 + 1]
        x = flt[0]
        for y in flt[1:]:
            if y["upfront"] < x["upfront"] or (y["upfront"] == x["upfront"] and y["cost_10y"] < x["cost_10y"]):
                x = y
        return x

    cands = [o for o in opts if allowed(o)]
    best = None
    if nothing in cands:
        better = [o for o in cands if o is not nothing and worth(o)]
        best = pick(better) if better else nothing
    elif cands:
        best = pick(cands)

    shortlist = ["nothing"]
    if best is not None and best is not nothing:
        shortlist.append(best["id"])
    used = {next(o for o in opts if o["id"] == i)["kind"] for i in shortlist}
    rest = [o for o in opts if o["id"] not in shortlist and (inp["subsidy_confirmed"] or not o["needs_subsidy"])]
    rest = sorted(rest, key=lambda o: (-int(o["meets_needs"]), -int(o["budget_ok"]), o["cost_10y"], o["upfront"]))
    for o in rest:
        if len(shortlist) >= 4:
            break
        if o["kind"] in used:
            continue
        shortlist.append(o["id"]); used.add(o["kind"])
    return {"engine_version": ENGINE_VERSION, "valid": True, "errors": errors, "warnings": warnings,
            "base_bill": jround(base_bill), "options": opts, "shortlist": shortlist,
            "recommended_id": best["id"] if best is not None else None}
