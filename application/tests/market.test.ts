import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import type { AreaRecord, MarketModel } from "../src/contracts/contract";
import { defaultWeights, rankAreas, scoreAreas } from "../src/lib/market";

const here = dirname(fileURLToPath(import.meta.url));
const data = (f: string) => JSON.parse(readFileSync(join(here, "..", "public", "data", f), "utf8"));
const areas: AreaRecord[] = data("areas.json");
const model: MarketModel = data("market_model.json");

describe("market re-weighting", () => {
  it("reproduces the pipeline's default scores and ranks", () => {
    const s = scoreAreas(areas, defaultWeights(model));
    for (const a of areas) expect(s.get(a.area)!).toBeCloseTo(a.score, 0);
    const ranked = rankAreas(areas, defaultWeights(model));
    for (const r of ranked) expect(r.rank).toBe(r.area.rank);
  });
  it("puts the highest-outage area first when only outage hours count", () => {
    const w = Object.fromEntries(model.indicators.map((i) => [i.key, i.key === "outage_hours_yr" ? 1 : 0]));
    const top = rankAreas(areas, w)[0].area;
    const maxAdj = Math.max(...areas.map((a) => a.adjusted.outage_hours_yr));
    expect(top.adjusted.outage_hours_yr).toBe(maxAdj);
  });
  it("returns zero scores when every weight is zero", () => {
    const w = Object.fromEntries(model.indicators.map((i) => [i.key, 0]));
    for (const v of scoreAreas(areas, w).values()) expect(v).toBe(0);
  });

  it("gives equal displayed scores the same rank instead of an invented order", () => {
    const only = Object.fromEntries(Object.keys(defaultWeights(model)).map((k) => [k, 0]));
    const mismatchKey = Object.keys(only).find((k) => k.includes("mismatch"));
    if (!mismatchKey) return;
    const ranked = rankAreas(areas, { ...only, [mismatchKey]: 1 });
    const distinct = new Set(ranked.map((r) => Math.round(r.score)));
    expect(new Set(ranked.map((r) => r.rank)).size).toBe(distinct.size);
    for (const r of ranked) if (r.tied) expect(ranked.filter((x) => x.rank === r.rank).length).toBeGreaterThan(1);
  });
});
