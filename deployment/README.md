# Suryavolt Intelligence: deployment

Production: https://suryavolt-intelligence.vercel.app (Vercel team `thrilok-m`, project `suryavolt-intelligence`).

The product is a static site: the built app plus the JSON data bundle. It has no server, database or secrets.

## Deploy a new version

```bash
cd application
npm ci
npm run build                                  # typecheck + vite build -> dist/
rm -rf /tmp/sv_release && cp -r dist /tmp/sv_release
cp ../deployment/vercel.json /tmp/sv_release/
printf '.env*\n.vercel\n' > /tmp/sv_release/.vercelignore
cd /tmp/sv_release && npx vercel@latest deploy --prod
```

Deploy from a **clean copy** of `dist`, never from the repository. `vercel link` writes a `.env.local` with a short-lived token into the folder it runs in. The `.vercelignore` above keeps such files out, and the release check below confirms they return 404.

## Check the live site

```bash
python3 tests/e2e/e2e.py https://suryavolt-intelligence.vercel.app
curl -sI https://suryavolt-intelligence.vercel.app/ | grep -iE "content-security|x-frame|strict-transport"
for p in .env.local .vercel/project.json vercel.json; do curl -s -o /dev/null -w "$p %{http_code}\n" https://suryavolt-intelligence.vercel.app/$p; done   # all 404
```

## Headers (`vercel.json`)

| Header | Value |
|---|---|
| Content-Security-Policy | scripts and data from this origin only; no framing; no plugins |
| X-Frame-Options | DENY |
| X-Content-Type-Options | nosniff |
| Referrer-Policy | strict-origin-when-cross-origin |
| Permissions-Policy | camera, microphone and geolocation off |
| Strict-Transport-Security | set by Vercel (2 years, preload) |

Hashed assets are cached as immutable. Data files are cached for 5 minutes, so a new bundle shows up quickly.

## Offline copy

`npm run build:offline` writes a single HTML file containing the app and its data, with no network calls (`exports/Suryavolt_Intelligence_offline_advisor.html`). Use it where the live site can't be reached.

## Before real customer data

Turn on Vercel deployment protection or put the site behind sign-in. The public demo serves each unit's daily aggregates, which would identify homes if the data were real. See `documentation/security_review.md`.
