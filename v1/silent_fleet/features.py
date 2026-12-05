"""Household Energy Behaviour Fingerprint + Telemetry Trust Index.

Every feature is one documented formula over the validated 5-minute readings of one unit.
H = 5/60 h per reading. "Reporting" = a row exists for that 5-minute slot.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from .config import FLEET, VALIDATION, TRUST

H = FLEET["interval_h"]

FINGERPRINT_DOC = {
    "annual_load_kwh": "sum(load_power_w) * H / 1000 / coverage  (backed-up circuits only, not whole house)",
    "daytime_load_share": "load kWh 06:00-18:00 / load kWh",
    "evening_peak_share": "load kWh 18:00-23:00 / load kWh",
    "load_p99_w": "99th percentile of load_power_w",
    "load_p99_ratio": "load_p99_w / rated_w",
    "overload_readings": "count(load_power_w > rated_w) + count(fault E01) (max of the two)",
    "outage_hours_yr": "count(grid_voltage_v < 150 V while reporting) * H / coverage",
    "outage_events_yr": "number of contiguous runs of outage readings / coverage",
    "outage_median_min": "median length of outage runs (minutes)",
    "outage_p90_min": "90th percentile length of outage runs (minutes)",
    "mean_daily_dod_pct": "mean over days with discharge of (100 - daily min SoC)",
    "deep_discharge_day_share": "share of days with min SoC <= 20 %",
    "temp_p95_c": "95th percentile battery temperature",
    "pv_kwh": "sum(pv_power_w) * H / 1000 / coverage",
    "yield_kwh_per_kwp": "pv_kwh / (pv_capacity_wp/1000)",
    "midday_full_share": "share of 11:00-14:00 readings with SoC >= 98 %",
    "night_grid_charge_share": "share of 20:00-05:00 readings charging (current < -1 A) with PV < 20 W and mains present",
    "soh_first, soh_last, soh_drop_pts": "first/last daily BMS SOH (LFP only)",
    "e01/e03/e04/e05": "fault readings per code",
    "lead_r_rise": "lead-acid only: relative change in internal-resistance proxy, last vs first quarter (see lead_resistance_proxy)",
}


def outage_events(tel: pd.DataFrame) -> pd.DataFrame:
    """Contiguous runs of mains < 150 V. A run breaks at any missing slot, so reporting gaps
    are never counted as outage time (a silent unit is 'offline', not 'power cut')."""
    d = tel[["device_id", "timestamp", "grid_voltage_v", "fault_code"]].copy()
    d["e03"] = d.fault_code.astype(str) == "E03"
    d["out"] = d.grid_voltage_v < VALIDATION["grid_outage_v"]
    step = d.groupby("device_id", observed=True).timestamp.diff().dt.total_seconds().ne(300)
    new = d.out & (step | ~d.groupby("device_id", observed=True).out.shift(fill_value=False).astype(bool))
    d["run"] = new.cumsum()
    ev = d[d.out].groupby(["device_id", "run"], observed=True).agg(
        start=("timestamp", "min"), n=("timestamp", "size"), shutdown=("e03", "any")).reset_index()
    ev["minutes"] = ev.n * 5
    return ev[["device_id", "start", "minutes", "shutdown"]]


def lead_resistance_proxy(g: pd.DataFrame) -> float:
    """Slope of battery voltage vs discharge current (ohm-like) inside SoC 50-90 %, fitted per
    quarter. Ageing lead-acid shows a rising slope. Returns last/first - 1, or NaN."""
    m = (g.battery_current_a > 2) & g.battery_soc_pct.between(50, 90)
    d = g.loc[m, ["timestamp", "battery_voltage_v", "battery_current_a"]]
    if len(d) < 200:
        return np.nan
    q = d.timestamp.dt.to_period("Q")
    slopes = {}
    for k, x in d.groupby(q):
        if len(x) >= 50 and x.battery_current_a.std() > 0.5:
            slopes[k] = -np.polyfit(x.battery_current_a, x.battery_voltage_v, 1)[0]
    if len(slopes) < 2:
        return np.nan
    ks = sorted(slopes)
    a, b = slopes[ks[0]], slopes[ks[-1]]
    return float(b / a - 1) if a > 0 else np.nan


def fingerprint(tel: pd.DataFrame, dev: pd.DataFrame, qlog: pd.DataFrame) -> pd.DataFrame:
    meta = dev.set_index("device_id")
    cov = qlog.set_index("device_id")["coverage"]
    ev = outage_events(tel)
    rows = []
    for did, g in tel.groupby("device_id", observed=True):
        m = meta.loc[did]; c = float(cov[did]); hr = g.timestamp.dt.hour
        r = {"device_id": did}
        load = g.load_power_w
        if load.notna().any():
            tot = load.sum()
            r["annual_load_kwh"] = tot * H / 1000 / c
            r["daytime_load_share"] = load[hr.between(6, 17)].sum() / tot if tot else np.nan
            r["evening_peak_share"] = load[hr.between(18, 22)].sum() / tot if tot else np.nan
            r["load_mean_w"] = load.mean()
            r["load_p99_w"] = load.quantile(0.99)
            r["load_p99_ratio"] = r["load_p99_w"] / m.rated_w
            over = int((load > m.rated_w).sum())
        else:
            over = 0
        fc = g.fault_code.astype(str)
        for code in ["E01", "E03", "E04", "E05"]:
            r[code.lower()] = int((fc == code).sum())
        r["faults_reported"] = bool(g.fault_code.notna().any())
        r["overload_readings"] = max(over, r["e01"])
        e = ev[ev.device_id == did]
        r["outage_hours_yr"] = e.minutes.sum() / 60 / c
        r["outage_events_yr"] = len(e) / c
        r["outage_median_min"] = e.minutes.median() if len(e) else 0.0
        r["outage_p90_min"] = e.minutes.quantile(0.9) if len(e) else 0.0
        r["outage_shutdown_share"] = float(e.shutdown.mean()) if len(e) and r["faults_reported"] else np.nan
        soc = g.battery_soc_pct
        if soc.notna().any():
            day = g.timestamp.dt.date
            dmin = soc.groupby(day).min()
            dis = (g.battery_current_a > 1).groupby(day).any()
            dd = (100 - dmin)[dis.reindex(dmin.index, fill_value=False)]
            r["mean_daily_dod_pct"] = dd.mean() if len(dd) else 0.0
            r["deep_discharge_day_share"] = float((dmin <= 20).mean())
            r["temp_p95_c"] = g.battery_temp_c.quantile(0.95)
        if m.system_type in ("solar_hybrid", "grid_tie_solar"):
            pv = g.pv_power_w.sum() * H / 1000 / c
            r["pv_kwh"] = pv
            r["yield_kwh_per_kwp"] = pv / (m.pv_capacity_wp / 1000) if m.pv_capacity_wp else np.nan
        if m.system_type == "solar_hybrid":
            mid = hr.between(11, 13)
            r["midday_full_share"] = float((soc[mid] >= 98).mean())
            night = (hr >= 20) | (hr < 5)
            gc = (g.battery_current_a < -1) & (g.pv_power_w < 20) & (g.grid_voltage_v >= VALIDATION["grid_outage_v"])
            r["night_grid_charge_share"] = float(gc[night].mean())
        if g.battery_soh_pct.notna().any():
            s = g.battery_soh_pct.dropna()
            r["soh_first"], r["soh_last"] = float(s.iloc[0]), float(s.iloc[-1])
            r["soh_drop_pts"] = r["soh_first"] - r["soh_last"]
            r["imbalance_p95_mv"] = g.cell_imbalance_mv.quantile(0.95)
        if m.battery_chemistry == "lead_acid":
            r["lead_r_rise"] = lead_resistance_proxy(g)
        if m.system_type == "grid_tie_solar":
            r["export_kwh"] = (-g.grid_power_w.clip(upper=0)).sum() * H / 1000 / c
        rows.append(r)
    fp = pd.DataFrame(rows)
    return dev.merge(fp, on="device_id", how="left")


def trust_index(qlog: pd.DataFrame) -> pd.DataFrame:
    """TTI = 100 * coverage * validity * continuity * integrity
    validity   = 1 - (invalid SoC + invalid temp + unknown fault codes) / slots
    continuity = 1 - 0.5 * min(1, longest_gap_h / 168)
    integrity  = 0.9 if any clock reset or conflicting duplicate, else 1
    Bands: High >= 95, Medium >= 85, else Low. Low trust caps a finding at 'suspected'."""
    q = qlog.copy()
    q["validity"] = 1 - (q.invalid_soc + q.invalid_temp + q.unknown_fault_codes) / q.slots
    q["continuity"] = 1 - 0.5 * np.minimum(1, q.longest_gap_h / TRUST["gap_full_penalty_h"])
    q["integrity"] = np.where((q.clock_outside_window > 0) | (q.conflicting_duplicates > 0),
                              TRUST["clock_or_conflict_factor"], 1.0)
    q["tti"] = (100 * q.coverage.clip(upper=1) * q.validity * q.continuity * q.integrity).round(1)
    q["tti_band"] = np.select([q.tti >= TRUST["high"], q.tti >= TRUST["medium"]], ["High", "Medium"], "Low")
    return q
