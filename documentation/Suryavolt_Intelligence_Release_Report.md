# Suryavolt Intelligence: release verification report (v2.1)

Date: 5 December 2026. Live: https://suryavolt-intelligence.vercel.app. Code: https://github.com/thrilokmanjunath/suryavolt-intelligence.

This report lists what was checked and how. Passed, failed and unverified items are kept separate. Nothing is marked passed unless the check was run and its output seen.

## 1. Passed (run, output seen)

| Area | Check | Result |
|---|---|---|
| Types | `npm run typecheck` (strict TypeScript) | clean |
| Advisor parity | 644 seeded scenarios, Python reference vs TypeScript engine, 4,106 options compared | 0 disagreements |
| Python tests | `pytest tests/python tests/advisor`: data bundle schemas, validation, outage detection, 18 advisor regressions | 53 passed |
| Frontend tests | `vitest`: market re-weighting (incl. tied ranks), review log, formatting | 11 passed |
| Browser, live site | `tests/e2e/e2e.py` against the production URL: 5 workspaces at 1440, 820 and 390 px, no sideways overflow, no console errors, 4 advisor demos, forced data-load failure shows an error state | 39 of 39 |
| Fleet sweep | Advisor run on all 54 fleet units with default inputs | every unit gets an answer; 0 dead-ends |
| Notebook | `Silent_Fleet_v2.ipynb` executed end to end from the raw data | 12 code cells, 0 errors; its area ranking is identical to the shipped bundle |
| Offline advisor | Single HTML file opened from disk with all network blocked | works; 0 requests |
| Deck | PPTX schema validation against the CHRIST template; LibreOffice render | passed; 5 slides; 5-page PDF |
| Live exposure | `.env.local`, `.vercel/project.json`, `.vercelignore`, `vercel.json` on the live site | all 404 |
| Live headers | CSP, X-Frame-Options DENY, HSTS preload, nosniff | present |
| Secrets | Scan of git history, `dist` and exports for token, key and private-key patterns | none |
| Independent review | An independent reviewer used the live product and checked 12 alert/advisor claims against raw CSVs | all numerical claims verified; 5 issues raised, all addressed (section 3) |

## 2. Failed during the release (found, fixed, re-run)

| What failed | Cause | Fix |
|---|---|---|
| Advisor sold panels to a home with confirmed dead solar (SV-0002) | Engine used rated kWp, ignored Fleet's alert | Alerts feed the advisor; repair visit first, no solar offered |
| ₹600 settings visit rested on 2 homes, one with dead panels | Peer-group SoC used as a promise | Replaced by a labelled backup-reserve assumption; peer groups exclude dead-solar units |
| 10-year cost flipped on a ₹171 gap | Undiscounted costs | Discounted at 8 %/yr (register); regression test added |
| 2 fleet units had "nothing fits" | No battery option fixing both causes; hybrid shortlist limited | Battery options bundle the reserve and load fix; hybrids need ≥ 1 kWp; grid-tie owners get backup options |
| Market invented an order between equal scores | `rank(method="first")` | Equal displayed scores share a rank |
| Local test asserted the old undiscounted formula | Test written for v2.0 | Updated, plus a zero-rate limit test |
| `vercel link` wrote a token file into the deploy folder (first deploy) | CLI behaviour | Never uploaded (404 verified); file deleted; deploys now use a clean folder and `.vercelignore` |

## 3. Review findings and status

| Finding | Status |
|---|---|
| P0 advisor ignores Fleet's confirmed solar fault | Fixed, tested |
| P1 settings visit evidence | Fixed: ASSUMED reserve, technician confirms |
| P1 undiscounted costs / tie rule | Fixed (8 %); near-ties still break to the cheaper upfront price |
| P2 shrinkage flattens "wrongly sized" | Flagged in the product; indicator not removed |
| P2 advisor dead-ends | Fixed |
| P3 rounding, ₹5.80 display, model copy, nested ridge LOO, LFP ratio note | Fixed |
| Public per-unit data, free-text reviewer name | **Open** (see section 5) |

## 4. Unverified

- The PPTX has not been opened in Microsoft PowerPoint, only validated against the schema and rendered in LibreOffice (fonts may differ slightly; the template's Archivo and IBM Plex fonts are not installed here).
- Phone layout was tested at 390 px in a desktop browser, not on a physical phone.
- No automated accessibility audit (axe or similar). Keyboard focus and contrast were reviewed by eye only.
- The 8 % discount rate and the 50 % backup reserve are assumptions. The recommendations depend on them; no technician has confirmed the reserve works on these inverter models.
- Battery life (lead-acid 4 years, LFP 10 years) is an assumption; SV-0047's saving rests on it.
- Alerts are rules on 12 months of data ending 30 April 2026. No failure labels exist, so detection accuracy is unmeasured.
- Area ranking rests on 3 to 7 customers per area. Ranks are ranges, not verdicts.
- The Vercel account has no two-factor authentication yet (recommended by Vercel).

## 5. Known limitations and open risks

1. Per-unit daily data is public on the demo. Needs sign-in before any real data.
2. Review decisions are stored in the browser only; the reviewer name is free text.
3. Static site: no server-side authorization, audit log, RAG or agents exist.

## 6. Feature status against the V2 enterprise brief

| Capability | Status |
|---|---|
| Fleet, Market, Customer Advisor, Decision Review workspaces | **Implemented** |
| Deterministic advisor with independent reference and parity test | **Implemented** |
| Evidence labels, trust index, quarantine log | **Implemented** |
| Analytics pipeline, notebook, bundle schemas | **Implemented** |
| CHRIST deck (5 slides), pitch, Q&A, offline advisor, CSV exports | **Implemented** |
| Dark theme, system theme | Planned |
| Multilingual (English, Kannada, Hindi) | Planned |
| Area map | Planned (a list with rank ranges exists) |
| Sign-in, role-based access, server-side audit | Planned (needs an identity provider decision) |
| Knowledge Assistant (RAG), agents, model gateway | Planned (needs a model provider decision) |
