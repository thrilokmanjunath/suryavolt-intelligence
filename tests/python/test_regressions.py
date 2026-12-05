"""Regression tests for the v2 fixes. Each test states the v1 behaviour and the corrected behaviour.
Run from submission/:  python3 -m pytest -q tests/python
"""
import os, sys
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analytics"))
from suryavolt.features import outage_events, soh_slope, trust_index, device_features
from suryavolt.ingest import reanchor_clock_resets, read_fw1
from suryavolt.market import _eb_beta, score
from suryavolt.health import build_alerts

W0 = pd.Timestamp("2025-05-01")


def frame(volts, socs=None, codes=None, start=W0, missing=()):
    n = len(volts)
    ts = [start + pd.Timedelta(minutes=5 * i) for i in range(n)]
    df = pd.DataFrame({"timestamp": ts, "grid_voltage_v": np.array(volts, dtype="float32"),
                       "battery_soc_pct": np.array(socs if socs is not None else [80.0] * n, dtype="float32"),
                       "fault_code": pd.Series(codes if codes is not None else [None] * n, dtype=object)})
    return df.drop(index=list(missing)).reset_index(drop=True)


# ---- Fix 4: outage event merging ------------------------------------------------------
def test_short_gap_inside_outage_is_bridged():
    # 3 outage readings, 2 missing slots, 3 outage readings
    g = frame([230, 0, 0, 0, 0, 0, 0, 0, 0, 230], missing=(4, 5))
    old = outage_events(g, merge_slots=0)            # v1: split into 2 events
    new = outage_events(g)                           # v2: one event, duration includes bridged slots
    assert len(old) == 2 and len(new) == 1
    assert new.minutes.iloc[0] == 8 * 5


def test_long_gap_is_never_an_outage():
    g = frame([230, 0, 0, 0, 0, 0, 0, 0, 0, 0, 230], missing=(3, 4, 5, 6, 7))   # 5 missing slots
    new = outage_events(g)
    assert len(new) == 2 and new.minutes.tolist() == [10, 10]    # the 5 silent slots are not outage time


def test_gap_next_to_normal_reading_is_not_bridged():
    g = frame([230, 0, 230, 0, 230], missing=())
    assert len(outage_events(g)) == 2


# ---- Fix 2: battery charge at the start of a cut ---------------------------------------
def test_soc_at_outage_start_uses_reading_before_cut():
    g = frame([230, 230, 0, 0, 230], socs=[64, 65, 60, 55, 56])
    ev = outage_events(g)
    assert ev.soc_at_start.iloc[0] == 65


def test_shutdown_flag_from_e03_inside_event():
    g = frame([230, 0, 0, 230], codes=[None, None, "E03", None])
    assert bool(outage_events(g).shutdown.iloc[0]) is True


# ---- Fix 5: clock reset re-anchoring and proportional trust penalty ---------------------
def test_clock_reset_run_is_reanchored():
    good = [pd.Timestamp("2025-10-19 09:30"), pd.Timestamp("2025-10-19 09:35")]
    bad = [pd.Timestamp("2000-01-01") + pd.Timedelta(minutes=5 * i) for i in range(3)]
    after = [pd.Timestamp("2025-10-19 09:55")]
    ts = good + bad + after
    tel = pd.DataFrame({"timestamp": ts, "_file": pd.Categorical(["SV-0054"] * 6), "_row": np.arange(6)})
    out, log = reanchor_clock_resets(tel)
    assert list(out.timestamp.iloc[2:5]) == [pd.Timestamp("2025-10-19 09:40"), pd.Timestamp("2025-10-19 09:45"), pd.Timestamp("2025-10-19 09:50")]
    assert log.action.iloc[0].startswith("re-anchored")


def test_clock_reset_not_contiguous_is_quarantined():
    ts = [pd.Timestamp("2025-10-19 09:35"), pd.Timestamp("2000-01-01"), pd.Timestamp("2025-10-20 12:00")]
    tel = pd.DataFrame({"timestamp": ts, "_file": pd.Categorical(["X"] * 3), "_row": np.arange(3)})
    out, log = reanchor_clock_resets(tel)
    assert out.timestamp.iloc[1].year == 2000 and "quarantined" in log.action.iloc[0]


def test_trust_integrity_is_proportional_not_flat():
    q = pd.DataFrame({"device_id": ["A", "B"], "slots": [104000, 104000], "coverage": [0.99, 0.99],
                      "invalid_soc": [0, 0], "invalid_temp": [0, 0], "unknown_fault_codes": [0, 0], "longest_gap_h": [0.5, 0.5],
                      "conflicting_duplicates": [0, 0], "clock_rows": [0, 240]})
    t = trust_index(q).set_index("device_id")
    # v1 multiplied any clock reset by 0.9 (-> Low). v2: 240 re-anchored rows cost ~1 %.
    assert t.loc["B", "integrity"] > 0.98 and t.loc["B", "band"] == "High"


# ---- SOH resets (v1 showed SV-0004 'gaining' health) ------------------------------------
def test_soh_slope_ignores_reset_jump():
    idx = pd.date_range("2025-05-01", periods=360, freq="D")
    v = np.r_[np.linspace(94, 89, 270), np.linspace(99.9, 98.5, 90)]
    slope, resets = soh_slope(pd.Series(v, index=idx))
    assert slope < -4 and len(resets) == 1


# ---- fw 1.x conversion still correct --------------------------------------------------
def test_fw1_conversion(tmp_path):
    p = tmp_path / "SV-0099.csv"
    p.write_text("ts,unit,state,soc,vbat,ibat,tbat,vac_in,p_out,p_grid,p_pv,soh,dv_cell,err,cyc\n"
                 "1746037800,SV0099,CHG,50,13.1,5.0,86.0,230,100,200,,,,3,10\n"
                 "1746038100,SV0099,DSG,49,12.9,-4.0,32.0,0,150,0,,,,33,10\n")
    t = read_fw1(str(p))
    assert str(t.timestamp.iloc[0]) == "2025-05-01 00:00:00"
    assert t.battery_temp_c.round(1).tolist() == [30.0, 0.0]
    assert t.battery_current_a.tolist() == [-5.0, 4.0]
    assert t.fault_code.tolist() == ["E03", "RAW_33"]


# ---- Fix 8: small-area shrinkage --------------------------------------------------------
def test_beta_binomial_shrinks_small_areas_more():
    k = pd.Series([3, 3, 1, 2, 2, 1]); n = pd.Series([3, 30, 4, 5, 6, 7])
    adj = _eb_beta(k, n)
    raw = k / n
    assert abs(adj[0] - raw.mean()) < abs(raw[0] - raw.mean())      # 3/3 pulled toward the fleet
    assert abs(adj[0] - raw[0]) > abs(adj[1] - raw[1])               # n = 3 moves more than n = 30


def test_score_uses_absolute_scale_not_min_max():
    a = pd.DataFrame({"adj_outage_hours_yr": [100.0, 100.0], "adj_stress_share": [0.40, 0.41],
                      "adj_mismatch_share": [0.45, 0.45], "evening_peak_share": [0.25, 0.25]})
    s = score(a, {"outage_hours_yr": 0.4, "stress_share": 0.25, "mismatch_share": 0.2, "evening_peak_share": 0.15})
    assert abs(s[0] - s[1]) < 1.0       # v1 min-max would turn a 0.01 difference into 25 points
