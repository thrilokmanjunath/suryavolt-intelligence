"""End-to-end run:  python3 -m suryavolt.pipeline <data_dir> <bundle_dir>"""
from __future__ import annotations
import json, logging, os, sys, time
import pandas as pd
from .ingest import load_reference, ingest, validate
from .features import device_features, trust_index
from .health import build_alerts
from .market import build_areas
from .models import solar, anomaly, archetypes, degradation
from .export import (dump, catalogue_records, assumptions_records, demos, device_records, daily_records,
                     manifest, clean)
from .indicators import INDICATORS
from .config import TARIFF

log = logging.getLogger("suryavolt")


def run(data_dir: str, bundle_dir: str) -> dict:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    t0 = time.time(); timings = {}
    os.makedirs(os.path.join(bundle_dir, "daily"), exist_ok=True)
    dev, cat = load_reference(data_dir)
    tel, sources = ingest(data_dir, dev); timings["ingest_s"] = round(time.time() - t0, 1)
    tel, qlog, q = validate(tel); timings["validate_s"] = round(time.time() - t0, 1)
    rows_clean = len(tel)
    daily, fp, events, shapes = device_features(tel, dev, qlog); timings["features_s"] = round(time.time() - t0, 1)
    del tel
    trust = trust_index(qlog)
    log.info("features done: %d devices, %d outage events", len(fp), len(events))

    so = solar.fit(daily, dev, fp); st = solar.unit_status(so, fp, dev)
    an = anomaly.fit(daily, dev, fp)
    ar = archetypes.fit(shapes)
    dg = degradation.fit(fp, dev)
    timings["models_s"] = round(time.time() - t0, 1)

    alerts = build_alerts(dev, fp, trust, daily, st)
    areas, mmodel = build_areas(fp, dev, alerts, ar["per_device"], events, cat)
    timings["market_s"] = round(time.time() - t0, 1)

    ev = events.merge(dev[["device_id", "area"]], on="device_id")
    area_minutes = {a: {str(k): int(v) for k, v in g.minutes.value_counts().sort_index().items()} for a, g in ev.groupby("area")}
    gt = fp.merge(dev[["device_id", "system_type"]], on="device_id")
    ref_yield = float(gt.loc[gt.system_type == "grid_tie_solar", "yield_kwh_per_kwp"].median())

    catl = catalogue_records(cat); cat_by = {p["sku"]: p for p in catl}
    devices = clean(device_records(dev, cat, fp, trust, ar["per_device"], an["frame"], alerts, st))
    dly = daily_records(daily, an["frame"], so["frame"][["device_id", "d", "pred"]])
    for did, obj in dly.items():
        dump(obj, os.path.join(bundle_dir, "daily", f"{did}.json"))
    dump(manifest(sources, qlog, q, dev, rows_clean), os.path.join(bundle_dir, "manifest.json"))
    dump(devices, os.path.join(bundle_dir, "devices.json"))
    dump(alerts.to_dict("records"), os.path.join(bundle_dir, "alerts.json"))
    dump(areas.to_dict("records"), os.path.join(bundle_dir, "areas.json"))
    dump(mmodel, os.path.join(bundle_dir, "market_model.json"))
    dump(catl, os.path.join(bundle_dir, "catalogue.json"))
    dump(TARIFF, os.path.join(bundle_dir, "tariffs.json"))
    topup = topup_peer_group(events, dev, fp, st)
    dump(assumptions_records(ref_yield, topup), os.path.join(bundle_dir, "assumptions.json"))
    dump(area_minutes, os.path.join(bundle_dir, "area_outage_minutes.json"))
    dump(demos(devices, area_minutes, cat_by), os.path.join(bundle_dir, "demos.json"))
    dump(INDICATORS, os.path.join(bundle_dir, "indicators.json"))
    models = {"solar": so["metrics"], "solar_unit_status": st.round(3).to_dict("records"),
              "anomaly": an["metrics"], "archetypes": ar["metrics"], "degradation": dg["metrics"],
              "degradation_units": dg["per_unit"],
              "outages": outage_summary(events, dev),
              "reference_yield_kwh_per_kwp": ref_yield, "timings": timings}
    dump(models, os.path.join(bundle_dir, "models.json"))
    timings["total_s"] = round(time.time() - t0, 1)
    log.info("bundle written to %s in %.1f s", bundle_dir, timings["total_s"])
    return {"devices": devices, "alerts": alerts, "areas": areas, "models": models, "trust": trust, "fp": fp,
            "events": events, "q": q, "timings": timings, "ref_yield": ref_yield}


