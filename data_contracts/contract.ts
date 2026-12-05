/**
 * Suryavolt Intelligence — canonical data contract, version 2.0.
 *
 * Single source of truth for every file the Python pipeline exports into the data bundle
 * (application/public/data/) and for the advisor engine's input/output.
 * JSON Schemas for the bundle live beside this file (*.schema.json) and are checked by pytest.
 *
 * Evidence categories (used everywhere a number is shown):
 *   OBSERVED   — read directly from telemetry or the device list
 *   CALCULATED — derived arithmetically from observed data
 *   INFERRED   — an interpretation or model output (rules, anomaly score, archetype)
 *   ASSUMED    — a documented assumption we chose (thresholds, efficiencies, lifetimes)
 *   SCENARIO   — typed in by a person for a what-if (bills, budgets, appliances)
 *   EXTERNAL   — a published source (tariff orders, subsidy rules), always with a citation
 */

export type Evidence = "OBSERVED" | "CALCULATED" | "INFERRED" | "ASSUMED" | "SCENARIO" | "EXTERNAL";
export type SystemType = "home_ups" | "solar_hybrid" | "grid_tie_solar";
export type Chemistry = "lead_acid" | "lfp" | "none";
export type Band = "High" | "Medium" | "Low";

/* ------------------------------------------------------------------ manifest.json */
export interface Manifest {
  contract_version: "2.0";
  pipeline_version: string;
  generated_at: string;                 // ISO timestamp
  window: { start: string; end: string };
  sources: { file: string; sha256: string; rows?: number }[];
  counts: { devices: number; fw1_devices: number; rows_raw: number; rows_clean: number; quarantined: number };
  quarantine: { rule: string; rows: number; action: string }[];   // every repair is recorded
  privacy: string[];                    // e.g. "no coordinates", "no raw telemetry"
}

/* ------------------------------------------------------------------ devices.json */
export interface Trust {
  tti: number; band: Band;
  coverage: number; validity: number; continuity: number; integrity: number;
  longest_gap_h: number; clock_rows: number; conflicting_duplicates: number; invalid_values: number;
  unknown_fault_codes: number;
  notes: string[];
}

export interface Fingerprint {   // annual household behaviour, formulas in indicators.json
  annual_load_kwh: number | null; load_mean_w: number | null; load_p99_w: number | null;
  load_p99_ratio: number | null; daytime_load_share: number | null; evening_peak_share: number | null;
  outage_hours_yr: number; outage_events_yr: number; outage_median_min: number; outage_p90_min: number;
  outage_load_median_w?: number | null; outage_load_p90_w?: number | null;   // load carried while the grid was down
  outage_shutdown_share: number | null;       // share of outages that ended in E03 (fault-reporting models)
  soc_at_outage_median: number | null; soc_at_outage_p10: number | null;
  mean_daily_dod_pct: number | null; deep_discharge_day_share: number | null;
  temp_p95_c: number | null;
  pv_kwh_yr: number | null; yield_kwh_per_kwp: number | null; performance_ratio: number | null;
  midday_full_share: number | null; night_grid_charge_share: number | null; grid_cycling_share: number | null;
  soh_first: number | null; soh_last: number | null; soh_slope_pts_per_yr: number | null;
  imbalance_p95_mv: number | null; lead_r_rise: number | null;
  overload_readings_total: number; overload_on_battery_readings: number;
  e01: number; e03: number; e04: number; e05: number; faults_reported: boolean;
}

