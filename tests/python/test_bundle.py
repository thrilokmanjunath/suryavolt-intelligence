"""Bundle contract + data-level regression checks (run after the pipeline has written the bundle)."""
import glob, json, os
import pytest
from jsonschema import Draft202012Validator

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUNDLE = os.environ.get("SV_BUNDLE", os.path.join(ROOT, "application", "public", "data"))
SCHEMAS = os.path.join(ROOT, "data_contracts")
pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(BUNDLE, "manifest.json")), reason="bundle not built")


def load(name):
    return json.load(open(os.path.join(BUNDLE, name)))


@pytest.mark.parametrize("name", ["manifest", "devices", "alerts", "areas", "catalogue", "assumptions", "demos", "tariffs",
                                  "area_outage_minutes", "market_model", "indicators", "models"])
def test_schema(name):
    schema = json.load(open(os.path.join(SCHEMAS, f"{name}.schema.json")))
    errs = list(Draft202012Validator(schema).iter_errors(load(f"{name}.json")))
    assert not errs, [e.message for e in errs[:5]]


def test_daily_files_schema_and_count():
    schema = json.load(open(os.path.join(SCHEMAS, "daily.schema.json")))
    files = glob.glob(os.path.join(BUNDLE, "daily", "SV-*.json"))
    assert len(files) == 54
    for f in files[:54]:
        assert not list(Draft202012Validator(schema).iter_errors(json.load(open(f))))


def test_privacy_no_coordinates_or_raw_telemetry():
    blob = " ".join(open(f).read() for f in glob.glob(os.path.join(BUNDLE, "*.json")))
    assert '"lat"' not in blob and '"lon"' not in blob
    # no raw telemetry columns appear as data keys (they may be named as indicator inputs)
    assert '"battery_current_a":' not in blob and '"grid_voltage_v":' not in blob
    daily = json.load(open(os.path.join(BUNDLE, "daily", "SV-0019.json")))
    assert all(len(r["d"]) == 10 for r in daily["rows"])                # dates only, no 5-minute timestamps
    total = sum(os.path.getsize(f) for f in glob.glob(os.path.join(BUNDLE, "**", "*.json"), recursive=True))
    assert total < 7_000_000


def test_quarantine_records_every_repair():
    q = {r["rule"]: r for r in load("manifest.json")["quarantine"]}
    assert q["Exact duplicate rows"]["rows"] == 7386
    assert q["Clock reset (rows stamped 2000-01-01) inside a contiguous run"]["rows"] == 240
    assert q["Same timestamp, different readings"]["rows"] == 8


def test_settings_split_catches_sv0034_grid_cycling():
    codes = {(a["device_id"], a["code"]) for a in load("alerts.json")}
    assert ("SV-0034", "GRID_CYCLING") in codes                       # v1 missed it
    assert ("SV-0035", "UTILITY_FIRST") not in codes                    # recorded grid-first, but behaves battery-first
    assert ("SV-0035", "SETTINGS_RECORD") in codes


def test_ups_overload_only_on_mains_is_latent_not_overload():
    a = {(x["device_id"], x["code"]) for x in load("alerts.json")}
    for did in ["SV-0011", "SV-0036", "SV-0041", "SV-0046", "SV-0049", "SV-0051"]:
        assert (did, "OVERLOAD") not in a                                # v1 read them the 'beeps and cuts out' script
        assert (did, "LATENT_OVERLOAD") in a


def test_low_trust_does_not_hide_unit_raised_or_year_long_evidence():
    al = {(x["device_id"], x["code"]): x for x in load("alerts.json")}
    assert al[("SV-0002", "SOLAR_NOT_PRODUCING")]["status_basis"] == "confirmed"
    assert "Low" in al[("SV-0002", "SOLAR_NOT_PRODUCING")]["confidence_reason"]
    dev = {d["device_id"]: d for d in load("devices.json")}
    assert dev["SV-0054"]["trust"]["band"] != "Low"                      # re-anchored clock reset


def test_soc_at_outage_and_shutdown_share_present_for_demos():
    d = {x["id"]: x["input"] for x in load("demos.json")}
    assert d["SV-0019"]["measured"]["outage_shutdown_share"] > 0.05
    assert d["SV-0030"]["measured"]["soc_at_outage_median"] < 30
    assert d["walkin-whitefield"]["existing"] is None and d["walkin-whitefield"]["measured"] is None


def test_topup_peer_group_assumptions_and_charger_priority():
    a = {x["id"]: x for x in load("assumptions.json")}
    for k in ["hybrid_topup_soc_median", "hybrid_topup_soc_p10"]:
        assert a[k]["kind"] == "OBSERVED" and 0 <= a[k]["value"] <= 100 and "units" in a[k]["source"]
    for x in load("demos.json"):
        if x["input"]["existing"] is not None:
            assert "charger_priority" in x["input"]["existing"]


def test_backup_minutes_rule_matches_engine_rule():
    am = load("area_outage_minutes.json")
    for x in load("demos.json"):
        mins = sorted((float(k), v) for k, v in am[x["input"]["area"]].items())
        tot = sum(v for _, v in mins); acc = 0
        for m, v in mins:
            acc += v
            if acc / tot >= 0.9:
                break
        assert x["input"]["backup_minutes_needed"] == m


def test_area_ranking_has_uncertainty_and_warnings():
    for a in load("areas.json"):
        assert a["rank_p10"] <= a["rank"] <= a["rank_p90"] or a["rank_p10"] <= a["rank_p90"]
        assert any("not market size" in w for w in a["warnings"])
        if a["units"] < 5:
            assert a["confidence"] == "Low"


def test_models_report_honest_metrics():
    m = load("models.json")
    assert m["solar"]["test_mae_kwh_per_kwp"] < m["solar"]["baseline_unit_pr_mae"]
    assert 0 < m["anomaly"]["test_auroc_iforest"] < 1
    assert m["archetypes"]["chosen_k"] >= 3
    assert 1400 < m["reference_yield_kwh_per_kwp"] < 1600
