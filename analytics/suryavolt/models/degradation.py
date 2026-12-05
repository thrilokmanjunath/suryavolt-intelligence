"""What is associated with faster LFP battery-health loss? (explanatory, n is small)

Target: SOH slope (points per year, from the BMS, daily). Candidate drivers: mean daily depth of
discharge, share of deep-discharge days, 95th percentile C-rate, throughput cycles per day,
95th percentile temperature, bank kWh, PV kWp per bank kWh.
Spearman correlations with bootstrap 95% CIs; ridge regression with alpha chosen by leave-one-out
CV and an honest leave-one-out R2. Not a failure predictor: no failure labels exist.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import Ridge
from sklearn.model_selection import LeaveOneOut, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DRIVERS = {"mean_daily_dod_pct": "Mean daily depth of discharge (%)",
           "deep_discharge_day_share": "Share of days drained to <= 20 %",
           "c_rate_p95": "95th percentile discharge C-rate",
           "throughput_cycles_per_day": "Throughput cycles per day",
           "temp_p95_c": "95th percentile battery temperature (°C)",
           "bank_kwh": "Battery bank size (kWh)",
           "pv_kwp_per_bank_kwh": "Solar kWp per battery kWh"}


def fit(fp: pd.DataFrame, dev: pd.DataFrame, n_boot: int = 2000, seed: int = 0) -> dict:
    d = fp.merge(dev[["device_id", "pv_capacity_wp", "battery_chemistry"]], on="device_id")
    d = d[(d.battery_chemistry == "lfp") & d.soh_slope_pts_per_yr.notna()].copy()
    d["pv_kwp_per_bank_kwh"] = d.pv_capacity_wp / 1000 / d.bank_kwh
    d["loss"] = -d.soh_slope_pts_per_yr
    rng = np.random.default_rng(seed)
    corr = []
    for k, label in DRIVERS.items():
        x, y = d[k].to_numpy(dtype=float), d.loss.to_numpy(dtype=float)
        rho = spearmanr(x, y).statistic
        bs = []
        for _ in range(n_boot):
            i = rng.integers(0, len(x), len(x))
            if np.unique(x[i]).size > 2:
                bs.append(spearmanr(x[i], y[i]).statistic)
        lo, hi = np.nanpercentile(bs, [2.5, 97.5])
        corr.append({"driver": k, "label": label, "spearman_rho": round(float(rho), 3), "ci95": [round(float(lo), 3), round(float(hi), 3)],
                     "ci_excludes_zero": bool(lo > 0 or hi < 0)})
    X = d[list(DRIVERS)].to_numpy(dtype=float); y = d.loss.to_numpy(dtype=float)
    best = None
    for a in [0.1, 0.3, 1, 3, 10, 30, 100]:
        p = cross_val_predict(make_pipeline(StandardScaler(), Ridge(alpha=a)), X, y, cv=LeaveOneOut())
        r2 = 1 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2)
        if best is None or r2 > best[1]:
            best = (a, r2, p)
    # Honest score: alpha is re-chosen inside each training fold (nested LOO), so the held-out unit
    # never influences the choice of alpha. The selection LOO above is optimistic.
    nested = np.empty_like(y)
    for i in range(len(y)):
        tr = np.arange(len(y)) != i
        inner = []
        for a in [0.1, 0.3, 1, 3, 10, 30, 100]:
            pi = cross_val_predict(make_pipeline(StandardScaler(), Ridge(alpha=a)), X[tr], y[tr], cv=LeaveOneOut())
            inner.append((np.sum((y[tr] - pi) ** 2), a))
        a_i = min(inner)[1]
        nested[i] = make_pipeline(StandardScaler(), Ridge(alpha=a_i)).fit(X[tr], y[tr]).predict(X[i:i + 1])[0]
    nested_r2 = 1 - np.sum((y - nested) ** 2) / np.sum((y - y.mean()) ** 2)
    model = make_pipeline(StandardScaler(), Ridge(alpha=best[0])).fit(X, y)
    coefs = dict(zip(DRIVERS, model[-1].coef_.round(3).tolist()))
    corr = sorted(corr, key=lambda c: -abs(c["spearman_rho"]))
    metrics = {"name": "LFP battery-health loss drivers (explanatory)", "n_units": int(len(d)),
               "target": "SOH loss, points per year (BMS)", "loss_range": [round(float(y.min()), 2), round(float(y.max()), 2)],
               "spearman": corr, "ridge_alpha_loo": best[0], "ridge_loo_r2": round(float(nested_r2), 3),
               "ridge_selection_loo_r2": round(float(best[1]), 3),
               "ridge_validation": "nested leave-one-out (alpha re-chosen in each fold); the selection LOO R2 is optimistic and shown for reference only",
               "ridge_standardised_coefficients": coefs,
               "caveat": "n is small and units differ in age and configuration; associations, not causes, and not a failure predictor."}
    per_unit = d[["device_id", "loss"]].assign(loo_pred=best[2]).round(2).to_dict("records")
    return {"metrics": metrics, "per_unit": per_unit}
