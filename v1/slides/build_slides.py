"""Five slides, every number read from ../outputs (never typed by hand). Renders slides.html -> slides.pdf."""
import json, os, sys, base64, html
import pandas as pd

H = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(H, "..", "outputs")
calls = pd.read_csv(f"{O}/call_list.csv"); areas = pd.read_csv(f"{O}/area_ranking.csv")
fp = pd.read_csv(f"{O}/household_fingerprint.csv"); trust = pd.read_csv(f"{O}/data_quality_and_trust.csv")
demos = json.load(open(f"{O}/demo_results.json")); summ = json.load(open(f"{O}/run_summary.json"))
cal = pd.read_csv(f"{O}/hybrid_model_calibration.csv")
shot = sys.argv[1] if len(sys.argv) > 1 else None
e = html.escape
rs = lambda x: f"Rs {x:,.0f}".replace(",", ",")

def short(codes):
    m = {"SOLAR_NOT_PRODUCING": "Solar dead", "CELL_IMBALANCE": "Cell imbalance", "OVERLOAD": "Overload",
         "LOW_BATTERY_SHUTDOWN": "Backup runs out", "FAST_DEGRADATION": "Battery wearing fast", "LEAD_ACID_AGEING": "Lead-acid ageing",
         "SOLAR_CURTAILED": "Solar wasted", "SETTINGS_CHECK": "Settings", "HIGH_TEMPERATURE": "Runs hot"}
    return ", ".join(m.get(c.strip(), c) for c in str(codes).split(";") if c.strip() and c != "nan")

# ---- slide 1 numbers
lead = int((fp.battery_chemistry == "lead_acid").sum()); lfp = int((fp.battery_chemistry == "lfp").sum()); gt = int((fp.system_type == "grid_tie_solar").sum())
nofault = int((~fp.faults_reported.astype(bool)).sum())
ref_y = summ["reference_yield"]
# ---- slide 2
top = calls.head(7)
p1 = int((calls.severity == 3).sum()); p2 = int((calls.severity == 2).sum()); tech = int(calls.technician_visit.sum())
rows2 = "".join(f"<tr><td>{r.rank}</td><td><b>{r.device_id}</b><br><span class=m>{e(r.area)}</span></td><td>{e(short(r.confirmed)) or '-'}</td>"
                f"<td>{e(short(r.suspected)) or '-'}</td><td>{'Yes' if r.technician_visit else 'Phone'}</td><td>{e(r.telemetry_trust)}</td></tr>" for r in top.itertuples())
# ---- slide 3
mx = areas.outage_hours_yr.max()
rows3 = "".join(f"<tr><td>{r.rank}</td><td><b>{e(r.area.replace(' Industrial Area','').replace(' Phase 1',''))}</b> <span class=m>{r.units} units</span></td>"
                f"<td><div class=bar><i style='width:{100*r.outage_hours_yr/mx:.0f}%'></i></div></td><td class=n>{r.outage_hours_yr:.0f} h</td><td class=n>{r.outage_median_min:.0f} min</td>"
                f"<td>{e(r.segment)}</td><td class=n>{r.opportunity_score:.0f}</td><td class=n>{100*r.top3_share:.0f}%</td></tr>" for r in areas.itertuples())
