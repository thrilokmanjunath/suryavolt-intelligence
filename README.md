# Suryavolt Intelligence
### From energy telemetry to intelligent decisions.

**Live:** https://suryavolt-intelligence.vercel.app &nbsp;·&nbsp; **Deck:** `presentation/Suryavolt_Intelligence_CHRIST.pdf` &nbsp;·&nbsp; **Pitch and Q&A:** `presentation/Suryavolt_Intelligence_Pitch_and_QA.md` &nbsp;·&nbsp; **Release report:** `documentation/Suryavolt_Intelligence_Release_Report.md`

Suryavolt has 12 months of five-minute readings from 54 connected inverters across two gateway generations. Suryavolt Intelligence turns them into three decisions, each with its evidence attached and a person approving the action:

| Decision | Workspace | Who acts |
|---|---|---|
| Which customers are about to have a bad experience, and what do we say? | **Fleet Intelligence**: prioritised alerts, device history, evidence, technician recommendation | Service manager approves dispatch |
| Where should we sell, and what? | **Market Intelligence**: area ranking with observed vs adjusted values, uncertainty and sample-size warnings, re-weightable | Regional sales head |
| What should this customer buy? (it may be nothing) | **Customer Advisor**: 7-step guided journey for existing and walk-in customers | Salesperson confirms before quoting |
| Did a person decide? | **Decision Review**: every recommendation, decision, reason and outcome | Reviewer; outcomes become future labels |

## Layout

```
submission/
  application/      web app (Vite + React + TypeScript); src/engine = the advisor engine the product runs
  analytics/        Python pipeline (package `suryavolt`): adapters, validation, features, models, alerts, areas, bundle
  backend/          advisor_ref.py — independent Python reference used to check the engine (parity)
  data_contracts/   contract.ts (canonical types) + JSON Schemas for every bundle file
  notebooks/        Silent_Fleet_v2.ipynb — the notebook deliverable (runs the pipeline end to end)
  tests/            python/ (pipeline + data regressions), advisor/ (calculation regressions),
                    parity/ (640+ scenario Python↔TypeScript check), e2e/ (browser journeys)
  documentation/    architecture, calculation spec, data dictionary, model cards, indicators,
                    design system, assumptions, security review, release report
  deployment/       vercel.json (security headers) and deployment steps
  presentation/     CHRIST-format 5-slide deck (PPTX + PDF), build_deck.py, pitch and judge Q&A
  exports/          offline advisor (single HTML file), call list CSV, area ranking CSV
  v1/               the original hackathon submission, preserved unchanged
```

## Run from a clean start

```bash
# 1. Data → validated bundle (about 2 minutes; raw files are never modified)
pip install pandas numpy scipy scikit-learn statsmodels pyarrow jsonschema pytest
python3 -m suryavolt.pipeline <path/to/silent_fleet_data> application/public/data      # run from analytics/

# 2. Tests
python3 -m pytest -q tests/python tests/advisor
python3 tests/parity/make_golden.py && npx tsx tests/parity/parity.ts     # Python ↔ TypeScript parity

# 3. App
cd application && npm ci && npm run build && npm test     # static site in application/dist
npm run build:offline                                     # single-file offline advisor
python3 -m http.server 4173 -d dist                        # open http://127.0.0.1:4173

# 4. Browser checks
python3 tests/e2e/e2e.py http://127.0.0.1:4173
```

## Principles the code enforces

- **Evidence kinds on every number:** OBSERVED, CALCULATED, INFERRED, ASSUMED, SCENARIO, EXTERNAL.
- **No failure prediction.** The data has no failure labels. Models are used where they can be checked: solar expected output (time-split validation), anomaly scores (checked against the units' own fault codes; weak, so context only), behaviour archetypes (silhouette and stability) and battery-wear drivers (nested leave-one-out).
- **Honest-money advisor.** "Buy nothing" is always an option and often the answer:
  - reliability purchases never show a payback;
  - subsidies are never assumed;
  - battery replacements are costed;
  - existing solar is never counted twice;
  - 10-year costs are in today's money (discount rate in the assumptions register);
  - a home whose panels Fleet has confirmed dead is offered a repair visit, never more solar.
- **Humans decide.** Dispatch, quotes and uncertain findings go to Decision Review. Review records are stored on the device that made them and say so.
- **Privacy.** The deployed bundle has no coordinates and no raw telemetry, only area-level and daily aggregates.

See `documentation/Suryavolt_Intelligence_Release_Report.md` for what was verified, what failed and what remains unverified, and `documentation/assumptions_register.md` for every assumption the answers rest on.
