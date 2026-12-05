"""Writes the versioned data bundle (contract 2.0) and the governance files."""
from __future__ import annotations
import json, math, os
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from .config import FLEET, ADVISOR, ASSUMPTIONS, TARIFF, PIPELINE_VERSION, TRUST, VALIDATION
from .health import FAMILY

AS_OF = pd.Timestamp(FLEET["as_of"])


def clean(o):
    """JSON-safe: NaN/inf -> None, numpy scalars -> python."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return str(o)
    return o


def dump(obj, path):
    with open(path, "w") as f:
        json.dump(clean(obj), f, separators=(",", ":"), ensure_ascii=False)


def catalogue_records(cat: pd.DataFrame) -> list:
    out = []
    for p in cat.to_dict("records"):
        sku = p["sku"]
        chem = "lead_acid" if sku.startswith("BAT-TUB") else ("lfp" if sku.startswith("BAT-LFP") else None)
        rec = {k: (0 if (isinstance(v, float) and math.isnan(v)) else v) for k, v in p.items()}
        for b in ["solar_input", "smart_app"]:
            rec[b] = bool(rec[b]) if rec[b] not in (0, None) else False
        rec["wave_type"] = p["wave_type"] if isinstance(p["wave_type"], str) else None
        rec["description"] = p["description"] if isinstance(p["description"], str) else ""
        rec["chemistry"] = chem
        rec["residential"] = sku != "HELIOS-8750"
        out.append(rec)
    return out


def assumptions_records(ref_yield: float, topup: dict | None = None) -> list:
    named = [
        ("inverter_efficiency", "Inverter battery-to-AC efficiency", ADVISOR["inverter_efficiency"], "ratio", "ASSUMED", "Typical pure-sine inverter; not in catalogue"),
        ("rte_lead_acid", "Round-trip efficiency, lead-acid", ADVISOR["rte_lead_acid"], "ratio", "ASSUMED", "Typical flooded lead-acid"),
        ("rte_lfp", "Round-trip efficiency, LFP", ADVISOR["rte_lfp"], "ratio", "ASSUMED", "Typical LiFePO4"),
        ("life_lead_acid_years", "Service life, lead-acid battery", ADVISOR["life_lead_acid_yr"], "years", "ASSUMED", "Planning assumption for 10-year cost"),
        ("life_lfp_years", "Service life, LFP battery", ADVISOR["life_lfp_yr"], "years", "ASSUMED", "Planning assumption for 10-year cost"),
        ("inverter_headroom", "Inverter sized at this multiple of must-run load", ADVISOR["inverter_headroom"], "x", "ASSUMED", "Headroom for start-up surges"),
        ("max_payback_months", "Savings purchase recommended only if it pays back within", ADVISOR["max_payback_months"], "months", "ASSUMED", "Honest-money rule"),
        ("max_shutdown_share", "Existing battery does not cover outages if more cuts than this ended in shutdown", ADVISOR["max_shutdown_share"], "share", "ASSUMED", "Independent review finding (SV-0019)"),
        ("min_saving_share_10y", "A savings purchase must cut the 10-year cost by at least", 0.05, "share", "ASSUMED", "Avoid selling for trivial savings"),
        ("daytime_load_share_default", "Daytime share of use when no telemetry exists", ADVISOR["daytime_load_share_default"], "share", "ASSUMED", "Close to the fleet median measured daytime share"),
        ("solar_yield_kwh_per_kwp", "Solar output per kWp per year (healthy grid-tie units, median)", ref_yield, "kWh/kWp/yr", "CALCULATED", "Measured on Suryavolt's own grid-tie units, May 2025-Apr 2026"),
        ("lead_usable_per_kwh_nominal", "Usable share of nominal kWh, lead-acid", 0.96 / 1.2, "ratio", "CALCULATED", "Catalogue: TallTubular 100Ah 12V = 0.96 kWh usable"),
        ("lfp_usable_per_kwh_nominal", "Usable kWh per (system voltage x Ah), LFP", 4.86 / 4.8, "ratio", "CALCULATED",
         "Catalogue: LithiumCore 48V-class 100Ah = 4.86 kWh usable. Above 1 because a 48 V-class LFP pack runs at 51.2 V nominal (5.12 kWh); 4.86 kWh is 95% of that."),
        ("outage_threshold_v", "Mains below this voltage while reporting = power cut", VALIDATION["grid_outage_v"], "V", "ASSUMED", "No readings exist between 50 and 150 V"),
        ("outage_gap_merge_slots", "Missing readings bridged inside an outage", VALIDATION["gap_merge_slots"], "readings", "ASSUMED", "Only when both sides are below 150 V"),
        ("tti_gap_full_penalty_h", "Trust Index: a one-week silence halves continuity", TRUST["gap_full_penalty_h"], "hours", "ASSUMED", "Design choice"),
        ("tti_integrity_scale", "Trust Index integrity penalty per share of affected rows", TRUST["integrity_scale"], "x", "ASSUMED", "Proportional; floored at 0.85"),
        ("tariff_escalation", "Tariff change per year in 10-year costs", ADVISOR["tariff_escalation"], "% per year", "ASSUMED", "Flat: conservative for solar"),
        ("discount_rate_annual", "Discount rate for 10-year costs (money today is worth more than money later)", ADVISOR["discount_rate_annual"], "per year", "ASSUMED",
         "Opportunity cost of household money, set near typical Indian deposit and home-loan rates. At 0% the advisor favours bigger upfront purchases."),
        ("backup_reserve_soc", "Backup reserve set on a settings visit (battery stops running the house at this charge)", ADVISOR["backup_reserve_soc"], "share", "ASSUMED",
         "Technician's setting on solar-first hybrids; keeps this much charge for cuts. Confirmed on site; a second cut before the grid recharges starts lower."),
    ]
    if topup:
        named += [("hybrid_topup_soc_median", "Battery charge when a cut starts, hybrids that charge from the grid (median)", topup["median"], "%", "OBSERVED", topup["source"]),
                  ("hybrid_topup_soc_p10", "Battery charge when a cut starts, hybrids that charge from the grid (10th percentile)", topup["p10"], "%", "OBSERVED", topup["source"]),
                  ("hybrid_gridfirst_soc_median", "Battery charge when a cut starts, hybrids set grid-first (median)", topup["gridfirst_median"], "%", "OBSERVED", topup["gridfirst_source"]),
                  ("hybrid_gridfirst_soc_p10", "Battery charge when a cut starts, hybrids set grid-first (10th percentile)", topup["gridfirst_p10"], "%", "OBSERVED", topup["gridfirst_source"])]
    out = [{"id": i, "label": l, "value": float(v), "unit": u, "kind": k, "source": s, "rationale": s, "used_in": ["advisor"]} for i, l, v, u, k, s in named]
    for a in ASSUMPTIONS:
        if isinstance(a["value"], (int, float)) and a["value"] == a["value"]:
            out.append({**a, "value": float(a["value"]), "rationale": a["source"]})
    return out


def p90_rule(minutes: dict) -> float:
    """Smallest duration whose cumulative share of events >= 0.9 (same rule as the advisor engine)."""
    items = sorted((float(k), int(v)) for k, v in minutes.items())
    tot = sum(c for _, c in items); acc = 0
    for m, c in items:
        acc += c
        if acc / tot >= 0.9:
            return m
    return items[-1][0] if items else 60.0


APPLIANCES = {
    "SV-0030": [("fridge", "Refrigerator", 200, 1, True), ("ac1", "1.5-ton AC (bedroom)", 1500, 1, True), ("fans", "Ceiling fan", 75, 4, True),
                ("lights", "LED light", 15, 10, True), ("tv", "Television", 120, 1, True), ("router", "Wi-Fi router", 20, 1, True),
                ("laptop", "Laptop", 65, 2, True), ("desktop", "Desktop PC", 80, 1, True), ("ac2", "Second 1.5-ton AC", 1500, 1, False),
                ("geyser", "Water heater", 2000, 1, False)],
    "SV-0019": [("fridge", "Refrigerator", 200, 1, True), ("fans", "Ceiling fan", 75, 5, True), ("lights", "LED light", 15, 10, True),
                ("tv", "Television", 120, 1, True), ("router", "Wi-Fi router", 20, 1, True), ("laptop", "Laptop", 65, 2, True),
                ("purifier", "Water purifier", 60, 1, True), ("desktop", "Desktop PC", 80, 1, True), ("chargers", "Phone charger", 10, 4, True),
                ("stb", "Set-top box", 25, 1, True), ("wm", "Washing machine", 500, 1, False)],
    "SV-0047": [("fridge", "Refrigerator", 150, 1, True), ("fans", "Ceiling fan", 75, 2, True), ("lights", "LED light", 15, 4, True),
                ("router", "Wi-Fi router", 20, 1, True), ("chargers", "Phone charger", 10, 2, True), ("tv", "Television", 100, 1, False)],
    "walkin": [("fridge", "Refrigerator", 200, 1, True), ("fans", "Ceiling fan", 75, 3, True), ("lights", "LED light", 15, 6, True),
               ("router", "Wi-Fi router", 20, 1, True), ("tv", "Television", 65, 1, True), ("ac", "1.5-ton AC", 1500, 1, False)],
}
SCEN = {"SV-0030": dict(sanctioned_kw=7, gj_entitlement=0, budget_rs=60000, roof_kwp=3),
        "SV-0019": dict(sanctioned_kw=5, gj_entitlement=0, budget_rs=120000, roof_kwp=2),
        "SV-0047": dict(sanctioned_kw=3, gj_entitlement=127, budget_rs=50000, roof_kwp=3)}
WHY = {"SV-0030": ("Overloaded solar hybrid, Koramangala", "Inverter trips when the second AC starts (6,400 overload faults)"),
       "SV-0019": ("Small battery, fast wear, Whitefield", "Battery ran out in some cuts; health falling fast; solar wasted at midday"),
       "SV-0047": ("Oversized UPS, Indiranagar", "3,750 VA unit carrying ~160 W where cuts last minutes; Gruha Jyothi home"),
       "walkin": ("Walk-in customer, Whitefield", "No Suryavolt equipment; wants backup for essentials and asks about solar")}


def _appl(key):
    return [{"id": i, "name": n, "watts": w, "qty": q, "must_run": m} for i, n, w, q, m in APPLIANCES[key]]


def demos(devices: list, area_minutes: dict, cat_by_sku: dict) -> list:
    dv = {d["device_id"]: d for d in devices}
    out = []
    for did in ["SV-0030", "SV-0019", "SV-0047"]:
        d = dv[did]; f = d["fingerprint"]
        circuit = (f["annual_load_kwh"] or 0) / 12
        pv_m = (f["pv_kwh_yr"] or 0) / 12 if d["system_type"] == "solar_hybrid" else 0
        ap = _appl(did)
        inp = {"customer_type": "existing", "area": d["area"], "appliances": ap,
               "critical_load_w": sum(a["watts"] * a["qty"] for a in ap if a["must_run"]),
               "backup_minutes_needed": p90_rule(area_minutes[d["area"]]),
               "monthly_units": round(max(circuit - pv_m, 0)), **SCEN[did],
               "subsidy_confirmed": False, "install_quote_rs": None,
               "existing": {"sku": d["sku"], "system_type": d["system_type"], "rated_w": d["rated_w"], "system_voltage_v": d["system_voltage_v"],
                            "battery_chemistry": d["battery_chemistry"], "battery_capacity_ah": d["battery_capacity_ah"],
                            "battery_age_years": d["battery_age_years"], "soh_pct": f["soh_last"] if d["battery_chemistry"] == "lfp" else None,
                            "pv_capacity_wp": d["pv_capacity_wp"], "max_pv_wp": cat_by_sku[d["sku"]]["max_pv_wp"] or 0,
                            "charger_priority": d["charger_priority"]},
               "measured": {"device_id": did, "circuit_kwh_month": round(circuit, 1), "daytime_load_share": f["daytime_load_share"],
                            "peak_load_w": f["load_p99_w"], "outage_shutdown_share": f["outage_shutdown_share"],
                            "soc_at_outage_median": f["soc_at_outage_median"], "soc_at_outage_p10": f["soc_at_outage_p10"],
                            "pv_kwh_month": round(pv_m, 1) if pv_m else None,
                            "solar_fault": f.get("solar_status") == "not producing"}}
        out.append({"id": did, "label": WHY[did][0], "why": WHY[did][1], "input": inp})
    ap = _appl("walkin")
    out.append({"id": "walkin-whitefield", "label": WHY["walkin"][0], "why": WHY["walkin"][1], "input": {
        "customer_type": "new", "area": "Whitefield", "appliances": ap,
        "critical_load_w": sum(a["watts"] * a["qty"] for a in ap if a["must_run"]),
        "backup_minutes_needed": p90_rule(area_minutes["Whitefield"]), "monthly_units": 180, "sanctioned_kw": 4, "gj_entitlement": 0,
        "roof_kwp": 2, "budget_rs": 90000, "subsidy_confirmed": False, "install_quote_rs": None, "existing": None, "measured": None}})
    return out


def device_records(dev, cat, fp, trust, archetypes, anomaly_frame, alerts, solar_status) -> list:
    cat_i = cat.set_index("sku"); tr = trust.set_index("device_id"); fpi = fp.set_index("device_id")
    ss = solar_status.set_index("device_id") if len(solar_status) else pd.DataFrame()
    an = anomaly_frame.groupby("device_id") if anomaly_frame is not None else None
    al = alerts.groupby("device_id")
    out = []
    for m in dev.itertuples():
        did = m.device_id; f = fpi.loc[did]; t = tr.loc[did]
        chem = m.battery_chemistry
        nominal = (m.system_voltage_v or 0) * (m.battery_capacity_ah or 0) / 1000 if chem != "none" else 0
        usable = nominal * (0.8 if chem == "lead_acid" else 4.86 / 4.8) if nominal else None
        bdate = m.battery_install_date if isinstance(m.battery_install_date, str) else None
        fpd = {k: f.get(k) for k in ["annual_load_kwh", "load_mean_w", "load_p99_w", "load_p99_ratio", "daytime_load_share", "evening_peak_share",
                                     "outage_hours_yr", "outage_events_yr", "outage_median_min", "outage_p90_min", "outage_shutdown_share",
                                     "soc_at_outage_median", "soc_at_outage_p10", "outage_load_median_w", "outage_load_p90_w", "mean_daily_dod_pct", "deep_discharge_day_share", "temp_p95_c",
                                     "pv_kwh_yr", "yield_kwh_per_kwp", "midday_full_share", "night_grid_charge_share", "grid_cycling_share",
                                     "soh_first", "soh_last", "soh_slope_pts_per_yr", "imbalance_p95_mv", "lead_r_rise",
                                     "overload_readings_total", "overload_on_battery_readings", "e01", "e03", "e04", "e05", "faults_reported"]}
        fpd["performance_ratio"] = float(ss.loc[did].performance_ratio) if did in ss.index else None
        fpd["solar_status"] = str(ss.loc[did].solar_status) if did in ss.index else None
        fpd["soh_resets"] = f.get("soh_resets") or []
        anom = None
        if an is not None and did in an.groups:
            g = an.get_group(did)
            top = g.sort_values("anomaly", ascending=False).head(5)
            anom = {"days_flagged": int(g.flag.sum()), "top_days": [str(pd.Timestamp(x).date()) for x in top.d], "score_p95": float(g.anomaly.quantile(0.95))}
        da = al.get_group(did) if did in al.groups else pd.DataFrame(columns=["severity"])
        notes = []
        if t.longest_gap_h > 24: notes.append(f"Silent for {t.longest_gap_h:.0f} hours at one point")
        if t.clock_rows: notes.append(f"{int(t.clock_rows)} rows had a clock reset (re-anchored)")
        if t.conflicting_duplicates: notes.append(f"{int(t.conflicting_duplicates)} conflicting duplicate readings")
        if t.unknown_fault_codes: notes.append(f"{int(t.unknown_fault_codes)} undocumented error codes kept as unknown")
        out.append({
            "device_id": did, "area": m.area, "area_type": m.area_type, "system_type": m.system_type, "family": FAMILY[m.system_type],
            "model": m.model, "sku": m.sku, "rated_w": m.rated_w, "rated_va": m.rated_va,
            "system_voltage_v": m.system_voltage_v if not pd.isna(m.system_voltage_v) else None,
            "battery_chemistry": chem, "battery_capacity_ah": m.battery_capacity_ah if not pd.isna(m.battery_capacity_ah) else None,
            "bank_usable_kwh": round(usable, 2) if usable else None, "pv_capacity_wp": m.pv_capacity_wp,
            "max_pv_wp": float(cat_i.loc[m.sku].max_pv_wp) if not pd.isna(cat_i.loc[m.sku].max_pv_wp) else None,
            "output_priority": m.output_priority if isinstance(m.output_priority, str) else None,
            "charger_priority": m.charger_priority if isinstance(m.charger_priority, str) else None,
            "install_date": m.install_date, "battery_install_date": bdate,
            "battery_age_years": round((AS_OF - pd.Timestamp(bdate)).days / 365.25, 2) if bdate else None,
            "gateway_fw": m.gateway_fw, "fw_generation": 1 if str(m.gateway_fw).startswith("1.") else 2, "app_connected": bool(m.app_connected),
            "trust": {"tti": t.tti, "band": t.band, "coverage": round(t.coverage, 4), "validity": round(t.validity, 5), "continuity": round(t.continuity, 4),
                      "integrity": round(t.integrity, 4), "longest_gap_h": round(t.longest_gap_h, 1), "clock_rows": int(t.clock_rows),
                      "conflicting_duplicates": int(t.conflicting_duplicates), "invalid_values": int(t.invalid_values),
                      "unknown_fault_codes": int(t.unknown_fault_codes), "notes": notes},
            "fingerprint": fpd, "archetype": archetypes.get(did), "anomaly": anom,
            "open_alerts": int(len(da)), "open_alert_codes": sorted(map(str, da.code)) if len(da) else [],
            "max_severity": int(da.severity.max()) if len(da) else 0,
            "last_valid_observation": str(t.last_valid)})
    return out


def daily_records(daily: dict, anomaly_frame, solar_frame) -> dict:
    an = anomaly_frame.set_index(["device_id", "d"]).anomaly if anomaly_frame is not None else None
    sp = solar_frame.set_index(["device_id", "d"]).pred if solar_frame is not None else None
    out = {}
    for did, d in daily.items():
        rows = []
        for dt, r in d.iterrows():
            def rr(v, n=2):
                return None if (v is None or pd.isna(v)) else round(float(v), n)
            rows.append({"d": str(dt.date()), "cov": rr(r["cov"], 2), "load_kwh": rr(r.load_kwh, 1), "pv_kwh": rr(r.pv_kwh, 1),
                         "pv_per_kwp": rr(r.pv_per_kwp), "pv_expected_per_kwp": rr(sp.get((did, dt))) if sp is not None else None,
                         "grid_kwh": rr(r.grid_kwh, 1), "export_kwh": rr(r.export_kwh, 1), "soc_min": rr(r.soc_min, 1), "soc_mean": rr(r.soc_mean, 1),
                         "temp_max": rr(r.temp_max, 1), "temp_mean": rr(r.temp_mean, 1), "vbat_min": rr(r.vbat_min, 1), "soh": rr(r.soh, 1),
                         "imb_p95": rr(r.imb, 0), "out_min": int(r.out_min), "out_events": int(r.out_events),
                         "e01": int(r.e01), "e03": int(r.e03), "e04": int(r.e04), "e05": int(r.e05), "over_batt_min": int(r.over_batt_min),
                         "anomaly": rr(an.get((did, dt)), 2) if an is not None else None})
        out[did] = {"device_id": did, "rows": rows}
    return out


def manifest(sources, qlog, q, dev, tel_rows_clean) -> dict:
    return {"contract_version": "2.0", "pipeline_version": PIPELINE_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "window": {"start": FLEET["window_start"], "end": FLEET["window_end"]},
            "sources": sources,
            "counts": {"devices": int(len(dev)), "fw1_devices": int(dev.gateway_fw.astype(str).str.startswith("1.").sum()),
                       "rows_raw": int(qlog.rows_raw.sum()), "rows_clean": int(tel_rows_clean),
                       "quarantined": int(qlog.rows_raw.sum() - tel_rows_clean)},
            "quarantine": q,
            "privacy": ["No installation coordinates (area names only)", "No raw 5-minute telemetry (daily aggregates only)",
                        "No customer names or contact details exist in the source data", "Device identifiers are fleet IDs, not customer identity"]}