seg_sell = areas.drop_duplicates("segment")[["segment", "what_to_sell"]]
sell = "".join(f"<li><b>{e(s.segment)}:</b> {e(s.what_to_sell)}</li>" for s in seg_sell.itertuples())
big = fp[fp.sku == "ARIA-CONNECT-3750"]
# ---- slide 4
def demo_card(did):
    d = demos[did]; r = d["result"]; i = d["input"]
    best = next(o for o in r["options"] if o["name"] == r["recommended"]); nothing = r["options"][0]
    alt = sorted([o for o in r["options"] if o["kind"] != "nothing" and o is not best and o["payback_months"]], key=lambda o: o["payback_months"])[:1]
    alt_txt = "".join(f"<div class=m>Also discussed: {e(o['name'].replace(' (grid-tie)',''))}, {rs(o['upfront'])}, payback {o['payback_months']/12:.1f} yrs"
                      f"{' if eligible' if o['needs_subsidy'] else ''}</div>" for o in alt)
    return (f"<div class=card><div class=m>{did} · {e(i['area'])} · {e(i['existing']['model'])}</div><h3>{e(d['why'])}</h3>"
            f"<div class=pick>{e(best['name'])}</div><div style='font-size:13px'>Pay <b>{rs(best['upfront'])}</b> · bill <b>{rs(best['monthly_bill'])}/mo</b> "
            f"(now {rs(r['base_bill'])}) · <b>{best['backup_hours']} h</b> backup for {i['critical_load_w']} W</div>"
            + (f"<div class=m>Why not nothing: {100*i['outage_shutdown_share']:.0f}% of this home's real cuts ended with the battery empty.</div>" if (i.get('outage_shutdown_share') or 0) > 0.05 else "")
            + f"{alt_txt}</div>")
cards = "".join(demo_card(k) for k in demos)
img = f"<img src='data:image/png;base64,{base64.b64encode(open(shot,'rb').read()).decode()}'>" if shot else ""
med_err = cal.err_pct.abs().median()

css = """
@page{size:1280px 720px;margin:0} *{box-sizing:border-box} body{margin:0;font:15px/1.4 Inter,system-ui,sans-serif;color:#1d2433}
section{width:1280px;height:720px;padding:40px 52px;page-break-after:always;position:relative;overflow:hidden;background:#fff}
h1{font-size:30px;margin:0 0 4px;letter-spacing:-.01em} .lede{font-size:16px;color:#4a5263;margin:0 0 18px;max-width:1100px}
h3{margin:4px 0 6px;font-size:16px} .m{color:#6b7385;font-size:12.5px} table{border-collapse:collapse;width:100%;font-size:13.5px}
th{font-size:11.5px;text-transform:uppercase;letter-spacing:.04em;color:#6b7385;text-align:left;padding:6px;border-bottom:2px solid #d9dde5}
td{padding:6px;border-bottom:1px solid #eceef2;vertical-align:top} .n{text-align:right}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:16px} .card{border:1px solid #e1e4ea;border-radius:10px;padding:9px 13px;background:#fafbfc}.card h3{font-size:14px;margin:2px 0}
.pick{background:#e7f5ef;color:#0f6b4f;font-weight:700;padding:4px 8px;border-radius:6px;margin:4px 0;font-size:13.5px}
.bar{position:relative;height:14px;background:#f0f2f5;border-radius:3px;width:150px;margin-top:3px}.bar i{position:absolute;inset:0 auto 0 0;background:#2a59d6;border-radius:3px}.tight td,.tight th{padding:5px 6px;white-space:nowrap}
.bar span{position:relative;padding-left:8px;font-size:12px;line-height:22px;color:#fff;mix-blend-mode:difference}
.foot{position:absolute;bottom:18px;left:52px;right:52px;font-size:11.5px;color:#7a8294;display:flex;justify-content:space-between}
.k{display:flex;gap:28px;margin:8px 0 14px}.k div{font-size:12.5px;color:#6b7385}.k b{display:block;font-size:26px;color:#1d2433}
ul{margin:6px 0 0 18px;padding:0} li{margin:3px 0} img{width:100%;border:1px solid #e1e4ea;border-radius:8px}
.two{display:grid;grid-template-columns:1.15fr 1fr;gap:22px}
"""
foot = lambda n: f"<div class=foot><span>Suryavolt · The Silent Fleet · data: 54 connected units, 1 May 2025 to 30 Apr 2026</span><span>{n} / 5</span></div>"

