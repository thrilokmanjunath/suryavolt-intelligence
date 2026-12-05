/**
 * Market re-weighting (pure). Reproduces the pipeline's opportunity score (analytics/suryavolt/market.py):
 *   score_a = 100 * sum_k w_k * z_ak / sum_k w_k
 * on absolute scales, not min-max: shares are already 0-1 and outage hours are divided by the
 * highest area's adjusted value. Indicator values use the adjusted (empirical-Bayes) estimate
 * when the bundle provides one, otherwise the observed value. Tested against areas.json.
 */
import type { AreaRecord, MarketModel } from "@/contracts/contract";

export type Weights = Record<string, number>;

export function indicatorValue(a: AreaRecord, key: string): number {
  const adj = (a.adjusted as unknown as Record<string, unknown>)?.[key];
  if (typeof adj === "number" && Number.isFinite(adj)) return adj;
  const obs = (a.observed as unknown as Record<string, unknown>)?.[key];
  if (typeof obs === "number" && Number.isFinite(obs)) return obs;
  return 0;
}

export function defaultWeights(model: MarketModel): Weights {
  return Object.fromEntries(model.indicators.map((i) => [i.key, i.default_weight]));
}

export function scoreAreas(areas: AreaRecord[], weights: Weights): Map<string, number> {
  const keys = Object.keys(weights).filter((k) => weights[k] > 0);
  const total = keys.reduce((s, k) => s + weights[k], 0);
  const out = new Map<string, number>();
  if (!areas.length) return out;
  if (total <= 0) {
    areas.forEach((a) => out.set(a.area, 0));
    return out;
  }
  const scale = new Map<string, number>();
  for (const k of keys) {
    // hours are not a share: divide by the highest area so every indicator sits on 0-1
    scale.set(k, k.endsWith("_share") ? 1 : Math.max(...areas.map((a) => indicatorValue(a, k)), 1e-9));
  }
  for (const a of areas) {
    let s = 0;
    for (const k of keys) s += weights[k] * (indicatorValue(a, k) / scale.get(k)!);
    out.set(a.area, (100 * s) / total);
  }
  return out;
}

export interface RankedArea { area: AreaRecord; score: number; rank: number; delta: number }

/** Rank areas under the given weights; delta = bundle rank minus new rank (positive = moved up). */
export function rankAreas(areas: AreaRecord[], weights: Weights): RankedArea[] {
  const scores = scoreAreas(areas, weights);
  const sorted = [...areas].sort((x, y) => (scores.get(y.area)! - scores.get(x.area)!) || x.area.localeCompare(y.area));
  return sorted.map((a, i) => ({ area: a, score: scores.get(a.area)!, rank: i + 1, delta: a.rank - (i + 1) }));
}

export function confidenceFromUnits(units: number): "High" | "Medium" | "Low" {
  if (units >= 8) return "High";
  if (units >= 5) return "Medium";
  return "Low";
}