def topup_peer_group(events: pd.DataFrame, dev: pd.DataFrame, fp: pd.DataFrame, solar_status: pd.DataFrame | None = None) -> dict:
    """Charge at the start of cuts for solar hybrids that DO charge from the grid.
    Rule: recorded charger_priority == 'solar_and_utility' OR observed night grid-charging >= 5 % of night readings."""
    import numpy as np
    d = dev.merge(fp[["device_id", "night_grid_charge_share", "soc_at_outage_median"]], on="device_id")
    dead = set(solar_status.loc[solar_status.solar_status == "not producing", "device_id"]) if solar_status is not None and len(solar_status) else set()
    excluded = sorted(set(d.device_id[d.system_type == "solar_hybrid"]) & dead)
    d = d[~d.device_id.isin(dead)]          # a dead array keeps the battery full for the wrong reason
    peer = d[(d.system_type == "solar_hybrid") & ((d.charger_priority == "solar_and_utility") | (d.night_grid_charge_share.fillna(0) >= 0.05))]
    ev = events[events.device_id.isin(peer.device_id) & events.soc_at_start.notna()]
    med, p10 = float(np.median(ev.soc_at_start)), float(np.quantile(ev.soc_at_start, 0.1))
    per = "; ".join(f"{r.device_id} ({r.charger_priority if isinstance(r.charger_priority, str) else 'not recorded'}) median {r.soc_at_outage_median:.0f}%"
                    for r in peer.itertuples())
    src = (f"Pooled SoC at outage start over {len(ev)} outage events from {len(peer)} solar-hybrid units that charge from the grid "
           f"(rule: recorded charger_priority solar_and_utility OR observed night grid-charging >= 5% of night readings). Per unit: {per}. "
           "Caution: grid-cycling units drain the battery at night, so this peer group mixes full and near-empty starts."
           + (" Peer group is small (< 3 units)." if len(peer) < 3 else "")
           + (f" Excluded because their solar is not producing: {', '.join(excluded)}." if excluded else ""))
    gf = d[(d.system_type == "solar_hybrid") & (d.output_priority == "utility_first")]
    evg = events[events.device_id.isin(gf.device_id) & events.soc_at_start.notna()]
    gsrc = (f"Pooled SoC at outage start over {len(evg)} events from {len(gf)} solar-hybrid units recorded as utility_first "
            f"({', '.join(gf.device_id)}): the grid runs the home, so the battery is kept charged for cuts."
            + (" Peer group is small (< 3 units)." if len(gf) < 3 else "")
            + (f" Excluded because their solar is not producing: {', '.join(excluded)}." if excluded else ""))
    return {"median": med, "p10": p10, "source": src, "units": len(peer), "events": int(len(ev)),
            "gridfirst_median": float(np.median(evg.soc_at_start)) if len(evg) else float("nan"),
            "gridfirst_p10": float(np.quantile(evg.soc_at_start, 0.1)) if len(evg) else float("nan"), "gridfirst_source": gsrc}


def outage_summary(events: pd.DataFrame, dev: pd.DataFrame, n_boot: int = 1000, seed: int = 3) -> dict:
    import numpy as np
    rng = np.random.default_rng(seed)
    ev = events.merge(dev[["device_id", "area"]], on="device_id")
    out = {}
    for area, g in ev.groupby("area"):
        units = g.device_id.unique()
        p90s = []
        for _ in range(n_boot):   # cluster bootstrap over homes: events from one home are not independent
            pick = rng.choice(units, len(units), replace=True)
            m = np.concatenate([g.loc[g.device_id == u, "minutes"].to_numpy() for u in pick])
            p90s.append(np.quantile(m, 0.9))
        out[area] = {"events": int(len(g)), "median_min": float(g.minutes.median()), "p90_min": float(g.minutes.quantile(0.9)),
                     "p90_ci95": [float(np.quantile(p90s, 0.025)), float(np.quantile(p90s, 0.975))],
                     "merged_rule": "gaps <= 3 readings bridged when both sides are below 150 V"}
    return out


if __name__ == "__main__":
    r = run(sys.argv[1], sys.argv[2])
    print(json.dumps(r["timings"]))
