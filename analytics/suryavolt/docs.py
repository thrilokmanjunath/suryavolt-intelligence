"""Render documentation from the bundle so numbers in docs always match the data.
python3 -m suryavolt.docs <bundle_dir> <documentation_dir>"""
from __future__ import annotations
import json, os, sys


def _j(b, n):
    return json.load(open(os.path.join(b, n)))


def data_dictionary(b) -> str:
    man = _j(b, "manifest.json")
    L = ["# Data dictionary", "", "Generated from the data bundle (contract 2.0). Evidence kinds: OBSERVED, CALCULATED, INFERRED, ASSUMED, SCENARIO, EXTERNAL.", "",
         "## Raw sources (read-only)", "", "| File | SHA-256 | Rows | Note |", "|---|---|---|---|"]
    for s in man["sources"]:
        L.append(f"| {s['file']} | `{s['sha256'][:16]}…` | {s.get('rows', '')} | {s.get('note', '')} |")
    L += ["", "## Telemetry columns (canonical fw 2.x schema)", "",
          "| Column | Unit | Meaning | fw 1.x source | Validation | Kind |", "|---|---|---|---|---|---|",
          "| timestamp | IST | Time of reading | `ts` epoch UTC seconds -> IST | inside 2025-05-01..2026-04-30; clock resets re-anchored or quarantined | OBSERVED |",
          "| device_id | | Unit id | `unit` (SV0020 -> SV-0020) | must match devices.csv | OBSERVED |",
          "| grid_voltage_v | V | Mains voltage at input | `vac_in` | < 150 V = outage while reporting | OBSERVED |",
          "| grid_power_w | W | Power from mains (negative = export) | `p_grid` | | OBSERVED |",
          "| pv_power_w | W | Power from panels | `p_pv` | <= 1.3 x kWp | OBSERVED |",
          "| load_power_w | W | Power to backed-up circuits | `p_out` | >= 0 | OBSERVED |",
          "| battery_voltage_v | V | Bank voltage | `vbat` | 0.7-1.4 x nominal | OBSERVED |",
          "| battery_current_a | A | + discharging, - charging | `ibat` with sign flipped | | OBSERVED |",
          "| battery_soc_pct | % | State of charge | `soc` | 0-100 else blanked (255 seen) | OBSERVED |",
          "| battery_soh_pct | % | State of health (BMS, daily; LFP only) | `soh` | 0-100 | OBSERVED |",
          "| battery_temp_c | °C | Battery temperature | `tbat` °F -> °C | -10..80 else blanked (-40 seen) | OBSERVED |",
          "| cell_imbalance_mv | mV | Max-min cell voltage (BMS) | `dv_cell` | | OBSERVED |",
          "| battery_status | | charging / discharging / idle | `state` CHG/DSG/IDLE | | OBSERVED |",
          "| fault_code | | E00-E06; RAW_n = undocumented | `err` 0-6 -> E0n; 17, 33 kept as RAW_17, RAW_33 | | OBSERVED |",
          "| cycle_count | | Cumulative cycles | `cyc` | | OBSERVED |", "",
          "## Bundle files", "", "| File | Contents |", "|---|---|",
          "| manifest.json | sources with SHA-256, counts, quarantine log, privacy statement |",
          "| devices.json | 54 units: configuration, Trust Index, fingerprint, archetype, anomaly summary, alert counts |",
          "| daily/<id>.json | 365 daily rows per unit (see DailyRow in contract.ts) |",
          "| alerts.json | rule-based alerts with evidence, confidence, persistence, call script |",
          "| areas.json, market_model.json | area metrics (observed and shrunk), score, rank range |",
          "| catalogue.json, tariffs.json, assumptions.json | products, cited tariffs, assumption register |",
          "| demos.json, area_outage_minutes.json | advisor demo households and area outage distributions |",
          "| models.json, indicators.json | model metrics and indicator governance |"]
    return "\n".join(L) + "\n"


def quarantine_log(b) -> str:
    man = _j(b, "manifest.json")
    L = ["# Validation and quarantine log", "", f"Rows read: {man['counts']['rows_raw']:,}. Rows kept: {man['counts']['rows_clean']:,}. "
         f"Rows removed: {man['counts']['quarantined']:,}. Nothing was interpolated.", "", "| Rule | Rows | Action |", "|---|---|---|"]
    for q in man["quarantine"]:
        L.append(f"| {q['rule']} | {q['rows']:,} | {q['action']} |")
    L += ["", "Privacy: " + "; ".join(man["privacy"]) + "."]
    return "\n".join(L) + "\n"


def indicators(b) -> str:
    L = ["# Indicator governance", ""]
    for i in _j(b, "indicators.json"):
        L += [f"## {i['name']} ({i['kind']})", "", f"- **Definition:** {i['definition']}", f"- **Formula:** {i['formula']}",
              f"- **Inputs:** {', '.join(i['inputs'])}", f"- **Threshold:** {i['threshold']}", f"- **Rationale:** {i['rationale']}",
              f"- **Limitations:** {i['limitations']}", f"- **Confidence:** {i['confidence']}", f"- **Appropriate use:** {i['appropriate_use']}",
              f"- **Inappropriate use:** {i['inappropriate_use']}", ""]
    L += ["## Assumption register", "", "| Id | Assumption | Value | Unit | Kind | Source |", "|---|---|---|---|---|---|"]
    for a in _j(b, "assumptions.json"):
        L.append(f"| {a['id']} | {a['label']} | {a['value']:g} | {a['unit']} | {a['kind']} | {a['source']} |")
    return "\n".join(L) + "\n"


