"""'So what should I buy?' - deterministic purchase advisor.

Pure functions only. No LLM touches a number. The same formulas are ported 1:1 to
advisor_tool/engine.js and checked for parity by tests/test_parity.py.

Money: rupees. Energy: kWh. Every option is compared with 'Buy nothing' on the same bill model.
"""
from __future__ import annotations
import math
from .config import TARIFF, SUBSIDY, ADVISOR

LEAD_USABLE_PER_KWH_NOMINAL = 0.96 / 1.2    # catalogue: TallTubular 100Ah 12V -> 0.96 kWh usable
LFP_USABLE_PER_KWH_NOMINAL = 4.86 / 4.8     # catalogue: LithiumCore 48V 100Ah -> 4.86 kWh usable


# ---------------------------------------------------------------- bill model
def monthly_bill(units: float, sanctioned_kw: float, gj_entitlement: float, solar_kw_for_rebate: float = 0.0) -> float:
    """BESCOM domestic, FY26-27. Gruha Jyothi: zero bill up to entitlement; pay only excess units
    while use <= 200; above 200 the whole bill is payable."""
    rate = TARIFF["energy_rs_per_kwh"] + TARIFF["surcharge_rs_per_kwh"]
    units = max(0.0, units)
    if gj_entitlement > 0 and units <= TARIFF["gruha_jyothi_cap_units"]:
        return max(0.0, units - gj_entitlement) * rate
    fixed = TARIFF["fixed_rs_per_kw_month"] * sanctioned_kw
    rebate = TARIFF["solar_fixed_rebate_rs_per_kw"] * min(solar_kw_for_rebate, 10.0)
    return units * rate + max(0.0, fixed - rebate)


def export_rate(kwp: float, subsidised: bool) -> float:
    if not subsidised:
        return TARIFF["export_rs_per_kwh_no_subsidy"]
    for upto, r in TARIFF["export_rs_per_kwh_subsidy"]:
        if kwp <= upto:
            return r
    return TARIFF["export_rs_per_kwh_subsidy"][-1][1]


def pm_surya_ghar(kwp: float) -> float:
    s = SUBSIDY["per_kw_first2"] * min(kwp, 2) + SUBSIDY["per_kw_third"] * max(0.0, min(kwp, 3) - 2)
    return min(s, SUBSIDY["cap"])


# ---------------------------------------------------------------- equipment helpers
def bank_usable_kwh(voltage: float, ah: float, chemistry: str, soh_pct: float | None = None) -> float:
    if not voltage or not ah or chemistry == "none":
        return 0.0
    f = LEAD_USABLE_PER_KWH_NOMINAL if chemistry == "lead_acid" else LFP_USABLE_PER_KWH_NOMINAL
    soh = (soh_pct / 100.0) if soh_pct else 1.0
    return voltage * ah / 1000.0 * f * soh


def backup_hours(usable_kwh: float, critical_w: float) -> float:
    if critical_w <= 0:
        return math.inf
    return usable_kwh * ADVISOR["inverter_efficiency"] / (critical_w / 1000.0)


def outage_coverage(hours: float, durations: dict) -> float:
    """Share of the area's measured outages (minutes -> count) that end before the battery does."""
    tot = sum(durations.values())
    if not tot:
        return 1.0
    return sum(c for m, c in durations.items() if float(m) <= hours * 60) / tot


