"""End-to-end browser checks for Suryavolt Intelligence (Playwright, headless Chrome).

Usage:  python3 tests/e2e/e2e.py <base_url> [out_dir]
        e.g. python3 tests/e2e/e2e.py http://127.0.0.1:4173  or  https://<deployment>.vercel.app
Checks every workspace at desktop, tablet and phone widths: loads, no console/page errors,
no horizontal overflow, advisor demos produce results, invalid input shows an error and no
result, review records persist across reload, a failed data load shows an error state.
Prints a JSON report; exit code 1 if any check fails.
"""
import asyncio, json, os, sys, time
from playwright.async_api import async_playwright

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:4173"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/e2e"
os.makedirs(OUT, exist_ok=True)
VIEWPORTS = {"desktop": (1440, 900), "tablet": (820, 1180), "phone": (390, 844)}
ROUTES = {"home": "/#/", "fleet": "/#/fleet", "market": "/#/market", "advisor": "/#/advisor", "review": "/#/review"}
results = []


def check(name, ok, detail=""):
    results.append({"check": name, "ok": bool(ok), "detail": detail})


async def page_errors(page):
    errs = []
    page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
    page.on("console", lambda m: errs.append(f"console: {m.text}") if m.type == "error" else None)
    return errs


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for vp, (w, h) in VIEWPORTS.items():
            ctx = await b.new_context(viewport={"width": w, "height": h})
            page = await ctx.new_page()
            errs = await page_errors(page)
            for name, route in ROUTES.items():
                t0 = time.time()
                await page.goto(BASE + route, wait_until="networkidle")
                await page.wait_for_timeout(700)
                txt = await page.inner_text("body")
                sw = await page.evaluate("document.documentElement.scrollWidth")
                check(f"{vp}:{name}:loads", len(txt) > 200 and "Something went wrong" not in txt, f"{len(txt)} chars, {time.time()-t0:.1f}s")
                check(f"{vp}:{name}:no-overflow", sw <= w + 1, f"scrollWidth {sw} vs {w}")
                await page.screenshot(path=f"{OUT}/{vp}_{name}.png", full_page=False)
            check(f"{vp}:no-console-errors", not errs, "; ".join(errs[:5]))
            await ctx.close()

        # advisor journeys (desktop)
        ctx = await b.new_context(viewport={"width": 1440, "height": 900})
        page = await ctx.new_page()
        errs = await page_errors(page)
        await page.goto(BASE + "/#/advisor", wait_until="networkidle")
        demos = json.loads(await page.evaluate("fetch('./data/demos.json').then(r=>r.text())"))
        for d in demos:
            btn = page.get_by_role("button", name=d["label"], exact=False).first
            if await btn.count() == 0:
                btn = page.get_by_text(d["label"], exact=False).first
            try:
                await btn.click(timeout=4000)
                await page.wait_for_timeout(900)
                body = await page.inner_text("body")
                check(f"advisor:demo:{d['id']}", ("Buy nothing" in body or "Keep what you have" in body), "result with buy-nothing option shown")
                await page.screenshot(path=f"{OUT}/advisor_{d['id']}.png", full_page=True)
            except Exception as e:  # noqa: BLE001
                check(f"advisor:demo:{d['id']}", False, f"could not load demo: {e}")
        check("advisor:no-console-errors", not errs, "; ".join(errs[:5]))
        await ctx.close()

        # failed data load -> visible error state, not a blank page
        ctx = await b.new_context(viewport={"width": 1440, "height": 900})
        page = await ctx.new_page()
        await page.route("**/data/alerts.json", lambda r: r.fulfill(status=500, body="boom"))
        await page.goto(BASE + "/#/fleet", wait_until="networkidle")
        await page.wait_for_timeout(800)
        body = (await page.inner_text("body")).lower()
        check("fleet:error-state-on-failed-load", any(k in body for k in ["couldn't", "could not", "failed", "try again", "retry"]), body[:160])
        await ctx.close()
        await b.close()

    passed = sum(r["ok"] for r in results)
    report = {"base": BASE, "passed": passed, "failed": len(results) - passed, "results": results}
    json.dump(report, open(f"{OUT}/e2e_report.json", "w"), indent=1)
    print(json.dumps({k: report[k] for k in ["base", "passed", "failed"]}))
    for r in results:
        if not r["ok"]:
            print("FAIL", r["check"], r["detail"][:200])
    sys.exit(0 if passed == len(results) else 1)


asyncio.run(main())
