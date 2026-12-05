"""Call list: transparent reason codes, not a black-box score.

No failure labels exist, so there is no 'probability of failure'. Each household gets reason
codes with evidence; priority = highest severity, then number of codes. Evidence from a fault
code the unit itself raised, or a direct measurement, is 'confirmed'; evidence from a derived
indicator is 'suspected'. Low telemetry trust caps everything at 'suspected'.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from .config import HEALTH as T

# code: (severity 3=this week / 2=this month / 1=monitor, who acts, technician?, script)
RULES = {
    "SOLAR_NOT_PRODUCING": (3, "Service", True,
        "Your panels have produced almost no power for months. That is not normal; we'd like to send a technician to check the panel connection at no charge."),
    "CELL_IMBALANCE": (3, "Service", True,
        "Your battery has repeatedly flagged uneven cells. We'd like a technician to inspect it before it affects backup."),
    "OVERLOAD": (2, "Service+Sales", False,
        "Your inverter is often asked to carry more than it is built for, which is why it beeps and cuts out (often when a second AC starts). We can show you which appliances to keep off backup, or what a correctly sized unit would cost."),
    "LOW_BATTERY_SHUTDOWN": (2, "Service+Sales", False,
        "Your backup has run out before the power returned on several occasions. We can check whether a settings change or a larger battery would cover your area's typical outage."),
    "FAST_DEGRADATION": (2, "Service", False,
        "Your battery's health has dropped faster than we expect. A quick check now can stop it getting worse; the deep daily discharges are the likely cause."),
    "LEAD_ACID_AGEING": (2, "Service", True,
        "Your battery is showing early signs of ageing. A technician check (water level, terminals) now can extend its life."),
    "SOLAR_CURTAILED": (1, "Sales", False,
        "Your battery fills up by late morning and the rest of your solar is wasted. Running washing machine / pump / geyser between 11 and 2 uses it for free. More panels would not help."),
    "SETTINGS_CHECK": (1, "Service", False,
        "Your inverter is set to run the home from the grid first, or its settings were never recorded. A Rs 600 settings visit can make sure solar is used first."),
    "HIGH_TEMPERATURE": (1, "Service", False,
        "Your battery runs warm. Moving it away from heat or improving ventilation will extend its life."),
}


def _codes(r, fleet_yield_median):
    out = []
    st, chem = r.system_type, r.battery_chemistry
    if st in ("solar_hybrid", "grid_tie_solar") and r.yield_kwh_per_kwp < T["solar_dead_ratio"] * fleet_yield_median:
        out.append(("SOLAR_NOT_PRODUCING", True, f"{r.pv_kwh:.0f} kWh from {r.pv_capacity_wp/1000:.1f} kWp in a year "
                    f"({r.yield_kwh_per_kwp:.0f} kWh/kWp vs {fleet_yield_median:.0f} healthy grid-tie reference)"))
    if r.e04 >= T["e04_min"]:
        out.append(("CELL_IMBALANCE", True, f"{r.e04} E04 cell-imbalance fault readings; p95 imbalance {r.get('imbalance_p95_mv', np.nan):.0f} mV"))
    if r.e01 >= T["overload_e01_min"]:
        out.append(("OVERLOAD", True, f"{r.e01} E01 overload readings; p99 load {r.load_p99_w:.0f} W vs {r.rated_w:.0f} W rating"))
    elif r.get("load_p99_ratio", 0) > T["overload_p99_ratio"]:
        out.append(("OVERLOAD", False, f"p99 load {r.load_p99_w:.0f} W above {r.rated_w:.0f} W rating; this model reports no fault codes"))
    if r.e03 >= T["e03_min"]:
        out.append(("LOW_BATTERY_SHUTDOWN", True, f"{r.e03} E03 low-battery shutdown readings; mean daily depth of discharge {r.mean_daily_dod_pct:.0f}%"))
    if chem == "lfp" and r.get("soh_drop_pts", 0) >= T["soh_drop_pts_per_yr"]:
        out.append(("FAST_DEGRADATION", True, f"BMS state of health {r.soh_first:.1f}% -> {r.soh_last:.1f}% in 12 months "
                    f"({r.battery_capacity_ah:.0f} Ah bank, mean daily DoD {r.mean_daily_dod_pct:.0f}%)"))
    if chem == "lead_acid" and r.get("lead_r_rise", 0) >= T["lead_r_rise"]:
        out.append(("LEAD_ACID_AGEING", False, f"voltage-sag proxy up {100*r.lead_r_rise:.0f}% first vs last quarter (estimated; no BMS on lead-acid)"))
    solar_dead = st in ("solar_hybrid", "grid_tie_solar") and r.yield_kwh_per_kwp < T["solar_dead_ratio"] * fleet_yield_median
    if st == "solar_hybrid" and not solar_dead and r.get("midday_full_share", 0) > T["curtail_midday_full"] and \
            r.yield_kwh_per_kwp < T["curtail_yield_ratio"] * fleet_yield_median:
        out.append(("SOLAR_CURTAILED", False, f"battery full at midday on {100*r.midday_full_share:.0f}% of readings; "
                    f"yield {r.yield_kwh_per_kwp:.0f} kWh/kWp vs {fleet_yield_median:.0f} reference; hybrids never export"))
    if st == "solar_hybrid":
        ngc = r.get("night_grid_charge_share", 0)
        if (r.charger_priority == "solar_only" and ngc > T["night_grid_charge_share"]) or \
           (pd.isna(r.charger_priority) and ngc > T["night_grid_charge_share"]) or r.output_priority == "utility_first":
            out.append(("SETTINGS_CHECK", False, f"recorded output={r.output_priority}, charger={r.charger_priority}; "
                        f"observed night grid-charging {100*ngc:.1f}% of night readings"))
    if r.get("temp_p95_c", 0) > T["temp_p95_c"]:
        out.append(("HIGH_TEMPERATURE", False, f"battery p95 temperature {r.temp_p95_c:.1f} C"))
    return out


def call_list(fp: pd.DataFrame, trust: pd.DataFrame) -> pd.DataFrame:
    fp = fp.merge(trust[["device_id", "tti", "tti_band"]], on="device_id")
    healthy_yield = fp.loc[fp.system_type == "grid_tie_solar", "yield_kwh_per_kwp"].median()
    rows = []
    for _, r in fp.iterrows():
        codes = _codes(r, healthy_yield)
        if not codes:
            continue
        low_trust = r.tti_band == "Low"
        sev = max(RULES[c][0] for c, _, _ in codes)
        rows.append({
            "device_id": r.device_id, "area": r.area, "model": r.model, "system_type": r.system_type,
            "priority": {3: "P1 this week", 2: "P2 this month", 1: "P3 next contact"}[sev],
            "severity": sev, "n_issues": len(codes),
            "confirmed": "; ".join(c for c, conf, _ in codes if conf and not low_trust),
            "suspected": "; ".join(c for c, conf, _ in codes if not conf or low_trust),
            "evidence": " | ".join(f"{c}: {e}" for c, _, e in codes),
            "technician_visit": any(RULES[c][2] for c, _, _ in codes),
            "owner": " / ".join(sorted({RULES[c][1] for c, _, _ in codes})),
            "call_script": " ".join(RULES[c][3] for c, _, _ in codes[:2]),
            "telemetry_trust": f"{r.tti:.0f} ({r.tti_band})",
            "reviewer": "", "decision (approve/modify/reject)": "", "outcome": "",
        })
    cl = pd.DataFrame(rows).sort_values(["severity", "n_issues"], ascending=False).reset_index(drop=True)
    cl.insert(0, "rank", range(1, len(cl) + 1))
    return cl, healthy_yield
