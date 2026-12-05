# Indicator governance

## Telemetry Trust Index (CALCULATED)

- **Definition:** How far a unit's readings can be relied on.
- **Formula:** 100 x coverage x validity x continuity x integrity; coverage = slots/105,120; validity = 1 - (invalid SoC + invalid temp + unknown codes)/slots; continuity = 1 - 0.5 x min(1, longest gap h / 168); integrity = max(0.85, 1 - 10 x (conflicting + 0.5 x re-anchored clock rows)/slots)
- **Inputs:** validation log
- **Threshold:** High >= 95, Medium >= 85, else Low
- **Rationale:** Low trust must not produce strong conclusions.
- **Limitations:** Factors are design choices.
- **Confidence:** n/a
- **Appropriate use:** Cap the confidence of alerts; flag data-ops follow-up.
- **Inappropriate use:** Judging equipment health.

## Power cut (outage event) (CALCULATED)

- **Definition:** Mains below 150 V while the unit is reporting.
- **Formula:** Consecutive outage readings form one event; gaps of <= 3 missing readings are bridged only when both sides are outage readings; duration includes bridged slots.
- **Inputs:** grid_voltage_v, timestamps
- **Threshold:** 150 V; 3-slot bridge
- **Rationale:** No readings exist between 50 and 150 V; a silent unit is offline, not a power cut.
- **Limitations:** If the module loses power during a cut, the cut is under-counted.
- **Confidence:** High for detected events
- **Appropriate use:** Backup sizing, area comparison.
- **Inappropriate use:** Counting reporting gaps as outages.

## Battery charge when a cut starts (CALCULATED)

- **Definition:** State of charge in the reading just before the cut (or the first cut reading).
- **Formula:** median and 10th percentile over all events
- **Inputs:** battery_soc_pct, outage events
- **Threshold:** Alert when median < 30 % on a hybrid with >= 20 cuts/yr
- **Rationale:** Backup depends on charge at the moment of the cut, not on battery size alone.
- **Limitations:** Lead-acid SoC is itself an estimate by the inverter.
- **Confidence:** Medium
- **Appropriate use:** Realistic backup hours.
- **Inappropriate use:** Battery health.

## Cuts ending in low-battery shutdown (CALCULATED)

- **Definition:** Share of outage events during which the unit raised E03.
- **Formula:** events with any E03 / events
- **Inputs:** fault_code, outage events
- **Threshold:** > 5 %: current battery does not 'cover' cuts in the advisor
- **Rationale:** The unit's own record beats a full-battery calculation.
- **Limitations:** Only for models that report fault codes.
- **Confidence:** High
- **Appropriate use:** Backup adequacy.
- **Inappropriate use:** Models without fault codes.

## Overload (OBSERVED)

- **Definition:** Confirmed: the unit raised E01 (output overload) >= 100 times. Suspected: load above rating while on battery >= 1 hour (models without fault codes). Latent: load above rating only while mains was on.
- **Formula:** counts of E01; minutes with load_power_w > rated_w and (mains < 150 V or discharging)
- **Inputs:** fault_code, load_power_w, rated_w
- **Threshold:** 100 E01 readings; 12 on-battery readings
- **Rationale:** v1 flagged UPS units whose high load occurred only on mains pass-through.
- **Limitations:** p99 load is of backed-up circuits only.
- **Confidence:** High (E01) / Low (latent)
- **Appropriate use:** Load management, right-sizing.
- **Inappropriate use:** Fault diagnosis.

## LFP battery health trend (CALCULATED)

- **Definition:** Slope of the BMS state of health, points per year.
- **Formula:** length-weighted mean of linear slopes of segments split at resets (day-to-day rise > 2 points)
- **Inputs:** battery_soh_pct (daily)
- **Threshold:** loss >= 5 points/yr
- **Rationale:** Typical LFP loses ~1-3 points a year.
- **Limitations:** BMS SOH is a manufacturer estimate; resets may be replacements or recalibrations.
- **Confidence:** High
- **Appropriate use:** Service prioritisation.
- **Inappropriate use:** Predicting a failure date.

