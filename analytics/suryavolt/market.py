"""Area intelligence with small-sample honesty.

Observed area values sit beside empirical-Bayes adjusted values:
  - outage hours per unit-year: normal-normal shrinkage on log hours (between-area variance tau^2 by
    method of moments; within-area variance s^2/n from unit dispersion)
  - outage events per unit-year: Poisson-Gamma (Gamma prior fitted by method of moments on unit rates)
  - shares (stressed units, wrongly sized units): Beta-Binomial (prior fitted by method of moments on areas)
Score = weighted sum of adjusted indicators on absolute scales (shares 0-1, outage hours / highest area). Robustness: 2,000 draws, each with Dirichlet weights AND a
bootstrap of units within every area (shrinkage re-applied) -> rank p10/p90 and share of draws in the top 3.
Telemetry describes existing connected customers, not market size.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from .config import WEIGHTS

INDICATORS = [
    {"key": "outage_hours_yr", "label": "Power-cut hours per home per year", "why": "How much backup homes here actually need", "default_weight": WEIGHTS["outage_hours_yr"]},
    {"key": "stress_share", "label": "Share of homes whose equipment is under stress", "why": "Service and upgrade conversations (overload, shutdowns, fast wear)", "default_weight": WEIGHTS["stress_share"]},
    {"key": "mismatch_share", "label": "Share of homes with wrongly sized equipment", "why": "Right-sizing sales: oversized units or undersized batteries", "default_weight": WEIGHTS["mismatch_share"]},
    {"key": "evening_peak_share", "label": "Share of use in the evening (18:00-23:00)", "why": "Backup matters most when cuts hit at peak use", "default_weight": WEIGHTS["evening_peak_share"]},
]
STRESS_CODES = {"OVERLOAD", "LOW_BATTERY_SHUTDOWN", "FAST_DEGRADATION", "LEAD_ACID_AGEING", "CELL_IMBALANCE", "LOW_CHARGE_AT_OUTAGE"}

SELL = {
    "Long-outage belt": [("ARIA-PRO-2250", "Long backup for 1.8 kW of must-run load"), ("HELIOS-2750", "Solar hybrid that also refills the battery by day"),
                         ("BAT-LFP-24-100", "LFP battery that survives daily deep cycling"), ("SVC-HEALTH-PLAN", "Cuts are long here; batteries work hard")],
    "Mid-outage suburbs": [("ARIA-MAX-1600", "1-2 hours covers most cuts here"), ("HELIOS-1800", "Entry solar hybrid"),
                           ("SVC-CONFIG", "Settings audits fix overloads and grid cycling cheaply")],
    "Short-blip core": [("ARIA-PRO-1100", "Pure sine, small: cuts last minutes"), ("HELIOS-GT-3K", "Grid-tie solar for bill savings (exports surplus)"),
                        ("SVC-CONFIG", "Right-size existing systems instead of selling 3,750 VA units")],
}


def _eb_lognormal(unit_vals: pd.DataFrame, value: str, group: str = "area") -> pd.Series:
    x = unit_vals.assign(lv=np.log1p(unit_vals[value]))
    g = x.groupby(group).lv
    mean, var, n = g.mean(), g.var(ddof=1).fillna(0), g.size()
    within = (var / n).replace(0, var[var > 0].median() / n.median() if (var > 0).any() else 1e-3)
    grand = mean.mean()
    tau2 = max(mean.var(ddof=1) - within.mean(), 1e-6)
    w = tau2 / (tau2 + within)
    return np.expm1(w * mean + (1 - w) * grand)


def _eb_beta(k: pd.Series, n: pd.Series) -> pd.Series:
    p = (k / n)
    m, v = p.mean(), p.var(ddof=1)
    nbar = n.mean()
    # method of moments for the beta prior, net of binomial noise
    v_between = max(v - m * (1 - m) / nbar, 1e-4)
    s = max(m * (1 - m) / v_between - 1, 0.5)
    a, b = m * s, (1 - m) * s
    return (k + a) / (n + a + b)


def unit_table(fp: pd.DataFrame, dev: pd.DataFrame, alerts: pd.DataFrame, archetypes: dict) -> pd.DataFrame:
    f = fp.merge(dev[["device_id", "area", "area_type", "system_type", "rated_w"]], on="device_id")
    codes = alerts.groupby("device_id").code.apply(set)
    f["stressed"] = f.device_id.map(lambda d: bool(codes.get(d, set()) & STRESS_CODES))
    has = f.load_p99_ratio.notna()
    f["oversized"] = has & (f.load_p99_ratio < 0.25)
    f["undersized"] = has & ((f.load_p99_ratio > 1.0) | (f.e03 >= 50) | (f.midday_full_share.fillna(0) > 0.8))
    f["mismatched"] = f.oversized | f.undersized
    f["archetype"] = f.device_id.map(lambda d: archetypes.get(d, {}).get("id"))
    return f


def adjusted(u: pd.DataFrame) -> pd.DataFrame:
    g = u.groupby("area")
    out = pd.DataFrame({"units": g.size(),
                        "outage_hours_yr": g.outage_hours_yr.mean(), "outage_events_yr": g.outage_events_yr.mean(),
                        "stress_k": g.stressed.sum(), "mismatch_k": g.mismatched.sum(),
                        "evening_peak_share": g.evening_peak_share.mean()})
    out["stress_share"] = out.stress_k / out.units
    out["mismatch_share"] = out.mismatch_k / out.units
    out["adj_outage_hours_yr"] = _eb_lognormal(u, "outage_hours_yr")
    out["adj_stress_share"] = _eb_beta(out.stress_k, out.units)
    out["adj_mismatch_share"] = _eb_beta(out.mismatch_k, out.units)
    # Poisson-Gamma for event rates (exposure = unit-years)
    r = u.outage_events_yr
    mu, var = r.mean(), r.var(ddof=1)
    alpha = mu ** 2 / max(var - mu, 1e-6); beta = alpha / mu
    tot = g.outage_events_yr.sum()
    out["adj_outage_events_yr"] = (tot + alpha) / (out.units + beta)
    return out


def score(a: pd.DataFrame, w: dict) -> pd.Series:
    """Absolute scaling, not min-max: shares are already on 0-1 and outage hours are divided by the
    highest area. Min-max would stretch differences that shrinkage shows are mostly noise (v2 change)."""
    z = {"outage_hours_yr": a.adj_outage_hours_yr / a.adj_outage_hours_yr.max(),
         "stress_share": a.adj_stress_share, "mismatch_share": a.adj_mismatch_share,
         "evening_peak_share": a.evening_peak_share}
    return 100 * sum(z[k] * w[k] for k in w) / sum(w.values())


def segment(hours: float) -> str:
    return "Long-outage belt" if hours >= 75 else ("Short-blip core" if hours <= 20 else "Mid-outage suburbs")


def build_areas(fp, dev, alerts, archetypes, events, cat, n_draws: int = 2000, seed: int = 11) -> tuple[pd.DataFrame, dict]:
    u = unit_table(fp, dev, alerts, archetypes)
    a = adjusted(u)
    a["score"] = score(a, WEIGHTS)
    # equal displayed (whole-number) scores share a rank: 1, 2, 2, 4 (JavaScript-style half-up rounding)
    a["rank"] = np.floor(a.score + 0.5).rank(ascending=False, method="min").astype(int)
    rng = np.random.default_rng(seed)
    keys = list(WEIGHTS)
    ranks, hours_bs = [], []
    groups = {ar: g for ar, g in u.groupby("area")}
    for _ in range(n_draws):
        bs = pd.concat([g.sample(len(g), replace=True, random_state=int(rng.integers(1e9))) for g in groups.values()])
        ab = adjusted(bs)
        hours_bs.append(ab.adj_outage_hours_yr)
        w = dict(zip(keys, rng.dirichlet(np.ones(len(keys)))))
        ranks.append(score(ab, w).rank(ascending=False))
    R = pd.concat(ranks, axis=1); HB = pd.concat(hours_bs, axis=1)
    a["rank_p10"] = R.quantile(0.1, axis=1); a["rank_p90"] = R.quantile(0.9, axis=1)
    a["top3_share"] = (R <= 3).mean(axis=1)
    a["hours_lo"] = HB.quantile(0.025, axis=1); a["hours_hi"] = HB.quantile(0.975, axis=1)
    prod = cat.set_index("sku").product_name
    ev = events.merge(dev[["device_id", "area"]], on="device_id")
    ev["hour"] = pd.to_datetime(ev.start).dt.hour
    recs = []
    for area, r in a.sort_values("rank").iterrows():
        uu = u[u.area == area]
        e = ev[ev.area == area]
        by_hour = e.groupby("hour").minutes.sum().reindex(range(24), fill_value=0)
        by_hour = (by_hour / max(1, by_hour.sum())).round(4).tolist()
        seg = segment(r.adj_outage_hours_yr)
        width = r.rank_p90 - r.rank_p10
        conf = "Medium" if (r.units >= 5 and (width <= 5 or r.top3_share >= 0.6)) else "Low"
        warn = []
        if r.units < 5:
            warn.append(f"Only {int(r.units)} connected homes: treat as a signal, not a finding.")
        if width > 5:
            warn.append(f"Rank moves between {int(r.rank_p10)} and {int(r.rank_p90)} under other weightings and resampling.")
        warn.append("Describes existing connected customers, not market size.")
        recs.append({
            "area": area, "units": int(r.units), "device_ids": sorted(uu.device_id),
            "family_mix": {k: int(v) for k, v in uu.system_type.map({"home_ups": "Home UPS", "solar_hybrid": "Solar hybrid", "grid_tie_solar": "Grid-tie solar"}).value_counts().items()},
            "observed": {"outage_hours_yr": round(float(r.outage_hours_yr), 1), "outage_median_min": float(e.minutes.median()) if len(e) else 0.0,
                         "outage_p90_min": float(e.minutes.quantile(0.9)) if len(e) else 0.0,
                         "outage_events_yr": round(float(r.outage_events_yr), 1), "stress_share": round(float(r.stress_share), 3),
                         "mismatch_share": round(float(r.mismatch_share), 3), "evening_peak_share": round(float(r.evening_peak_share), 3)},
            "adjusted": {"outage_hours_yr": round(float(r.adj_outage_hours_yr), 1), "outage_hours_ci": [round(float(r.hours_lo), 1), round(float(r.hours_hi), 1)],
                         "outage_events_yr": round(float(r.adj_outage_events_yr), 1),
                         "stress_share": round(float(r.adj_stress_share), 3), "mismatch_share": round(float(r.adj_mismatch_share), 3)},
            "outage_by_hour": by_hour,
            "archetype_mix": {k: int(v) for k, v in uu.archetype.value_counts().items()},
            "score": round(float(r.score), 1), "rank": int(r["rank"]), "rank_p10": int(r.rank_p10), "rank_p90": int(r.rank_p90),
            "top3_share": round(float(r.top3_share), 3), "segment": seg,
            "what_to_sell": [{"sku": s, "name": prod.get(s, s), "why": why} for s, why in SELL[seg]],
            "open_alerts": int(alerts[alerts.area == area].shape[0]),
            "confidence": conf, "warnings": warn})
    model = {"indicators": INDICATORS, "sensitivity_runs": n_draws,
             "method": "Score = weighted sum of empirical-Bayes adjusted indicators on absolute scales (shares 0-1; outage hours divided by the highest area). Each of 2,000 robustness draws resamples homes within every area (shrinkage re-applied) and draws random weights (Dirichlet); rank p10-p90 and top-3 share summarise the spread.",
             "shrinkage": {"outage_hours": "normal-normal on log hours", "events": "Poisson-Gamma", "shares": "Beta-Binomial"}}
    return pd.DataFrame(recs), model
