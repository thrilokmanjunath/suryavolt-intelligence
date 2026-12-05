"""Outage events, daily feature rows and the annual Household Energy Behaviour Fingerprint.

All formulas are documented in indicators.json (export.INDICATORS). Measured vs derived:
daily sums/minima are CALCULATED from OBSERVED readings; nothing here is a model output.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from .config import FLEET, VALIDATION, TRUST

H = FLEET["interval_h"]
W0 = pd.Timestamp(FLEET["window_start"])


def slot_index(ts: pd.Series) -> np.ndarray:
    return ((ts - W0).dt.total_seconds() // 300).astype(np.int64).to_numpy()


def outage_events(g: pd.DataFrame, merge_slots: int = VALIDATION["gap_merge_slots"]) -> pd.DataFrame:
    """Outage = mains < 150 V while the unit reports. Consecutive outage readings form one event.
    A gap of <= merge_slots missing readings is bridged ONLY when the readings on both sides are
    outage readings. Any longer gap, or a gap next to a normal reading, ends the event: a silent
    unit is 'offline', never 'power cut'. Duration counts the bridged slots.
    merge_slots=0 reproduces v1 behaviour (any missing slot splits an event)."""
    g = g.sort_values("timestamp")
    k = slot_index(g.timestamp)
    o = (g.grid_voltage_v.to_numpy() < VALIDATION["grid_outage_v"])
    soc = g.battery_soc_pct.to_numpy(dtype=float)
    e03 = (g.fault_code.astype(str).to_numpy() == "E03")
    ts = g.timestamp.to_numpy()
    oi = np.flatnonzero(o)
    if len(oi) == 0:
        return pd.DataFrame(columns=["start", "minutes", "soc_at_start", "shutdown", "slot"])
    adjacent = np.r_[False, np.diff(oi) == 1]                 # no normal reading in between
    small_gap = np.r_[False, np.diff(k[oi]) <= merge_slots + 1]
    new = ~(adjacent & small_gap)
    eid = np.cumsum(new) - 1
    starts = oi[new]
    ends = oi[np.r_[new[1:], True]]
    prev_ok = (starts > 0)
    prev_idx = np.where(prev_ok, starts - 1, starts)
    use_prev = prev_ok & (k[starts] - k[prev_idx] == 1) & ~o[prev_idx]
    s0 = np.where(use_prev, soc[prev_idx], soc[starts])
    shut = np.bincount(eid, weights=e03[oi].astype(float), minlength=len(starts)) > 0
    rows = list(zip(ts[starts], ((k[ends] - k[starts] + 1) * 5).astype(int), s0, shut, k[starts].astype(int)))
    ev = pd.DataFrame(rows, columns=["start", "minutes", "soc_at_start", "shutdown", "slot"])
    return ev


def _per_device_daily(g: pd.DataFrame, meta: pd.Series, ev: pd.DataFrame) -> pd.DataFrame:
    g = g.sort_values("timestamp")
    day = g.timestamp.dt.floor("D")
    rated = float(meta.rated_w)
    on_batt = (g.grid_voltage_v < VALIDATION["grid_outage_v"]) | (g.battery_current_a > 1)
    over_b = (g.load_power_w > rated) & on_batt
    fc = g.fault_code.astype(str)
    df = pd.DataFrame({
        "day": day, "load": g.load_power_w, "pv": g.pv_power_w,
        "gimp": g.grid_power_w.clip(lower=0), "gexp": (-g.grid_power_w).clip(lower=0),
        "soc": g.battery_soc_pct, "temp": g.battery_temp_c, "vbat": g.battery_voltage_v,
        "soh": g.battery_soh_pct, "imb": g.cell_imbalance_mv,
        "e01": fc == "E01", "e03": fc == "E03", "e04": fc == "E04", "e05": fc == "E05",
        "ob": over_b,
    })
    a = df.groupby("day").agg(
        n=("load", "size"),
        load=("load", lambda s: s.sum(min_count=1)), pv=("pv", lambda s: s.sum(min_count=1)),
        gimp=("gimp", "sum"), gexp=("gexp", "sum"),
        soc_min=("soc", "min"), soc_mean=("soc", "mean"), temp_max=("temp", "max"), temp_mean=("temp", "mean"),
        vbat_min=("vbat", "min"), soh=("soh", "last"), imb=("imb", lambda s: s.quantile(0.95) if s.notna().any() else np.nan),
        e01=("e01", "sum"), e03=("e03", "sum"), e04=("e04", "sum"), e05=("e05", "sum"), ob=("ob", "sum"))
    out = pd.DataFrame(index=pd.date_range(W0.normalize(), pd.Timestamp(FLEET["window_end"]).normalize(), freq="D"))
    out = out.join(a)
    out["cov"] = out.n.fillna(0) / FLEET["slots_per_day"]
    out["load_kwh"] = out.load * H / 1000
    out["pv_kwh"] = out.pv * H / 1000
    kwp = (meta.pv_capacity_wp or 0) / 1000
    out["pv_per_kwp"] = out.pv_kwh / kwp if kwp else np.nan
    has_grid_flow = meta.system_type != "grid_tie_solar" or True
    out["grid_kwh"] = out.gimp * H / 1000
    out["export_kwh"] = out.gexp * H / 1000
    if len(ev):
        evd = ev.assign(day=pd.to_datetime(ev.start).dt.floor("D")).groupby("day").agg(out_min=("minutes", "sum"), out_events=("minutes", "size"))
        out = out.join(evd)
    else:
        out["out_min"] = 0; out["out_events"] = 0
    out[["out_min", "out_events"]] = out[["out_min", "out_events"]].fillna(0)
    out["over_batt_min"] = out.ob.fillna(0) * 5
    for c in ["e01", "e03", "e04", "e05"]:
        out[c] = out[c].fillna(0)
    nodata = out.n.isna()
    out.loc[nodata, ["grid_kwh", "export_kwh"]] = np.nan
    return out


def soh_slope(sd: pd.Series, jump: float = 2.0) -> tuple[float | None, list]:
    """SOH trend in points/year. A day-to-day rise of more than `jump` points is a reset (battery
    replaced or BMS recalibrated): the year is split there and the slope is the length-weighted mean of
    the segment slopes (segments >= 30 days). v1 fitted one line through the reset, so SV-0004 looked
    like it was gaining health."""
    v = sd.to_numpy(dtype=float); idx = sd.index
    cuts = np.flatnonzero(np.diff(v) > jump) + 1
    bounds = np.r_[0, cuts, len(v)]
    slopes, w = [], []
    for a, b in zip(bounds[:-1], bounds[1:]):
        if b - a >= 30:
            x = (idx[a:b] - idx[a]).days.to_numpy(dtype=float) / 365.25
            slopes.append(np.polyfit(x, v[a:b], 1)[0]); w.append(b - a)
    resets = [str(idx[c].date()) for c in cuts]
    return (float(np.average(slopes, weights=w)) if slopes else None), resets


def lead_resistance_proxy(g: pd.DataFrame) -> float:
    m = (g.battery_current_a > 2) & g.battery_soc_pct.between(50, 90)
    d = g.loc[m, ["timestamp", "battery_voltage_v", "battery_current_a"]]
    if len(d) < 200:
        return np.nan
    q = d.timestamp.dt.to_period("Q")
    slopes = {}
    for key, x in d.groupby(q):
        if len(x) >= 50 and x.battery_current_a.std() > 0.5:
            slopes[key] = -np.polyfit(x.battery_current_a, x.battery_voltage_v, 1)[0]
    if len(slopes) < 2:
        return np.nan
    ks = sorted(slopes); a, b = slopes[ks[0]], slopes[ks[-1]]
    return float(b / a - 1) if a > 0 else np.nan


def device_features(tel: pd.DataFrame, dev: pd.DataFrame, qlog: pd.DataFrame):
    """Returns: daily (dict device -> DataFrame), fp (DataFrame of annual features), events (DataFrame),
    load_shapes (DataFrame: device, daytype, h0..h23 normalised)."""
    meta = dev.set_index("device_id")
    cov = qlog.set_index("device_id")["coverage"]
    daily, fps, evs, shapes = {}, [], [], []
    for did, g in tel.groupby("device_id", observed=True):
        g = g.sort_values("timestamp")
        m = meta.loc[did]; c = float(cov[did])
        ev = outage_events(g); ev.insert(0, "device_id", did)
        evs.append(ev)
        d = _per_device_daily(g, m, ev)
        daily[did] = d
        hr = g.timestamp.dt.hour
        r = {"device_id": did}
        load = g.load_power_w
        if load.notna().any():
            tot = float(load.sum())
            r["annual_load_kwh"] = tot * H / 1000 / c
            r["load_mean_w"] = float(load.mean()); r["load_p99_w"] = float(load.quantile(0.99))
            r["load_p99_ratio"] = r["load_p99_w"] / float(m.rated_w)
            r["daytime_load_share"] = float(load[hr.between(6, 17)].sum() / tot) if tot else None
            r["evening_peak_share"] = float(load[hr.between(18, 22)].sum() / tot) if tot else None
            # 24-hour load shape, weekday / weekend, normalised to mean 1 (input to archetype clustering)
            wk = np.where(g.timestamp.dt.dayofweek < 5, "weekday", "weekend")
            prof = load.groupby([wk, hr]).mean().unstack()
            for dt in prof.index:
                v = prof.loc[dt].reindex(range(24)).to_numpy(dtype=float)
                if np.nanmean(v) > 0:
                    shapes.append({"device_id": did, "daytype": dt, **{f"h{i}": v[i] / np.nanmean(v) for i in range(24)}})
        else:
            r.update({k: None for k in ["annual_load_kwh", "load_mean_w", "load_p99_w", "load_p99_ratio", "daytime_load_share", "evening_peak_share"]})
        fc = g.fault_code.astype(str)
        for code in ["E01", "E03", "E04", "E05"]:
            r[code.lower()] = int((fc == code).sum())
        r["faults_reported"] = bool(g.fault_code.notna().any())
        r["overload_readings_total"] = int((load > m.rated_w).sum()) if load.notna().any() else 0
        r["overload_on_battery_readings"] = int(d.over_batt_min.sum() // 5)
        r["outage_hours_yr"] = float(ev.minutes.sum() / 60 / c)
        r["outage_events_yr"] = float(len(ev) / c)
        r["outage_median_min"] = float(ev.minutes.median()) if len(ev) else 0.0
        r["outage_p90_min"] = float(ev.minutes.quantile(0.9)) if len(ev) else 0.0
        r["outage_shutdown_share"] = float(ev.shutdown.mean()) if (len(ev) and r["faults_reported"]) else None
        # load the inverter actually carried while the grid was down (basis for the default must-run load)
        ol = g.load_power_w[(g.grid_voltage_v < VALIDATION["grid_outage_v"]).to_numpy()].dropna()
        r["outage_load_median_w"] = float(ol.median()) if len(ol) >= 12 else None
        r["outage_load_p90_w"] = float(ol.quantile(0.9)) if len(ol) >= 12 else None
        sas = ev.soc_at_start.dropna()
        r["soc_at_outage_median"] = float(sas.median()) if len(sas) else None
        r["soc_at_outage_p10"] = float(sas.quantile(0.1)) if len(sas) else None
        soc = g.battery_soc_pct
        if soc.notna().any():
            dis_day = d.soc_min.notna()
            dod = (100 - d.soc_min)[dis_day]
            r["mean_daily_dod_pct"] = float(dod.mean())
            r["deep_discharge_day_share"] = float((d.soc_min[dis_day] <= 20).mean())
            r["temp_p95_c"] = float(g.battery_temp_c.quantile(0.95))
        else:
            r.update({"mean_daily_dod_pct": None, "deep_discharge_day_share": None, "temp_p95_c": None})
        if m.system_type in ("solar_hybrid", "grid_tie_solar"):
            pv = float(g.pv_power_w.sum() * H / 1000 / c)
            r["pv_kwh_yr"] = pv
            r["yield_kwh_per_kwp"] = pv / (m.pv_capacity_wp / 1000) if m.pv_capacity_wp else None
        else:
            r["pv_kwh_yr"] = None; r["yield_kwh_per_kwp"] = None
        if m.system_type == "solar_hybrid":
            mid = hr.between(11, 13)
            r["midday_full_share"] = float((soc[mid] >= 98).mean())
            night = (hr >= 20) | (hr < 5)
            grid_ok = g.grid_voltage_v >= VALIDATION["grid_outage_v"]
            dark = g.pv_power_w < 20
            chg = (g.battery_current_a < -1) & dark & grid_ok
            dis = (g.battery_current_a > 1) & dark & grid_ok
            r["night_grid_charge_share"] = float(chg[night].mean())
            r["night_grid_discharge_share"] = float(dis[night].mean())
            r["grid_cycling_share"] = float(min(r["night_grid_charge_share"], r["night_grid_discharge_share"]))
        else:
            r.update({"midday_full_share": None, "night_grid_charge_share": None, "night_grid_discharge_share": None, "grid_cycling_share": None})
        sd = d.soh.dropna()
        if len(sd) >= 30:
            r["soh_first"], r["soh_last"] = float(sd.iloc[0]), float(sd.iloc[-1])
            slope, resets = soh_slope(sd)
            r["soh_slope_pts_per_yr"] = slope
            r["soh_resets"] = resets
            r["imbalance_p95_mv"] = float(g.cell_imbalance_mv.quantile(0.95))
        else:
            r.update({"soh_first": None, "soh_last": None, "soh_slope_pts_per_yr": None, "imbalance_p95_mv": None, "soh_resets": []})
        r["lead_r_rise"] = lead_resistance_proxy(g) if m.battery_chemistry == "lead_acid" else None
        # stress features for the degradation model (LFP)
        if m.battery_chemistry == "lfp" and m.system_voltage_v and m.battery_capacity_ah:
            ah = float(m.battery_capacity_ah)
            dis_i = g.battery_current_a.clip(lower=0)
            r["c_rate_p95"] = float(dis_i.quantile(0.95) / ah)
            r["throughput_cycles_per_day"] = float((dis_i.sum() * H / ah) / max(1, d.n.notna().sum()))
            r["bank_kwh"] = float(m.system_voltage_v * ah / 1000)
        r["last_valid_observation"] = str(g.timestamp.max())
        fps.append(r)
    fp = pd.DataFrame(fps)
    events = pd.concat(evs, ignore_index=True)
    return daily, fp, events, pd.DataFrame(shapes)


def trust_index(qlog: pd.DataFrame) -> pd.DataFrame:
    """TTI = 100 * coverage * validity * continuity * integrity
       validity   = 1 - (invalid SoC + invalid temp + unknown codes) / slots
       continuity = 1 - 0.5 * min(1, longest_gap_h / 168)
       integrity  = max(0.85, 1 - 10 * (conflicting + 0.5 * re-anchored clock rows + unrecovered clock rows) / slots)
    v1 used a flat x0.9 for any clock reset; v2 is proportional to the rows affected."""
    q = qlog.copy()
    q["invalid_values"] = q.invalid_soc + q.invalid_temp
    q["validity"] = 1 - (q.invalid_values + q.unknown_fault_codes) / q.slots
    q["continuity"] = 1 - 0.5 * np.minimum(1, q.longest_gap_h / TRUST["gap_full_penalty_h"])
    affected = q.conflicting_duplicates + TRUST["recovered_row_weight"] * q.clock_rows
    q["integrity"] = np.maximum(TRUST["integrity_floor"], 1 - TRUST["integrity_scale"] * affected / q.slots)
    q["tti"] = (100 * q.coverage.clip(upper=1) * q.validity * q.continuity * q.integrity).round(1)
    q["band"] = np.select([q.tti >= TRUST["high"], q.tti >= TRUST["medium"]], ["High", "Medium"], "Low")
    return q
