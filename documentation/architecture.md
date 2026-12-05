# Suryavolt Intelligence: architecture

**From energy telemetry to intelligent decisions.** The product turns 12 months of 5-minute telemetry from 54 connected units into three decisions:
- who needs service;
- where to sell what;
- what a customer should buy, which may be nothing.

Every consequential step ends with a person.

```mermaid
flowchart LR
  subgraph RAW["Raw data (read-only, never modified)"]
    D[devices.csv]:::raw
    C[catalogue.csv]:::raw
    T1["telemetry fw 1.x CSV (12 units)"]:::raw
    T2["telemetry fw 2.x CSV (42 units)"]:::raw
  end
  subgraph PIPE["analytics/suryavolt (Python)"]
    A1[Firmware adapters<br/>UTC→IST, °F→°C, sign flip, code map]
    A2[Validation + quarantine log<br/>duplicates, clock resets, sentinels]
    A3[Daily feature store<br/>54 units × 365 days]
    A4[Models<br/>solar expected yield · anomaly · archetypes<br/>battery-wear drivers · outage stats]
    A5[Decision rules<br/>alerts with evidence and confidence]
    A6[Area intelligence<br/>empirical-Bayes shrinkage, rank intervals]
  end
  subgraph BUNDLE["Versioned data bundle (JSON, schema-checked, no coordinates, no raw telemetry)"]
    B[(manifest · devices · daily/* · alerts · areas<br/>catalogue · tariffs · assumptions · demos · models)]
  end
  subgraph APP["application/ (Vite + React + TypeScript, static)"]
    W1[Fleet Intelligence]
    W2[Market Intelligence]
    W3[Customer Advisor]
    W4[Decision Review]
    E[[Advisor engine<br/>src/engine — the only copy the product runs]]
  end
  REF[[backend/advisor_ref.py<br/>independent reference]]
  GOLD[(tests/fixtures/advisor_golden.json<br/>640+ scenarios)]
  HUMAN((Service manager · salesperson · reviewer))
  RAW --> A1 --> A2 --> A3 --> A4 --> A5 --> B
  A3 --> A6 --> B
  B --> W1 & W2 & W3
  W3 --> E
  REF --> GOLD -. parity test: 0 disagreements allowed .-> E
  W1 & W3 --> W4 --> HUMAN
  classDef raw fill:#eef2f6,stroke:#9aa7b4
```

## Boundaries

| Layer | Owns | Never does |
|---|---|---|
| Firmware adapters | Converting each gateway format into the canonical schema | Guessing unknown error codes (kept as `RAW_n`) |
| Validation and quarantine | Every repair, logged in `manifest.quarantine` with row counts | Interpolating missing data |
| Feature store and models | Measured features, model scores, and their governance (`indicators.json`, `model_cards.md`) | Failure prediction (no failure labels exist) |
| Decision rules | Alerts with an evidence kind on every item, persistence, confidence, call script and "what it is not" | Confirming a finding on Low-trust data, except for fault codes the unit itself raised |
| Advisor engine | Deterministic money and engineering calculations (`calculation_spec.md`) | Inventing prices, subsidies, savings or compatibility |
| UI components | Presentation, navigation, review capture | Business calculations (they live in `src/engine` and `src/lib`) |
| Decision Review | A human decision on every consequential recommendation, with its reason | Pre-filling approvals, or implying that local records are shared |

## Why static

- The analysis is batch (12 months of history), so precomputing it is correct.
- The advisor is pure arithmetic over the catalogue and tariffs, so it runs in the browser, works offline, and is instant.
- A server would add cost, cold starts and attack surface, and would add no accuracy.
- A shared, authenticated review log (Postgres behind login) is the first server feature a production rollout would need. It is designed for but not built: the review log is labelled "stored on this device only".

## Hosting

- Vercel, static deployment, with security headers in `deployment/vercel.json`: CSP, nosniff, frame-deny and permissions policy.
- The bundle carries only area-level location data and daily aggregates.
- The offline fallback is `exports/Suryavolt_Intelligence_offline_advisor.html`, a single file that runs from disk.
