"""Capture product screenshots for the deck from a local build (read-only use of the app).
Usage: python3 presentation/shots.py [base_url]"""
import asyncio, sys, os
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4180"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
os.makedirs(OUT, exist_ok=True)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2, reduced_motion="reduce")
        pg = await ctx.new_page()
        async def go(route, name, wait=1200):
            await pg.goto(BASE + route, wait_until="networkidle"); await pg.wait_for_timeout(wait)
            await pg.screenshot(path=f"{OUT}/{name}.png")
        await go("/#/fleet", "fleet")
        await go("/#/fleet/SV-0018", "device", 1800)
        await go("/#/market", "market", 1500)
        await go("/#/advisor", "advisor_start")
        for label, name in [("Walk-in customer", "advisor_walkin"), ("Oversized UPS", "advisor_sv0047")]:
            await pg.goto(BASE + "/#/advisor", wait_until="networkidle"); await pg.wait_for_timeout(800)
            await pg.get_by_text(label, exact=False).first.click(); await pg.wait_for_timeout(1200)
            await pg.screenshot(path=f"{OUT}/{name}.png", full_page=True)
        await b.close()
asyncio.run(main())
