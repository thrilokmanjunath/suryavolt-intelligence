"""Every tunable number in one place, each with its provenance.

Kinds follow the contract: OBSERVED, CALCULATED, INFERRED, ASSUMED, SCENARIO, EXTERNAL.
The ASSUMPTIONS list is exported verbatim to the data bundle (assumptions.json).
"""
PIPELINE_VERSION = "2.0.0"

FLEET = {
    "window_start": "2025-05-01 00:00:00",
    "window_end": "2026-04-30 23:55:00",
    "slots_per_day": 288,
    "slots_per_year": 105_120,
    "interval_h": 5 / 60,
    "as_of": "2026-12-05",          # date used for battery age in the advisor
}

VALIDATION = {
    "soc_valid": (0.0, 100.0),
    "temp_valid_c": (-10.0, 80.0),
    "grid_outage_v": 150.0,
    "gap_merge_slots": 3,           # bridge <= 3 missing readings inside an outage
}

TRUST = {
    "gap_full_penalty_h": 168.0,
    "integrity_floor": 0.85,        # integrity = 1 - scale * (affected rows / slots), floored
    "integrity_scale": 10.0,
    "recovered_row_weight": 0.5,    # a re-anchored clock-reset row counts half
    "high": 95.0, "medium": 85.0,
    "selfraised_multiplier": 10,    # unit-raised codes > 10x threshold keep "confirmed" under Low trust
}

HEALTH = {
    "overload_e01_min": 100,
    "overload_batt_min_readings": 12,   # >= 1 hour of above-rating load on battery
    "solar_not_producing_pr": 0.2,      # performance ratio vs expected
    "solar_under_pr": 0.7,
    "curtail_midday_full": 0.8,
    "soh_drop_pts_per_yr": 5.0,
    "e03_min": 50,
    "e04_min": 100,
    "temp_p95_c": 35.0,
    "lead_r_rise": 0.30,
    "grid_cycling_share": 0.05,
    "low_trust_coverage_note": 0.98,
}

ADVISOR = {
    "inverter_efficiency": 0.90,
    "rte_lead_acid": 0.80,
    "rte_lfp": 0.92,
    "life_lead_acid_yr": 4,
    "life_lfp_yr": 10,
    "inverter_headroom": 1.2,
    "max_payback_months": 84,
    "max_shutdown_share": 0.05,
    "daytime_load_share_default": 0.45,
    "tariff_escalation": 0.0,
    "discount_rate_annual": 0.08,
    "backup_reserve_soc": 0.50,
}

