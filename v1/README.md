# The Silent Fleet: Suryavolt household intelligence

Three decision engines on one shared foundation, built from 12 months of 5-minute telemetry from 54 connected units.

| Question (Meera) | Output | File |
|---|---|---|
| Who will have a bad experience, and what do we say? | Call list with reason codes, evidence, confirmed vs suspected, call script, technician flag, approval columns | `outputs/call_list.csv` |
| Where do we sell, what, and why? | Area ranking, segment, products, opportunity score, rank stability, confidence | `outputs/area_ranking.csv` |
| "So what should I buy?" | Deterministic purchase advisor, including **buy nothing**, demonstrated on 3 real households | `advisor_tool/index.html`, `outputs/demo_results.json` |

## Run it

```bash
pip install pandas numpy pytest          # Python 3.10+; node only needed for the parity test
python -m silent_fleet.pipeline <path/to/silent_fleet_data> outputs   # ~30 s, ~2 GB RAM
python advisor_tool/build.py outputs      # builds the self-contained advisor page
SF_DATA=<path/to/silent_fleet_data> pytest -q tests                   # 9 tests
python slides/build_slides.py <tool_screenshot.png>                   # slides.html (PDF via any browser print)
```

On Kaggle or Colab, open `Silent_Fleet.ipynb`, set `DATA_DIR`, and Run All.

## Layout

```
silent_fleet/
  config.py     every threshold, tariff and price assumption, tagged OBSERVED / EXTERNAL / ASSUMED
  ingest.py     fw 2.x reader, fw 1.x adapter (UTC->IST, F->C, current sign, numeric codes), validation log
  features.py   Household Energy Behaviour Fingerprint (FINGERPRINT_DOC lists every formula), Telemetry Trust Index
  health.py     reason-code rules -> call list (no black-box score)
  market.py     area aggregation, opportunity score, 2,000-weighting rank-stability test, segments
  advisor.py    bill model, Gruha Jyothi, net metering, PM Surya Ghar, compatibility, payback, honest-money rule
  pipeline.py   end-to-end run + three demo households (MEASURED vs SCENARIO inputs labelled)
advisor_tool/   engine.js (1:1 port of advisor.py, parity-tested), template.html, build.py -> index.html
slides/         build_slides.py -> slides.html -> Silent_Fleet_5_slides.pdf (every number read from outputs/)
tests/          conversion, bill, subsidy, advisor invariants, Python/JS parity, output coverage
PITCH_AND_QA.md three-minute pitch, judge Q&A, what not to claim
```

## Key design decisions

- **Rebuild from all 54 CSVs**, not the platform parquet: the parquet is identical to the 42 fw 2.x files and leaves out the 12 fw 1.x units.
- **Nothing is interpolated.** Exact duplicates are dropped; conflicting duplicates keep the first reading; clock-reset rows (year 2000) are quarantined; sensor sentinels (SoC 255 %, -40 °C) are blanked; unknown 1.x codes 17 and 33 are kept as `RAW_n`.
- **A power cut** is mains under 150 V *while the unit reports*. A missing reading breaks the run, so offline time never counts as an outage.
- **Telemetry Trust Index** = 100 × coverage × validity × continuity × integrity (see `features.trust_index`). Low trust caps every finding at "suspected".
- **No supervised model:** there are no failure labels. The call list's reviewer/decision/outcome columns start collecting them.
- **Advisor:** every rupee is deterministic code. "Buy nothing" is the baseline. A savings purchase must pay back within 7 years and cut the 10-year cost by at least 5 %. Subsidy-dependent options are never the pick until eligibility is confirmed.
- **Hybrid solar model** (hybrids never export): the model is within 11.5 % (median) of measured output on 22 working hybrids, with a +4.4 % bias (`outputs/hybrid_model_calibration.csv`).

## External sources (Part 4)

- BESCOM domestic tariff FY 2026-27: Rs 5.80/kWh energy charge, 35 paise surcharge, Rs 150/kW/month fixed charge (Rs 145 + Rs 5), and a Rs 25/kW fixed-charge rebate for rooftop solar. Source: KERC multi-year tariff order, 27 Mar 2025, as reported by PTI/ThePrint and Deccan Herald.
- KERC DSPV order effective 25 Aug 2026: Rs 3.86/kWh export without subsidy; Rs 2.30 / 2.48 / 2.93 under PM Surya Ghar. Source: srtpv.bescom.org, "KERC Tariff Order from 25.08.2026".
- PM Surya Ghar central financial assistance: Rs 30,000/kW for the first 2 kW, Rs 18,000 for the 3rd kW, capped at Rs 78,000.
- Gruha Jyothi: zero bill up to the entitlement; above it, pay only the excess units while use stays at or under 200; above 200 units the whole bill is payable.
- Excluded, so savings are conservative: electricity tax, and the FY24-25 true-up (56 p/unit, based on past use).

## Known limitations

- 3–7 units per area: the ranking reflects existing customers' needs, not market size.
- Lead-acid health is an estimate (voltage-sag proxy); 18 older UPS models report no fault codes.
- Installation cost for batteries and inverters is not in the catalogue, so it is shown as "quote needed".
- Tariff is held flat over 10 years; battery replacements are not costed.
