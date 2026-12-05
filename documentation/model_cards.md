# Model cards

No failure or warranty labels exist, so no model here predicts failures. Alerts come from documented rules; models add context.

## 1. Solar expected-generation model

- **Purpose:** separate 'nowhere to put the energy' (curtailment) and weather from equipment problems.
- **Algorithm:** HistGradientBoostingRegressor; features sky, doy_sin, doy_cos, load_per_kwp, is_hybrid, batt_kwh_per_kwp.
- **Validation:** train 2025-05-01..2025-12-31 (healthy units), test 2026-01-01..2026-04-30; grid of 16 settings, TimeSeriesSplit(3) on training days, by MAE. Best: {'learning_rate': 0.03, 'max_leaf_nodes': 15.0, 'l2_regularization': 1.0, 'max_depth': None}.
- **Result:** test MAE 0.216 kWh/kWp/day (6.0% of the mean 3.573); naive sky-index baseline 1.285, per-unit ratio baseline 0.476 -> 54.6% lower error than the best baseline.
- **Excluded from training (not producing):** SV-0002, SV-0018, SV-0021.
- **Use:** solar status labels (producing / curtailed / under-producing / not producing). **Not for:** proving a panel fault.

## 2. Daily anomaly detector (secondary signal)

- **Algorithm:** IsolationForest on per-device robust-standardised daily features (fault codes excluded).
- **Weak labels:** days with >= 3 unit-raised E01/E03/E04 readings (units that report faults only).
- **Tuning:** grid {'n_estimators': [100, 300], 'max_samples': [256, 2048], 'max_features': [0.6, 1.0]} on validation 2025-11..2025-12; best {'n_estimators': 100, 'max_samples': 2048, 'max_features': 0.6} (validation AUROC 0.508); threshold top 5%.
- **Test (2026-01..2026-04):** AUROC IsolationForest 0.664 vs robust-z baseline 0.596; precision@k 0.231 vs 0.216 (base rate 0.147).
- **By code:** E01: IF 0.655 / robust-z 0.566 (n+=571); E03: IF 0.747 / robust-z 0.829 (n+=79); E04: IF 0.523 / robust-z 0.706 (n+=15).
- **Honest reading:** weak-to-moderate agreement; useful to point an investigator at unusual days, never to raise alerts.

## 3. Household behaviour archetypes

- **Algorithm:** KMeans on normalised 24-hour load shapes (weekday + weekend per unit); 100 shapes.
- **Selection rule:** k >= 3, every cluster >= 4 % of shapes, bootstrap ARI >= 0.85; highest silhouette among those (k = 2 had the top silhouette but only split off 8 shapes).
- **Chosen:** k = 3, silhouette 0.573, bootstrap ARI 0.983.
- **Archetypes:** Daytime-heavy (someone home or working by day) (8 shapes); Evening peak, quiet nights (55 shapes); Evening and late-night use (likely night cooling) (37 shapes).
- **Use:** sales conversation and solar self-use expectations. **Not for:** inferring who lives in a home.

## 4. LFP battery-health loss drivers (explanatory)

- **Data:** 25 LFP units, loss 1.6-7.8 points/yr (resets handled).
- **Spearman (bootstrap 95% CI):** Throughput cycles per day rho 0.947 [0.843, 0.979]; 95th percentile discharge C-rate rho 0.84 [0.636, 0.927]; Share of days drained to <= 20 % rho 0.632 [0.315, 0.848]; Battery bank size (kWh) rho -0.617 [-0.808, -0.307]; Mean daily depth of discharge (%) rho 0.601 [0.174, 0.888]; Solar kWp per battery kWh rho 0.475 [0.018, 0.75]; 95th percentile battery temperature (°C) rho 0.384 [-0.019, 0.684].
- **Ridge (alpha 1 by leave-one-out):** LOO R² 0.955.
- **Caveat:** n is small and units differ in age and configuration; associations, not causes, and not a failure predictor.

## 5. Outage intelligence

| Area | Events | Median min | p90 min | p90 95% CI (home-level bootstrap) |
|---|---|---|---|---|
| BTM Layout | 389 | 10 | 35 | 30-35 |
| Electronic City Phase 1 | 820 | 25 | 60 | 60-65 |
| Indiranagar | 99 | 5 | 15 | 10-15 |
| Jayanagar | 232 | 10 | 20 | 15-20 |
| Kadugodi | 351 | 25 | 70 | 68-75 |
| Kengeri | 271 | 30 | 75 | 75-80 |
| Koramangala | 405 | 10 | 30 | 25-35 |
| Marathahalli | 271 | 15 | 25 | 25-30 |
| Peenya Industrial Area | 1626 | 30 | 80 | 80-85 |
| Sarjapur Road | 300 | 10 | 20 | 20-20 |
| Whitefield | 1567 | 25 | 60 | 60-60 |
| Yelahanka | 285 | 25 | 68 | 65-72 |

## 6. Area ranking

Empirical-Bayes shrinkage (log-normal for outage hours, Poisson-Gamma for event rates, Beta-Binomial for shares), absolute-scaled weighted score, 2,000 draws of resampled homes x Dirichlet weights. See areas.json for rank_p10/p90 and top-3 share.
