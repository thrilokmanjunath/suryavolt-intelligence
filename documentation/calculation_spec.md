# Suryavolt Intelligence: advisor calculation specification (engine 2.1.0)

This is the contract both advisor implementations follow:
- `application/src/engine/index.ts` is the **product engine**.
- `backend/advisor_ref.py` is the **independent reference**.
- `tests/parity/` generates 640+ seeded scenarios plus the product demos from the reference, and fails if the product engine disagrees beyond these tolerances: ₹1 money, 0.1 h backup, 0.002 coverage, 0.1 month payback.
- Option ids, kinds, purposes, item lists, validity flags, the shortlist and the recommendation must match **exactly**.

Every number carries an evidence kind: **OBSERVED**, **CALCULATED**, **INFERRED**, **ASSUMED**, **SCENARIO** or **EXTERNAL**. Values marked ASSUMED come from `assumptions.json` and are listed in `documentation/assumptions_register.md`. The engine refuses to run if any of them is missing; it never substitutes a silent default.

## 1. Validation (no result is produced for invalid input)

| Input | Allowed | Notes |
|---|---|---|
| customer type | `existing` or `new` | An existing customer must supply their current system. |
| area | one of the 12 areas with outage data | |
| units on bill | 0 – 10,000 | |
| sanctioned load | 1 – 50 kW | |
| Gruha Jyothi free units | 0 – 200 | A warning is shown above 200 units: the whole bill is then payable. |
| roof | 0 – 50 kWp | |
| budget | ≥ 0 | |
| must-run load | 1 – 50,000 W | A warning is shown if it differs from the ticked appliances. |
| backup needed | 0 – 1,440 min | |
| appliances | watts 1 – 20,000; whole-number quantity 0 – 50 | |
| existing system | known SKU; rating 100 – 20,000 W; battery 12 – 48 V and 10 – 1,000 Ah; health 1 – 100 %; age 0 – 30 yr | Unknown battery age raises a warning, because it flatters "buy nothing". |
| measured shares and state of charge | within 0–1 or 0–100 | |

## 2. Bill (EXTERNAL: BESCOM domestic FY 2026-27)

`bill(u) = u × (5.80 + 0.35) + max(0, 150 × kW − 25 × solar_kW)`, with u ≥ 0.

Gruha Jyothi applies when entitlement > 0 and u ≤ 200: `bill = max(0, u − entitlement) × 6.15`. Above 200 units the normal bill applies.

The customer's units are **after** any solar they already own. The engine adds the existing solar back exactly once (`gross = units + existing self-use`) before evaluating any option. Existing generation is therefore never counted twice.

## 3. Energy

- **Solar yield:** `Y` kWh per kWp per year, measured on the fleet's healthy grid-tie units (CALCULATED). Monthly generation per kWp = `Y / 12`.
- **Existing panels that Fleet confirmed are not producing** (`measured.solar_fault`, from the open alert SOLAR_NOT_PRODUCING): the existing generation is the **measured** monthly output, never rating × yield. No solar purchase of any kind is generated for that home; a repair visit is offered first (section 4).
- **No-export hybrid self-use** (daily average): with generation `g`, backed-up load `l`, daytime share `s`, usable battery `b` and round-trip efficiency `r`:
  - `direct = min(g, l·s)`
  - `stored = min(g − direct, b, l·(1−s)/r)`
  - `self-use = (direct + stored·r) × 30` per month.
  - No hybrid in the fleet ever exported, so surplus beyond this is lost.
- **Grid-tie export:** `net = units − generation`. Imports are billed at retail. Exports are credited at ₹3.86/kWh, or the PM Surya Ghar band (₹2.30 / 2.48 / 2.93) when subsidised. A Gruha Jyothi home's export payment is flagged for human review.
- **Usable battery** = V × Ah / 1000 × usable ratio, then × state of health:
  - lead-acid ratio 0.8;
  - LFP ratio 1.0125 per (system voltage × Ah): above 1 because a 48 V-class LFP pack runs at 51.2 V nominal; 4.86 kWh usable is 95 % of its 5.12 kWh;
  - both ratios derived from catalogue usable kWh.
- **Backup hours** = usable × inverter efficiency (0.90) × state of charge when the cut starts ÷ must-run kW.
  - For existing customers the state of charge is the **OBSERVED** median at outage start; the worst case uses the observed 10th percentile.
  - New systems are ASSUMED full, and say so.
  - A **backup reserve** set on a settings visit (ASSUMED register value `backup_reserve_soc`, 50 %) replaces the observed charge with the reserve. No worst case is claimed: a second cut before the grid recharges the battery starts lower. Peer hybrids that let the grid charge but keep no reserve still start cuts at about 20 % (OBSERVED, shown for context, not used).
  - Backup **minutes** are computed from unrounded hours, so "30 min" never sits beside "runs out" for a 28-minute battery.
- **Outage coverage** = share of the area's measured outage events, after merging, that end before the battery does.
- **Backup needed** defaults to the area's 90th-percentile outage duration: the smallest duration whose cumulative share of events is at least 0.9.

## 4. Options generated