def battery_configs(cat: list, voltage: float, chemistry: str) -> list:
    out = []
    for p in cat:
        if p["category"] != "battery" or not p["system_voltage_v"]:
            continue
        is_lfp = "LFP" in p["sku"]
        if chemistry == "lead_acid" and not is_lfp and voltage % p["system_voltage_v"] == 0:
            n = int(voltage // p["system_voltage_v"])
            out.append({"skus": [p["sku"]] * n, "price": n * p["price_inr"], "usable_kwh": n * p["usable_kwh"]})
        if chemistry == "lfp" and is_lfp and p["system_voltage_v"] == voltage:
            out.append({"skus": [p["sku"]], "price": p["price_inr"], "usable_kwh": p["usable_kwh"]})
    return sorted(out, key=lambda c: c["price"])


# ---------------------------------------------------------------- solar energy
def hybrid_self_use_month(gen_month: float, circuit_kwh_month: float, daytime_share: float, battery_kwh: float) -> float:
    """Hybrids in this fleet never export. Solar is worth only what the home uses in daytime
    plus what the battery can hold for the evening (daily-average model)."""
    day_gen = gen_month / 30.0
    day_load = circuit_kwh_month / 30.0
    absorb = day_load * daytime_share + min(battery_kwh, day_load * (1 - daytime_share))
    return min(day_gen, absorb) * 30.0


# ---------------------------------------------------------------- options
def evaluate(c: dict, cat: list, yield_kwh_per_kwp: float, durations: dict) -> dict:
    """c: customer dict (see demo_households in pipeline). Returns options + recommendation."""
    units, kw, gj = c["monthly_units"], c["sanctioned_kw"], c["gj_entitlement"]
    crit = c["critical_load_w"]                       # SCENARIO: what must never switch off
    peak = max(crit, c.get("measured_peak_w") or 0)   # MEASURED p99 on the backed-up circuits
    shut = c.get("outage_shutdown_share") or 0.0       # MEASURED share of real cuts that ended in low-battery shutdown (E03)
    need_min = c["backup_minutes_needed"]
    ex = c["existing"]
    base_bill = monthly_bill(units, kw, gj)
    circuit = c["circuit_kwh_month"]
    dshare = c.get("daytime_load_share") or ADVISOR["daytime_load_share_default"]
    by_sku = {p["sku"]: p for p in cat}
    gen_per_kwp_m = yield_kwh_per_kwp / 12.0
    opts = []

    def add(name, kind, upfront, new_bill, rated_w, usable, notes, review=None, items=None, load_w=None, subsidy=False, same_battery=False):
        load_w = peak if load_w is None else load_w   # existing wiring carries the measured peak
        hrs = backup_hours(usable, crit) if rated_w else 0.0
        saving = base_bill - new_bill
        o = {
            "name": name, "kind": kind, "items": items or [], "upfront": round(upfront),
            "monthly_bill": round(new_bill), "monthly_saving": round(saving),
            "annual_saving": round(12 * saving),
            "payback_months": (round(upfront / saving, 1) if saving > 0 and upfront > 0 else (0.0 if upfront == 0 else None)),
            "cost_5y": round(upfront + 60 * new_bill), "cost_10y": round(upfront + 120 * new_bill),
            "backup_hours": (round(hrs, 1) if math.isfinite(hrs) else None),
            "outage_coverage": round(outage_coverage(hrs, durations), 3) if rated_w else 0.0,
            "power_ok": bool(rated_w and rated_w >= load_w), "needs_subsidy": subsidy,
            "backup_ok": bool(rated_w and hrs * 60 >= need_min),
            "budget_ok": upfront <= c["budget"], "notes": notes, "human_review": review,
        }
        if same_battery and shut > ADVISOR["max_shutdown_share"]:
            # the unit's own log beats the full-battery calculation
            o["backup_ok"] = False
            o["notes"] += f" In reality {100*shut:.0f}% of this home's cuts ended in a low-battery shutdown."
        if gj > 0 and kind == "solar":
            o["human_review"] = ((o["human_review"] + "; ") if o["human_review"] else "") + "Confirm export payment for a Gruha Jyothi home"
        o["meets_needs"] = o["power_ok"] and o["backup_ok"]
        opts.append(o)

    # existing system state
    ex_usable = bank_usable_kwh(ex["system_voltage_v"], ex["battery_capacity_ah"], ex["battery_chemistry"], ex.get("soh_pct"))
    ex_pv_kwp = (ex.get("pv_capacity_wp") or 0) / 1000.0
    is_hybrid = ex["system_type"] == "solar_hybrid"
    # monthly_units = grid units on the customer's bill, i.e. AFTER their existing solar.
    # gross = what the home consumes; an option changes only the solar self-use term (no double count).
    ex_self = hybrid_self_use_month(ex_pv_kwp * gen_per_kwp_m, circuit, dshare, ex_usable) if is_hybrid else 0.0
    gross = units + ex_self
    bill_now = base_bill
    add("Buy nothing (keep what you have)", "nothing", 0, bill_now, ex["rated_w"], ex_usable,
        "Your current system, as measured." + (" Lead-acid health cannot be measured; real backup may be shorter." if ex["battery_chemistry"] == "lead_acid" else ""), same_battery=True)

    # free / cheap fix: take heavy appliances off the backup circuit
    if peak > ex["rated_w"] >= crit:
        add("Installer visit: move heavy appliances (e.g. 2nd AC) off backup", "config", by_sku["SVC-CONFIG"]["price_inr"],
            bill_now, ex["rated_w"], ex_usable, f"Measured peak {peak:.0f} W is above the {ex['rated_w']:.0f} W rating; "
            f"your must-run load ({crit:.0f} W) fits. Stops the overload trips." + (" Moving daytime load off the inverter can reduce solar self-use." if is_hybrid else ""), None, ["SVC-CONFIG"], load_w=crit, same_battery=True)

    # battery upgrades on the existing inverter
    if ex["battery_chemistry"] in ("lead_acid", "lfp"):
        for b in battery_configs(cat, ex["system_voltage_v"], ex["battery_chemistry"]):
            if ex["battery_chemistry"] == "lfp":
                usable = ex_usable + b["usable_kwh"]
                label, rev = f"Add battery: {' + '.join(b['skus'])}", "Technician to confirm BMS pairing with the existing LFP module"
            else:
                usable = b["usable_kwh"]
                label, rev = f"Replace battery: {len(b['skus'])} x {b['skus'][0]}", None
                if usable <= ex_usable:
                    continue
            nb = monthly_bill(gross - hybrid_self_use_month(ex_pv_kwp * gen_per_kwp_m, circuit, dshare, usable), kw, gj) if is_hybrid else bill_now
            add(label, "battery", b["price"], nb, ex["rated_w"], usable,
                "Longer backup" + (" and less wasted solar" if is_hybrid else "") + ". Installation not included.", rev, b["skus"])

    # inverter upgrade within the same family
    fam = "solar_hybrid" if is_hybrid else "home_ups"
    if ex["system_type"] in ("home_ups", "solar_hybrid"):
        for p in cat:
            if ex["rated_w"] >= ADVISOR["inverter_headroom"] * crit:
                break  # current inverter already carries the must-run load
            if p["category"] != fam or p["rated_w"] <= ex["rated_w"] or p["rated_w"] < ADVISOR["inverter_headroom"] * crit:
                continue
            if is_hybrid and p["max_pv_wp"] < ex.get("pv_capacity_wp", 0):
                continue
            price, usable, skus = p["price_inr"], ex_usable, [p["sku"]]
            note = "Carries your must-run load with 20% headroom."
            if p["system_voltage_v"] != ex["system_voltage_v"]:
                bcs = battery_configs(cat, p["system_voltage_v"], ex["battery_chemistry"])
                if not bcs:
                    continue
                b = next((x for x in bcs if backup_hours(x["usable_kwh"], crit) * 60 >= need_min), bcs[-1])
                price += b["price"]; usable = b["usable_kwh"]; skus += b["skus"]
                note += f" Battery voltage changes ({ex['system_voltage_v']:.0f}V -> {p['system_voltage_v']:.0f}V), so the battery is replaced too."
            nb = monthly_bill(gross - hybrid_self_use_month(ex_pv_kwp * gen_per_kwp_m, circuit, dshare, usable), kw, gj) if is_hybrid else bill_now
            add(f"Upgrade inverter: {p['product_name']}", "inverter", price, nb, p["rated_w"], usable, note + " Installation not included.", None, skus, load_w=crit)
            break  # smallest sufficient model only

    # grid-tie rooftop solar (bill savings, no backup)
    pv_price = by_sku["PV-KIT-1KW"]["price_inr"]
    for kwp in range(1, int(min(c["roof_kwp"], kw, 6)) + 1):
        inv = next((p for p in cat if p["category"] == "grid_tie_solar" and p["max_pv_wp"] >= kwp * 1000), None)
        if not inv:
            continue
        for sub in ([False, True] if c.get("show_subsidy", True) else [False]):
            gen = kwp * gen_per_kwp_m
            net = units - gen
            nb = monthly_bill(max(0.0, net), kw, gj, kwp) - max(0.0, -net) * export_rate(kwp, sub)
            up = kwp * pv_price + inv["price_inr"] - (pm_surya_ghar(kwp) if sub else 0)
            add(f"Rooftop solar {kwp} kWp (grid-tie){' with PM Surya Ghar subsidy' if sub else ''}", "solar", up, nb,
                ex["rated_w"], ex_usable,
                f"About {gen:.0f} kWh/month at the fleet's measured {yield_kwh_per_kwp:.0f} kWh/kWp/yr. No extra backup."
                + (" Subsidy only if the customer qualifies (national portal, DCR panels, DISCOM approval)." if sub else ""),
                "Confirm subsidy eligibility" if sub else None, [inv["sku"]] + ["PV-KIT-1KW"] * kwp, subsidy=sub, same_battery=True)

    # solar expansion on an existing hybrid
    if is_hybrid and ex.get("max_pv_wp"):
        room = int((ex["max_pv_wp"] - ex["pv_capacity_wp"]) // 1000)
        for k in range(1, min(room, int(c["roof_kwp"])) + 1):
            s = hybrid_self_use_month((ex_pv_kwp + k) * gen_per_kwp_m, circuit, dshare, ex_usable)
            add(f"Add {k} kWp panels to your hybrid", "solar_expand", k * pv_price, monthly_bill(gross - s, kw, gj),
                ex["rated_w"], ex_usable, "Hybrid cannot export: extra panels only help if the home can use the power.", None, ["PV-KIT-1KW"] * k, same_battery=True)

    # UPS -> hybrid conversion
    if ex["system_type"] == "home_ups":
        for p in cat:
            if p["category"] != "solar_hybrid" or p["rated_w"] < ADVISOR["inverter_headroom"] * crit or p["sku"] == "HELIOS-8750":
                continue
            bcs = battery_configs(cat, p["system_voltage_v"], "lfp")
            if not bcs:
                continue
            kwp = int(min(c["roof_kwp"], p["max_pv_wp"] / 1000))
            if kwp < 1:
                continue
            b = bcs[0]
            s = hybrid_self_use_month(kwp * gen_per_kwp_m, circuit, dshare, b["usable_kwh"])
            add(f"Switch to solar hybrid: {p['product_name']} + {kwp} kWp + {b['skus'][0]}", "hybrid",
                p["price_inr"] + b["price"] + kwp * pv_price, monthly_bill(gross - s, kw, gj), p["rated_w"], b["usable_kwh"],
                "Solar + backup in one box. No export, so savings are limited to what the home uses.", None,
                [p["sku"], b["skus"][0]] + ["PV-KIT-1KW"] * kwp, load_w=crit)
            break

    # recommendation (honest-money rule):
    #  1. must keep must-run appliances on through the area's p90 outage, within budget;
    #  2. a purchase made only for savings must pay back within max_payback_months AND cut the
    #     10-year cost by >= 5 %; otherwise 'Buy nothing' (or the cheapest fix) wins;
    #  3. subsidy-dependent options are never the pick until eligibility is confirmed.
    sub_ok = c.get("subsidy_confirmed", False)
    nothing = opts[0]
    def ok(o):
        return o["meets_needs"] and o["budget_ok"] and (sub_ok or not o["needs_subsidy"])
    def worth_it(o):
        return o["kind"] == "config" or (o["payback_months"] is not None and o["payback_months"] <= ADVISOR["max_payback_months"]
                                       and nothing["cost_10y"] - o["cost_10y"] >= 0.05 * max(1, nothing["cost_10y"]))
    cands = [o for o in opts if ok(o)]
    def pick(lst):  # lowest 10-year cost; within 2 % of it, the cheapest to buy today
        m = min(o["cost_10y"] for o in lst)
        return min([o for o in lst if o["cost_10y"] <= m * 1.02 + 1], key=lambda o: (o["upfront"], o["cost_10y"]))
    best = None
    if nothing in cands:
        better = [o for o in cands if o is not nothing and worth_it(o)]
        best = pick(better) if better else nothing
    elif cands:
        best = pick(cands)
    if best is nothing:
        why = "Your current system already keeps your must-run appliances on through your area's typical outages, and no purchase pays for itself fast enough."
    elif best is not None:
        why = (f"Lowest-cost way to keep your must-run appliances ({crit:.0f} W) on through {need_min:.0f}-minute outages"
               + (f"; pays back in {best['payback_months']:.0f} months." if best["payback_months"] else "."))
    else:
        why = "No option meets both needs within the budget. Show the closest options and the extra budget needed."
    outside = [o for o in opts if o["meets_needs"] and not o["budget_ok"] and o["payback_months"]
               and o["payback_months"] <= ADVISOR["max_payback_months"]]
    stretch = min(outside, key=lambda o: o["cost_10y"]) if outside else None
    return {"base_bill": round(base_bill), "options": opts, "recommended": best["name"] if best else None, "why": why,
            "stretch_option": stretch["name"] if stretch else None}
