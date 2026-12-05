/** Display formatting only. No business rules here. */

const inr0 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const n1 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });

export function rupees(x: number | null | undefined): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "–";
  const s = inr0.format(Math.round(Math.abs(x)));
  return `${x < 0 ? "−" : ""}₹${s}`;
}

/** A signed monthly change: "saves ₹420 a month" / "adds ₹120 a month" / "no change". */
export function monthlyChange(delta: number | null | undefined): string {
  if (delta === null || delta === undefined || !Number.isFinite(delta)) return "–";
  const r = Math.round(delta);
  if (r === 0) return "No change to the bill";
  return r < 0 ? `Saves ${rupees(-r)} a month` : `Adds ${rupees(r)} a month`;
}

/** A bill that can be a credit under net metering. */
export function bill(x: number | null | undefined): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "–";
  if (x < 0) return `${rupees(-x)} credit`;
  return rupees(x);
}

export function num(x: number | null | undefined, digits = 0): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "–";
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: 0 }).format(x);
}

export function pct(x: number | null | undefined, digits = 0): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "–";
  return `${(x * 100).toFixed(digits)}%`;
}

export function hours(h: number | null | undefined): string {
  if (h === null || h === undefined || !Number.isFinite(h)) return "–";
  if (h < 1) return `${Math.round(h * 60)} min`;
  return `${n1.format(h)} h`;
}

export function minutes(m: number | null | undefined): string {
  if (m === null || m === undefined || !Number.isFinite(m)) return "–";
  if (m >= 90) return `${n1.format(m / 60)} h`;
  return `${Math.round(m)} min`;
}

export function months(m: number | null | undefined): string {
  if (m === null || m === undefined || !Number.isFinite(m)) return "Does not pay back";
  if (m > 240) return "More than 20 years";
  if (m >= 24) return `${n1.format(m / 12)} years`;
  return `${Math.round(m)} months`;
}

export function watts(w: number | null | undefined): string {
  if (w === null || w === undefined || !Number.isFinite(w)) return "–";
  if (Math.abs(w) >= 1000) return `${n1.format(w / 1000)} kW`;
  return `${Math.round(w)} W`;
}

export function date(d: string | null | undefined): string {
  if (!d) return "–";
  const t = new Date(d.length === 10 ? `${d}T00:00:00` : d);
  if (Number.isNaN(t.getTime())) return d;
  return t.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export function dateTime(d: string | null | undefined): string {
  if (!d) return "–";
  const t = new Date(d);
  if (Number.isNaN(t.getTime())) return d;
  return t.toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function plural(n: number, one: string, many?: string): string {
  return `${num(n)} ${n === 1 ? one : many ?? `${one}s`}`;
}

export const severityLabel: Record<number, string> = { 3: "Call this week", 2: "Call this month", 1: "Next contact", 0: "No open issue" };

export const familyLabel: Record<string, string> = { home_ups: "Home UPS", solar_hybrid: "Solar hybrid", grid_tie_solar: "Grid-tie solar" };

/** Display-only: bundle and engine prose writes "Rs 600"; show the rupee sign. Text stays text. */
export function cleanText(s: string | null | undefined): string {
  if (!s) return "";
  return s.replace(/\bRs\.?\s?(?=[−-]?\d)/g, "₹").replace(/ >= /g, " ≥ ").replace(/ <= /g, " ≤ ");
}

const SETTING: Record<string, string> = {
  solar_first: "Solar first", utility_first: "Grid first", sbu: "Solar, then battery, then grid",
  solar_only: "solar only", solar_and_utility: "solar and grid", utility_only: "grid only",
};
/** Inverter setting codes to words; unknown codes fall back to spaced text. */
export function setting(code: string | null | undefined): string {
  if (!code) return "not recorded";
  return SETTING[code] ?? code.replace(/_/g, " ");
}
