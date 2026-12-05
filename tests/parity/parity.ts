/**
 * Python <-> TypeScript parity check for the advisor engine.
 * Runs the product engine (application/src/engine) over every golden case produced by the
 * independent Python reference and fails (exit 1) on any disagreement beyond tolerance.
 * Usage: npx tsx tests/parity/parity.ts [tests/fixtures/advisor_golden.json]
 */
import { readFileSync } from "node:fs";
import { evaluate } from "../../application/src/engine/index";

const path = process.argv[2] ?? new URL("../fixtures/advisor_golden.json", import.meta.url).pathname;
const g = JSON.parse(readFileSync(path, "utf8"));
const tol = g.tolerances;
const revive = (x: any): any =>
  x === "__NaN__" ? NaN : Array.isArray(x) ? x.map(revive) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k, revive(v)])) : x;

const MONEY = ["upfront", "monthly_bill", "monthly_change", "cost_5y", "cost_10y", "replacement_10y", "extra_10y_vs_nothing"];
const EXACT = ["id", "kind", "purpose", "power_ok", "backup_ok", "budget_ok", "meets_needs", "needs_subsidy", "install_known"];
let fails = 0, checked = 0, compared = 0;
const failures: string[] = [];
const close = (a: number | null, b: number | null, t: number) => (a === null || b === null ? a === b : Math.abs(a - b) <= t + 1e-9);

g.cases.forEach((c: any, i: number) => {
  const got = evaluate(revive(c.input), revive(g.ctx));
  const exp = c.expected;
  const bad = (msg: string) => { fails++; if (failures.length < 25) failures.push(`case ${i}${c.demo ? ` (${c.demo})` : ""}: ${msg}`); };
  checked++;
  if (got.valid !== exp.valid) return bad(`valid ${got.valid} vs ${exp.valid} (${got.errors.join("; ")})`);
  if (!exp.valid) return;
  if (Math.abs(got.base_bill - exp.base_bill) > tol.money_rs) bad(`base_bill ${got.base_bill} vs ${exp.base_bill}`);
  if (got.recommended_id !== exp.recommended_id) bad(`recommended ${got.recommended_id} vs ${exp.recommended_id}`);
  if (JSON.stringify(got.shortlist) !== JSON.stringify(exp.shortlist)) bad(`shortlist ${got.shortlist} vs ${exp.shortlist}`);
  if (got.options.length !== exp.options.length) return bad(`options ${got.options.map((o) => o.id)} vs ${exp.options.map((o: any) => o.id)}`);
  got.options.forEach((o: any, k: number) => {
    const e = exp.options[k];
    compared++;
    for (const f of EXACT) if (o[f] !== e[f]) bad(`${e.id}.${f} ${o[f]} vs ${e[f]}`);
    for (const f of MONEY) if (!close(o[f], e[f], tol.money_rs)) bad(`${e.id}.${f} ${o[f]} vs ${e[f]}`);
    if (!close(o.backup_hours, e.backup_hours, tol.hours)) bad(`${e.id}.backup_hours ${o.backup_hours} vs ${e.backup_hours}`);
    if (!close(o.backup_hours_worst, e.backup_hours_worst, tol.hours)) bad(`${e.id}.backup_hours_worst ${o.backup_hours_worst} vs ${e.backup_hours_worst}`);
    if (!close(o.backup_minutes, e.backup_minutes, 1)) bad(`${e.id}.backup_minutes ${o.backup_minutes} vs ${e.backup_minutes}`);
    if (!close(o.backup_minutes_worst, e.backup_minutes_worst, 1)) bad(`${e.id}.backup_minutes_worst ${o.backup_minutes_worst} vs ${e.backup_minutes_worst}`);
    if (!close(o.outage_coverage, e.outage_coverage, tol.coverage)) bad(`${e.id}.outage_coverage ${o.outage_coverage} vs ${e.outage_coverage}`);
    if (!close(o.payback_months, e.payback_months, tol.payback_months)) bad(`${e.id}.payback ${o.payback_months} vs ${e.payback_months}`);
    const gi = JSON.stringify(o.items.map((x: any) => [x.sku, x.qty])), ei = JSON.stringify(e.items.map((x: any) => [x.sku, x.qty]));
    if (gi !== ei) bad(`${e.id}.items ${gi} vs ${ei}`);
  });
});
console.log(`parity: ${checked} scenarios, ${compared} options compared, ${fails} disagreements`);
failures.forEach((f) => console.log("  " + f));
process.exit(fails ? 1 : 0);
