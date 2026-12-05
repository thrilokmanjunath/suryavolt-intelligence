"""Area intelligence: is Bengaluru one market? Transparent score + robustness check.

Telemetry shows the needs of existing connected customers in each area, not total market size.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

WEIGHTS = {  # ASSUMED, shown on the slide, stress-tested in rank_stability()
    "outage_hours_yr": 0.40,        # how much backup the area needs
    "stress_share": 0.25,           # share of units overloaded / shutting down / degrading
    "mismatch_share": 0.20,         # share of units wrongly sized (over- or under-) = upgrade/right-size sales
    "evening_peak_share": 0.15,     # backup used when it matters most
}


def area_table(fp: pd.DataFrame, calls: pd.DataFrame) -> pd.DataFrame:
    f = fp.copy()
    flagged = set(calls.loc[calls.evidence.str.contains("OVERLOAD|LOW_BATTERY|FAST_DEG|AGEING"), "device_id"])
    f["stressed"] = f.device_id.isin(flagged)
    has_load = f.load_p99_ratio.notna()
    f["oversized"] = has_load & (f.load_p99_ratio < 0.25)          # p99 load under 25 % of rating
    f["undersized"] = has_load & ((f.load_p99_ratio > 1.0) | (f.e03 >= 50) | (f.get("midday_full_share", 0) > 0.8))
    a = f.groupby("area").agg(
        units=("device_id", "size"),
        ups=("system_type", lambda s: int((s == "home_ups").sum())),
        hybrid=("system_type", lambda s: int((s == "solar_hybrid").sum())),
        grid_tie=("system_type", lambda s: int((s == "grid_tie_solar").sum())),
        outage_hours_yr=("outage_hours_yr", "mean"),
        outage_median_min=("outage_median_min", "median"),
        outage_p90_min=("outage_p90_min", "median"),
        outage_events_yr=("outage_events_yr", "mean"),
        load_mean_w=("load_mean_w", "mean"),
        load_p99_w=("load_p99_w", "median"),
        evening_peak_share=("evening_peak_share", "mean"),
        stress_share=("stressed", "mean"),
        oversized=("oversized", "sum"),
        undersized=("undersized", "sum"),
        area_type=("area_type", lambda s: s.mode().iat[0]),
    )
    a["mismatch_share"] = (a.oversized + a.undersized) / a.units
    return a


def score(a: pd.DataFrame, w: dict = WEIGHTS) -> pd.Series:
    z = pd.DataFrame({k: (a[k] - a[k].min()) / (a[k].max() - a[k].min() or 1) for k in w})
    return 100 * sum(z[k] * v for k, v in w.items()) / sum(w.values())


def rank_stability(a: pd.DataFrame, n: int = 2000, seed: int = 7) -> pd.DataFrame:
    """Re-rank under n random weightings (Dirichlet). Reports each area's rank range."""
    rng = np.random.default_rng(seed)
    keys = list(WEIGHTS)
    ranks = []
    for wv in rng.dirichlet(np.ones(len(keys)), n):
        ranks.append(score(a, dict(zip(keys, wv))).rank(ascending=False))
    R = pd.concat(ranks, axis=1)
    return pd.DataFrame({"rank_p10": R.quantile(0.1, axis=1), "rank_p90": R.quantile(0.9, axis=1),
                         "top3_share": (R <= 3).mean(axis=1)})


def segment(r) -> tuple[str, str, str]:
    if r.outage_hours_yr >= 75:
        return ("Long-outage belt",
                "Long backup: Aria Pro 2250 / Helios 1800-2750 + LFP; Battery Health Plan",
                "Cuts are long (median {:.0f} min, {:.0f} h/yr): customers buy hours of backup".format(r.outage_median_min, r.outage_hours_yr))
    if r.outage_hours_yr <= 20:
        return ("Short-blip core",
                "Small pure-sine UPS (Aria Pro 1000/1100); grid-tie solar for bill savings; do not push 3750 VA",
                "Cuts are short (median {:.0f} min, {:.0f} h/yr): a big inverter is idle; savings, not backup, sell".format(r.outage_median_min, r.outage_hours_yr))
    return ("Mid-outage suburbs",
            "Mid-size UPS (Aria Max 1600 / Connect 1650) or entry hybrid (Helios 1150/1800)",
            "Cuts are moderate (median {:.0f} min, {:.0f} h/yr): 1-2 hours of backup covers most cuts".format(r.outage_median_min, r.outage_hours_yr))


def area_ranking(fp: pd.DataFrame, calls: pd.DataFrame) -> pd.DataFrame:
    a = area_table(fp, calls)
    a["opportunity_score"] = score(a).round(0)
    a = a.join(rank_stability(a))
    seg = a.apply(segment, axis=1, result_type="expand")
    a[["segment", "what_to_sell", "why"]] = seg
    a["confidence"] = np.where(a.units >= 5, "Medium (5-7 units)", "Low (3-4 units)")
    a = a.sort_values("opportunity_score", ascending=False)
    a.insert(0, "rank", range(1, len(a) + 1))
    return a.reset_index()
