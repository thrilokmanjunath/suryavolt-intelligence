"""Solar expected-generation model + per-unit solar status.

Sky index: for each day, the median kWh/kWp of the healthy grid-tie units (they export, so they are
never curtailed). For a grid-tie unit itself the index is computed leave-one-unit-out.
Model: HistGradientBoostingRegressor predicting a unit's daily kWh/kWp from the sky index,
season and its configuration (battery kWh per kWp, daily load per kWp, hybrid flag).
Validation is temporal: tune on May-Dec with TimeSeriesSplit, test on Jan-Apr.
Baselines: (1) naive = sky index, (2) unit's own mean performance ratio x sky index.
Status labels never claim a hardware fault: "not producing" means measured output is near zero.
"""
from __future__ import annotations
import itertools
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import TimeSeriesSplit
from ..config import HEALTH

SPLIT = pd.Timestamp("2026-01-01")


def build_frame(daily: dict, dev: pd.DataFrame, fp: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    meta = dev.set_index("device_id")
    solar = meta[meta.pv_capacity_wp > 0]
    rows = []
    for did, m in solar.iterrows():
        d = daily[did]
        x = pd.DataFrame({"device_id": did, "d": d.index, "y": d.pv_per_kwp, "cov": d["cov"],
                          "load_per_kwp": d.load_kwh / (m.pv_capacity_wp / 1000),
                          "is_hybrid": float(m.system_type == "solar_hybrid"),
                          "batt_kwh_per_kwp": (m.system_voltage_v or 0) * (m.battery_capacity_ah or 0) / 1000 / (m.pv_capacity_wp / 1000),
                          "kwp": m.pv_capacity_wp / 1000, "system_type": m.system_type})
        rows.append(x)
    f = pd.concat(rows, ignore_index=True)
    f = f[f["cov"] >= 0.9]
    gt = f[f.system_type == "grid_tie_solar"]
    piv = gt.pivot_table(index="d", columns="device_id", values="y")
    sky_all = piv.median(axis=1)
    sky = []
    for r in f.itertuples():
        if r.system_type == "grid_tie_solar" and r.d in piv.index:
            sky.append(piv.loc[r.d].drop(r.device_id).median())
        else:
            sky.append(sky_all.get(r.d, np.nan))
    f["sky"] = sky
    doy = pd.to_datetime(f.d).dt.dayofyear
    f["doy_sin"], f["doy_cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    f["load_per_kwp"] = f.load_per_kwp.fillna(0)          # grid-tie units do not measure load
    f = f.dropna(subset=["y", "sky"])
    return f, sky_all


FEATS = ["sky", "doy_sin", "doy_cos", "load_per_kwp", "is_hybrid", "batt_kwh_per_kwp"]


def fit(daily: dict, dev: pd.DataFrame, fp: pd.DataFrame) -> dict:
    f, sky_all = build_frame(daily, dev, fp)
    # healthy units for training: exclude units whose annual output is near zero
    pr_unit = f.groupby("device_id").apply(lambda g: g.y.sum() / max(1e-9, g.sky.sum()), include_groups=False)
    dead = set(pr_unit[pr_unit < HEALTH["solar_not_producing_pr"]].index)
    tr = f[(f.d < SPLIT) & ~f.device_id.isin(dead)].sort_values("d")
    te = f[(f.d >= SPLIT) & ~f.device_id.isin(dead)]
    grid = {"learning_rate": [0.03, 0.08], "max_leaf_nodes": [15, 31], "l2_regularization": [0.0, 1.0], "max_depth": [None, 6]}
    days = np.sort(tr.d.unique())
    tss = TimeSeriesSplit(n_splits=3)
    results = []
    for lr, leaves, l2, depth in itertools.product(*grid.values()):
        maes = []
        for a, b in tss.split(days):
            dtr, dva = set(days[a]), set(days[b])
            A, B = tr[tr.d.isin(dtr)], tr[tr.d.isin(dva)]
            m = HistGradientBoostingRegressor(learning_rate=lr, max_leaf_nodes=leaves, l2_regularization=l2,
                                              max_depth=depth, max_iter=300, random_state=0)
            m.fit(A[FEATS], A.y)
            maes.append(np.mean(np.abs(m.predict(B[FEATS]) - B.y)))
        results.append({"learning_rate": lr, "max_leaf_nodes": leaves, "l2_regularization": l2, "max_depth": depth, "cv_mae": float(np.mean(maes))})
    res = pd.DataFrame(results).sort_values("cv_mae")
    best = res.iloc[0].to_dict()
    model = HistGradientBoostingRegressor(learning_rate=best["learning_rate"], max_leaf_nodes=int(best["max_leaf_nodes"]),
                                          l2_regularization=best["l2_regularization"],
                                          max_depth=None if pd.isna(best["max_depth"]) else int(best["max_depth"]),
                                          max_iter=300, random_state=0)
    model.fit(tr[FEATS], tr.y)
    pred = model.predict(te[FEATS])
    mae = float(np.mean(np.abs(pred - te.y)))
    naive = float(np.mean(np.abs(te.sky - te.y)))
    unit_pr = tr.groupby("device_id").apply(lambda g: g.y.sum() / g.sky.sum(), include_groups=False)
    b2 = te.device_id.map(unit_pr).fillna(1.0) * te.sky
    base2 = float(np.mean(np.abs(b2 - te.y)))
    mean_y = float(te.y.mean())
    # predictions for every solar day (for the device page) — model trained on train period only
    f["pred"] = model.predict(f[FEATS])
    metrics = {
        "name": "Solar expected-generation model",
        "target": "daily kWh per kWp", "algorithm": "HistGradientBoostingRegressor",
        "features": FEATS,
        "train": "2025-05-01..2025-12-31 (healthy units)", "test": "2026-01-01..2026-04-30",
        "tuning": f"grid of {len(res)} settings, TimeSeriesSplit(3) on training days, by MAE",
        "best_params": {k: (None if (isinstance(v, float) and np.isnan(v)) else v) for k, v in best.items() if k != "cv_mae"},
        "cv_mae": round(best["cv_mae"], 3),
        "test_mae_kwh_per_kwp": round(mae, 3), "test_mean_kwh_per_kwp": round(mean_y, 3),
        "test_mae_pct_of_mean": round(100 * mae / mean_y, 1),
        "baseline_naive_sky_mae": round(naive, 3), "baseline_unit_pr_mae": round(base2, 3),
        "improvement_vs_best_baseline_pct": round(100 * (1 - mae / min(naive, base2)), 1),
        "n_units": int(f.device_id.nunique()), "n_train_days": int(len(tr)), "n_test_days": int(len(te)),
        "excluded_from_training": sorted(dead),
    }
    return {"frame": f, "sky": sky_all, "metrics": metrics, "tuning": res}


def unit_status(fit_out: dict, fp: pd.DataFrame, dev: pd.DataFrame) -> pd.DataFrame:
    """Per solar unit: potential performance ratio (vs unconstrained sky), configuration-adjusted
    ratio (vs the model, which already knows battery size and load), and a status label."""
    f = fit_out["frame"]
    meta = dev.set_index("device_id"); fpi = fp.set_index("device_id")
    rows = []
    for did, g in f.groupby("device_id"):
        pr = g.y.sum() / max(1e-9, g.sky.sum())
        adj = g.y.sum() / max(1e-9, g.pred.clip(lower=0).sum())
        full = fpi.loc[did].get("midday_full_share")
        st = meta.loc[did].system_type
        # The model already knows battery size and home use, so a hybrid whose output matches the model
        # (adjusted ratio >= 0.85) is limited by having nowhere to put the energy (no export), not by equipment.
        if pr < HEALTH["solar_not_producing_pr"]:
            status = "not producing"
        elif st == "solar_hybrid" and pr < HEALTH["solar_under_pr"] and ((full or 0) > HEALTH["curtail_midday_full"] or adj >= 0.85):
            status = "curtailed"
        elif pr < HEALTH["solar_under_pr"] or adj < 0.85:
            status = "under-producing"
        else:
            status = "producing"
        low = g[(g.sky > 1) & (g.y < 0.2 * g.sky)]
        rows.append({"device_id": did, "performance_ratio": float(pr), "config_adjusted_ratio": float(adj), "solar_status": status,
                     "low_days": int(len(low)), "first_low": str(low.d.min().date()) if len(low) else None,
                     "last_low": str(low.d.max().date()) if len(low) else None})
    return pd.DataFrame(rows)
