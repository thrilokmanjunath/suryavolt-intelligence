"""Load both gateway generations into one canonical (fw 2.x) schema, then validate.

Canonical schema = data_dictionary.md fw 2.x columns, timestamps in IST, battery current
positive = discharging.
"""
from __future__ import annotations
import glob, os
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


def load_reference(data_dir: str):
    dev = pd.read_csv(os.path.join(data_dir, "devices.csv"))
    cat = pd.read_csv(os.path.join(data_dir, "catalogue.csv"))
    return dev, cat


def read_fw1(path: str) -> pd.DataFrame:
    """fw 1.x per Arjun's notes: epoch UTC seconds, SV0020 ids, deg F, +current = charging,
    numeric error codes 0-6 (anything else kept as RAW_n, never guessed)."""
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


def ingest(data_dir: str, dev: pd.DataFrame) -> pd.DataFrame:
    fw1 = set(dev.loc[dev.gateway_fw.astype(str).str.startswith("1."), "device_id"])
    parts = []
    for f in sorted(glob.glob(os.path.join(data_dir, "telemetry", "SV-*.csv"))):
        did = os.path.basename(f)[:-4]
        t = read_fw1(f) if did in fw1 else read_fw2(f)
        t["src"] = "fw1" if did in fw1 else "fw2"
        t["_file"] = did
        for c in NUM:
            t[c] = pd.to_numeric(t[c], errors="coerce").astype("float32")
        parts.append(t)
    tel = pd.concat(parts, ignore_index=True)
    for c in ["device_id", "battery_status", "fault_code", "src", "_file"]:
        tel[c] = tel[c].astype("category")
    return tel


def validate(tel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns clean telemetry and a per-device log of every rule and how many rows it touched.
    Nothing is interpolated or invented."""
    log = {}
    g = tel.groupby("_file", observed=True)
    log["rows_raw"] = g.size()
    log["id_mismatch"] = g.apply(lambda d: int((d.device_id.astype(str) != d.name).sum()))
    log["out_of_order"] = g.timestamp.apply(lambda s: int((s.diff().dt.total_seconds() < 0).sum()))

    lo, hi = pd.Timestamp(FLEET["window_start"]), pd.Timestamp(FLEET["window_end"])
    outside = ~tel.timestamp.between(lo, hi)
    log["clock_outside_window"] = outside.groupby(tel["_file"], observed=True).sum()
    tel = tel[~outside]

    key = ["device_id", "timestamp"]
    exact = tel.duplicated()
    log["exact_duplicates"] = exact.groupby(tel["_file"], observed=True).sum()
    tel = tel[~exact]
    conflict = tel.duplicated(subset=key, keep="first")
    log["conflicting_duplicates"] = conflict.groupby(tel["_file"], observed=True).sum()
    tel = tel[~conflict].sort_values(key).reset_index(drop=True)

    s0, s1 = VALIDATION["soc_valid"]
    bad_soc = (tel.battery_soc_pct < s0) | (tel.battery_soc_pct > s1)
    t0, t1 = VALIDATION["temp_valid_c"]
    bad_t = (tel.battery_temp_c < t0) | (tel.battery_temp_c > t1)
    log["invalid_soc"] = bad_soc.groupby(tel["_file"], observed=True).sum()
    log["invalid_temp"] = bad_t.groupby(tel["_file"], observed=True).sum()
    tel.loc[bad_soc, "battery_soc_pct"] = np.nan
    tel.loc[bad_t, "battery_temp_c"] = np.nan
    log["unknown_fault_codes"] = tel.fault_code.astype(str).str.startswith("RAW_").groupby(tel["_file"], observed=True).sum()

    gaps = tel.groupby("device_id", observed=True).timestamp.apply(
        lambda s: s.diff().dt.total_seconds().div(3600).max())
    log["longest_gap_h"] = gaps
    log["slots"] = tel.groupby("device_id", observed=True).size()
    out = pd.DataFrame(log)
    out.index.name = "device_id"
    out["coverage"] = out["slots"] / FLEET["slots_per_year"]
    return tel.drop(columns="_file"), out.reset_index()
