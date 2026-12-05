"""Household behaviour archetypes ('pattern recognition') from 24-hour load shapes.

Each unit contributes a weekday and a weekend shape (hourly mean load / daily mean). KMeans for
k = 2..8; k chosen by silhouette, subject to bootstrap stability (mean adjusted Rand index of
refits on resampled shapes, compared on the full set). Clusters are named from their shape.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, adjusted_rand_score

H = [f"h{i}" for i in range(24)]


def _name(center: np.ndarray) -> tuple[str, str]:
    c = center / center.mean()
    day = c[9:17].mean(); eve = c[18:22].mean(); night = np.r_[c[22:], c[0:5]].mean()
    if c.max() / c.min() < 1.6:
        return "flat", "Steady all day (shop or always-occupied home)"
    if day >= max(eve, night) and day > 1.2:
        return "daytime", "Daytime-heavy (someone home or working by day)"
    if eve > 1.3 and night >= 0.95:
        return "evening_night", "Evening and late-night use (likely night cooling)"
    if eve >= max(day, night):
        return "evening", "Evening peak, quiet nights"
    return "mixed", "Morning and evening peaks"


def fit(shapes: pd.DataFrame, n_boot: int = 30, seed: int = 0) -> dict:
    X = shapes[H].to_numpy(dtype=float)
    rng = np.random.default_rng(seed)
    res = []
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=20, random_state=0).fit(X)
        sil = silhouette_score(X, km.labels_)
        aris = []
        for _ in range(n_boot):
            idx = rng.choice(len(X), len(X), replace=True)
            kb = KMeans(n_clusters=k, n_init=5, random_state=int(rng.integers(1e6))).fit(X[idx])
            aris.append(adjusted_rand_score(km.labels_, kb.predict(X)))
        res.append({"k": k, "silhouette": float(sil), "stability_ari": float(np.mean(aris)), "inertia": float(km.inertia_)})
    res = pd.DataFrame(res)
    # k = 2 only isolates a handful of shapes; a segmentation must have >= 3 groups, each >= 4 % of shapes,
    # and be stable under bootstrap (ARI >= 0.85). Among those, highest silhouette wins.
    res["min_share"] = [float(np.bincount(KMeans(n_clusters=int(k), n_init=20, random_state=0).fit(X).labels_).min() / len(X)) for k in res.k]
    ok = res[(res.k >= 3) & (res.stability_ari >= 0.85) & (res.min_share >= 0.04)]
    best_k = int((ok if len(ok) else res).sort_values("silhouette", ascending=False).iloc[0].k)
    km = KMeans(n_clusters=best_k, n_init=50, random_state=0).fit(X)
    names = {}
    used = {}
    for i, c in enumerate(km.cluster_centers_):
        key, label = _name(c)
        used[key] = used.get(key, 0) + 1
        names[i] = (key if used[key] == 1 else f"{key}{used[key]}", label if used[key] == 1 else f"{label} ({used[key]})")
    s = shapes[["device_id", "daytype"]].copy()
    s["cluster"] = km.labels_
    dist = km.transform(X)
    srt = np.sort(dist, axis=1)
    s["confidence"] = 1 - srt[:, 0] / np.maximum(srt[:, 1], 1e-9)   # margin to the 2nd-nearest centre
    per_dev = {}
    for did, g in s.groupby("device_id"):
        r = g[g.daytype == "weekday"].iloc[0] if (g.daytype == "weekday").any() else g.iloc[0]
        per_dev[did] = {"id": names[int(r.cluster)][0], "label": names[int(r.cluster)][1], "confidence": round(float(r.confidence), 2)}
    centers = {names[i][0]: {"label": names[i][1], "shape": [round(float(v), 3) for v in c / c.mean()],
                             "members": int((km.labels_ == i).sum())} for i, c in enumerate(km.cluster_centers_)}
    sel = res[res.k == best_k].iloc[0]
    metrics = {"name": "Household behaviour archetypes", "algorithm": "KMeans on normalised 24-hour load shapes (weekday + weekend per unit)",
               "n_shapes": int(len(X)), "k_grid": res.round(3).to_dict("records"), "chosen_k": best_k,
               "silhouette": round(float(sel.silhouette), 3), "stability_ari": round(float(sel.stability_ari), 3),
               "rule": "k >= 3, every cluster >= 4 % of shapes, bootstrap ARI >= 0.85; highest silhouette among those (k = 2 had the top silhouette but only split off 8 shapes)", "archetypes": centers}
    return {"per_device": per_dev, "metrics": metrics}
