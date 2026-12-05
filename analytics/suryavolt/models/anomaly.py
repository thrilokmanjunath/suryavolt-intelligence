"""Secondary anomaly signal on daily device behaviour.

Inputs exclude every fault-code feature, so the unit-raised fault codes (E01/E03/E04) can serve as
independent weak labels. Features are standardised per device with a robust (median/IQR) baseline
fitted on the training months only. Two detectors are compared:
  - IsolationForest, hyper-parameters tuned on a validation window (Nov-Dec 2025)
  - robust-z rolling baseline: max |z| against the device's own trailing 28-day median/MAD
Final evaluation on Jan-Apr 2026. This is a triage signal, never a failure prediction.
"""
from __future__ import annotations
import itertools
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import roc_auc_score

FEATS = ["load_kwh", "pv_per_kwp", "grid_kwh", "soc_min", "soc_mean", "temp_max", "temp_mean", "vbat_min", "out_min", "over_batt_min"]
TRAIN_END, VAL_END = pd.Timestamp("2025-11-01"), pd.Timestamp("2026-01-01")


def daily_matrix(daily: dict, dev: pd.DataFrame, fp: pd.DataFrame) -> pd.DataFrame:
    rep = set(fp.loc[fp.faults_reported.astype(bool), "device_id"])
    rows = []
    for did, d in daily.items():
        x = d[d["cov"] >= 0.8].copy()
        x["device_id"] = did; x["d"] = x.index
        x["label"] = ((x.e01 + x.e03 + x.e04) >= 3).astype(int)
        x["labelled_unit"] = did in rep
        rows.append(x[["device_id", "d", "label", "labelled_unit"] + FEATS])
    m = pd.concat(rows, ignore_index=True)
    # robust per-device standardisation using the training months only
    tr = m[m.d < TRAIN_END]
    med = tr.groupby("device_id")[FEATS].median()
    iqr = tr.groupby("device_id")[FEATS].quantile(0.75) - tr.groupby("device_id")[FEATS].quantile(0.25)
    iqr = iqr.where(iqr > 1e-6, 1.0)
    Z = (m.set_index("device_id")[FEATS] - med) / iqr
    m[[f"z_{c}" for c in FEATS]] = Z.to_numpy()
    m[[f"z_{c}" for c in FEATS]] = m[[f"z_{c}" for c in FEATS]].fillna(0).clip(-20, 20)
    return m


def _auc(y, s):
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else float("nan")


def _p_at_k(y, s, k):
    idx = np.argsort(-s)[:k]
    return float(np.mean(y[idx])) if len(idx) else float("nan")


def robust_z(m: pd.DataFrame) -> np.ndarray:
    out = np.zeros(len(m))
    for did, g in m.groupby("device_id"):
        g = g.sort_values("d")
        zs = []
        for c in FEATS:
            s = g[c]
            med = s.rolling(28, min_periods=10).median().shift(1)
            mad = (s - med).abs().rolling(28, min_periods=10).median().shift(1)
            zs.append(((s - med) / (1.4826 * mad.where(mad > 1e-6))).abs())
        z = pd.concat(zs, axis=1).max(axis=1).fillna(0).clip(upper=50)
        out[g.index] = z.to_numpy()
    return out


def fit(daily: dict, dev: pd.DataFrame, fp: pd.DataFrame) -> dict:
    m = daily_matrix(daily, dev, fp)
    zc = [f"z_{c}" for c in FEATS]
    tr, va, te = m[m.d < TRAIN_END], m[(m.d >= TRAIN_END) & (m.d < VAL_END)], m[m.d >= VAL_END]
    lab_va = va[va.labelled_unit]; lab_te = te[te.labelled_unit]
    grid = {"n_estimators": [100, 300], "max_samples": [256, 2048], "max_features": [0.6, 1.0]}
    res = []
    for ne, ms, mf in itertools.product(*grid.values()):
        f = IsolationForest(n_estimators=ne, max_samples=ms, max_features=mf, random_state=0, n_jobs=1).fit(tr[zc])
        s = -f.score_samples(lab_va[zc])
        res.append({"n_estimators": ne, "max_samples": ms, "max_features": mf, "val_auroc": _auc(lab_va.label.to_numpy(), s)})
    res = pd.DataFrame(res).sort_values("val_auroc", ascending=False)
    b = res.iloc[0]
    iso = IsolationForest(n_estimators=int(b.n_estimators), max_samples=int(b.max_samples), max_features=float(b.max_features),
                          random_state=0, n_jobs=1).fit(pd.concat([tr, va])[zc])
    raw = -iso.score_samples(m[zc])
    # contamination is a threshold, not a model change: choose it on validation by precision@k
    cut_va = {}
    s_va = -iso.score_samples(lab_va[zc])
    for cont in [0.01, 0.02, 0.05]:
        thr = np.quantile(-iso.score_samples(tr[zc]), 1 - cont)
        flag = s_va >= thr
        cut_va[cont] = float(lab_va.label.to_numpy()[flag].mean()) if flag.any() else 0.0
    best_cont = max(cut_va, key=cut_va.get)
    thr = float(np.quantile(-iso.score_samples(tr[zc]), 1 - best_cont))
    # scale to 0..1 for display: rank against training distribution
    train_scores = np.sort(-iso.score_samples(tr[zc]))
    m["anomaly"] = np.searchsorted(train_scores, raw) / len(train_scores)
    m["flag"] = raw >= thr
    rz = robust_z(m)
    y = lab_te.label.to_numpy(); k = max(1, int(y.sum()))
    s_if = raw[lab_te.index]; s_rz = rz[lab_te.index]
    per_code = {}
    for code in ["e01", "e03", "e04"]:
        yy = np.array([daily[r.device_id].loc[r.d, code] >= 3 for r in lab_te.itertuples()], dtype=int)
        per_code[code] = {"positives": int(yy.sum()), "iforest_auroc": round(_auc(yy, s_if), 3), "robust_z_auroc": round(_auc(yy, s_rz), 3)}
    metrics = {
        "name": "Daily behaviour anomaly detector (secondary signal)",
        "algorithm": "IsolationForest on per-device robust-standardised daily features (fault codes excluded)",
        "features": FEATS, "weak_labels": "days with >= 3 unit-raised E01/E03/E04 readings (units that report faults only)",
        "train": "2025-05..2025-10", "validation": "2025-11..2025-12", "test": "2026-01..2026-04",
        "tuning_grid": grid, "best_params": {k2: (int(v) if k2 != "max_features" else float(v)) for k2, v in b.items() if k2 != "val_auroc"},
        "val_auroc": round(float(b.val_auroc), 3),
        "contamination_threshold": best_cont, "val_precision_at_threshold": round(cut_va[best_cont], 3),
        "test_positive_days": int(y.sum()), "test_days": int(len(y)), "test_base_rate": round(float(y.mean()), 3),
        "test_auroc_iforest": round(_auc(y, s_if), 3), "test_auroc_robust_z": round(_auc(y, s_rz), 3),
        "test_precision_at_k_iforest": round(_p_at_k(y, s_if, k), 3), "test_precision_at_k_robust_z": round(_p_at_k(y, s_rz, k), 3),
        "per_code_test": per_code,
        "interpretation": "Anomaly days are shown as context on the device page; alerts are raised only by documented rules.",
    }
    return {"frame": m[["device_id", "d", "anomaly", "flag"]], "metrics": metrics, "tuning": res}
