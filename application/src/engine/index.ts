/**
 * Suryavolt Intelligence — advisor engine (the only copy the product runs).
 *
 * Deterministic, pure, no I/O. Every number it returns is either read from the inputs
 * (SCENARIO / OBSERVED), from the catalogue / tariff / assumption register (EXTERNAL /
 * ASSUMED), or calculated here (CALCULATED).
 *
 * Parity contract: backend/advisor_ref.py is an independent Python implementation of
 * documentation/calculation_spec.md. tests/fixtures/advisor_golden.json holds 500+
 * scenarios produced by the Python reference; application/src/engine/parity.test.ts
 * fails if this engine disagrees beyond the tolerances defined there.
 */
import type {
  AdvisorInput, AdvisorOption, AdvisorResult, Assumption, BreakdownRow, Check, LineItem,
  OptionKind, Product, Purpose, Tariff, Chemistry,
} from "../contracts/contract";

export const ENGINE_VERSION = "2.1.0";

export interface EngineContext {
  catalogue: Product[];
  tariffs: Tariff;
  assumptions: Assumption[];
  areaOutageMinutes: Record<string, Record<string, number>>;
}

/* ----------------------------------------------------------------- numeric helpers */
const round0 = (x: number) => Math.round(x);
const round1 = (x: number) => Math.round(x * 10) / 10;
const round3 = (x: number) => Math.round(x * 1000) / 1000;
const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

export const REQUIRED_ASSUMPTIONS = [
  "inverter_efficiency", "rte_lead_acid", "rte_lfp", "life_lead_acid_years", "life_lfp_years",
  "inverter_headroom", "max_payback_months", "max_shutdown_share", "min_saving_share_10y",
  "daytime_load_share_default", "solar_yield_kwh_per_kwp", "lead_usable_per_kwh_nominal",
  "lfp_usable_per_kwh_nominal", "discount_rate_annual", "backup_reserve_soc",
] as const;
type AKey = (typeof REQUIRED_ASSUMPTIONS)[number];

function assumptionMap(list: Assumption[]): { a: Record<AKey, number>; missing: string[] } {
  const a = {} as Record<AKey, number>;
  const missing: string[] = [];
  for (const k of REQUIRED_ASSUMPTIONS) {
    const hit = list.find((x) => x.id === k);
    const v = hit ? Number(hit.value) : NaN;
    if (!Number.isFinite(v)) missing.push(k);
    else a[k] = v;
  }
  return { a, missing };
}

/** Optional assumption (absent = feature not offered). */
function optA(list: Assumption[], id: string): number | null {
  const hit = list.find((x) => x.id === id);
  const v = hit ? Number(hit.value) : NaN;
  return Number.isFinite(v) ? v : null;
}

/* ----------------------------------------------------------------- validation */
export function validate(inp: AdvisorInput, ctx: EngineContext): { errors: string[]; warnings: string[] } {
  const errors: string[] = [];
  const warnings: string[] = [];
  const rng = (v: unknown, lo: number, hi: number, label: string) => {
    if (!isNum(v)) errors.push(`${label} is missing.`);
    else if (v < lo || v > hi) errors.push(`${label} must be between ${lo} and ${hi}.`);
  };
  if (!inp || typeof inp !== "object") return { errors: ["No input."], warnings };
  if (inp.customer_type !== "existing" && inp.customer_type !== "new") errors.push("Choose existing or new customer.");
  if (!inp.area || !(inp.area in ctx.areaOutageMinutes)) errors.push("Choose an area we have outage data for.");
  rng(inp.monthly_units, 0, 10000, "Units on the bill");
  rng(inp.sanctioned_kw, 1, 50, "Sanctioned load (kW)");
  rng(inp.gj_entitlement, 0, 200, "Gruha Jyothi free units");
  rng(inp.roof_kwp, 0, 50, "Free roof (kWp)");
  rng(inp.budget_rs, 0, 10_000_000, "Budget");
  rng(inp.critical_load_w, 1, 50_000, "Must-run load (W)");
  rng(inp.backup_minutes_needed, 0, 1440, "Backup needed (minutes)");
  if (inp.install_quote_rs != null) rng(inp.install_quote_rs, 0, 1_000_000, "Installation quote");
  if (!Array.isArray(inp.appliances)) errors.push("Appliance list is missing.");
  else {
    for (const ap of inp.appliances) {
      if (!isNum(ap.watts) || ap.watts <= 0 || ap.watts > 20000) errors.push(`${ap.name || "An appliance"} needs a wattage between 1 and 20000.`);
      if (!isNum(ap.qty) || ap.qty < 0 || ap.qty > 50 || Math.floor(ap.qty) !== ap.qty) errors.push(`${ap.name || "An appliance"} needs a whole-number quantity from 0 to 50.`);
    }
    const mr = inp.appliances.filter((x) => x.must_run).reduce((s, x) => s + x.watts * x.qty, 0);
    if (inp.appliances.length && isNum(inp.critical_load_w) && Math.abs(mr - inp.critical_load_w) > 1)
      warnings.push(`Must-run load was edited to ${inp.critical_load_w} W; the ticked appliances add up to ${mr} W.`);
  }
  if (inp.customer_type === "existing") {
    const ex = inp.existing;
    if (!ex) errors.push("An existing customer needs their current system.");
    else {
      if (!ctx.catalogue.some((p) => p.sku === ex.sku)) errors.push(`Unknown product ${ex.sku}.`);
      rng(ex.rated_w, 100, 20000, "Current inverter rating (W)");
      if (ex.battery_chemistry !== "none") {
        rng(ex.system_voltage_v, 12, 48, "Battery voltage");
        rng(ex.battery_capacity_ah, 10, 1000, "Battery capacity (Ah)");
      }
      if (ex.soh_pct != null) rng(ex.soh_pct, 1, 100, "Battery health (%)");
      if (ex.battery_age_years != null) rng(ex.battery_age_years, 0, 30, "Battery age (years)");
      else if (ex.battery_chemistry !== "none") warnings.push("Battery age unknown: replacement timing assumes a new battery, which flatters 'Buy nothing'.");
    }
  } else if (inp.existing) warnings.push("A new customer's existing-system details are ignored.");
  const m = inp.measured;
  if (m) {
    if (m.daytime_load_share != null) rng(m.daytime_load_share, 0, 1, "Daytime share of use");
    if (m.outage_shutdown_share != null) rng(m.outage_shutdown_share, 0, 1, "Share of cuts ending in shutdown");
    if (m.soc_at_outage_median != null) rng(m.soc_at_outage_median, 0, 100, "Battery charge at outage start");
    if (m.soc_at_outage_p10 != null) rng(m.soc_at_outage_p10, 0, 100, "Battery charge at outage start (worst 10%)");
  }
  if (isNum(inp.gj_entitlement) && inp.gj_entitlement > 0 && isNum(inp.monthly_units) && inp.monthly_units > ctx.tariffs.gruha_jyothi_cap_units)
    warnings.push("Above 200 units the whole bill is payable under Gruha Jyothi.");
  const { missing } = assumptionMap(ctx.assumptions);
  if (missing.length) errors.push(`Assumption register incomplete: ${missing.join(", ")}.`);
  if (!ctx.catalogue.some((p) => p.sku === "PV-KIT-1KW")) errors.push("Catalogue has no solar kit.");
  return { errors, warnings };
}

