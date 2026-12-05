"""End-to-end run: python -m silent_fleet.pipeline <data_dir> <out_dir>"""
from __future__ import annotations
import json, os, sys, time
import numpy as np
import pandas as pd
from .ingest import load_reference, ingest, validate
from .features import fingerprint, trust_index, outage_events, FINGERPRINT_DOC
from .health import call_list
from .market import area_ranking, WEIGHTS
from .advisor import evaluate
from .config import TARIFF, SUBSIDY, ADVISOR

DEMO = {  # three real households. MEASURED fields come from telemetry; SCENARIO fields are typed by the salesperson.
    "SV-0030": {"why": "Overloaded hybrid (inverter trips), Koramangala",
                "scenario": {"sanctioned_kw": 7, "gj_entitlement": 0, "budget": 60000, "roof_kwp": 3, "critical_load_w": 2500}},
    "SV-0019": {"why": "Small battery wastes solar and is wearing fast, Whitefield",
                "scenario": {"sanctioned_kw": 5, "gj_entitlement": 0, "budget": 120000, "roof_kwp": 2, "critical_load_w": 1200}},
    "SV-0047": {"why": "Big 3,750 VA UPS where cuts last minutes, Indiranagar (Gruha Jyothi home)",
                "scenario": {"sanctioned_kw": 3, "gj_entitlement": 127, "budget": 50000, "roof_kwp": 3, "critical_load_w": 400}},
}


def household_input(r: pd.Series, area_minutes: dict, scen: dict) -> dict:
    """Salesperson's form for a real unit. Bill units: SCENARIO set to the measured backed-up
    circuit use (a floor for the real bill). Must-run load: MEASURED p99 of backed-up circuits."""
    circuit = float(r.annual_load_kwh) / 12
    grid_units = circuit - (float(r.pv_kwh) / 12 if r.system_type == "solar_hybrid" and pd.notna(r.pv_kwh) else 0)
    return {
        "device_id": r.device_id, "area": r.area,
        "monthly_units": round(max(grid_units, 0)), "circuit_kwh_month": round(circuit, 1),
        "daytime_load_share": round(float(r.daytime_load_share), 3),
        "critical_load_w": round(float(r.load_p99_w)), "measured_peak_w": round(float(r.load_p99_w)),
        "subsidy_confirmed": False,
        "outage_shutdown_share": (None if pd.isna(r.get("outage_shutdown_share")) else round(float(r.outage_shutdown_share), 3)),
        "backup_minutes_needed": float(np.percentile(np.repeat([float(k) for k in area_minutes], list(area_minutes.values())), 90)) if area_minutes else 60.0,
        "show_subsidy": True,
        "existing": {k: (None if pd.isna(r[k]) else (r[k].item() if hasattr(r[k], "item") else r[k])) for k in
                     ["sku", "model", "system_type", "rated_w", "system_voltage_v", "battery_chemistry",
                      "battery_capacity_ah", "pv_capacity_wp", "max_pv_wp"]} | {"soh_pct": (None if pd.isna(r.get("soh_last")) else float(r.soh_last))},
        **scen,
        "labels": {"MEASURED": ["outage_shutdown_share", "circuit_kwh_month", "daytime_load_share", "measured_peak_w", "backup_minutes_needed", "existing"],
                   "SCENARIO": ["monthly_units", "critical_load_w", "sanctioned_kw", "gj_entitlement", "budget", "roof_kwp", "subsidy_confirmed"]},
    }


def run(data_dir: str, out_dir: str) -> dict:
    t0 = time.time()
    os.makedirs(out_dir, exist_ok=True)
    dev, cat = load_reference(data_dir)
    tel, qlog = validate(ingest(data_dir, dev))
    trust = trust_index(qlog)
    fp = fingerprint(tel, dev, qlog)
    calls, ref_yield = call_list(fp, trust)
    areas = area_ranking(fp, calls)
    ev = outage_events(tel).merge(dev[["device_id", "area"]], on="device_id")
    area_minutes = {a: {str(k): int(v) for k, v in g.minutes.value_counts().sort_index().items()} for a, g in ev.groupby("area")}

    catl = cat.replace({np.nan: None}).to_dict("records")
    for p in catl:
        for k in ["rated_w", "system_voltage_v", "max_pv_wp", "usable_kwh"]:
            p[k] = p[k] or 0
    demos = {}
    fpi = fp.merge(cat[["sku", "max_pv_wp"]], on="sku", how="left").set_index("device_id", drop=False)
    for did, d in DEMO.items():
        r = fpi.loc[did]
        inp = household_input(r, area_minutes[r.area], d["scenario"])
        demos[did] = {"why": d["why"], "input": inp, "result": evaluate(inp, catl, ref_yield, area_minutes[r.area])}

    # model check: hybrid self-use model vs measured PV on hybrids with working solar
    from .advisor import hybrid_self_use_month, bank_usable_kwh
    cal = []
    for _, r in fp[(fp.system_type == "solar_hybrid") & (fp.yield_kwh_per_kwp > 300)].iterrows():
        u = bank_usable_kwh(r.system_voltage_v, r.battery_capacity_ah, "lfp", r.soh_last)
        pred = hybrid_self_use_month(r.pv_capacity_wp / 1000 * ref_yield / 12, r.annual_load_kwh / 12, r.daytime_load_share, u)
        cal.append({"device_id": r.device_id, "measured_pv_kwh_month": round(r.pv_kwh / 12), "model_kwh_month": round(pred)})
    cal = pd.DataFrame(cal); cal["err_pct"] = (100 * (cal.model_kwh_month / cal.measured_pv_kwh_month - 1)).round(0)
    cal.to_csv(f"{out_dir}/hybrid_model_calibration.csv", index=False)
    trust.to_csv(f"{out_dir}/data_quality_and_trust.csv", index=False)
    fp.to_csv(f"{out_dir}/household_fingerprint.csv", index=False)
    calls.to_csv(f"{out_dir}/call_list.csv", index=False)
    areas.to_csv(f"{out_dir}/area_ranking.csv", index=False)
    json.dump(FINGERPRINT_DOC, open(f"{out_dir}/fingerprint_formulas.json", "w"), indent=1)
    tool = {"catalogue": catl, "tariff": TARIFF, "subsidy": SUBSIDY, "advisor": ADVISOR,
            "yield_kwh_per_kwp": float(ref_yield), "area_outage_minutes": area_minutes,
            "areas": areas[["area", "rank", "segment", "what_to_sell", "outage_hours_yr", "outage_median_min", "units"]].round(1).to_dict("records"),
            "demos": {k: v["input"] for k, v in demos.items()}}
    json.dump(tool, open(f"{out_dir}/advisor_data.json", "w"), indent=1, default=float)
    json.dump(demos, open(f"{out_dir}/demo_results.json", "w"), indent=1, default=float)
    summary = {"devices": int(dev.shape[0]), "rows_raw": int(qlog.rows_raw.sum()), "rows_clean": int(len(tel)),
               "fw1_units": int((dev.gateway_fw.str.startswith("1.")).sum()), "reference_yield": float(ref_yield),
               "calls_total": int(len(calls)), "calls_p1": int((calls.severity == 3).sum()), "calls_p2": int((calls.severity == 2).sum()),
               "runtime_s": round(time.time() - t0, 1), "weights": WEIGHTS}
    json.dump(summary, open(f"{out_dir}/run_summary.json", "w"), indent=1, default=float)
    return {"tel": tel, "qlog": qlog, "trust": trust, "fp": fp, "calls": calls, "areas": areas, "demos": demos, "summary": summary}


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2])["summary"], indent=1, default=float))
