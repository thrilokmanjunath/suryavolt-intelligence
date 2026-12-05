/** Evaluate every demo household in the data bundle with the PRODUCT engine (no numbers typed by hand).
 *  Usage: npx tsx presentation/eval_demos.ts  -> presentation/demo_results.json */
import { readFileSync, writeFileSync } from "node:fs";
import { evaluate, ENGINE_VERSION } from "../application/src/engine/index";
const B = new URL("../application/public/data/", import.meta.url).pathname;
const j = (f: string) => JSON.parse(readFileSync(B + f, "utf8"));
const ctx = { catalogue: j("catalogue.json"), tariffs: j("tariffs.json"), assumptions: j("assumptions.json"), areaOutageMinutes: j("area_outage_minutes.json") };
const out = j("demos.json").map((d: any) => ({ id: d.id, label: d.label, why: d.why, input: d.input, result: evaluate(d.input, ctx) }));
writeFileSync(new URL("./demo_results.json", import.meta.url).pathname, JSON.stringify({ engine_version: ENGINE_VERSION, demos: out }, null, 1));
for (const d of out) console.log(d.id, "|", d.result.recommended_id, "|", d.result.headline);
