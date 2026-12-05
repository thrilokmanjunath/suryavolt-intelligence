/** Plain-language summaries of the pipeline's model documentation (models.json). Display only. */

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const n = (v: unknown, d = 2) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(d) : null);

export interface ModelSummary { name: string; what: string; check: string | null }

export function summariseModels(raw: unknown): ModelSummary[] {
  if (!isObj(raw)) return [];
  const out: ModelSummary[] = [];
  const solar = raw.solar;
  if (isObj(solar)) {
    const err = n(solar.test_mae_pct_of_mean, 1), imp = n(solar.improvement_vs_best_baseline_pct, 0);
    out.push({
      name: String(solar.name ?? "Solar expected-generation model"),
      what: `Predicts each solar unit's daily output per kWp from the fleet's weather signal and season, so a weak day is judged against what was possible. ${solar.tuning ? `Tuned over ${String(solar.tuning).replace(/ by MAE$/, "")}.` : ""}`,
      check: err ? `On held-out months (${String(solar.test ?? "test period")}) the error is ${err}% of mean output${imp ? `, ${imp}% better than the best simple baseline` : ""}.` : null,
    });
  }
  const an = raw.anomaly;
  if (isObj(an)) {
    const t = n(an.test_auroc_iforest), z = n(an.test_auroc_robust_z), v = n(an.val_auroc);
    const pc = isObj(an.per_code_test) ? (an.per_code_test as Obj) : {};
    const zWins = Object.entries(pc).filter(([, s]) => isObj(s) && Number(s.robust_z_auroc) > Number(s.iforest_auroc))
      .map(([code, s]) => `${code.toUpperCase()} (${n((s as Obj).robust_z_auroc)} vs ${n((s as Obj).iforest_auroc)})`);
    out.push({
      name: String(an.name ?? "Anomaly detector"),
      what: "Flags days that look unusual for that particular home. Fault codes are kept out of its inputs so they can be used to check it.",
      check: t ? `Weak. On held-out months it separates days with unit-raised faults at AUROC ${t}${z ? ` (a simple z-score: ${z})` : ""}`
        + `${v ? `; on the validation months used for tuning it scored only ${v}, close to chance` : ""}.`
        + `${zWins.length ? ` The simple z-score is better for ${zWins.join(" and ")}.` : ""}`
        + " A secondary signal that never raises an alert on its own." : null,
    });
  }
  const ar = raw.archetypes;
  if (isObj(ar)) {
    const sil = n(ar.silhouette), ari = n(ar.stability_ari);
    out.push({
      name: String(ar.name ?? "Household archetypes"),
      what: `Groups homes by the shape of their 24-hour use into ${String(ar.chosen_k ?? "a few")} patterns, used to match products to how a home lives.`,
      check: sil ? `Silhouette ${sil}; the same groups reappear across bootstrap resamples (ARI ${ari ?? "–"}).` : null,
    });
  }
  const dg = raw.degradation;
  if (isObj(dg)) {
    const sp = Array.isArray(dg.spearman) ? (dg.spearman[0] as Obj | undefined) : undefined;
    const r2 = n(dg.ridge_loo_r2);
    out.push({
      name: String(dg.name ?? "Battery wear drivers"),
      what: `Explains why some lithium batteries lose health faster than others across ${String(dg.n_units ?? "")} units.${sp ? ` Strongest link: ${String(sp.label ?? sp.driver).toLowerCase()} (rank correlation ${n(sp.spearman_rho)}).` : ""}`,
      check: r2 ? `Nested leave-one-out R² ${r2} (the penalty is re-chosen inside each fold, so the held-out battery never influences it). ${String(dg.n_units ?? "A few")} units: explanatory, not a forecast of failure.` : (dg.caveat ? String(dg.caveat) : null),
    });
  }
  return out;
}

export interface ArchetypeInfo { id: string; label: string; members: number }

export function archetypeLabels(raw: unknown): Record<string, string> {
  if (!isObj(raw) || !isObj(raw.archetypes) || !isObj((raw.archetypes as Obj).archetypes)) return {};
  const a = (raw.archetypes as Obj).archetypes as Obj;
  return Object.fromEntries(Object.entries(a).map(([k, v]) => [k, isObj(v) && typeof v.label === "string" ? v.label : k]));
}