ASSUMPTIONS = [
    {"id": "A01", "label": "Mains below this voltage while the unit reports = power cut", "value": 150, "unit": "V", "kind": "ASSUMED",
     "source": "Observed gap in the voltage distribution: no readings between 50 V and 150 V (independent review)", "used_in": ["outages", "advisor"]},
    {"id": "A02", "label": "Missing readings bridged inside an outage when both sides are below 150 V", "value": 3, "unit": "readings (15 min)", "kind": "ASSUMED",
     "source": "Short upload gaps split about 1% of events; a longer gap is treated as unknown, never as outage", "used_in": ["outages"]},
    {"id": "A03", "label": "Inverter battery-to-AC efficiency", "value": 0.90, "unit": "ratio", "kind": "ASSUMED", "source": "Typical pure-sine inverter efficiency; not in catalogue", "used_in": ["advisor backup hours"]},
    {"id": "A04", "label": "Round-trip efficiency, lead-acid", "value": 0.80, "unit": "ratio", "kind": "ASSUMED", "source": "Typical flooded lead-acid charge/discharge efficiency", "used_in": ["advisor solar-through-battery savings"]},
    {"id": "A05", "label": "Round-trip efficiency, LFP", "value": 0.92, "unit": "ratio", "kind": "ASSUMED", "source": "Typical LiFePO4 round-trip efficiency", "used_in": ["advisor solar-through-battery savings"]},
    {"id": "A06", "label": "Service life, lead-acid battery", "value": 4, "unit": "years", "kind": "ASSUMED", "source": "Planning assumption; replace when age reaches this", "used_in": ["advisor 10-year cost"]},
    {"id": "A07", "label": "Service life, LFP battery", "value": 10, "unit": "years", "kind": "ASSUMED", "source": "Planning assumption", "used_in": ["advisor 10-year cost"]},
    {"id": "A08", "label": "Inverter sized at this multiple of the must-run load", "value": 1.2, "unit": "x", "kind": "ASSUMED", "source": "Headroom for start-up surges", "used_in": ["advisor compatibility"]},
    {"id": "A09", "label": "A savings purchase is recommended only if it pays back within", "value": 84, "unit": "months", "kind": "ASSUMED", "source": "Honest-money rule", "used_in": ["advisor recommendation"]},
    {"id": "A10", "label": "Existing battery does not 'cover' outages if more cuts than this ended in low-battery shutdown", "value": 0.05, "unit": "share", "kind": "ASSUMED", "source": "Independent review finding on SV-0019", "used_in": ["advisor backup check"]},
    {"id": "A11", "label": "Daytime share of use when no telemetry exists", "value": 0.45, "unit": "share", "kind": "ASSUMED", "source": "Close to the fleet median of measured daytime share", "used_in": ["advisor walk-in"]},
    {"id": "A12", "label": "Tariff held flat for 10 years", "value": 0, "unit": "% per year", "kind": "ASSUMED", "source": "Conservative for solar", "used_in": ["advisor 10-year cost"]},
    {"id": "A13", "label": "Trust Index: a one-week silence halves continuity", "value": 168, "unit": "hours", "kind": "ASSUMED", "source": "Design choice", "used_in": ["trust"]},
    {"id": "A14", "label": "Trust Index integrity penalty per share of affected rows (re-anchored rows count half)", "value": 10, "unit": "x", "kind": "ASSUMED", "source": "Proportional to rows affected; floored at 0.85 (v1 used a flat x0.9)", "used_in": ["trust"]},
    {"id": "A15", "label": "Overload pattern: unit-raised E01 readings per year", "value": 100, "unit": "readings", "kind": "ASSUMED", "source": "About 8 hours a year", "used_in": ["alerts"]},
    {"id": "A16", "label": "Low-battery shutdown pattern: E03 readings per year", "value": 50, "unit": "readings", "kind": "ASSUMED", "source": "Design choice", "used_in": ["alerts"]},
    {"id": "A17", "label": "Cell-imbalance pattern: E04 readings per year", "value": 100, "unit": "readings", "kind": "ASSUMED", "source": "Design choice", "used_in": ["alerts"]},
    {"id": "A18", "label": "Fast LFP degradation: SOH loss per year", "value": 5, "unit": "points", "kind": "ASSUMED", "source": "Typical LFP loses ~1-3 points a year", "used_in": ["alerts"]},
    {"id": "A19", "label": "Battery runs hot: 95th percentile temperature above", "value": 35, "unit": "°C", "kind": "ASSUMED", "source": "Design choice", "used_in": ["alerts"]},
    {"id": "A20", "label": "Solar not producing: performance ratio below", "value": 0.2, "unit": "ratio", "kind": "ASSUMED", "source": "Of model-expected output", "used_in": ["alerts", "solar"]},
    {"id": "A21", "label": "Solar under-producing: performance ratio below", "value": 0.7, "unit": "ratio", "kind": "ASSUMED", "source": "Of model-expected output, when not explained by a full battery", "used_in": ["alerts", "solar"]},
    {"id": "A22", "label": "Grid cycling: share of night readings charging from grid, then discharging with grid present", "value": 0.05, "unit": "share", "kind": "ASSUMED", "source": "Design choice", "used_in": ["alerts"]},
    {"id": "A23", "label": "Lead-acid ageing proxy: rise in voltage-sag slope, first vs last quarter", "value": 0.30, "unit": "ratio", "kind": "ASSUMED", "source": "Estimate only; no BMS on lead-acid", "used_in": ["alerts"]},
    {"id": "A24", "label": "Area score weights (default)", "value": "outage 0.40 / stress 0.25 / mismatch 0.20 / evening 0.15", "unit": "weights", "kind": "ASSUMED", "source": "Stress-tested with 2,000 random weightings", "used_in": ["market"]},
]

TARIFF = {
    "energy_rs_per_kwh": 5.80,
    "surcharge_rs_per_kwh": 0.35,
    "fixed_rs_per_kw_month": 150.0,
    "solar_fixed_rebate_rs_per_kw": 25.0,
    "export_rs_per_kwh_no_subsidy": 3.86,
    "export_rs_per_kwh_subsidy": [[2, 2.30], [3, 2.48], [999, 2.93]],
    "gruha_jyothi_cap_units": 200,
    "subsidy": {"per_kw_first2": 30000, "per_kw_third": 18000, "cap": 78000},
    "sources": [
        {"item": "Energy charge Rs 5.80/kWh (FY26 and FY27), fixed Rs 145/kW FY26 + Rs 5 FY27, surcharge 35 p FY27, Rs 25/kW rooftop-solar fixed-charge rebate",
         "source": "KERC multi-year retail tariff order, 27 Mar 2025 (as reported by PTI/ThePrint, Deccan Herald)", "effective": "FY 2026-27"},
        {"item": "Export (net metering) Rs 3.86/kWh domestic 1-10 kW without subsidy; Rs 2.30 / 2.48 / 2.93 with PM Surya Ghar subsidy",
         "source": "KERC DSPV tariff order effective 25 Aug 2026", "url": "https://srtpv.bescom.org/document/KERC Tariff Order from 25.08.2026.pdf", "effective": "2026-08-25"},
        {"item": "Gruha Jyothi: zero bill up to entitlement; excess units paid while use <= 200; above 200 the whole bill is payable",
         "source": "Karnataka Gruha Jyothi scheme rules (Deccan Herald, Star of Mysore reporting)"},
        {"item": "PM Surya Ghar: Rs 30,000/kW for first 2 kW, Rs 18,000 for the 3rd kW, cap Rs 78,000",
         "source": "PM Surya Ghar Muft Bijli Yojana central financial assistance structure"},
    ],
    "excluded": ["Electricity tax (savings are conservative)",
                 "FY24-25 true-up of 56 paise/unit (charged on past consumption, not affected by a purchase today)"],
}

WEIGHTS = {"outage_hours_yr": 0.40, "stress_share": 0.25, "mismatch_share": 0.20, "evening_peak_share": 0.15}