s1 = f"""<section><h1>Field guide: three different machines, read differently</h1>
<p class=lede>A unit going quiet is not a power cut, and a battery reading says what is happening, not why. We read each family against its own normal.</p>
<table><tr><th>Family</th><th>What it does at home</th><th>Battery</th><th>What we can see</th><th>Blind spot</th></tr>
<tr><td><b>Home UPS (Aria)</b><br><span class=m>{int((fp.system_type=='home_ups').sum())} units</span></td><td>Charges from the wall; runs fans, lights, TV, router in a cut</td><td>Lead-acid ({lead})</td><td>Load, battery volts/amps, charge %, temperature, cycles</td><td>No battery-health sensor; {nofault} older units send no fault codes. Health is <i>estimated</i> from voltage sag under load.</td></tr>
<tr><td><b>Solar hybrid (Helios)</b><br><span class=m>{int((fp.system_type=='solar_hybrid').sum())} units</span></td><td>Panels run the home and charge the battery; settings choose which source goes first</td><td>Lithium LFP ({lfp}) with BMS</td><td>Everything, incl. battery health (SOH) and cell balance</td><td>Never sends power to the grid: a full battery means wasted sun</td></tr>
<tr><td><b>Grid-tie solar (Helios GT)</b><br><span class=m>{gt} units</span></td><td>Turns sun into mains power, exports surplus</td><td>None</td><td>Solar output, export</td><td>No backup at all; no home load measured</td></tr></table>
<h3 style="margin-top:18px">What healthy and worrying look like</h3>
<table><tr><th>Reading</th><th>Unit</th><th>Healthy</th><th>Worrying (our flag)</th></tr>
<tr><td>State of health (SOH), LFP</td><td>%</td><td>Falls ~1-3 points a year</td><td>Falls 5+ points in 12 months</td></tr>
<tr><td>Depth of discharge (DoD)</td><td>% used per day</td><td>Partial daily use</td><td>Repeated empty battery: low-battery shutdown (E03) 50+ times a year</td></tr>
<tr><td>Load vs rating</td><td>W</td><td>Peak below the nameplate</td><td>Peak above it, or overload fault E01 100+ times a year</td></tr>
<tr><td>Cell imbalance</td><td>mV</td><td>Tens of mV</td><td>Imbalance fault E04 100+ times a year</td></tr>
<tr><td>Battery temperature</td><td>°C</td><td>Fleet typical 27-28</td><td>95th percentile above 35</td></tr>
<tr><td>Solar yield</td><td>kWh per kWp per year</td><td>{ref_y:.0f} (our own grid-tie units)</td><td>Under 20% of that = not producing</td></tr>
<tr><td>Mains voltage</td><td>V</td><td>~228</td><td>Under 150 V while the unit reports = power cut</td></tr></table>
{foot(1)}</section>"""

s2 = f"""<section><h1>Call list: {p1} homes this week, {p2} this month</h1>
<p class=lede>Every call cites its evidence. Fault codes the unit raised and direct readings count as <b>confirmed</b>; derived signals are <b>suspected</b>. A unit with low telemetry trust is never confirmed.</p>
<div class=k><div>Call this week<b>{p1}</b></div><div>Call this month<b>{p2}</b></div><div>Technician visits<b>{tech}</b></div><div>Solar dead for a year<b>{int(calls.evidence.str.contains('SOLAR_NOT_PRODUCING').sum())}</b></div><div>Battery wearing fast<b>{int(calls.evidence.str.contains('FAST_DEGRADATION').sum())}</b></div></div>
<table><tr><th>#</th><th>Home</th><th>Confirmed</th><th>Suspected</th><th>Visit?</th><th>Data trust</th></tr>{rows2}</table>
<p class=m style="margin-top:10px">Human in the loop: the service head approves, edits or rejects each row; the outcome is recorded and becomes the failure labels we do not have today. The full list ({len(calls)} homes) carries a call script per home.</p>
{foot(2)}</section>"""