/* ----------------------------------------------------------------- tariff */
export function monthlyBill(t: Tariff, units: number, kw: number, gj: number, solarKw = 0): number {
  const rate = t.energy_rs_per_kwh + t.surcharge_rs_per_kwh;
  const u = Math.max(0, units);
  if (gj > 0 && u <= t.gruha_jyothi_cap_units) return Math.max(0, u - gj) * rate;
  const fixed = t.fixed_rs_per_kw_month * kw;
  const rebate = t.solar_fixed_rebate_rs_per_kw * Math.min(solarKw, 10);
  return u * rate + Math.max(0, fixed - rebate);
}
export function exportRate(t: Tariff, kwp: number, subsidised: boolean): number {
  if (!subsidised) return t.export_rs_per_kwh_no_subsidy;
  for (const [upto, r] of t.export_rs_per_kwh_subsidy) if (kwp <= upto) return r;
  return t.export_rs_per_kwh_subsidy[t.export_rs_per_kwh_subsidy.length - 1][1];
}
export function pmSuryaGhar(t: Tariff, kwp: number): number {
  const s = t.subsidy.per_kw_first2 * Math.min(kwp, 2) + t.subsidy.per_kw_third * Math.max(0, Math.min(kwp, 3) - 2);
  return Math.min(s, t.subsidy.cap);
}

/* ----------------------------------------------------------------- energy physics */
/** Grid energy a no-export hybrid avoids per month: daytime use directly, plus evening use
 *  served from solar stored in the battery after round-trip losses. Daily-average model. */
export function hybridSelfUse(genMonth: number, loadMonth: number, dayShare: number, battKwh: number, rte: number): number {
  const g = genMonth / 30, l = loadMonth / 30;
  const direct = Math.min(g, l * dayShare);
  const surplus = g - direct;
  const stored = Math.min(surplus, battKwh, (l * (1 - dayShare)) / rte);
  return (direct + stored * rte) * 30;
}
export function outageCoverage(hours: number, dur: Record<string, number>): number {
  let tot = 0, ok = 0;
  for (const [m, c] of Object.entries(dur)) { tot += c; if (parseFloat(m) <= hours * 60) ok += c; }
  return tot ? ok / tot : 1;
}
export function areaNeedMinutes(dur: Record<string, number>, q = 0.9): number {
  const keys = Object.keys(dur).map(Number).sort((a, b) => a - b);
  const tot = keys.reduce((s, k) => s + dur[String(k)], 0);
  if (!tot) return 0;
  let cum = 0;
  for (const k of keys) { cum += dur[String(k)]; if (cum / tot >= q) return k; }
  return keys[keys.length - 1];
}

/* ----------------------------------------------------------------- equipment */
interface Bank { skus: string[]; price: number; usable: number; chem: Chemistry; voltage: number }
function bankConfigs(cat: Product[], voltage: number, chem: Chemistry): Bank[] {
  const out: Bank[] = [];
  for (const p of cat) {
    if (p.category !== "battery" || !p.system_voltage_v || p.chemistry !== chem) continue;
    if (chem === "lead_acid" && voltage % p.system_voltage_v === 0) {
      const n = Math.floor(voltage / p.system_voltage_v);
      out.push({ skus: Array(n).fill(p.sku), price: n * p.price_inr, usable: n * p.usable_kwh, chem, voltage });
    }
    if (chem === "lfp" && p.system_voltage_v === voltage) out.push({ skus: [p.sku], price: p.price_inr, usable: p.usable_kwh, chem, voltage });
  }
  return out.sort((x, y) => x.price - y.price || x.usable - y.usable);
}
/** Price of buying the customer's current bank again (closest catalogue equivalent, not smaller). */
function replacementPrice(cat: Product[], voltage: number, ah: number, chem: Chemistry, leadF: number, lfpF: number): number {
  const nominal = (voltage * ah) / 1000;
  const cands = bankConfigs(cat, voltage, chem);
  if (!cands.length) return 0;
  const f = (b: Bank) => (chem === "lead_acid" ? b.usable / leadF : b.usable / lfpF);
  const ok = cands.filter((b) => f(b) >= nominal - 1e-9);
  return (ok.length ? ok[0] : cands[cands.length - 1]).price;
}
/** Times (years from now) at which a bank of a given age must be replaced within the horizon. */
export function replacementTimes(ageYears: number, life: number, horizon: number): number[] {
  const t: number[] = [];
  let next = ageYears >= life ? 0 : life - ageYears;
  while (next < horizon) { t.push(next); next += life; }
  return t;
}