export interface Device {
  device_id: string;                    // fleet identifier; no customer identity is attached
  area: string; area_type: string;
  system_type: SystemType; family: string;   // "Home UPS" | "Solar hybrid" | "Grid-tie solar"
  model: string; sku: string; rated_w: number; rated_va: number;
  system_voltage_v: number | null; battery_chemistry: Chemistry; battery_capacity_ah: number | null;
  bank_usable_kwh: number | null;       // CALCULATED from catalogue usable ratio
  pv_capacity_wp: number; max_pv_wp: number | null;
  output_priority: string | null; charger_priority: string | null;
  install_date: string; battery_install_date: string | null; battery_age_years: number | null;
  gateway_fw: string; fw_generation: 1 | 2; app_connected: boolean;
  trust: Trust;
  fingerprint: Fingerprint;
  archetype: { id: string; label: string; confidence: number } | null;   // INFERRED (clustering)
  anomaly: { days_flagged: number; top_days: string[]; score_p95: number } | null; // INFERRED
  open_alerts: number; open_alert_codes?: string[]; max_severity: 0 | 1 | 2 | 3;
  last_valid_observation: string;
}

/* ------------------------------------------------------------------ daily/<device_id>.json */
export interface DailyRow {
  d: string;              // YYYY-MM-DD
  cov: number;            // share of 288 slots reporting
  load_kwh: number | null; pv_kwh: number | null; pv_per_kwp: number | null; pv_expected_per_kwp: number | null;
  grid_kwh: number | null; export_kwh: number | null;
  soc_min: number | null; soc_mean: number | null; temp_max: number | null; temp_mean: number | null;
  vbat_min: number | null; soh: number | null; imb_p95: number | null;
  out_min: number; out_events: number;
  e01: number; e03: number; e04: number; e05: number;
  over_batt_min: number;  // minutes above rating while on battery
  anomaly: number | null; // 0..1 anomaly score (INFERRED)
}
export interface DailyFile { device_id: string; rows: DailyRow[] }

/* ------------------------------------------------------------------ alerts.json */
export interface EvidenceItem { label: string; value: string; kind: Evidence }
export interface Alert {
  alert_id: string;            // stable: <device>-<code>
  device_id: string; area: string; family: string;
  code: string;                // e.g. SOLAR_NOT_PRODUCING
  title: string;               // plain words
  category: "Battery" | "Overload" | "Solar" | "Configuration" | "Data quality" | "Backup";
  severity: 1 | 2 | 3;         // 3 = call this week, 2 = this month, 1 = next contact
  status_basis: "confirmed" | "suspected";   // suspected if derived-only or Low trust
  confidence: Band; confidence_reason: string;
  evidence: EvidenceItem[];
  first_seen: string | null; last_seen: string | null; persistence_days: number;
  recommended_action: string; owner: "Service" | "Sales" | "Service + Sales" | "Data ops";
  technician_visit: boolean;
  call_script: string;
  what_it_is_not: string;      // guard against over-claiming, e.g. "not proof the panels are broken"
}

/* ------------------------------------------------------------------ areas.json */
export interface AreaRecord {
  area: string; units: number; device_ids: string[];
  family_mix: Record<string, number>;
  observed: { outage_hours_yr: number; outage_median_min: number; outage_p90_min: number;
              outage_events_yr: number; stress_share: number; mismatch_share: number; evening_peak_share: number };
  adjusted: { outage_hours_yr: number; outage_hours_ci: [number, number];
              stress_share: number; mismatch_share: number };   // empirical-Bayes shrinkage toward fleet
  outage_by_hour: number[];      // 24 values, share of outage minutes starting in each hour
  archetype_mix: Record<string, number>;
  score: number; rank: number; rank_p10: number; rank_p90: number; top3_share: number;
  segment: string; what_to_sell: { sku: string; name: string; why: string }[];
  open_alerts: number;
  confidence: Band; warnings: string[];
}
export interface MarketModel {
  indicators: { key: keyof AreaRecord["adjusted"] | "evening_peak_share"; label: string; why: string; default_weight: number }[];
  method: string; sensitivity_runs: number;
}