| Kind | When offered | Purpose |
|---|---|---|
| Keep what you have / buy nothing | always (first) | none |
| Fix: repair panels Fleet confirmed are not producing (₹600 diagnostic visit; parts quoted on site) | existing hybrid or grid-tie with `solar_fault` | savings: generation restored to rating × yield |
| Fix: move heavy appliances off backup (₹600 installer visit) | measured peak > rating ≥ must-run load (not grid-tie) | reliability |
| Fix: settings visit, keep a backup reserve (optionally also moving heavy appliances off backup) | hybrid whose observed charge at outage start is below the reserve and whose backup today is short of the need | reliability; bill computed with only (1 − reserve) of the battery cycling solar |
| Battery: replace a lead-acid bank with a larger one, or add an LFP module | same voltage, same chemistry. When the settings fix applies, the same visit also sets the reserve; when the peak exceeds the rating but the must-run fits, it also moves heavy appliances off backup (₹600 added once) | reliability, or both when hybrid bills fall |
| Inverter upgrade | current rating < 1.2 × must-run; cheapest residential model in the same family; battery replaced if the voltage changes | reliability |
| Right-size | UPS whose measured peak is < 25 % of rating; smallest cheaper pure-sine unit (never downgrades pure sine) carrying 1.2 × peak, with the cheapest bank meeting the backup need | savings: avoided replacement cost |
| New backup system | walk-in customers and grid-tie owners (a grid-tie inverter switches off in a cut); two cheapest UPS units that carry 1.2 × must-run, with the cheapest bank meeting the need | reliability |
| Solar hybrid | UPS owners and walk-ins; cheapest residential hybrid that carries 1.2 × load **and can take at least 1 kWp**, entry LFP module, panels = min(roof, PV limit) | both |
| Grid-tie rooftop solar | 1 kWp up to min(roof, sanctioned kW, 5), each with and without subsidy; never while existing panels are not producing | savings |
| Add panels to a hybrid | space left under the inverter's PV limit; never while existing panels are not producing | savings |

## 5. Money over time

- **Upfront** = catalogue hardware − subsidy (only when the subsidy option is shown) + installation quote (when typed in). An un-quoted installation is excluded and labelled "not quoted".
- **Battery replacements (ASSUMED life):** lead-acid 4 years, LFP 10 years.
  - An existing bank of age `a` is replaced at `life − a` (immediately if already past its life), then every `life` years.
  - Each replacement costs the catalogue price of the same bank.
  - Replacements falling within 5 and 10 years are added to the 5- and 10-year costs.
- **Costs are in today's money.** With annual discount rate `d` (ASSUMED register value `discount_rate_annual`, 8 %), the monthly rate is `i = (1 + d)^(1/12) − 1` and the annuity factor for `n` months is `AF(n) = (1 − (1 + i)^−n) / i` (`n` when `d = 0`).
  - **5-year cost** = upfront + AF(60) × monthly bill + Σ replacement price × (1 + d)^−t over replacements at `t < 5`.
  - **10-year cost** = upfront + AF(120) × monthly bill + Σ replacement price × (1 + d)^−t over replacements at `t < 10`.
  - The tariff is held flat. "Battery replacements in 10 years" is also shown **as paid** (undiscounted).
  - Why: undiscounted, a ₹171 gap made a ₹98,000 module beat a ₹54,000 one that also met the need (independent review, SV-0019). Above about 2.5 % a year the cheaper module wins.
- **Payback** is shown **only for savings purchases that save money**: simple (undiscounted) `upfront ÷ monthly saving`. Reliability purchases never show a payback. Instead they show how much more they cost over 10 years than doing nothing.

## 6. Decision (honest-money rule)

1. **An option meets the needs** when its rating covers the load and it gives enough backup.
   - The load is the measured peak if the existing wiring is kept, otherwise the must-run load.
   - Enough backup means it lasts at least the backup needed, and for options that keep today's battery, no more than 5 % of the home's real cuts ended with the battery empty (E03).
   - A customer who needs no backup (0 minutes) is judged on money only.
2. **Candidates** meet the needs, fit the budget, and don't depend on an unconfirmed subsidy.
3. **If "keep / buy nothing" is a candidate, it wins** unless another candidate is a ₹600 fix, or a savings option that:
   - lowers the 10-year cost by at least 5 %, **and**
   - either pays back within 84 months or is already cheaper over 5 years.
4. **Otherwise** the pick is the lowest 10-year cost. Within 2 % of that lowest cost, the option with the cheapest upfront price wins.
5. **If there are no candidates**, the result says so, with the cheapest option that would meet the needs and how far over budget it is.
6. **Shortlist** (at most 4): "keep / buy nothing", the recommendation, then the best option of each other family (a solar hybrid is its own family, not just another system). Options needing an unconfirmed subsidy are excluded.

## 7. What the engine will not do

- It invents no prices, subsidies, savings or compatibility.
- It never recommends an option that needs an unconfirmed subsidy.
- It shows no payback for a backup purchase.
- It never counts existing solar twice.
- It always shows "buy nothing" as an option.
- It never sells solar to a home whose panels Fleet has confirmed are not producing.

## 8. Inputs filled from the fleet (existing customers)

- **Must-run load** defaults to the load the unit actually carried while the grid was down (90th percentile of cut readings, `outage_load_p90_w`), capped at the rating and rounded to 10 W. Units without load metering (grid-tie) start from the walk-in appliance list. Never the yearly peak: a backup sized to the yearly peak is a sale, not a need.
- **solar_fault** = the unit has an open SOLAR_NOT_PRODUCING alert. **charger_priority** is copied from the installation record.
- The salesperson can change every input; the evidence label then changes to SCENARIO.