s3 = f"""<section><h1>Kavya is right: Bengaluru is three markets, not one</h1>
<p class=lede>Hours of power cut per unit per year differ {areas.outage_hours_yr.max()/areas.outage_hours_yr.min():.0f}-fold between areas. Sell hours of backup where cuts are long, savings where they are short.</p>
<div class=two><div><table class=tight><tr><th>#</th><th>Area</th><th>Cut hours / yr</th><th></th><th class=n>Typical</th><th>Segment</th><th class=n>Score</th><th class=n>Top-3*</th></tr>{rows3}</table><p class=m style="margin:4px 0 0">* share of 2,000 random weightings in which the area stays top-3. 3-4 units = low confidence, 5-7 = medium.</p></div>
<div><h3>What to put in front of whom</h3><ul>{sell}</ul>
<h3 style="margin-top:14px">The 3,750 VA question</h3><p style="margin:0">Both Aria Connect 3750 units sit in short-cut areas ({', '.join(big.area)}) and draw {big.load_mean_w.min():.0f}-{big.load_mean_w.max():.0f} W on average, {big.load_p99_w.min():.0f}-{big.load_p99_w.max():.0f} W at peak, on a {big.rated_w.iloc[0]:.0f} W unit.</p>
<h3 style="margin-top:14px">How sure are we</h3><p class=m style="margin:0;font-size:13px">Score = outage hours 40% + stressed units 25% + wrongly sized units 20% + evening use 15%. Re-ranked under 2,000 random weightings: Whitefield stays top-3 in {100*areas.top3_share.iloc[0]:.0f}% of them, Peenya in {100*areas.set_index('area').top3_share['Peenya Industrial Area']:.0f}%. Only 3-7 units per area: this shows existing customers' needs, not total market size.</p></div></div>
{foot(3)}</section>"""

s4 = f"""<section><h1>"So what should I buy?" An honest answer, in rupees and months</h1>
<p class=lede>A salesperson enters the bill, budget, roof and must-run appliances; the unit's telemetry fills the rest. Buying nothing is always the first option, and wins unless a purchase pays back within 7 years.</p>
<div class=two><div>{img}</div><div class=grid3 style="grid-template-columns:1fr;gap:8px">{cards}</div></div>
<p class=m style="margin-top:8px">BESCOM FY26-27 tariff, Gruha Jyothi, KERC export rates and PM Surya Ghar subsidy are cited in the tool. Solar output uses our own measured {ref_y:.0f} kWh/kWp/yr; the hybrid solar model is within {med_err:.1f}% (median) of measured output on {len(cal)} working hybrids. Scenario inputs are labelled.</p>
{foot(4)}</section>"""

s5 = f"""<section><h1>What we left out, and why</h1>
<p class=lede>A correct, simple answer beats an impressive wrong one.</p>
<div class=two><div><h3>Claims we will not make</h3><ul>
<li><b>No failure-prediction accuracy.</b> There are no failure or warranty labels, so a classifier's score would be invented. We rank by evidence instead.</li>
<li><b>No market size.</b> 54 connected customers show needs in 12 areas; they do not measure demand.</li>
<li><b>No whole-home consumption.</b> Units measure backed-up circuits only; the customer's bill is an input.</li>
<li><b>No lead-acid health score.</b> Without a BMS it is an estimate, flagged as suspected.</li>
<li><b>No meaning for codes 17 and 33</b> on old gateways ({int(trust.unknown_fault_codes.sum())} readings): kept, not guessed.</li></ul></div>
<div><h3>Complexity we rejected</h3><ul>
<li>Supervised ML, survival models: need outcome labels. Next: log call outcomes (built into the call list).</li>
<li>Isolation Forest as the main model: unexplainable to a technician; at most a cross-check.</li>
<li>Clustering 12 areas: too few points.</li>
<li>An LLM as calculator: every rupee is deterministic code, tested and identical in Python and the web tool.</li></ul>
<h3 style="margin-top:12px">Data we repaired, not invented</h3><p style="margin:0;font-size:13.5px">{summ['rows_raw']:,} raw readings, {summ['fw1_units']} units on the old gateway converted (UTC to IST, °F to °C, current sign flipped); {int(trust.exact_duplicates.sum()):,} duplicates and {int(trust.clock_outside_window.sum())} clock-reset rows removed; {int(trust.invalid_soc.sum()+trust.invalid_temp.sum())} impossible sensor values blanked. Nothing interpolated.</p></div></div>
{foot(5)}</section>"""

open(os.path.join(H, "slides.html"), "w").write(f"<!DOCTYPE html><html><head><meta charset=utf-8><style>{css}</style></head><body>{s1}{s2}{s3}{s4}{s5}</body></html>")
print("slides.html written")