/* ------------------------------------------------------------------ catalogue / tariffs / assumptions */
export interface Product {
  sku: string; category: "home_ups" | "solar_hybrid" | "grid_tie_solar" | "battery" | "solar_kit" | "service";
  product_name: string; rated_va: number; rated_w: number; system_voltage_v: number; wave_type: string | null;
  solar_input: boolean; max_pv_wp: number; smart_app: boolean; usable_kwh: number; price_inr: number; description: string;
  chemistry: Chemistry | null; residential: boolean;
}
export interface Tariff {
  energy_rs_per_kwh: number; surcharge_rs_per_kwh: number; fixed_rs_per_kw_month: number;
  solar_fixed_rebate_rs_per_kw: number; export_rs_per_kwh_no_subsidy: number;
  export_rs_per_kwh_subsidy: [number, number][]; gruha_jyothi_cap_units: number;
  subsidy: { per_kw_first2: number; per_kw_third: number; cap: number };
  sources: { item: string; source: string; url?: string; effective?: string }[];
  excluded: string[];
}
export interface Assumption { id: string; label: string; value: number | string; unit: string; kind: Evidence; source: string; used_in: string[] }

/* ------------------------------------------------------------------ advisor engine I/O */
export interface Appliance { id: string; name: string; watts: number; qty: number; must_run: boolean }
export interface ExistingSystem {
  sku: string; system_type: SystemType; rated_w: number; system_voltage_v: number | null;
  battery_chemistry: Chemistry; battery_capacity_ah: number | null; battery_age_years: number | null;
  soh_pct: number | null; pv_capacity_wp: number; max_pv_wp: number | null;
  charger_priority?: string | null;      // as recorded by the installer (hybrids only)
}
export interface Measured {            // only for existing connected customers (OBSERVED/CALCULATED)
  device_id: string; circuit_kwh_month: number | null; daytime_load_share: number | null;
  peak_load_w: number | null; outage_shutdown_share: number | null;
  soc_at_outage_median: number | null; soc_at_outage_p10: number | null; pv_kwh_month: number | null;
  solar_fault?: boolean | null;          // Fleet confirmed the panels are not producing (alert SOLAR_NOT_PRODUCING)
}
export interface AdvisorInput {
  customer_type: "existing" | "new";
  area: string;
  appliances: Appliance[];                    // SCENARIO
  critical_load_w: number;                    // SCENARIO (sum of must-run, editable)
  backup_minutes_needed: number;              // CALCULATED from area outages (editable -> SCENARIO)
  monthly_units: number; sanctioned_kw: number; gj_entitlement: number;   // SCENARIO (from bill)
  roof_kwp: number; budget_rs: number; subsidy_confirmed: boolean;       // SCENARIO
  install_quote_rs: number | null;            // SCENARIO; null = not quoted yet
  existing: ExistingSystem | null;
  measured: Measured | null;
}
export interface LineItem { sku: string; name: string; qty: number; unit_price: number }
export interface Check { label: string; ok: boolean; note: string }
export interface BreakdownRow { label: string; value: number; unit: string; kind: Evidence }
export type OptionKind = "nothing" | "fix" | "battery" | "inverter" | "solar" | "solar_expand" | "system";
export type Purpose = "none" | "savings" | "reliability" | "both";
export interface AdvisorOption {
  id: string; kind: OptionKind; title: string; summary: string;
  items: LineItem[]; compatibility: Check[];
  upfront: number; install_known: boolean;
  monthly_bill: number; monthly_change: number;          // negative = saves money
  purpose: Purpose;
  payback_months: number | null;                          // only for savings purchases that save money
  cost_5y: number; cost_10y: number; replacement_10y: number;
  extra_10y_vs_nothing: number;
  backup_hours: number | null; backup_hours_worst: number | null; outage_coverage: number | null;
  backup_minutes: number | null; backup_minutes_worst: number | null;   // from unrounded hours
  power_ok: boolean; backup_ok: boolean; budget_ok: boolean; meets_needs: boolean;
  needs_subsidy: boolean; review_flags: string[]; notes: string[]; breakdown: BreakdownRow[];
}
export interface AdvisorResult {
  engine_version: string;
  valid: boolean; errors: string[]; warnings: string[];
  base_bill: number;
  options: AdvisorOption[];
  shortlist: string[];            // at most 4 option ids, always includes "nothing"
  recommended_id: string | null;
  headline: string; reasons: string[];
}