def model_cards(b) -> str:
    m = _j(b, "models.json")
    s, a, ar, d = m["solar"], m["anomaly"], m["archetypes"], m["degradation"]
    L = ["# Model cards", "", "No failure or warranty labels exist, so no model here predicts failures. Alerts come from documented rules; models add context.", "",
         "## 1. Solar expected-generation model", "",
         f"- **Purpose:** separate 'nowhere to put the energy' (curtailment) and weather from equipment problems.",
         f"- **Algorithm:** {s['algorithm']}; features {', '.join(s['features'])}.",
         f"- **Validation:** train {s['train']}, test {s['test']}; {s['tuning']}. Best: {s['best_params']}.",
         f"- **Result:** test MAE {s['test_mae_kwh_per_kwp']} kWh/kWp/day ({s['test_mae_pct_of_mean']}% of the mean {s['test_mean_kwh_per_kwp']}); "
         f"naive sky-index baseline {s['baseline_naive_sky_mae']}, per-unit ratio baseline {s['baseline_unit_pr_mae']} -> {s['improvement_vs_best_baseline_pct']}% lower error than the best baseline.",
         f"- **Excluded from training (not producing):** {', '.join(s['excluded_from_training'])}.",
         "- **Use:** solar status labels (producing / curtailed / under-producing / not producing). **Not for:** proving a panel fault.", "",
         "## 2. Daily anomaly detector (secondary signal)", "",
         f"- **Algorithm:** {a['algorithm']}.", f"- **Weak labels:** {a['weak_labels']}.",
         f"- **Tuning:** grid {a['tuning_grid']} on validation {a['validation']}; best {a['best_params']} (validation AUROC {a['val_auroc']}); threshold top {int(a['contamination_threshold']*100)}%.",
         f"- **Test ({a['test']}):** AUROC IsolationForest {a['test_auroc_iforest']} vs robust-z baseline {a['test_auroc_robust_z']}; precision@k {a['test_precision_at_k_iforest']} vs {a['test_precision_at_k_robust_z']} (base rate {a['test_base_rate']}).",
         f"- **By code:** " + "; ".join(f"{k.upper()}: IF {v['iforest_auroc']} / robust-z {v['robust_z_auroc']} (n+={v['positives']})" for k, v in a["per_code_test"].items()) + ".",
         "- **Honest reading:** weak-to-moderate agreement; useful to point an investigator at unusual days, never to raise alerts.", "",
         "## 3. Household behaviour archetypes", "",
         f"- **Algorithm:** {ar['algorithm']}; {ar['n_shapes']} shapes.", f"- **Selection rule:** {ar['rule']}.",
         f"- **Chosen:** k = {ar['chosen_k']}, silhouette {ar['silhouette']}, bootstrap ARI {ar['stability_ari']}.",
         "- **Archetypes:** " + "; ".join(f"{v['label']} ({v['members']} shapes)" for v in ar["archetypes"].values()) + ".",
         "- **Use:** sales conversation and solar self-use expectations. **Not for:** inferring who lives in a home.", "",
         "## 4. LFP battery-health loss drivers (explanatory)", "",
         f"- **Data:** {d['n_units']} LFP units, loss {d['loss_range'][0]}-{d['loss_range'][1]} points/yr (resets handled).",
         "- **Spearman (bootstrap 95% CI):** " + "; ".join(f"{x['label']} rho {x['spearman_rho']} [{x['ci95'][0]}, {x['ci95'][1]}]" for x in d["spearman"]) + ".",
         f"- **Ridge (alpha {d['ridge_alpha_loo']} by leave-one-out):** LOO R² {d['ridge_loo_r2']}.",
         f"- **Caveat:** {d['caveat']}", "",
         "## 5. Outage intelligence", "",
         "| Area | Events | Median min | p90 min | p90 95% CI (home-level bootstrap) |", "|---|---|---|---|---|"]
    for k, v in sorted(m["outages"].items()):
        L.append(f"| {k} | {v['events']} | {v['median_min']:.0f} | {v['p90_min']:.0f} | {v['p90_ci95'][0]:.0f}-{v['p90_ci95'][1]:.0f} |")
    L += ["", "## 6. Area ranking", "", "Empirical-Bayes shrinkage (log-normal for outage hours, Poisson-Gamma for event rates, Beta-Binomial for shares), "
          "absolute-scaled weighted score, 2,000 draws of resampled homes x Dirichlet weights. See areas.json for rank_p10/p90 and top-3 share."]
    return "\n".join(L) + "\n"


def main(b, out):
    os.makedirs(out, exist_ok=True)
    for name, fn in [("data_dictionary.md", data_dictionary), ("quarantine_log.md", quarantine_log), ("indicators.md", indicators), ("model_cards.md", model_cards)]:
        open(os.path.join(out, name), "w").write(fn(b))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
