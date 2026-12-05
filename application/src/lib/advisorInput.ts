/**
 * Building advisor inputs (pure). Maps a fleet device to an AdvisorInput and provides the
 * appliance picker presets. No financial or engineering calculation happens here; the engine
 * (src/engine) does all of it.
 */
import type { AdvisorInput, Appliance, Device } from "@/contracts/contract";
import { areaNeedMinutes } from "@/engine";

/** Typical nameplate ratings used only as editable starting points (SCENARIO). */
export const APPLIANCE_PRESETS: Omit<Appliance, "qty" | "must_run">[] = [
  { id: "fan", name: "Ceiling fan", watts: 75 },
  { id: "light", name: "LED light", watts: 10 },
  { id: "router", name: "Wi-Fi router", watts: 15 },
  { id: "tv", name: "Television", watts: 100 },
  { id: "fridge", name: "Refrigerator", watts: 150 },
  { id: "laptop", name: "Laptop", watts: 65 },
  { id: "mixer", name: "Mixer grinder", watts: 500 },
  { id: "pump", name: "Water pump", watts: 750 },
  { id: "washer", name: "Washing machine", watts: 500 },
  { id: "microwave", name: "Microwave", watts: 1200 },
  { id: "geyser", name: "Water heater", watts: 2000 },
  { id: "ac", name: "1.5-ton air conditioner", watts: 1500 },
];

export const DEFAULT_APPLIANCES: Appliance[] = APPLIANCE_PRESETS.map((p) => ({
  ...p,
  qty: ({ fan: 3, light: 6, router: 1, tv: 1, fridge: 1 } as Record<string, number>)[p.id] ?? 0,
  must_run: ["fan", "light", "router", "tv", "fridge"].includes(p.id),
}));

export function mustRunWatts(apps: Appliance[]): number {
  return apps.filter((a) => a.must_run).reduce((s, a) => s + a.watts * a.qty, 0);
}

export function allWatts(apps: Appliance[]): number {
  return apps.reduce((s, a) => s + a.watts * a.qty, 0);
}

export function needFor(area: string, minutes: Record<string, Record<string, number>>): number {
  const d = minutes[area];
  return d ? areaNeedMinutes(d, 0.9) : 60;
}

export function walkInInput(area: string, minutes: Record<string, Record<string, number>>): AdvisorInput {
  return {
    customer_type: "new",
    area,
    appliances: DEFAULT_APPLIANCES.map((a) => ({ ...a })),
    critical_load_w: mustRunWatts(DEFAULT_APPLIANCES),
    backup_minutes_needed: needFor(area, minutes),
    monthly_units: 180,
    sanctioned_kw: 3,
    gj_entitlement: 0,
    roof_kwp: 2,
    budget_rs: 50000,
    subsidy_confirmed: false,
    install_quote_rs: null,
    existing: null,
    measured: null,
  };
}

const n = (x: number | null | undefined) => (typeof x === "number" && Number.isFinite(x) ? x : null);

/**
 * An existing connected customer. Equipment and behaviour are OBSERVED/CALCULATED from telemetry.
 * Bill units are a SCENARIO starting point: the backed-up circuits' monthly use (minus their own
 * measured solar for hybrids), which is a floor for the real bill. The salesperson replaces it.
 */
export function deviceInput(d: Device, minutes: Record<string, Record<string, number>>): AdvisorInput {
  const f = d.fingerprint;
  const circuit = f.annual_load_kwh !== null ? f.annual_load_kwh / 12 : null;
  const pvMonth = f.pv_kwh_yr !== null ? f.pv_kwh_yr / 12 : null;
  const units = circuit !== null ? Math.max(0, Math.round(circuit - (d.system_type === "solar_hybrid" && pvMonth ? pvMonth : 0))) : 150;
  const peak = n(f.load_p99_w);
  /* Default must-run = what this home actually ran while the grid was down (90th percentile),
   * not its whole-year peak: a backup sized to the yearly peak is a sale, not a need. */
  const cutLoad = n(f.outage_load_p90_w);
  const basis = cutLoad ?? peak;
  /* no load metering (grid-tie units): start from the same must-run list a walk-in gets */
  const apps = basis === null ? DEFAULT_APPLIANCES.map((a) => ({ ...a })) : [];
  const crit = basis !== null ? Math.round(Math.min(basis, d.rated_w || basis) / 10) * 10 : mustRunWatts(apps);
  return {
    customer_type: "existing",
    area: d.area,
    appliances: apps,
    critical_load_w: Math.max(1, crit),
    backup_minutes_needed: needFor(d.area, minutes),
    monthly_units: units,
    sanctioned_kw: 4,
    gj_entitlement: 0,
    roof_kwp: d.system_type === "home_ups" ? 2 : 1,
    budget_rs: 60000,
    subsidy_confirmed: false,
    install_quote_rs: null,
    existing: {
      sku: d.sku, system_type: d.system_type, rated_w: d.rated_w, system_voltage_v: d.system_voltage_v,
      battery_chemistry: d.battery_chemistry, battery_capacity_ah: d.battery_capacity_ah,
      battery_age_years: n(d.battery_age_years), soh_pct: n(f.soh_last), pv_capacity_wp: d.pv_capacity_wp || 0,
      max_pv_wp: n(d.max_pv_wp), charger_priority: d.charger_priority ?? null,
    },
    measured: {
      device_id: d.device_id,
      circuit_kwh_month: circuit !== null ? Math.round(circuit * 10) / 10 : null,
      daytime_load_share: n(f.daytime_load_share),
      peak_load_w: peak,
      outage_shutdown_share: n(f.outage_shutdown_share),
      soc_at_outage_median: n(f.soc_at_outage_median),
      soc_at_outage_p10: n(f.soc_at_outage_p10),
      pv_kwh_month: pvMonth !== null ? Math.round(pvMonth) : null,
      solar_fault: (d.open_alert_codes ?? []).includes("SOLAR_NOT_PRODUCING"),
    },
  };
}