## Lead-acid ageing proxy (INFERRED)

- **Definition:** Rise in the slope of battery voltage vs discharge current (SoC 50-90 %), last vs first quarter.
- **Formula:** slope_Qlast / slope_Qfirst - 1
- **Inputs:** battery_voltage_v, battery_current_a, battery_soc_pct
- **Threshold:** >= +30 %
- **Rationale:** Internal resistance rises as lead-acid ages.
- **Limitations:** Temperature and load mix also change the slope; estimate only.
- **Confidence:** Low
- **Appropriate use:** Suggest a technician check.
- **Inappropriate use:** Health percentage.

## Solar performance ratio (CALCULATED)

- **Definition:** Unit output / (fleet sky index x kWp). Sky index = daily median kWh/kWp of healthy grid-tie units (leave-one-out).
- **Formula:** sum(daily kWh/kWp) / sum(sky index)
- **Inputs:** pv_power_w, pv_capacity_wp, grid-tie fleet
- **Threshold:** < 0.2 not producing; < 0.7 under-producing or curtailed
- **Rationale:** Normalises weather and capacity.
- **Limitations:** Four grid-tie reference units.
- **Confidence:** High
- **Appropriate use:** Solar triage.
- **Inappropriate use:** Proof of panel failure.

## Model-adjusted solar ratio (INFERRED)

- **Definition:** Unit output / output expected by the solar model, which knows battery size and home use.
- **Formula:** sum(actual) / sum(model prediction)
- **Inputs:** solar model
- **Threshold:** >= 0.85 means low output is explained by configuration (curtailment)
- **Rationale:** Separates 'nowhere to put the energy' from equipment problems.
- **Limitations:** Model error ~6 % of mean daily output.
- **Confidence:** Medium
- **Appropriate use:** Curtailed vs under-producing.
- **Inappropriate use:** Billing.

## Grid cycling (CALCULATED)

- **Definition:** Hybrid charges its battery from the grid at night and also discharges it while the grid is present.
- **Formula:** min(share of night readings charging from grid, share discharging with grid present), PV < 20 W
- **Inputs:** battery_current_a, grid_voltage_v, pv_power_w
- **Threshold:** >= 5 %
- **Rationale:** Costs round-trip losses and battery wear for no benefit.
- **Limitations:** Settings may be intentional.
- **Confidence:** Medium
- **Appropriate use:** Settings visit.
- **Inappropriate use:** Fault diagnosis.

## Household behaviour archetype (INFERRED)

- **Definition:** Cluster of the unit's normalised 24-hour load shape.
- **Formula:** KMeans on weekday/weekend hourly means / daily mean; k by silhouette + bootstrap stability
- **Inputs:** load_power_w
- **Threshold:** n/a
- **Rationale:** When a home uses power drives what to sell (solar self-use vs backup hours).
- **Limitations:** Backed-up circuits only; 54 homes.
- **Confidence:** see confidence score
- **Appropriate use:** Segmentation, sales conversation.
- **Inappropriate use:** Inferring who lives there.

## Daily anomaly score (INFERRED)

- **Definition:** How unusual a day is for this unit, from an IsolationForest on robust-standardised daily features (fault codes excluded).
- **Formula:** percentile of -score_samples against the training distribution
- **Inputs:** daily features
- **Threshold:** top 5 % flagged
- **Rationale:** Context for investigators.
- **Limitations:** Weak agreement with unit-raised faults (test AUROC ~0.66).
- **Confidence:** Low
- **Appropriate use:** Pointing at days to look at.
- **Inappropriate use:** Raising alerts or predicting failure.

## Area opportunity score (INFERRED)

- **Definition:** Weighted sum of empirical-Bayes adjusted area indicators on absolute scales.
- **Formula:** 0.40 outage hours + 0.25 stressed share + 0.20 mismatched share + 0.15 evening share
- **Inputs:** unit fingerprints, alerts
- **Threshold:** n/a
- **Rationale:** Each term is a reason to sell or service.
- **Limitations:** 3-7 connected homes per area; existing customers only.
- **Confidence:** see rank range and top-3 share
- **Appropriate use:** Prioritising sales attention.
- **Inappropriate use:** Market size.

