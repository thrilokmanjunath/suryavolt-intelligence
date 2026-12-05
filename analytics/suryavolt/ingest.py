"""Firmware adapters + validation/quarantine.

Output: one canonical (fw 2.x schema) frame, IST timestamps, battery current positive = discharging,
plus a quarantine log in which every repair or removal is recorded with a row count.
Nothing is interpolated.
"""
from __future__ import annotations
import glob, hashlib, os
import numpy as np
import pandas as pd
from .config import FLEET, VALIDATION

NUM = ["grid_voltage_v", "grid_power_w", "pv_power_w", "load_power_w", "battery_voltage_v",
       "battery_current_a", "battery_soc_pct", "battery_soh_pct", "battery_temp_c",
       "cell_imbalance_mv", "cycle_count"]
FW1_MAP = {"vac_in": "grid_voltage_v", "p_grid": "grid_power_w", "p_pv": "pv_power_w",
           "p_out": "load_power_w", "vbat": "battery_voltage_v", "soc": "battery_soc_pct",
           "soh": "battery_soh_pct", "dv_cell": "cell_imbalance_mv", "cyc": "cycle_count"}
FW1_STATE = {"CHG": "charging", "DSG": "discharging", "IDLE": "idle"}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_reference(data_dir: str):
    dev = pd.read_csv(os.path.join(data_dir, "devices.csv"))
    cat = pd.read_csv(os.path.join(data_dir, "catalogue.csv"))
    return dev, cat


def read_fw1(path: str) -> pd.DataFrame:
    """fw 1.x (Arjun's notes): epoch UTC seconds, ids without hyphen, deg F, +current = charging,
    numeric error codes 0-6; any other code is kept as RAW_n and never mapped."""
    r = pd.read_csv(path, dtype={"err": str, "state": str, "unit": str})
    t = pd.DataFrame({"device_id": "SV-" + r["unit"].str.replace("SV", "", regex=False)})
    t["timestamp"] = (pd.to_datetime(pd.to_numeric(r["ts"], errors="coerce"), unit="s", utc=True)
                      .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None))
    for k, v in FW1_MAP.items():
        t[v] = pd.to_numeric(r[k], errors="coerce")
    t["battery_current_a"] = -pd.to_numeric(r["ibat"], errors="coerce")
    t["battery_temp_c"] = (pd.to_numeric(r["tbat"], errors="coerce") - 32.0) * 5.0 / 9.0
    t["battery_status"] = r["state"].map(FW1_STATE)
    e = pd.to_numeric(r["err"], errors="coerce")
    code = pd.Series(np.nan, index=r.index, dtype=object)
    ok = e.isin(range(7))
    code[ok] = "E0" + e[ok].astype(int).astype(str)
    raw = e.notna() & ~ok
    code[raw] = "RAW_" + e[raw].astype(int).astype(str)
    t["fault_code"] = code
    return t


def read_fw2(path: str) -> pd.DataFrame:
    t = pd.read_csv(path)
    t["timestamp"] = pd.to_datetime(t["timestamp"], errors="coerce")
    return t


