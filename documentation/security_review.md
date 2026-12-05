# Suryavolt Intelligence: security and privacy review

Scope: the static web app at https://suryavolt-intelligence.vercel.app, its public data bundle, the offline single-file advisor and the repository. The review was done on 5 December 2026: an independent reviewer agent used the live site plus automated checks. Findings below are from that review and the checks re-run after the fixes.

## Verdict

**Low risk for a public demo on fictional data. Not ready for real customer data without sign-in.**

## What was checked

| Check | Result |
|---|---|
| Script injection: `dangerouslySetInnerHTML` / `innerHTML` in the app's own code | none found; all text rendered as text |
| Free-text fields (reviewer name, notes) with `<img onerror=…>` | rendered inert |
| Content-Security-Policy (live) | `default-src 'self'; script-src 'self'`, no framing (`frame-ancestors 'none'`), no plugins |
| Other headers (live) | X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy, HSTS (2 years, preload) |
| Source maps, `.env.local`, `.vercel/project.json`, `vercel.json` on the live site | all 404 |
| Secrets in the built JavaScript and in git history (token, key, secret, VERCEL, private keys, cloud keys) | none |
| Spreadsheet formula injection in CSV exports | cells starting with `= + - @` are prefixed with `'` |
| Offline file | makes no network requests (tested with all network blocked) |
| Review log | stored in this browser only and labelled "on this device only"; a second browser sees nothing |

## Privacy

- **Not published:** installation coordinates, customer names or contacts (none exist in the source), raw 5-minute telemetry.
- **Kept out of the repository:** the v1 output `household_fingerprint.csv`, which holds per-installation latitude and longitude. It stays local and is listed in `.gitignore`. A scan confirmed none of its coordinate values appear in any committed file.
- **Raw data** is never modified and never committed.

## Open risks (accepted for the demo, must be fixed before real data)

1. **Per-unit daily data is public.** Anyone with the link can read each unit's daily load, outage and charge series, plus its area, model, install date and household archetype (for example "someone home by day"). On real data that combination could identify a home. **Fix:** Vercel deployment protection or sign-in before real data.
2. **Decisions are not traceable to a person.** The reviewer name is free text in the browser's local storage. **Fix:** sign-in plus a shared, append-only decision log.
3. **Data is served to any origin** (`Access-Control-Allow-Origin: *` on static files). This is harmless while the data is public; remove it together with item 1.

## Operational notes

- Deploy from a clean copy of `dist` with `.vercelignore` (see `deployment/README.md`). In the first deploy, `vercel link` wrote a `.env.local` token into the deploy folder. It was not uploaded (the live site returns 404 for it) and has been deleted.
- Repository commits carry no credentials. The `.gitignore` excludes `.env*`, `.vercel/`, caches and raw data.
- The Vercel account does not yet have two-factor authentication. Turning it on is recommended: https://vercel.com/account/settings/authentication