## Assumption register

| Id | Assumption | Value | Unit | Kind | Source |
|---|---|---|---|---|---|
| inverter_efficiency | Inverter battery-to-AC efficiency | 0.9 | ratio | ASSUMED | Typical pure-sine inverter; not in catalogue |
| rte_lead_acid | Round-trip efficiency, lead-acid | 0.8 | ratio | ASSUMED | Typical flooded lead-acid |
| rte_lfp | Round-trip efficiency, LFP | 0.92 | ratio | ASSUMED | Typical LiFePO4 |
| life_lead_acid_years | Service life, lead-acid battery | 4 | years | ASSUMED | Planning assumption for 10-year cost |
| life_lfp_years | Service life, LFP battery | 10 | years | ASSUMED | Planning assumption for 10-year cost |
| inverter_headroom | Inverter sized at this multiple of must-run load | 1.2 | x | ASSUMED | Headroom for start-up surges |
| max_payback_months | Savings purchase recommended only if it pays back within | 84 | months | ASSUMED | Honest-money rule |
| max_shutdown_share | Existing battery does not cover outages if more cuts than this ended in shutdown | 0.05 | share | ASSUMED | Independent review finding (SV-0019) |
| min_saving_share_10y | A savings purchase must cut the 10-year cost by at least | 0.05 | share | ASSUMED | Avoid selling for trivial savings |
| daytime_load_share_default | Daytime share of use when no telemetry exists | 0.45 | share | ASSUMED | Close to the fleet median measured daytime share |
| solar_yield_kwh_per_kwp | Solar output per kWp per year (healthy grid-tie units, median) | 1506.05 | kWh/kWp/yr | CALCULATED | Measured on Suryavolt's own grid-tie units, May 2025-Apr 2026 |
| lead_usable_per_kwh_nominal | Usable share of nominal kWh, lead-acid | 0.8 | ratio | CALCULATED | Catalogue: TallTubular 100Ah 12V = 0.96 kWh usable |
| lfp_usable_per_kwh_nominal | Usable share of nominal kWh, LFP | 1.0125 | ratio | CALCULATED | Catalogue: LithiumCore 48V 100Ah = 4.86 kWh usable |
| outage_threshold_v | Mains below this voltage while reporting = power cut | 150 | V | ASSUMED | No readings exist between 50 and 150 V |
| outage_gap_merge_slots | Missing readings bridged inside an outage | 3 | readings | ASSUMED | Only when both sides are below 150 V |
| tti_gap_full_penalty_h | Trust Index: a one-week silence halves continuity | 168 | hours | ASSUMED | Design choice |
| tti_integrity_scale | Trust Index integrity penalty per share of affected rows | 10 | x | ASSUMED | Proportional; floored at 0.85 |
| tariff_escalation | Tariff change per year in 10-year costs | 0 | % per year | ASSUMED | Flat: conservative for solar |
| hybrid_topup_soc_median | Battery charge when a cut starts, hybrids that charge from the grid (median) | 27.2 | % | OBSERVED | Pooled SoC at outage start over 387 outage events from 5 solar-hybrid units that charge from the grid (rule: recorded charger_priority solar_and_utility OR observed night grid-charging >= 5% of night readings). Per unit: SV-0016 (not recorded) median 20%; SV-0018 (solar_and_utility) median 100%; SV-0032 (not recorded) median 20%; SV-0034 (solar_and_utility) median 20%; SV-0035 (solar_and_utility) median 86%. Caution: grid-cycling units drain the battery at night, so this peer group mixes full and near-empty starts. |
| hybrid_topup_soc_p10 | Battery charge when a cut starts, hybrids that charge from the grid (10th percentile) | 19 | % | OBSERVED | Pooled SoC at outage start over 387 outage events from 5 solar-hybrid units that charge from the grid (rule: recorded charger_priority solar_and_utility OR observed night grid-charging >= 5% of night readings). Per unit: SV-0016 (not recorded) median 20%; SV-0018 (solar_and_utility) median 100%; SV-0032 (not recorded) median 20%; SV-0034 (solar_and_utility) median 20%; SV-0035 (solar_and_utility) median 86%. Caution: grid-cycling units drain the battery at night, so this peer group mixes full and near-empty starts. |
| hybrid_gridfirst_soc_median | Battery charge when a cut starts, hybrids set grid-first (median) | 100 | % | OBSERVED | Pooled SoC at outage start over 163 events from 2 solar-hybrid units recorded as utility_first (SV-0018, SV-0035): the grid runs the home, so the battery is kept charged for cuts. Peer group is small (< 3 units). |
| hybrid_gridfirst_soc_p10 | Battery charge when a cut starts, hybrids set grid-first (10th percentile) | 60.24 | % | OBSERVED | Pooled SoC at outage start over 163 events from 2 solar-hybrid units recorded as utility_first (SV-0018, SV-0035): the grid runs the home, so the battery is kept charged for cuts. Peer group is small (< 3 units). |
| A01 | Mains below this voltage while the unit reports = power cut | 150 | V | ASSUMED | Observed gap in the voltage distribution: no readings between 50 V and 150 V (independent review) |
| A02 | Missing readings bridged inside an outage when both sides are below 150 V | 3 | readings (15 min) | ASSUMED | Short upload gaps split about 1% of events; a longer gap is treated as unknown, never as outage |
| A03 | Inverter battery-to-AC efficiency | 0.9 | ratio | ASSUMED | Typical pure-sine inverter efficiency; not in catalogue |
| A04 | Round-trip efficiency, lead-acid | 0.8 | ratio | ASSUMED | Typical flooded lead-acid charge/discharge efficiency |
| A05 | Round-trip efficiency, LFP | 0.92 | ratio | ASSUMED | Typical LiFePO4 round-trip efficiency |
| A06 | Service life, lead-acid battery | 4 | years | ASSUMED | Planning assumption; replace when age reaches this |
| A07 | Service life, LFP battery | 10 | years | ASSUMED | Planning assumption |
| A08 | Inverter sized at this multiple of the must-run load | 1.2 | x | ASSUMED | Headroom for start-up surges |
| A09 | A savings purchase is recommended only if it pays back within | 84 | months | ASSUMED | Honest-money rule |
| A10 | Existing battery does not 'cover' outages if more cuts than this ended in low-battery shutdown | 0.05 | share | ASSUMED | Independent review finding on SV-0019 |
| A11 | Daytime share of use when no telemetry exists | 0.45 | share | ASSUMED | Close to the fleet median of measured daytime share |
| A12 | Tariff held flat for 10 years | 0 | % per year | ASSUMED | Conservative for solar |
| A13 | Trust Index: a one-week silence halves continuity | 168 | hours | ASSUMED | Design choice |
| A14 | Trust Index integrity penalty per share of affected rows (re-anchored rows count half) | 10 | x | ASSUMED | Proportional to rows affected; floored at 0.85 (v1 used a flat x0.9) |
| A15 | Overload pattern: unit-raised E01 readings per year | 100 | readings | ASSUMED | About 8 hours a year |
| A16 | Low-battery shutdown pattern: E03 readings per year | 50 | readings | ASSUMED | Design choice |
| A17 | Cell-imbalance pattern: E04 readings per year | 100 | readings | ASSUMED | Design choice |
| A18 | Fast LFP degradation: SOH loss per year | 5 | points | ASSUMED | Typical LFP loses ~1-3 points a year |
| A19 | Battery runs hot: 95th percentile temperature above | 35 | °C | ASSUMED | Design choice |
| A20 | Solar not producing: performance ratio below | 0.2 | ratio | ASSUMED | Of model-expected output |
| A21 | Solar under-producing: performance ratio below | 0.7 | ratio | ASSUMED | Of model-expected output, when not explained by a full battery |
| A22 | Grid cycling: share of night readings charging from grid, then discharging with grid present | 0.05 | share | ASSUMED | Design choice |
| A23 | Lead-acid ageing proxy: rise in voltage-sag slope, first vs last quarter | 0.3 | ratio | ASSUMED | Estimate only; no BMS on lead-acid |