/* ----------------------------------------------------------------- engine */
export function evaluate(inp: AdvisorInput, ctx: EngineContext): AdvisorResult {
  const { errors, warnings } = validate(inp, ctx);
  const empty: AdvisorResult = { engine_version: ENGINE_VERSION, valid: false, errors, warnings, base_bill: 0, options: [],
    shortlist: [], recommended_id: null, headline: "Fix the highlighted inputs to see options.", reasons: [] };
  if (errors.length) return empty;

  const { a } = assumptionMap(ctx.assumptions);
  const T = ctx.tariffs, cat = ctx.catalogue;
  const bySku = Object.fromEntries(cat.map((p) => [p.sku, p])) as Record<string, Product>;
  const dur = ctx.areaOutageMinutes[inp.area];
  const need = inp.backup_minutes_needed;
  const crit = inp.critical_load_w;
  const units = inp.monthly_units, kw = inp.sanctioned_kw, gj = inp.gj_entitlement;
  const ex = inp.customer_type === "existing" ? inp.existing : null;
  const m = inp.customer_type === "existing" ? inp.measured : null;
  const install = inp.install_quote_rs;
  const Y = a.solar_yield_kwh_per_kwp, gpk = Y / 12;
  /* 10-year and 5-year costs are in today's money: bills discounted monthly, replacements at their year */
  const dr = a.discount_rate_annual;
  const im = Math.pow(1 + dr, 1 / 12) - 1;
  const annuity = (n: number) => (im > 0 ? (1 - Math.pow(1 + im, -n)) / im : n);
  const pvAt = (yr: number) => Math.pow(1 + dr, -yr);
  const AF120 = annuity(120), AF60 = annuity(60);
  const rteOf = (c: Chemistry) => (c === "lead_acid" ? a.rte_lead_acid : a.rte_lfp);
  const lifeOf = (c: Chemistry) => (c === "lead_acid" ? a.life_lead_acid_years : a.life_lfp_years);
  const usableOf = (v: number | null, ah: number | null, c: Chemistry, soh: number | null) =>
    !v || !ah || c === "none" ? 0 : ((v * ah) / 1000) * (c === "lead_acid" ? a.lead_usable_per_kwh_nominal : a.lfp_usable_per_kwh_nominal) * (soh ? soh / 100 : 1);

  const loadMonth = m && isNum(m.circuit_kwh_month) ? m.circuit_kwh_month : units;          // circuits on the inverter
  const dayShare = m && isNum(m.daytime_load_share) ? m.daytime_load_share : a.daytime_load_share_default;
  const peak = Math.max(crit, m && isNum(m.peak_load_w) ? m.peak_load_w : 0);
  const shut = m && isNum(m.outage_shutdown_share) ? m.outage_shutdown_share : 0;
  const socTyp = m && isNum(m.soc_at_outage_median) ? m.soc_at_outage_median / 100 : 1;
  const socWorst = m && isNum(m.soc_at_outage_p10) ? m.soc_at_outage_p10 / 100 : null;

  const exUsable = ex ? usableOf(ex.system_voltage_v, ex.battery_capacity_ah, ex.battery_chemistry, ex.soh_pct) : 0;
  const exPv = ex ? (ex.pv_capacity_wp || 0) / 1000 : 0;
  const isHy = !!ex && ex.system_type === "solar_hybrid";
  const isGt = !!ex && ex.system_type === "grid_tie_solar";
  const exRated = ex && !isGt ? ex.rated_w : 0;            // a grid-tie inverter switches off in a cut
  /* Fleet confirmed the panels are not producing: count the solar actually measured, never the rating */
  const solarFault = !!ex && !!m && m.solar_fault === true && exPv > 0 && ex.system_type !== "home_ups";
  const exGen = solarFault ? Math.max(0, m && isNum(m.pv_kwh_month) ? m.pv_kwh_month : 0) : exPv * gpk;
  const exRte = ex ? rteOf(ex.battery_chemistry) : 1;
  const exSelf = isHy ? hybridSelfUse(exGen, loadMonth, dayShare, exUsable, exRte) : 0;
  const gross = units + exSelf;      // the bill is AFTER existing solar: add it back once, never twice
  const baseBill = monthlyBill(T, units, kw, gj);

  const exRepl = ex && ex.battery_chemistry !== "none" && ex.system_voltage_v && ex.battery_capacity_ah
    ? { times: replacementTimes(ex.battery_age_years ?? 0, lifeOf(ex.battery_chemistry), 10),
        price: replacementPrice(cat, ex.system_voltage_v, ex.battery_capacity_ah, ex.battery_chemistry, a.lead_usable_per_kwh_nominal, a.lfp_usable_per_kwh_nominal) }
    : { times: [] as number[], price: 0 };

  const opts: AdvisorOption[] = [];
  let nothingCost10 = 0, nothingCost5 = 0;

  interface Spec {
    id: string; kind: OptionKind; title: string; summary: string; items: LineItem[]; checks: Check[];
    hardware: number; subsidy: number; newBill: number; ratedW: number; loadW: number;
    usable: number; socT: number; socW: number | null; socKind?: "OBSERVED" | "ASSUMED"; sameBattery: boolean;
    repl: { times: number[]; price: number }[]; purpose: Purpose; needsInstall: boolean;
    needsSubsidy: boolean; flags: string[]; notes: string[]; extra: BreakdownRow[];
  }
  const add = (s: Spec) => {
    const installCost = s.needsInstall && isNum(install) ? install : 0;
    const upfront = s.hardware - s.subsidy + installCost;
    const r10 = s.repl.reduce((acc, r) => acc + r.times.filter((t) => t < 10).length * r.price, 0);
    const pv10 = s.repl.reduce((acc, r) => acc + r.times.filter((t) => t < 10).reduce((q, t) => q + pvAt(t) * r.price, 0), 0);
    const pv5 = s.repl.reduce((acc, r) => acc + r.times.filter((t) => t < 5).reduce((q, t) => q + pvAt(t) * r.price, 0), 0);
    const cost10 = upfront + AF120 * s.newBill + pv10;
    const cost5 = upfront + AF60 * s.newBill + pv5;
    const hrs = s.ratedW ? (s.usable * a.inverter_efficiency * s.socT) / (crit / 1000) : 0;
    const hrsW = s.ratedW && s.socW !== null ? (s.usable * a.inverter_efficiency * s.socW) / (crit / 1000) : null;
    const change = s.newBill - baseBill;
    const required = need > 0;                       // a customer who needs no backup is judged on money only
    let backupOk = !required || (!!s.ratedW && hrs * 60 >= need);
    const notes = [...s.notes];
    if (required && s.sameBattery && shut > a.max_shutdown_share) {
      backupOk = false;
      notes.push(`${Math.round(shut * 100)}% of this home's measured cuts ended with the battery empty.`);
    }
    const powerOk = !required || (!!s.ratedW && s.ratedW >= s.loadW);
    const saving = -change;
    const payback = s.purpose === "savings" && saving > 0 && upfront > 0 ? round1(upfront / saving) : null;
    if (s.kind === "nothing") { nothingCost10 = cost10; nothingCost5 = cost5; }
    const breakdown: BreakdownRow[] = [
      { label: "Bill today", value: round0(baseBill), unit: "Rs/month", kind: "CALCULATED" },
      { label: "Bill with this option", value: round0(s.newBill), unit: "Rs/month", kind: "CALCULATED" },
      { label: "Hardware at catalogue price", value: round0(s.hardware), unit: "Rs", kind: "EXTERNAL" },
      ...(s.subsidy ? [{ label: "PM Surya Ghar subsidy", value: -round0(s.subsidy), unit: "Rs", kind: "EXTERNAL" as const }] : []),
      ...(s.needsInstall ? [{ label: isNum(install) ? "Installation quote" : "Installation (not quoted, excluded)", value: round0(installCost), unit: "Rs", kind: isNum(install) ? "SCENARIO" as const : "ASSUMED" as const }] : []),
      { label: "Battery replacements in 10 years (as paid)", value: round0(r10), unit: "Rs", kind: "ASSUMED" },
      { label: "Discount rate for 10-year cost (today's money)", value: round1(dr * 100), unit: "% a year", kind: "ASSUMED" },
      ...(s.ratedW ? [{ label: "Usable battery energy", value: round1(s.usable * 10) / 10, unit: "kWh", kind: "CALCULATED" as const },
        { label: "Charge at outage start (typical)", value: round0(s.socT * 100), unit: "%", kind: s.socKind ?? ((m && s.socT !== 1 ? "OBSERVED" : "ASSUMED") as "OBSERVED" | "ASSUMED") }] : []),
      ...s.extra,
    ];
    opts.push({
      id: s.id, kind: s.kind, title: s.title, summary: s.summary, items: s.items, compatibility: s.checks,
      upfront: round0(upfront), install_known: !s.needsInstall || isNum(install),
      monthly_bill: round0(s.newBill), monthly_change: round0(change), purpose: s.purpose, payback_months: payback,
      cost_5y: round0(cost5), cost_10y: round0(cost10), replacement_10y: round0(r10),
      extra_10y_vs_nothing: 0,
      backup_hours: s.ratedW ? round1(hrs) : null, backup_hours_worst: hrsW === null ? null : round1(hrsW),
      backup_minutes: s.ratedW ? round0(hrs * 60) : null, backup_minutes_worst: hrsW === null ? null : round0(hrsW * 60),
      outage_coverage: s.ratedW ? round3(outageCoverage(hrs, dur)) : null,
      power_ok: powerOk, backup_ok: backupOk, budget_ok: upfront <= inp.budget_rs, meets_needs: powerOk && backupOk,
      needs_subsidy: s.needsSubsidy, review_flags: s.flags, notes, breakdown,
    });
  };
  const item = (sku: string, qty = 1): LineItem => ({ sku, name: bySku[sku]?.product_name ?? sku, qty, unit_price: bySku[sku]?.price_inr ?? 0 });
  const group = (skus: string[]): LineItem[] => {
    const c: Record<string, number> = {};
    for (const s of skus) c[s] = (c[s] ?? 0) + 1;
    return Object.entries(c).map(([s, q]) => item(s, q));
  };
  const selfRow = (v: number): BreakdownRow => ({ label: "Solar used at home", value: round0(v), unit: "kWh/month", kind: "CALCULATED" });

  /* 1. Buy nothing */
  if (ex) {
    add({ id: "nothing", kind: "nothing", title: "Keep what you have", summary: "Your current system, as measured.",
      items: [], checks: [], hardware: 0, subsidy: 0, newBill: baseBill, ratedW: exRated, loadW: peak,
      usable: exUsable, socT: socTyp, socW: socWorst, sameBattery: true, repl: [exRepl], purpose: "none",
      needsInstall: false, needsSubsidy: false, flags: [],
      notes: ex.battery_chemistry === "lead_acid" ? ["Lead-acid health cannot be measured remotely; real backup may be shorter."] : [],
      extra: isHy ? [selfRow(exSelf)] : [] });
  } else {
    add({ id: "nothing", kind: "nothing", title: "Buy nothing", summary: "No backup; your bill stays as it is.",
      items: [], checks: [], hardware: 0, subsidy: 0, newBill: baseBill, ratedW: 0, loadW: crit, usable: 0, socT: 1,
      socW: null, sameBattery: false, repl: [], purpose: "none", needsInstall: false, needsSubsidy: false, flags: [], notes: [], extra: [] });
  }

  /* 1b. Fix: panels Fleet confirmed are not producing. Repair before selling any solar. */
  if (ex && solarFault && bySku["SVC-CONFIG"]) {
    const expGen = exPv * gpk;
    const extra: BreakdownRow[] = [
      { label: "Solar measured now", value: round0(exGen), unit: "kWh/month", kind: "OBSERVED" },
      { label: "Solar expected when working", value: round0(expGen), unit: "kWh/month", kind: "CALCULATED" }];
    let nb: number;
    if (isHy) {
      const self = hybridSelfUse(expGen, loadMonth, dayShare, exUsable, exRte);
      nb = monthlyBill(T, gross - self, kw, gj);
      extra.push(selfRow(self));
    } else {
      const restored = Math.max(0, expGen - exGen);
      const net = units - restored;
      const exportKwh = Math.max(0, -net);
      const credit = exportKwh * exportRate(T, exPv, false);
      nb = monthlyBill(T, Math.max(0, net), kw, gj) - credit;
      extra.push({ label: "Exported (credited)", value: round0(exportKwh), unit: "kWh/month", kind: "CALCULATED" });
    }
    add({ id: "fix-solar", kind: "fix", title: "Repair visit: get your panels producing again",
      summary: `Your ${exPv} kWp of panels made about ${round0(exGen)} kWh a month; working, they would make about ${round0(expGen)}.`,
      items: [item("SVC-CONFIG")],
      checks: [{ label: "Fleet alert: solar not producing", ok: true, note: "near-zero output across 12 months of telemetry" }],
      hardware: bySku["SVC-CONFIG"].price_inr, subsidy: 0, newBill: nb, ratedW: exRated, loadW: peak,
      usable: exUsable, socT: socTyp, socW: socWorst, sameBattery: true, repl: [exRepl], purpose: "savings",
      needsInstall: false, needsSubsidy: false, flags: ["Price covers the diagnostic visit; any parts are quoted on site"],
      notes: ["Fix this before buying more solar: any solar purchase depends on it."], extra });
  }

  /* 2. Fix: take heavy appliances off the backup circuit */
  if (ex && !isGt && peak > ex.rated_w && ex.rated_w >= crit && bySku["SVC-CONFIG"]) {
    add({ id: "fix-loads", kind: "fix", title: "Move heavy appliances off backup",
      summary: `Peak use ${round0(peak)} W is above the ${round0(ex.rated_w)} W rating; your must-run load fits.`,
      items: [item("SVC-CONFIG")], checks: [{ label: "Must-run load fits the inverter", ok: true, note: `${round0(crit)} W of ${round0(ex.rated_w)} W` }],
      hardware: bySku["SVC-CONFIG"].price_inr, subsidy: 0, newBill: baseBill, ratedW: ex.rated_w, loadW: crit,
      usable: exUsable, socT: socTyp, socW: socWorst, sameBattery: true, repl: [exRepl], purpose: "reliability",
      needsInstall: false, needsSubsidy: false, flags: [],
      notes: isHy ? ["Moving daytime appliances off the inverter can reduce how much solar the home uses."] : [], extra: [] });
  }

  /* 2b. Settings: the battery is nearly empty when cuts start because it runs the house every
   *     evening (solar-first). A backup reserve stops it at a set charge and keeps that for cuts.
   *     The reserve is a technician's setting (ASSUMED), not a peer measurement. Peer hybrids that
   *     only let the grid charge, without a reserve, still start cuts nearly empty (shown for context). */
  const reserve = a.backup_reserve_soc;
  const topT = optA(ctx.assumptions, "hybrid_topup_soc_median");
  const exHrs = ex ? (exUsable * a.inverter_efficiency * socTyp) / (crit / 1000) : 0;
  const reserveFix = !!ex && isHy && !!m && reserve > socTyp && exHrs * 60 < need && !!bySku["SVC-CONFIG"];
  if (ex && reserveFix) {
    const alsoLoads = peak > ex.rated_w && ex.rated_w >= crit;
    const self = hybridSelfUse(exGen, loadMonth, dayShare, exUsable * (1 - reserve), exRte);
    add({ id: alsoLoads ? "fix-settings-loads" : "fix-settings", kind: "fix",
      title: alsoLoads ? "Settings visit: keep a backup reserve and move heavy appliances off backup" : "Settings visit: keep a backup reserve",
      summary: `Your battery holds about ${round0(socTyp * 100)}% when cuts start because it runs the house every evening. A ${round0(reserve * 100)}% backup reserve keeps that much for cuts.`,
      items: [item("SVC-CONFIG")],
      checks: [{ label: "Backup reserve set on the inverter", ok: true, note: `${round0(reserve * 100)}%; technician confirms the model supports it` },
               ...(alsoLoads ? [{ label: "Must-run load fits the inverter", ok: true, note: `${round0(crit)} W of ${round0(ex.rated_w)} W` }] : [])],
      hardware: bySku["SVC-CONFIG"].price_inr, subsidy: 0, newBill: monthlyBill(T, gross - self, kw, gj), ratedW: ex.rated_w,
      loadW: alsoLoads ? crit : peak, usable: exUsable, socT: reserve, socW: null, socKind: "ASSUMED", sameBattery: false,
      repl: [exRepl], purpose: "reliability", needsInstall: false, needsSubsidy: false,
      flags: ["Technician to confirm the inverter supports a backup reserve and set it on site"],
      notes: ["The battery covers less of the evening, so the bill may rise slightly.",
              "Assumes cuts are not back to back: a second cut before the grid recharges the battery starts lower."],
      extra: [selfRow(self), ...(topT !== null ? [{ label: "Charge at cut start, homes that let the grid charge but keep no reserve", value: round0(topT), unit: "%", kind: "OBSERVED" as const }] : [])] });
  }

  /* 3. Battery: replace (lead-acid) or add a module (LFP) on the existing inverter */
  if (ex && ex.battery_chemistry !== "none" && ex.system_voltage_v) {
    for (const b of bankConfigs(cat, ex.system_voltage_v, ex.battery_chemistry)) {
      const lfp = ex.battery_chemistry === "lfp";
      const usable = lfp ? exUsable + b.usable : b.usable;
      if (!lfp && usable <= exUsable + 1e-9) continue;
      /* a battery that is nearly empty when cuts start gets the backup reserve set at the same visit */
      const rs = reserveFix;
      const mv = peak > ex.rated_w && ex.rated_w >= crit;      // heavy appliances moved off backup at the same visit
      const visit = rs || mv;
      const self = isHy ? hybridSelfUse(exGen, loadMonth, dayShare, rs ? usable * (1 - reserve) : usable, exRte) : 0;
      const nb = isHy ? monthlyBill(T, gross - self, kw, gj) : baseBill;
      const repl = lfp ? [exRepl, { times: replacementTimes(0, lifeOf("lfp"), 10), price: b.price }]
                       : [{ times: replacementTimes(0, lifeOf("lead_acid"), 10), price: b.price }];
      add({ id: `battery-${b.skus[0]}-${b.skus.length}`, kind: "battery",
        title: (lfp ? `Add a ${b.usable.toFixed(2)} kWh battery module` : `Replace battery with ${b.skus.length} x ${bySku[b.skus[0]].product_name}`)
          + (rs && mv ? ", keep a backup reserve and move heavy appliances off backup" : rs ? " and keep a backup reserve" : mv ? " and move heavy appliances off backup" : ""),
        summary: rs ? `More battery, with a ${round0(reserve * 100)}% reserve kept for cuts instead of running the house every evening.`
          : lfp ? "More backup and less wasted solar." : "More backup on your current inverter.",
        items: group(visit ? [...b.skus, "SVC-CONFIG"] : b.skus),
        checks: [{ label: "Battery voltage matches inverter", ok: true, note: `${ex.system_voltage_v} V` },
                 { label: "Same battery chemistry", ok: true, note: lfp ? "LFP with BMS" : "Lead-acid" },
                 ...(rs ? [{ label: "Backup reserve set on the inverter", ok: true, note: `${round0(reserve * 100)}%; set during installation` }] : []),
                 ...(mv ? [{ label: "Must-run load fits the inverter", ok: true, note: `${round0(crit)} W of ${round0(ex.rated_w)} W` }] : [])],
        hardware: b.price + (visit && bySku["SVC-CONFIG"] ? bySku["SVC-CONFIG"].price_inr : 0), subsidy: 0, newBill: nb, ratedW: ex.rated_w,
        loadW: mv && bySku["SVC-CONFIG"] ? crit : peak, usable,
        socT: rs ? reserve : socTyp, socW: rs ? null : socWorst, socKind: rs ? "ASSUMED" : undefined,
        sameBattery: false, repl, purpose: isHy && nb < baseBill ? "both" : "reliability", needsInstall: true, needsSubsidy: false,
        flags: [...(lfp ? ["Technician to confirm the new module pairs with the existing BMS"] : []),
                ...(rs ? ["Technician sets the backup reserve during installation"] : [])],
        notes: rs ? ["Assumes cuts are not back to back: a second cut before the grid recharges the battery starts lower."] : [],
        extra: isHy ? [selfRow(self)] : [] });
    }
  }

  /* 4. Inverter upgrade when the must-run load itself is too big */
  const invFam = isHy ? "solar_hybrid" : "home_ups";
  if (ex && ex.system_type !== "grid_tie_solar" && ex.rated_w < a.inverter_headroom * crit) {
    const inv = cat.filter((p) => p.category === invFam && p.residential && p.rated_w > ex.rated_w && p.rated_w >= a.inverter_headroom * crit
      && (!isHy || p.max_pv_wp >= (ex.pv_capacity_wp || 0))).sort((x, y) => x.price_inr - y.price_inr)[0];
    if (inv) {
      let price = inv.price_inr, usable = exUsable, skus = [inv.sku], repl = [exRepl];
      const notes: string[] = [];
      if (inv.system_voltage_v !== ex.system_voltage_v && ex.battery_chemistry !== "none") {
        const bcs = bankConfigs(cat, inv.system_voltage_v, ex.battery_chemistry);
        const b = bcs.find((x) => (x.usable * a.inverter_efficiency) / (crit / 1000) * 60 >= need) ?? bcs[bcs.length - 1];
        if (b) { price += b.price; usable = b.usable; skus = skus.concat(b.skus); repl = [{ times: replacementTimes(0, lifeOf(ex.battery_chemistry), 10), price: b.price }];
          notes.push(`Battery voltage changes from ${ex.system_voltage_v} V to ${inv.system_voltage_v} V, so the battery is replaced too.`); }
      }
      const self = isHy ? hybridSelfUse(exGen, loadMonth, dayShare, usable, exRte) : 0;
      add({ id: `inverter-${inv.sku}`, kind: "inverter", title: `Upgrade to ${inv.product_name}`,
        summary: "Carries your must-run load with headroom.", items: group(skus),
        checks: [{ label: `Rating covers must-run x ${a.inverter_headroom}`, ok: true, note: `${inv.rated_w} W >= ${round0(a.inverter_headroom * crit)} W` }],
        hardware: price, subsidy: 0, newBill: isHy ? monthlyBill(T, gross - self, kw, gj) : baseBill, ratedW: inv.rated_w, loadW: crit,
        usable, socT: socTyp, socW: socWorst, sameBattery: usable === exUsable, repl, purpose: "reliability", needsInstall: true,
        needsSubsidy: false, flags: [], notes, extra: [] });
    }
  }

  /* 5. Right-size an oversized UPS (bought too big for the home) */
  if (ex && ex.system_type === "home_ups" && peak < 0.25 * ex.rated_w) {
    const exWave = bySku[ex.sku]?.wave_type ?? null;     // never downgrade a pure-sine home to modified sine
    const ups = cat.filter((p) => p.category === "home_ups" && p.residential && p.rated_w >= a.inverter_headroom * peak && p.rated_w < ex.rated_w
      && (exWave !== "pure_sine" || p.wave_type === "pure_sine"))
      .sort((x, y) => x.price_inr - y.price_inr)[0];
    if (ups) {
      const bcs = bankConfigs(cat, ups.system_voltage_v, "lead_acid");
      const b = bcs.find((x) => (x.usable * a.inverter_efficiency) / (crit / 1000) * 60 >= need) ?? bcs[bcs.length - 1];
      if (b) add({ id: `rightsize-${ups.sku}`, kind: "system", title: `Right-size to ${ups.product_name}`,
        summary: "A smaller unit and battery that still carry your peak use; cheaper battery replacements from now on.",
        items: group([ups.sku, ...b.skus]),
        checks: [{ label: "Rating covers measured peak with headroom", ok: true, note: `${ups.rated_w} W >= ${round0(a.inverter_headroom * peak)} W` }],
        hardware: ups.price_inr + b.price, subsidy: 0, newBill: baseBill, ratedW: ups.rated_w, loadW: peak, usable: b.usable,
        socT: socTyp, socW: socWorst, sameBattery: false, repl: [{ times: replacementTimes(0, lifeOf("lead_acid"), 10), price: b.price }],
        purpose: "savings", needsInstall: true, needsSubsidy: false, flags: ["Salesperson to confirm the customer accepts a smaller unit"],
        notes: ["Savings come from cheaper battery replacements, which depend on the assumed battery life."], extra: [] });
    }
  }

  /* 6. Backup systems: new customers, and grid-tie owners (their inverter has no battery) */
  if (!ex || isGt) {
    const ups = cat.filter((p) => p.category === "home_ups" && p.residential && p.rated_w >= a.inverter_headroom * crit)
      .sort((x, y) => x.price_inr - y.price_inr).slice(0, 2);
    for (const u of ups) {
      const bcs = bankConfigs(cat, u.system_voltage_v, "lead_acid");
      const b = bcs.find((x) => (x.usable * a.inverter_efficiency) / (crit / 1000) * 60 >= need) ?? bcs[bcs.length - 1];
      if (!b) continue;
      add({ id: `ups-${u.sku}`, kind: "system", title: `${u.product_name} with ${b.skus.length} x ${bySku[b.skus[0]].product_name}`,
        summary: "Backup for your must-run appliances.", items: group([u.sku, ...b.skus]),
        checks: [{ label: `Rating covers must-run x ${a.inverter_headroom}`, ok: true, note: `${u.rated_w} W >= ${round0(a.inverter_headroom * crit)} W` },
                 { label: "Battery voltage matches inverter", ok: true, note: `${u.system_voltage_v} V` },
                 { label: "Pure sine wave output", ok: u.wave_type === "pure_sine", note: u.wave_type === "pure_sine" ? "Safe for electronics" : "Modified sine: fans may hum; avoid for sensitive electronics" }],
        hardware: u.price_inr + b.price, subsidy: 0, newBill: baseBill, ratedW: u.rated_w, loadW: crit, usable: b.usable,
        socT: 1, socW: null, sameBattery: false, repl: [{ times: replacementTimes(0, lifeOf("lead_acid"), 10), price: b.price }],
        purpose: "reliability", needsInstall: true, needsSubsidy: false, flags: [], notes: ["Assumes the battery is full when a cut starts."], extra: [] });
    }
  }

  /* 7. Hybrid system (UPS owners and new customers) */
  if (!ex || ex.system_type === "home_ups") {
    const hy = cat.filter((p) => p.category === "solar_hybrid" && p.residential && p.max_pv_wp >= 1000
      && p.rated_w >= a.inverter_headroom * Math.max(crit, ex ? peak : crit))
      .sort((x, y) => x.price_inr - y.price_inr)[0];
    if (hy) {
      const b = bankConfigs(cat, hy.system_voltage_v, "lfp")[0];
      const kwp = Math.floor(Math.min(inp.roof_kwp, hy.max_pv_wp / 1000));
      if (b && kwp >= 1) {
        const self = hybridSelfUse(kwp * gpk, loadMonth, dayShare, b.usable, a.rte_lfp);
        add({ id: `hybrid-${hy.sku}-${kwp}`, kind: "system", title: `${hy.product_name} + ${kwp} kWp solar + LFP battery`,
          summary: "Solar and backup in one system. It cannot export, so savings are limited to what the home uses.",
          items: group([hy.sku, b.skus[0], ...Array(kwp).fill("PV-KIT-1KW")]),
          checks: [{ label: "Panels within inverter PV limit", ok: true, note: `${kwp * 1000} Wp <= ${hy.max_pv_wp} Wp` },
                   { label: "Battery voltage matches inverter", ok: true, note: `${hy.system_voltage_v} V` }],
          hardware: hy.price_inr + b.price + kwp * bySku["PV-KIT-1KW"].price_inr, subsidy: 0,
          newBill: monthlyBill(T, gross - self, kw, gj), ratedW: hy.rated_w, loadW: ex ? peak : crit, usable: b.usable, socT: 1, socW: null,
          sameBattery: false, repl: [{ times: replacementTimes(0, lifeOf("lfp"), 10), price: b.price }], purpose: "both",
          needsInstall: true, needsSubsidy: false, flags: [], notes: ["Assumes the battery is full when a cut starts."],
          extra: [selfRow(self), { label: "Solar generated", value: round0(kwp * gpk), unit: "kWh/month", kind: "CALCULATED" }] });
      }
    }
  }

  /* 8. Grid-tie rooftop solar (bill savings, no backup) */
  const pvPrice = bySku["PV-KIT-1KW"].price_inr;
  for (let k = 1; !solarFault && k <= Math.floor(Math.min(inp.roof_kwp, kw, 5)); k++) {
    const inv = cat.filter((p) => p.category === "grid_tie_solar" && p.max_pv_wp >= k * 1000).sort((x, y) => x.price_inr - y.price_inr)[0];
    if (!inv) continue;
    for (const sub of [false, true]) {
      const gen = k * gpk;
      const net = units - gen;
      const exportKwh = Math.max(0, -net);
      const credit = exportKwh * exportRate(T, k, sub);
      const nb = monthlyBill(T, Math.max(0, net), kw, gj, k) - credit;
      const flags = sub ? ["Confirm PM Surya Ghar eligibility before quoting this price"] : [];
      if (gj > 0) flags.push("Confirm export payment for a Gruha Jyothi home");
      add({ id: `solar-${k}${sub ? "-sub" : ""}`, kind: "solar", title: `${k} kWp rooftop solar${sub ? " with PM Surya Ghar subsidy" : ""}`,
        summary: "Lowers the bill; gives no backup during cuts.", items: group([inv.sku, ...Array(k).fill("PV-KIT-1KW")]),
        checks: [{ label: "Within sanctioned load", ok: true, note: `${k} kWp <= ${kw} kW` },
                 { label: "Within inverter PV limit", ok: true, note: `${k * 1000} Wp <= ${inv.max_pv_wp} Wp` }],
        hardware: k * pvPrice + inv.price_inr, subsidy: sub ? pmSuryaGhar(T, k) : 0, newBill: nb,
        ratedW: ex ? (ex.system_type === "grid_tie_solar" ? 0 : ex.rated_w) : 0, loadW: ex ? peak : crit,
        usable: exUsable, socT: socTyp, socW: socWorst, sameBattery: !!ex, repl: ex ? [exRepl] : [], purpose: "savings",
        needsInstall: false, needsSubsidy: sub, flags,
        notes: [`About ${round0(gen)} kWh a month at the fleet's measured ${round0(Y)} kWh per kWp per year.`],
        extra: [{ label: "Solar generated", value: round0(gen), unit: "kWh/month", kind: "CALCULATED" },
                { label: "Exported (credited)", value: round0(exportKwh), unit: "kWh/month", kind: "CALCULATED" },
                { label: "Export credit", value: round0(credit), unit: "Rs/month", kind: "EXTERNAL" }] });
    }
  }

  /* 9. Add panels to an existing hybrid */
  if (isHy && ex && ex.max_pv_wp && !solarFault) {
    const room = Math.floor((ex.max_pv_wp - ex.pv_capacity_wp) / 1000);
    for (let k = 1; k <= Math.min(room, Math.floor(inp.roof_kwp)); k++) {
      const self = hybridSelfUse((exPv + k) * gpk, loadMonth, dayShare, exUsable, exRte);
      add({ id: `expand-${k}`, kind: "solar_expand", title: `Add ${k} kWp panels to your hybrid`,
        summary: "Your hybrid cannot export: extra panels only help if the home can use the power.",
        items: group(Array(k).fill("PV-KIT-1KW")),
        checks: [{ label: "Within inverter PV limit", ok: true, note: `${ex.pv_capacity_wp + k * 1000} Wp <= ${ex.max_pv_wp} Wp` }],
        hardware: k * pvPrice, subsidy: 0, newBill: monthlyBill(T, gross - self, kw, gj), ratedW: ex.rated_w, loadW: peak,
        usable: exUsable, socT: socTyp, socW: socWorst, sameBattery: true, repl: [exRepl], purpose: "savings", needsInstall: false,
        needsSubsidy: false, flags: [], notes: [], extra: [selfRow(self)] });
    }
  }

  /* ----------------------------------------------------------------- decision */
  for (const o of opts) o.extra_10y_vs_nothing = round0(o.cost_10y - nothingCost10);
  const nothing = opts[0];
  const allowed = (o: AdvisorOption) => o.meets_needs && o.budget_ok && (inp.subsidy_confirmed || !o.needs_subsidy);
  const worth = (o: AdvisorOption) => o.kind === "fix" || (o.cost_10y <= (1 - a.min_saving_share_10y) * nothingCost10
    && ((o.payback_months !== null && o.payback_months <= a.max_payback_months) || o.cost_5y <= nothingCost5));
  const pick = (list: AdvisorOption[]) => {
    const lo = Math.min(...list.map((o) => o.cost_10y));
    return list.filter((o) => o.cost_10y <= lo * 1.02 + 1).reduce((x, y) => (y.upfront < x.upfront || (y.upfront === x.upfront && y.cost_10y < x.cost_10y) ? y : x));
  };
  const cands = opts.filter(allowed);
  let best: AdvisorOption | null = null;
  if (cands.includes(nothing)) {
    const better = cands.filter((o) => o !== nothing && worth(o));
    best = better.length ? pick(better) : nothing;
  } else if (cands.length) best = pick(cands);

  const reasons: string[] = [];
  let headline: string;
  if (!best) {
    const closest = [...opts].filter((o) => o.meets_needs).sort((x, y) => x.upfront - y.upfront)[0];
    headline = "Nothing fits both your must-run load and your budget.";
    if (closest) reasons.push(`The cheapest option that meets your needs costs Rs ${closest.upfront.toLocaleString("en-IN")}, ${(closest.upfront - inp.budget_rs).toLocaleString("en-IN")} over budget.`);
    else reasons.push(`None of the options we can offer keeps ${round0(crit)} W on for ${round0(need)} minutes. Reduce the must-run list or the backup time, or ask for a custom design.`);
  } else if (best === nothing) {
    headline = ex ? "Keep what you have. Nothing pays for itself or is needed." : "Buy nothing for now.";
    if (ex) reasons.push(`Your system carries ${round0(crit)} W through ${round0(need)}-minute cuts, which covers ${Math.round((nothing.outage_coverage ?? 0) * 100)}% of cuts in ${inp.area}.`);
    const bestSave = opts.filter((o) => o.purpose === "savings" && o.payback_months !== null).sort((x, y) => (x.payback_months ?? 0) - (y.payback_months ?? 0))[0];
    if (bestSave) reasons.push(`The fastest money-saver, ${bestSave.title.toLowerCase()}, would take ${Math.round((bestSave.payback_months ?? 0) / 12)} years to pay back${bestSave.needs_subsidy ? " and needs subsidy eligibility" : ""}.`);
  } else {
    headline = best.title;
    if (!nothing.meets_needs) {
      if (!nothing.power_ok) reasons.push(!ex ? "Without a system nothing stays on during a cut."
        : isGt ? "Your grid-tie solar has no battery, so it switches off during every cut."
        : `Your current setup trips: measured peak ${round0(peak)} W is above its ${round0(ex.rated_w)} W rating.`);
      if (ex && !nothing.backup_ok) {
        if (shut > a.max_shutdown_share) reasons.push(`${Math.round(shut * 100)}% of your measured cuts ended with the battery empty.`);
        else if (socTyp < 0.5) reasons.push(`Your battery typically holds only ${round0(socTyp * 100)}% when a cut starts, so it lasts about ${nothing.backup_hours} h; cuts here need ${round0(need)} minutes.`);
        else reasons.push(`Your current battery lasts ${nothing.backup_hours} h; cuts here need ${round0(need)} minutes.`);
      }
    }
    if (best.id.startsWith("rightsize") && ex) reasons.push(`Your unit is rated ${round0(ex.rated_w)} W but your measured peak is ${round0(peak)} W; a smaller pure-sine unit carries it with headroom.`);
    if (best.purpose === "savings" && best.payback_months !== null) reasons.push(`Pays back in about ${Math.round(best.payback_months)} months, then saves Rs ${(-best.monthly_change).toLocaleString("en-IN")} a month.`);
    else if (best.extra_10y_vs_nothing > 0) reasons.push(`Costs Rs ${best.extra_10y_vs_nothing.toLocaleString("en-IN")} more over 10 years than doing nothing (in today's money): this buys reliability, not savings.`);
    else if (best.extra_10y_vs_nothing < 0) reasons.push(`Over 10 years it costs Rs ${(-best.extra_10y_vs_nothing).toLocaleString("en-IN")} less than keeping what you have (in today's money).`);
    if (best.backup_hours !== null) reasons.push(`Keeps ${round0(crit)} W on for about ${best.backup_hours} h, covering ${Math.round((best.outage_coverage ?? 0) * 100)}% of cuts in ${inp.area}.`);
  }

  /* shortlist: at most 4, always "nothing", recommended next, then the best of other kinds */
  if (solarFault) reasons.unshift("Fleet telemetry shows your panels produced almost nothing for a year, so no solar purchase is offered until they are repaired.");
  const shortlist: string[] = ["nothing"];
  if (best && best !== nothing) shortlist.push(best.id);
  /* one slot per family; a hybrid (solar + backup) is its own family, not just another "system" */
  const fam = (o: AdvisorOption) => (o.id.startsWith("hybrid-") ? "hybrid" : o.kind);
  const usedKinds = new Set(shortlist.map((id) => fam(opts.find((o) => o.id === id)!)));
  const rest = opts.filter((o) => !shortlist.includes(o.id) && (inp.subsidy_confirmed || !o.needs_subsidy))
    .sort((x, y) => Number(y.meets_needs) - Number(x.meets_needs) || Number(y.budget_ok) - Number(x.budget_ok) || x.cost_10y - y.cost_10y || x.upfront - y.upfront);
  for (const o of rest) {
    if (shortlist.length >= 4) break;
    if (usedKinds.has(fam(o))) continue;
    shortlist.push(o.id); usedKinds.add(fam(o));
  }
  return { engine_version: ENGINE_VERSION, valid: true, errors, warnings, base_bill: round0(baseBill), options: opts,
    shortlist, recommended_id: best ? best.id : null, headline, reasons };
}
