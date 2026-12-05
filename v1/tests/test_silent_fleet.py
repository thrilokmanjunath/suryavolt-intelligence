"""Run: pytest -q tests  (from the submission folder). Data-dependent tests need SF_DATA."""
import json, os, subprocess, sys, copy, math
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from silent_fleet import advisor as A
from silent_fleet.ingest import read_fw1
from silent_fleet.config import TARIFF

OUT = os.path.join(ROOT, "outputs")
DATA = os.environ.get("SF_DATA", "/mnt/user-data/uploads/silent_fleet_data")


# ---------- gateway conversion (fw 1.x) ----------
def test_fw1_conversion(tmp_path):
    p = tmp_path / "SV-0099.csv"
    p.write_text("ts,unit,state,soc,vbat,ibat,tbat,vac_in,p_out,p_grid,p_pv,soh,dv_cell,err,cyc\n"
                 "1746037800,SV0099,CHG,50,13.1,5.0,86.0,230,100,200,,,,3,10\n"
                 "1746038100,SV0099,DSG,49,12.9,-4.0,32.0,0,150,0,,,,33,10\n")
    t = read_fw1(str(p))
    assert t.device_id.tolist() == ["SV-0099", "SV-0099"]
    assert str(t.timestamp.iloc[0]) == "2025-05-01 00:00:00"          # 1746037800 UTC = 00:00 IST
    assert t.battery_temp_c.round(1).tolist() == [30.0, 0.0]          # F -> C
    assert t.battery_current_a.tolist() == [-5.0, 4.0]                # +charging -> negative
    assert t.fault_code.tolist() == ["E03", "RAW_33"]                 # unknown code kept, not guessed
    assert t.battery_status.tolist() == ["charging", "discharging"]


# ---------- bill and subsidy ----------
def test_bill_gruha_jyothi():
    rate = TARIFF["energy_rs_per_kwh"] + TARIFF["surcharge_rs_per_kwh"]
    assert A.monthly_bill(120, 3, 127) == 0
    assert A.monthly_bill(150, 3, 127) == pytest.approx(23 * rate)
    full = A.monthly_bill(201, 3, 127)
    assert full == pytest.approx(201 * rate + 3 * TARIFF["fixed_rs_per_kw_month"])
    assert A.monthly_bill(-50, 3, 0) == 3 * TARIFF["fixed_rs_per_kw_month"]


def test_subsidy_caps():
    assert A.pm_surya_ghar(1) == 30000 and A.pm_surya_ghar(2) == 60000
    assert A.pm_surya_ghar(3) == 78000 and A.pm_surya_ghar(6) == 78000


# ---------- advisor invariants on the three real households ----------
@pytest.fixture(scope="module")
def tool():
    return json.load(open(os.path.join(OUT, "advisor_data.json")))


def _run(tool, c):
    return A.evaluate(c, tool["catalogue"], tool["yield_kwh_per_kwp"], tool["area_outage_minutes"][c["area"]])


def test_invariants(tool):
    for did, c in tool["demos"].items():
        r = _run(tool, c)
        assert r["options"][0]["kind"] == "nothing"                    # buy-nothing always shown first
        for o in r["options"]:
            if o["monthly_saving"] <= 0 and o["upfront"] > 0:
                assert o["payback_months"] is None                     # no division by zero / negative payback
            assert o["cost_10y"] == o["upfront"] + 120 * o["monthly_bill"] or abs(o["cost_10y"] - (o["upfront"] + 120 * o["monthly_bill"])) <= 120
            if o["needs_subsidy"]:
                assert "subsidy" in o["name"].lower()
            if o["kind"] == "battery":                                  # battery bank matches inverter voltage
                v = [next(p for p in tool["catalogue"] if p["sku"] == s)["system_voltage_v"] for s in o["items"]]
                bank_v = sum(v) if c["existing"]["battery_chemistry"] == "lead_acid" else v[0]
                assert bank_v == c["existing"]["system_voltage_v"]
        rec = next((o for o in r["options"] if o["name"] == r["recommended"]), None)
        if rec is not None:
            assert rec["budget_ok"] and rec["meets_needs"]
            assert not rec["needs_subsidy"] or c.get("subsidy_confirmed")


def test_gruha_jyothi_home_is_told_to_buy_nothing(tool):
    r = _run(tool, tool["demos"]["SV-0047"])
    assert r["base_bill"] == 0 and r["recommended"].startswith("Buy nothing")


def test_overload_gets_cheap_fix_not_new_inverter(tool):
    r = _run(tool, tool["demos"]["SV-0030"])
    assert r["recommended"].startswith("Installer visit")


def test_subsidy_never_picked_unless_confirmed(tool):
    c = copy.deepcopy(tool["demos"]["SV-0019"])
    assert not next(o for o in _run(tool, c)["options"] if o["name"] == _run(tool, c)["recommended"])["needs_subsidy"]


# ---------- Python <-> JavaScript parity (the web tool uses engine.js) ----------
def test_js_parity(tool):
    cases = []
    for did, c in tool["demos"].items():
        for mod in [{}, {"gj_entitlement": 0}, {"budget": 300000}, {"subsidy_confirmed": True}, {"critical_load_w": 3500}]:
            cc = copy.deepcopy(c); cc.update(mod); cases.append(cc)
    js = os.path.join(ROOT, "advisor_tool", "engine.js")
    script = ("const D=require(process.argv[1]);const E=require(process.argv[2]).make(D);const cs=require(process.argv[3]);"
              "console.log(JSON.stringify(cs.map(c=>E.evaluate(c,D.area_outage_minutes[c.area]))));")
    cf = os.path.join(OUT, "_parity_cases.json"); json.dump(cases, open(cf, "w"))
    res = json.loads(subprocess.check_output(["node", "-e", script, os.path.join(OUT, "advisor_data.json"), js, cf]))
    for c, j in zip(cases, res):
        p = _run(tool, c)
        assert p["recommended"] == j["recommended"]
        for a, b in zip(p["options"], j["options"]):
            for k in ["name", "upfront", "monthly_bill", "cost_10y", "backup_hours", "power_ok", "backup_ok", "budget_ok"]:
                assert a[k] == b[k], (c["device_id"], a["name"], k, a[k], b[k])
            assert (a["payback_months"] is None) == (b["payback_months"] is None)


# ---------- pipeline outputs ----------
def test_outputs_cover_all_units():
    fp = pd.read_csv(os.path.join(OUT, "household_fingerprint.csv"))
    tr = pd.read_csv(os.path.join(OUT, "data_quality_and_trust.csv"))
    assert len(fp) == 54 and len(tr) == 54
    assert tr.coverage.between(0.95, 1.0).all()
    assert (tr.clock_outside_window.sum() == 240)
    calls = pd.read_csv(os.path.join(OUT, "call_list.csv"))
    low = set(tr.loc[tr.tti_band == "Low", "device_id"])
    assert calls.loc[calls.device_id.isin(low), "confirmed"].isna().all()   # low trust never 'confirmed'