def ingest(data_dir: str, dev: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    fw1 = set(dev.loc[dev.gateway_fw.astype(str).str.startswith("1."), "device_id"])
    parts, sources = [], []
    for f in sorted(glob.glob(os.path.join(data_dir, "telemetry", "SV-*.csv"))):
        did = os.path.basename(f)[:-4]
        t = read_fw1(f) if did in fw1 else read_fw2(f)
        t["src"] = "fw1" if did in fw1 else "fw2"
        t["_file"] = did
        t["_row"] = np.arange(len(t), dtype=np.int32)      # original file order (needed for re-anchoring)
        for c in NUM:
            t[c] = pd.to_numeric(t[c], errors="coerce").astype("float32")
        parts.append(t)
        sources.append({"file": f"telemetry/{did}.csv", "sha256": sha256(f), "rows": int(len(t))})
    for name in ["devices.csv", "catalogue.csv", "data_dictionary.md"]:
        p = os.path.join(data_dir, name)
        sources.insert(0, {"file": name, "sha256": sha256(p)})
    pq = os.path.join(data_dir, "telemetry", "all_devices.parquet")
    if os.path.exists(pq):
        sources.append({"file": "telemetry/all_devices.parquet", "sha256": sha256(pq),
                        "note": "not used: identical to the 42 fw 2.x CSVs and missing the 12 fw 1.x units"})
    tel = pd.concat(parts, ignore_index=True)
    for c in ["device_id", "battery_status", "fault_code", "src", "_file"]:
        tel[c] = tel[c].astype("category")
    return tel, sources


def reanchor_clock_resets(tel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A run of rows stamped outside the window (e.g. 2000-01-01) that sits, in file order, between
    two valid rows whose time gap equals the run length + 1 slot is a clock reset of a still-reporting
    unit. Its true times are recoverable: previous valid time + k*5 min. Anything else stays quarantined."""
    lo, hi = pd.Timestamp(FLEET["window_start"]), pd.Timestamp(FLEET["window_end"])
    out = ~tel.timestamp.between(lo, hi)
    log = []
    if not out.any():
        return tel, pd.DataFrame(columns=["device_id", "rows", "action"])
    for did in tel.loc[out, "_file"].unique():
        idx = tel.index[(tel["_file"] == did)]
        d = tel.loc[idx].sort_values("_row")
        bad = d.timestamp.lt(lo) | d.timestamp.gt(hi)
        run_id = (bad != bad.shift()).cumsum()
        for _, run in d[bad].groupby(run_id[bad]):
            first, last = run["_row"].min(), run["_row"].max()
            prev = d[d["_row"] == first - 1]; nxt = d[d["_row"] == last + 1]
            n = len(run)
            contiguous = (run.timestamp.diff().dropna().dt.total_seconds() == 300).all()
            if len(prev) and len(nxt) and contiguous:
                p, q = prev.timestamp.iloc[0], nxt.timestamp.iloc[0]
                if (q - p) == pd.Timedelta(minutes=5 * (n + 1)):
                    tel.loc[run.index, "timestamp"] = p + pd.to_timedelta(5 * np.arange(1, n + 1), unit="min")
                    log.append({"device_id": did, "rows": n, "action": f"re-anchored to {p + pd.Timedelta(minutes=5)} .. {q - pd.Timedelta(minutes=5)}"})
                    continue
            log.append({"device_id": did, "rows": n, "action": "quarantined (not recoverable)"})
    return tel, pd.DataFrame(log)


def validate(tel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, list]:
    """Returns clean telemetry, per-device validation log, and the fleet quarantine log."""
    q = []
    g = tel.groupby("_file", observed=True)
    log = {"rows_raw": g.size(),
           "out_of_order": g.timestamp.apply(lambda s: int((s.diff().dt.total_seconds() < 0).sum()))}
    q.append({"rule": "Rows out of time order (late uploads)", "rows": int(log["out_of_order"].sum()), "action": "sorted; no rows changed"})

    tel, re = reanchor_clock_resets(tel)
    lo, hi = pd.Timestamp(FLEET["window_start"]), pd.Timestamp(FLEET["window_end"])
    outside = ~tel.timestamp.between(lo, hi)
    re_rows = re.groupby("device_id").rows.sum() if len(re) else pd.Series(dtype=float)
    log["clock_rows"] = re_rows
    reanch = int(re.loc[re.action.str.startswith("re-anchored"), "rows"].sum()) if len(re) else 0
    if reanch:
        q.append({"rule": "Clock reset (rows stamped 2000-01-01) inside a contiguous run", "rows": reanch,
                  "action": "; ".join(f"{r.device_id}: {r.action}" for r in re.itertuples() if r.action.startswith("re-anchored"))})
    q.append({"rule": "Timestamps outside the study window, not recoverable", "rows": int(outside.sum()), "action": "quarantined"})
    tel = tel[~outside]

    exact = tel.duplicated(subset=[c for c in tel.columns if c != "_row"])
    log["exact_duplicates"] = exact.groupby(tel["_file"], observed=True).sum()
    q.append({"rule": "Exact duplicate rows", "rows": int(exact.sum()), "action": "dropped"})
    tel = tel[~exact]
    conflict = tel.duplicated(subset=["device_id", "timestamp"], keep="first")
    log["conflicting_duplicates"] = conflict.groupby(tel["_file"], observed=True).sum()
    q.append({"rule": "Same timestamp, different readings", "rows": int(conflict.sum()), "action": "kept first reading in file order, others quarantined"})
    tel = tel[~conflict].sort_values(["device_id", "timestamp"]).reset_index(drop=True)

    s0, s1 = VALIDATION["soc_valid"]; t0, t1 = VALIDATION["temp_valid_c"]
    bad_soc = (tel.battery_soc_pct < s0) | (tel.battery_soc_pct > s1)
    bad_t = (tel.battery_temp_c < t0) | (tel.battery_temp_c > t1)
    log["invalid_soc"] = bad_soc.groupby(tel["_file"], observed=True).sum()
    log["invalid_temp"] = bad_t.groupby(tel["_file"], observed=True).sum()
    q.append({"rule": "Impossible state of charge (e.g. 255 %)", "rows": int(bad_soc.sum()), "action": "value blanked, row kept"})
    q.append({"rule": "Impossible battery temperature (e.g. -40 °C)", "rows": int(bad_t.sum()), "action": "value blanked, row kept"})
    tel.loc[bad_soc, "battery_soc_pct"] = np.nan
    tel.loc[bad_t, "battery_temp_c"] = np.nan
    unk = tel.fault_code.astype(str).str.startswith("RAW_")
    log["unknown_fault_codes"] = unk.groupby(tel["_file"], observed=True).sum()
    q.append({"rule": "Undocumented fw 1.x error codes (17, 33)", "rows": int(unk.sum()), "action": "kept as RAW_n; never mapped to a meaning"})

    ts = tel.groupby("device_id", observed=True).timestamp
    log["longest_gap_h"] = ts.apply(lambda s: s.diff().dt.total_seconds().div(3600).max())
    log["slots"] = tel.groupby("device_id", observed=True).size()
    log["last_valid"] = ts.max()
    out = pd.DataFrame(log)
    out.index.name = "device_id"
    out = out.fillna({"clock_rows": 0}).reset_index()
    out["coverage"] = out["slots"] / FLEET["slots_per_year"]
    return tel.drop(columns=["_file", "_row"]), out, q
