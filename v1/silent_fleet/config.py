"""All tunable numbers in one place. Every value says where it came from.

Tags: OBSERVED (in the data), EXTERNAL (published source), ASSUMED (our choice, flagged on slides).
"""

FLEET = {
    "window_start": "2025-05-01 00:00:00",
    "window_end": "2026-04-30 23:55:00",
    "slots_per_year": 105_120,          # 365 days x 288 five-minute readings
    "interval_h": 5 / 60,
}

VALIDATION = {
    # Sensor sentinels seen in the raw export (SoC 255 %, temperature -40 C). ASSUMED invalid.
    "soc_valid": (0.0, 100.0),
    "temp_valid_c": (-10.0, 80.0),
    "grid_outage_v": 150.0,             # ASSUMED: mains below 150 V while the unit reports = supply interruption
}

TRUST = {
    # Telemetry Trust Index (TTI), 0-100. Formula in features.trust_index().
    "gap_full_penalty_h": 168.0,        # ASSUMED: a one-week silence halves continuity
    "clock_or_conflict_factor": 0.9,    # ASSUMED: any clock reset / conflicting duplicate
    "high": 95.0, "medium": 85.0,       # bands; below medium = Low
}

HEALTH = {  # ASSUMED engineering thresholds, kept deliberately conservative
    "overload_e01_min": 100,            # E01 readings / year to call it a pattern (approx. 8 h)
    "overload_p99_ratio": 1.0,          # p99 load above nameplate W
    "solar_dead_ratio": 0.2,            # yield < 20 % of fleet median
    "curtail_midday_full": 0.8,         # battery full 11:00-14:00 on > 80 % of days
    "curtail_yield_ratio": 0.6,
    "soh_drop_pts_per_yr": 5.0,
    "e03_min": 50,                      # low-battery shutdown readings / year
    "e04_min": 100,                     # cell-imbalance fault readings / year
    "temp_p95_c": 35.0,
    "lead_r_rise": 0.30,                # +30 % internal-resistance proxy, first vs last quarter
    "night_grid_charge_share": 0.03,
}

TARIFF = {  # Karnataka / BESCOM domestic, FY 2026-27. EXTERNAL.
    "energy_rs_per_kwh": 5.80,          # KERC MYT order 27-Mar-2025 (Rs 5.80 for FY26 and FY27)
    "surcharge_rs_per_kwh": 0.35,       # KERC MYT order: 35 paise in FY27
    "fixed_rs_per_kw_month": 150.0,     # Rs 145/kW FY26 + Rs 5 in FY27
    "solar_fixed_rebate_rs_per_kw": 25.0,  # domestic with rooftop solar, up to 10 kW
    "export_rs_per_kwh_no_subsidy": 3.86,  # KERC DSPV order effective 25-Aug-2026 (srtpv.bescom.org)
    "export_rs_per_kwh_subsidy": [(2, 2.30), (3, 2.48), (999, 2.93)],  # same order, PM Surya Ghar bands
    "gruha_jyothi_cap_units": 200,      # Karnataka Gruha Jyothi: zero bill up to entitlement; >200 = full bill
    "excluded": "Electricity tax and the FY24-25 true-up (56 p/unit on past use) are excluded: savings are conservative.",
}

SUBSIDY = {  # PM Surya Ghar central financial assistance. EXTERNAL.
    "per_kw_first2": 30_000, "per_kw_third": 18_000, "cap": 78_000,
    "applies_to": "grid-connected rooftop solar (grid-tie) for domestic consumers; eligibility not verified per customer",
}

ADVISOR = {
    "inverter_efficiency": 0.90,        # ASSUMED battery-to-AC efficiency for backup hours
    "inverter_headroom": 1.20,          # ASSUMED: size inverter at 1.2 x critical load
    "daytime_load_share_default": 0.45, # ASSUMED when no telemetry; measured value used where available
    "horizon_years": (5, 10),
    "tariff_escalation": 0.0,           # ASSUMED flat tariff (conservative for solar)
    "max_payback_months": 84,
    "max_shutdown_share": 0.05,         # ASSUMED: if >5 % of real cuts ended in E03, the existing battery does not 'cover' cuts           # ASSUMED: only recommend a savings purchase that pays back within 7 years
}
