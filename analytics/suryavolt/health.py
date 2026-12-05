"""Alert rules -> alerts.json. Transparent reason codes; no failure probability (no labels exist).

Status basis: 'confirmed' = the unit raised the fault code itself, or a direct measurement shows it
(e.g. near-zero solar output, BMS state of health). 'suspected' = a derived indicator or estimate.
Low telemetry trust downgrades to 'suspected' unless a documented exception applies, and the reason is
recorded in confidence_reason.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from .config import HEALTH as T, TRUST

FAMILY = {"home_ups": "Home UPS", "solar_hybrid": "Solar hybrid", "grid_tie_solar": "Grid-tie solar"}

# code: (title, category, severity, owner, technician, base_confidence, recommended_action, call_script, what_it_is_not)
RULES = {
    "SOLAR_NOT_PRODUCING": ("Solar panels produced almost nothing for a year", "Solar", 3, "Service", True, "High",
        "Send a technician to check the PV isolator, string wiring, inverter PV input and the PV sensor.",
        "Your solar panels have recorded almost no output since May 2025. We'd like a technician to check the panel connection, at no charge.",
        "Not proof that the panels are broken: a switched-off isolator, loose wiring, an inverter input fault or a faulty PV sensor give the same reading."),
    "CELL_IMBALANCE": ("Battery cells repeatedly out of balance", "Battery", 3, "Service", True, "High",
        "Technician inspection of the battery and BMS; check cell voltages and balancing.",
        "Your battery has repeatedly flagged uneven cells. We'd like a technician to inspect it before it affects your backup.",
        "Not a prediction that the battery will fail; the unit raised the imbalance fault itself."),
    "OVERLOAD": ("Inverter repeatedly overloaded", "Overload", 2, "Service + Sales", False, "High",
        "Review which appliances are on the backup circuit; offer a Rs 600 installer visit to move heavy loads, or a correctly sized unit.",
        "Your inverter is often asked to carry more than it is built for, which is why it beeps and switches off, often when a second AC starts. We can move heavy appliances off backup, or show you what a correctly sized unit would cost.",
        "Not a fault in the inverter; it is protecting itself from too much load."),
    "LOW_BATTERY_SHUTDOWN": ("Backup ran out before the power came back", "Backup", 2, "Service + Sales", False, "High",
        "Check the battery reserve setting; compare the area's typical outage with the usable battery.",
        "On several occasions your backup ran out before the power returned. We can check your settings and whether a larger battery would cover your area's typical outages.",
        "Not necessarily a weak battery: a low charge when the cut starts has the same effect."),
    "LOW_CHARGE_AT_OUTAGE": ("Battery is usually nearly empty when the power cuts", "Configuration", 2, "Service", False, "Medium",
        "Raise the battery reserve (minimum state of charge for backup) on this solar-first hybrid; Rs 600 settings visit.",
        "When the power cuts, your battery is usually already near-empty because it has been running the house. A small settings change keeps a reserve for outages.",
        "Not a battery defect; it is how the inverter is set to use the battery."),
    "FAST_DEGRADATION": ("Battery health falling faster than expected", "Battery", 2, "Service", False, "High",
        "Review depth of discharge and reserve settings; consider a Battery Health Plan.",
        "Your battery's health has dropped faster than we expect. Deep daily discharges are the most likely reason, and a settings change can slow it down.",
        "Not a prediction of when it will fail; it is the battery's own health reading over 12 months."),
    "LEAD_ACID_AGEING": ("Lead-acid battery showing signs of ageing (estimate)", "Battery", 2, "Service", True, "Low",
        "Technician check: electrolyte level, terminals, load test.",
        "Your battery is showing early signs of ageing. A quick technician check now (water level, terminals) can extend its life.",
        "An estimate from voltage behaviour; lead-acid batteries have no health sensor."),
    "SOLAR_UNDER_PRODUCING": ("Solar output below what similar systems make", "Solar", 2, "Service", True, "Medium",
        "Check panel shading, soiling and string health.",
        "Your panels are producing less than similar Suryavolt systems in the same weather. A technician can check for shading, dirt or a weak string.",
        "Not proof of a fault: shading or dirty panels have the same effect."),
    "SOLAR_CURTAILED": ("Solar energy wasted because the battery is full", "Solar", 1, "Sales", False, "Medium",
        "Advise shifting daytime loads (washing machine, pump, geyser) to 11:00-14:00; a larger battery only if it pays back.",
        "Your battery fills up by late morning and the rest of your solar is wasted, because this system cannot send power to the grid. Running the washing machine, pump or geyser between 11 and 2 uses it for free. More panels would not help.",
        "Not an equipment fault; the system is working as designed."),
    "GRID_CYCLING": ("Battery cycles grid power at night", "Configuration", 1, "Service", False, "Medium",
        "Rs 600 settings visit: stop grid charging at night (charger priority: solar only) or switch to grid-first at night.",
        "Your inverter charges the battery from the grid at night and then runs the house from it, which wears the battery for no benefit. A Rs 600 settings visit fixes this.",
        "Not a fault; it is a settings choice that costs battery life."),
    "UTILITY_FIRST": ("Set to run the home from the grid first", "Configuration", 1, "Service", False, "Medium",
        "Confirm the customer's intent; switch output priority to solar-first if they want savings.",
        "Your inverter is set to run your home from the grid first, so your solar is used less than it could be. We can change this on a short settings visit.",
        "Not a fault; it is a recorded setting."),
    "SETTINGS_RECORD": ("Installer settings missing or out of date", "Data quality", 1, "Data ops", False, "Medium",
        "Update the installation record during the next contact.",
        "No customer call needed; update the record at the next visit.",
        "Not a customer problem."),
    "LATENT_OVERLOAD": ("Load exceeds the inverter rating while mains is on", "Overload", 1, "Sales", False, "Low",
        "Mention at next contact: if a power cut happens while these appliances run, the inverter will switch off.",
        "Some of the appliances on your backup circuit together exceed what your inverter can carry on battery. If a power cut happens while they run, the inverter will switch off.",
        "It has not tripped on battery so far; this model reports no fault codes."),
    "HIGH_TEMPERATURE": ("Battery runs warm", "Battery", 1, "Service", False, "Medium",
        "Advise ventilation and moving the battery away from heat sources.",
        "Your battery runs warm. Moving it away from heat or improving ventilation will extend its life.",
        "Not overheating; a warm battery simply ages faster."),
    "TELEMETRY_GAP": ("Unit was silent for days, data partly missing", "Data quality", 1, "Data ops", False, "Medium",
        "Check the Wi-Fi module and app connection; no customer call needed unless repeated.",
        "No customer call needed.",
        "Not a power cut: a silent unit is offline, which can be Wi-Fi, power or the module itself."),
}
SEV_LABEL = {3: "Call this week", 2: "Call this month", 1: "Next contact"}


def _persist(d: pd.DataFrame, mask: pd.Series) -> tuple[int, str | None, str | None]:
    days = d.index[mask.fillna(False).astype(bool)]
    if len(days) == 0:
        return 0, None, None
    return int(len(days)), str(days.min().date()), str(days.max().date())


def build_alerts(dev: pd.DataFrame, fp: pd.DataFrame, trust: pd.DataFrame, daily: dict, solar_status: pd.DataFrame) -> pd.DataFrame:
    meta = dev.set_index("device_id"); tr = trust.set_index("device_id")
    ss = solar_status.set_index("device_id") if len(solar_status) else pd.DataFrame()
    out = []
    for r in fp.itertuples():
        did = r.device_id; m = meta.loc[did]; d = daily[did]; t = tr.loc[did]
        st, chem = m.system_type, m.battery_chemistry
        cand = []   # (code, confirmed, evidence[], persistence mask, selfraised_ratio)
        if did in ss.index:
            s = ss.loc[did]
            if s.solar_status == "not producing":
                cand.append(("SOLAR_NOT_PRODUCING", True, [
                    ("Solar output, 12 months", f"{(r.pv_kwh_yr or 0):.0f} kWh from {m.pv_capacity_wp/1000:.1f} kWp", "OBSERVED"),
                    ("Performance ratio vs fleet sky index", f"{s.performance_ratio:.2f}", "CALCULATED"),
                    ("Days with near-zero output on sunny days", f"{s.low_days}", "CALCULATED")],
                    (d.pv_per_kwp < 0.5) & d["cov"].ge(0.5), None))
            elif s.solar_status == "under-producing":
                cand.append(("SOLAR_UNDER_PRODUCING", False, [
                    ("Output vs similar systems (model-adjusted ratio)", f"{s.config_adjusted_ratio:.2f}", "INFERRED"),
                    ("Performance ratio vs fleet sky index", f"{s.performance_ratio:.2f}", "CALCULATED")], None, None))
            elif s.solar_status == "curtailed":
                cand.append(("SOLAR_CURTAILED", False, [
                    ("Performance ratio vs unconstrained sky", f"{s.performance_ratio:.2f}", "CALCULATED"),
                    ("Output vs model that knows battery size and home use", f"{s.config_adjusted_ratio:.2f}", "INFERRED"),
                    ("Battery full at midday", f"{100*(r.midday_full_share or 0):.0f}% of readings", "CALCULATED"),
                    ("Hybrid export to grid", "never observed", "OBSERVED")], None, None))
        if r.e04 >= T["e04_min"]:
            cand.append(("CELL_IMBALANCE", True, [
                ("E04 cell-imbalance fault readings", f"{r.e04}", "OBSERVED"),
                ("95th percentile cell imbalance", f"{r.imbalance_p95_mv:.0f} mV" if pd.notna(r.imbalance_p95_mv) else "n/a", "CALCULATED")],
                d.e04 > 0, r.e04 / T["e04_min"]))
        if r.e01 >= T["overload_e01_min"]:
            cand.append(("OVERLOAD", True, [
                ("E01 overload fault readings", f"{r.e01}", "OBSERVED"),
                ("99th percentile load", f"{r.load_p99_w:.0f} W vs {m.rated_w:.0f} W rating", "CALCULATED")],
                d.e01 > 0, r.e01 / T["overload_e01_min"]))
        elif (not r.faults_reported) and r.overload_readings_total >= 100:
            if r.overload_on_battery_readings >= T["overload_batt_min_readings"]:
                cand.append(("OVERLOAD", False, [
                    ("Minutes above rating while on battery", f"{5*r.overload_on_battery_readings}", "CALCULATED"),
                    ("Fault codes", "not reported by this model", "OBSERVED")], d.over_batt_min > 0, None))
            else:
                cand.append(("LATENT_OVERLOAD", False, [
                    ("Readings above rating, all while mains was on", f"{r.overload_readings_total}", "CALCULATED"),
                    ("Readings above rating on battery", f"{r.overload_on_battery_readings}", "CALCULATED"),
                    ("99th percentile load", f"{r.load_p99_w:.0f} W vs {m.rated_w:.0f} W rating", "CALCULATED")], None, None))
        if r.e03 >= T["e03_min"]:
            ev = [("E03 low-battery shutdown readings", f"{r.e03}", "OBSERVED")]
            if pd.notna(r.outage_shutdown_share):
                ev.append(("Power cuts that ended in shutdown", f"{100*r.outage_shutdown_share:.0f}%", "CALCULATED"))
            if pd.notna(r.soc_at_outage_median):
                ev.append(("Median charge when a cut starts", f"{r.soc_at_outage_median:.0f}%", "CALCULATED"))
            cand.append(("LOW_BATTERY_SHUTDOWN", True, ev, d.e03 > 0, r.e03 / T["e03_min"]))
        if st == "solar_hybrid" and pd.notna(r.soc_at_outage_median) and r.soc_at_outage_median < 30 and r.outage_events_yr >= 20:
            cand.append(("LOW_CHARGE_AT_OUTAGE", False, [
                ("Median charge when a cut starts", f"{r.soc_at_outage_median:.0f}%", "CALCULATED"),
                ("Lowest 10% of cuts start at", f"{r.soc_at_outage_p10:.0f}%", "CALCULATED"),
                ("Recorded output priority", f"{m.output_priority if isinstance(m.output_priority, str) else 'not recorded'}", "OBSERVED")], None, None))
        if chem == "lfp" and pd.notna(r.soh_slope_pts_per_yr) and -r.soh_slope_pts_per_yr >= T["soh_drop_pts_per_yr"]:
            ev = [("Battery health (BMS) trend", f"{r.soh_slope_pts_per_yr:.1f} points per year", "CALCULATED"),
                  ("Health, first and last reading", f"{r.soh_first:.1f}% to {r.soh_last:.1f}%", "OBSERVED"),
                  ("Mean daily depth of discharge", f"{r.mean_daily_dod_pct:.0f}%", "CALCULATED"),
                  ("Bank size", f"{m.battery_capacity_ah:.0f} Ah at {m.system_voltage_v:.0f} V", "OBSERVED")]
            if r.soh_resets:
                ev.append(("Health reading reset (battery replaced or recalibrated)", ", ".join(r.soh_resets), "INFERRED"))
            cand.append(("FAST_DEGRADATION", True, ev, None, None))
        if chem == "lead_acid" and pd.notna(r.lead_r_rise) and r.lead_r_rise >= T["lead_r_rise"]:
            cand.append(("LEAD_ACID_AGEING", False, [
                ("Voltage-sag slope, last vs first quarter", f"+{100*r.lead_r_rise:.0f}%", "INFERRED")], None, None))
        if st == "solar_hybrid":
            if (r.grid_cycling_share or 0) >= T["grid_cycling_share"]:
                cand.append(("GRID_CYCLING", False, [
                    ("Night readings charging from grid", f"{100*r.night_grid_charge_share:.0f}%", "CALCULATED"),
                    ("Night readings discharging with grid present", f"{100*r.night_grid_discharge_share:.0f}%", "CALCULATED"),
                    ("Recorded charger priority", f"{m.charger_priority if isinstance(m.charger_priority, str) else 'not recorded'}", "OBSERVED")], None, None))
            rec_util = m.output_priority == "utility_first"
            if rec_util and (r.night_grid_discharge_share or 0) < 0.5:
                cand.append(("UTILITY_FIRST", False, [("Recorded output priority", "utility_first", "OBSERVED")], None, None))
            if (rec_util and (r.night_grid_discharge_share or 0) >= 0.5) or not isinstance(m.output_priority, str):
                why = ("recorded utility_first, but the battery runs the house at night with grid present "
                       f"({100*(r.night_grid_discharge_share or 0):.0f}% of night readings)") if rec_util else "output and charger priority were never recorded"
                cand.append(("SETTINGS_RECORD", False, [("Installation record", why, "OBSERVED")], None, None))
        if pd.notna(r.temp_p95_c) and r.temp_p95_c > T["temp_p95_c"]:
            cand.append(("HIGH_TEMPERATURE", False, [("95th percentile battery temperature", f"{r.temp_p95_c:.1f} °C", "CALCULATED")], d.temp_max > T["temp_p95_c"], None))
        if t.band == "Low":
            cand.append(("TELEMETRY_GAP", True, [("Longest silence", f"{t.longest_gap_h:.0f} h", "OBSERVED"),
                                                  ("Telemetry Trust Index", f"{t.tti:.0f} ({t.band})", "CALCULATED")],
                         d["cov"] < 0.5, None))
        for code, confirmed, ev, pmask, selfraised in cand:
            title, cat, sev, owner, tech, conf, action, script, isnot = RULES[code]
            reason = "Unit-raised fault code or direct measurement." if confirmed else "Derived indicator, not a direct reading."
            basis = "confirmed" if confirmed else "suspected"
            if t.band == "Low" and code != "TELEMETRY_GAP":
                if confirmed and selfraised is not None and selfraised >= TRUST["selfraised_multiplier"]:
                    reason = f"Telemetry trust is Low ({t.tti:.0f}), but the unit raised this code {selfraised:.0f}x the alert threshold, so it stays confirmed."
                elif confirmed and code == "SOLAR_NOT_PRODUCING" and t.coverage >= 0.95:
                    reason = f"Telemetry trust is Low ({t.tti:.0f}, one long gap), but {100*t.coverage:.1f}% of the year was reported and output was near zero throughout, so it stays confirmed."
                else:
                    basis = "suspected"; reason = f"Downgraded: telemetry trust is Low ({t.tti:.0f})."
                conf = "Medium" if conf == "High" else "Low"
            elif t.band == "Medium" and conf == "High":
                conf = "Medium"; reason += f" Trust is Medium ({t.tti:.0f})."
            # persistence: days on which the signal appears; for year-level aggregates, the reporting days
            pdays, f0, f1 = _persist(d, pmask if pmask is not None else d["cov"].ge(0.5))
            out.append({"alert_id": f"{did}-{code}", "device_id": did, "area": m.area, "family": FAMILY[st], "code": code,
                        "title": title, "category": cat, "severity": sev, "status_basis": basis, "confidence": conf,
                        "confidence_reason": reason, "evidence": [{"label": a, "value": b, "kind": c} for a, b, c in ev],
                        "first_seen": f0, "last_seen": f1, "persistence_days": pdays,
                        "recommended_action": action, "owner": owner, "technician_visit": tech, "call_script": script,
                        "what_it_is_not": isnot})
    a = pd.DataFrame(out)
    a["_conf"] = a.status_basis.eq("confirmed").astype(int)
    a = a.sort_values(["severity", "_conf", "persistence_days"], ascending=False).drop(columns="_conf").reset_index(drop=True)
    return a
