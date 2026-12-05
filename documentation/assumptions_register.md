# Suryavolt Intelligence: assumptions register

Generated from `application/public/data/assumptions.json`, the register the product engine reads. The engine refuses to run if a required entry is missing. Change a value in `analytics/suryavolt/config.py` or `export.py`, rerun the pipeline, and every answer follows.

- **ASSUMED**: a planning choice, labelled as such in the product.
- **CALCULATED** / **OBSERVED**: measured from the fleet.
- **EXTERNAL**: a published tariff or subsidy (see `tariffs.json` for sources).

Entries changed after the independent review (engine 2.1.0):
- `discount_rate_annual`: new. 10-year costs are in today's money.
- `backup_reserve_soc`: new. Replaces a 2-unit peer group as the basis of the settings visit.
- `hybrid_topup_soc_*` and `hybrid_gridfirst_soc_*`: now exclude units whose solar is not producing. They are shown for context only.
- `lfp_usable_per_kwh_nominal`: relabelled. A value above 1 is explained by the 51.2 V nominal pack.

| id | What it is | Value | Kind | Used in | Source / rationale |
|---|---|---|---|---|---|
| `inverter_efficiency` | Inverter battery-to-AC efficiency | 0.9 ratio | ASSUMED | advisor | Typical pure-sine inverter; not in catalogue |
| `rte_lead_acid` | Round-trip efficiency, lead-acid | 0.8 ratio | ASSUMED | advisor | Typical flooded lead-acid |
| `rte_lfp` | Round-trip efficiency, LFP | 0.92 ratio | ASSUMED | advisor | Typical LiFePO4 |
| `life_lead_acid_years` | Service life, lead-acid battery | 4 years | ASSUMED | advisor | Planning assumption for 10-year cost |
| `life_lfp_years` | Service life, LFP battery | 10 years | ASSUMED | advisor | Planning assumption for 10-year cost |
| `inverter_headroom` | Inverter sized at this multiple of must-run load | 1.2 x | ASSUMED | advisor | Headroom for start-up surges |
| `max_payback_months` | Savings purchase recommended only if it pays back within | 84 months | ASSUMED | advisor | Honest-money rule |
| `max_shutdown_share` | Existing battery does not cover outages if more cuts than this ended in shutdown | 0.05 share | ASSUMED | advisor | Independent review finding (SV-0019) |
| `min_saving_share_10y` | A savings purchase must cut the 10-year cost by at least | 0.05 share | ASSUMED | advisor | Avoid selling for trivial savings |
| `daytime_load_share_default` | Daytime share of use when no telemetry exists | 0.45 share | ASSUMED | advisor | Close to the fleet median measured daytime share |
| `solar_yield_kwh_per_kwp` | Solar output per kWp per year (healthy grid-tie units, median) | 1506.05 kWh/kWp/yr | CALCULATED | advisor | Measured on Suryavolt's own grid-tie units, May 2025-Apr 2026 |
| `lead_usable_per_kwh_nominal` | Usable share of nominal kWh, lead-acid | 0.8 ratio | CALCULATED | advisor | Catalogue: TallTubular 100Ah 12V = 0.96 kWh usable |
| `lfp_usable_per_kwh_nominal` | Usable kWh per (system voltage x Ah), LFP | 1.0125 ratio | CALCULATED | advisor | Catalogue: LithiumCore 48V-class 100Ah = 4.86 kWh usable. Above 1 because a 48 V-class LFP pack runs at 51.2 V nominal (5.12 kWh); 4.86 kWh is 95% of that. |
| `outage_threshold_v` | Mains below this voltage while reporting = power cut | 150 V | ASSUMED | advisor | No readings exist between 50 and 150 V |
| `outage_gap_merge_slots` | Missing readings bridged inside an outage | 3 readings | ASSUMED | advisor | Only when both sides are below 150 V |
| `tti_gap_full_penalty_h` | Trust Index: a one-week silence halves continuity | 168 hours | ASSUMED | advisor | Design choice |
| `tti_integrity_scale` | Trust Index integrity penalty per share of affected rows | 10 x | ASSUMED | advisor | Proportional; floored at 0.85 |
| `tariff_escalation` | Tariff change per year in 10-year costs | 0 % per year | ASSUMED | advisor | Flat: conservative for solar |
| `discount_rate_annual` | Discount rate for 10-year costs (money today is worth more than money later) | 0.08 per year | ASSUMED | advisor | Opportunity cost of household money, set near typical Indian deposit and home-loan rates. At 0% the advisor favours bigger upfront purchases. |
| `backup_reserve_soc` | Backup reserve set on a settings visit (battery stops running the house at this charge) | 0.5 share | ASSUMED | advisor | Technician's setting on solar-first hybrids; keeps this much charge for cuts. Confirmed on site; a second cut before the grid recharges starts lower. |
| `hybrid_topup_soc_median` | Battery charge when a cut starts, hybrids that charge from the grid (median) | 20.05 % | OBSERVED | advisor | Pooled SoC at outage start over 318 outage events from 4 solar-hybrid units that charge from the grid (rule: recorded charger_priority solar_and_utility OR observed night grid-charging >= 5% of night readings). Per unit: SV-0016 (not recorded) median 20%; SV-0032 (not recorded) median 20%; SV-0034 (solar_and_utility) median 20%; SV-0035 (solar_and_utility) median 86%. Caution: grid-cycling units drain the battery at night, so this peer group mixes full and near-empty starts. Excluded because their solar is not producing: SV-0002, SV-0018, SV-0021. |
| `hybrid_topup_soc_p10` | Battery charge when a cut starts, hybrids that charge from the grid (10th percentile) | 18.9 % | OBSERVED | advisor | Pooled SoC at outage start over 318 outage events from 4 solar-hybrid units that charge from the grid (rule: recorded charger_priority solar_and_utility OR observed night grid-charging >= 5% of night readings). Per unit: SV-0016 (not recorded) median 20%; SV-0032 (not recorded) median 20%; SV-0034 (solar_and_utility) median 20%; SV-0035 (solar_and_utility) median 86%. Caution: grid-cycling units drain the battery at night, so this peer group mixes full and near-empty starts. Excluded because their solar is not producing: SV-0002, SV-0018, SV-0021. |
| `hybrid_gridfirst_soc_median` | Battery charge when a cut starts, hybrids set grid-first (median) | 85.95 % | OBSERVED | advisor | Pooled SoC at outage start over 94 events from 1 solar-hybrid units recorded as utility_first (SV-0035): the grid runs the home, so the battery is kept charged for cuts. Peer group is small (< 3 units). Excluded because their solar is not producing: SV-0002, SV-0018, SV-0021. |
| `hybrid_gridfirst_soc_p10` | Battery charge when a cut starts, hybrids set grid-first (10th percentile) | 52.58 % | OBSERVED | advisor | Pooled SoC at outage start over 94 events from 1 solar-hybrid units recorded as utility_first (SV-0035): the grid runs the home, so the battery is kept charged for cuts. Peer group is small (< 3 units). Excluded because their solar is not producing: SV-0002, SV-0018, SV-0021. |
| `A01` | Mains below this voltage while the unit reports = power cut | 150 V | ASSUMED | outages, advisor | Observed gap in the voltage distribution: no readings between 50 V and 150 V (independent review) |
| `A02` | Missing readings bridged inside an outage when both sides are below 150 V | 3 readings (15 min) | ASSUMED | outages | Short upload gaps split about 1% of events; a longer gap is treated as unknown, never as outage |
| `A03` | Inverter battery-to-AC efficiency | 0.9 ratio | ASSUMED | advisor backup hours | Typical pure-sine inverter efficiency; not in catalogue |
| `A04` | Round-trip efficiency, lead-acid | 0.8 ratio | ASSUMED | advisor solar-through-battery savings | Typical flooded lead-acid charge/discharge efficiency |
| `A05` | Round-trip efficiency, LFP | 0.92 ratio | ASSUMED | advisor solar-through-battery savings | Typical LiFePO4 round-trip efficiency |
| `A06` | Service life, lead-acid battery | 4 years | ASSUMED | advisor 10-year cost | Planning assumption; replace when age reaches this |
| `A07` | Service life, LFP battery | 10 years | ASSUMED | advisor 10-year cost | Planning assumption |
| `A08` | Inverter sized at this multiple of the must-run load | 1.2 x | ASSUMED | advisor compatibility | Headroom for start-up surges |
| `A09` | A savings purchase is recommended only if it pays back within | 84 months | ASSUMED | advisor recommendation | Honest-money rule |
| `A10` | Existing battery does not 'cover' outages if more cuts than this ended in low-battery shutdown | 0.05 share | ASSUMED | advisor backup check | Independent review finding on SV-0019 |
| `A11` | Daytime share of use when no telemetry exists | 0.45 share | ASSUMED | advisor walk-in | Close to the fleet median of measured daytime share |
| `A12` | Tariff held flat for 10 years | 0 % per year | ASSUMED | advisor 10-year cost | Conservative for solar |
| `A13` | Trust Index: a one-week silence halves continuity | 168 hours | ASSUMED | trust | Design choice |
| `A14` | Trust Index integrity penalty per share of affected rows (re-anchored rows count half) | 10 x | ASSUMED | trust | Proportional to rows affected; floored at 0.85 (v1 used a flat x0.9) |
| `A15` | Overload pattern: unit-raised E01 readings per year | 100 readings | ASSUMED | alerts | About 8 hours a year |
| `A16` | Low-battery shutdown pattern: E03 readings per year | 50 readings | ASSUMED | alerts | Design choice |
| `A17` | Cell-imbalance pattern: E04 readings per year | 100 readings | ASSUMED | alerts | Design choice |
| `A18` | Fast LFP degradation: SOH loss per year | 5 points | ASSUMED | alerts | Typical LFP loses ~1-3 points a year |
| `A19` | Battery runs hot: 95th percentile temperature above | 35 °C | ASSUMED | alerts | Design choice |
| `A20` | Solar not producing: performance ratio below | 0.2 ratio | ASSUMED | alerts, solar | Of model-expected output |
| `A21` | Solar under-producing: performance ratio below | 0.7 ratio | ASSUMED | alerts, solar | Of model-expected output, when not explained by a full battery |
| `A22` | Grid cycling: share of night readings charging from grid, then discharging with grid present | 0.05 share | ASSUMED | alerts | Design choice |
| `A23` | Lead-acid ageing proxy: rise in voltage-sag slope, first vs last quarter | 0.3 ratio | ASSUMED | alerts | Estimate only; no BMS on lead-acid |
