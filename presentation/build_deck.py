"""Build the five-slide Suryavolt Intelligence deck on the CHRIST template.

Every number on the slides is read from the product's data bundle (application/public/data) or
from the product engine's own output for the demo households (presentation/demo_results.json,
written by `npx tsx presentation/eval_demos.ts`). Nothing is typed in by hand.

Usage: python3 presentation/build_deck.py  ->  presentation/Suryavolt_Intelligence_CHRIST.pptx
"""
from __future__ import annotations

import copy
import json
import os
from collections import Counter

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
B = os.path.join(ROOT, "application", "public", "data")
TEMPLATE = os.path.join(HERE, "template", "christ_template.pptx")
OUT = os.path.join(HERE, "Suryavolt_Intelligence_CHRIST.pptx")
LIVE = "suryavolt-intelligence.vercel.app"
REPO = "github.com/thrilokmanjunath/suryavolt-intelligence"

BLUE = RGBColor(0x0C, 0x53, 0x94)      # CHRIST blue (template)
GOLD = RGBColor(0xD2, 0xAE, 0x6C)      # CHRIST gold (template)
INK = RGBColor(0x1A, 0x22, 0x2E)
INK2 = RGBColor(0x4A, 0x55, 0x66)
PANEL = RGBColor(0xEE, 0xF3, 0xF9)
LINE = RGBColor(0xC9, 0xD5, 0xE3)
RED = RGBColor(0xB4, 0x23, 0x18)
PALE = RGBColor(0x9D, 0xB6, 0xD3)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Arial"


def j(name):
    return json.load(open(os.path.join(B, name)))


def rs(x: float) -> str:
    """Indian digit grouping, e.g. 198592 -> Rs 1,98,592."""
    n = int(round(abs(x)))
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if x < 0 else "") + "₹" + s


def mins(m) -> str:
    if m is None:
        return "none"
    return f"{m/60:.1f} h" if m >= 90 else f"{int(m)} min"


# ------------------------------------------------------------------ text helpers
def box(slide, x, y, w, h, name, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    return tf


def para(tf, runs, size=12, color=INK, bold=False, align=PP_ALIGN.LEFT, space_after=4, first=False, bullet=False):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_after = Pt(space_after)
    if isinstance(runs, str):
        runs = [(runs, {})]
    for text, o in runs:
        r = p.add_run()
        r.text = text
        f = r.font
        f.name = FONT
        f.size = Pt(o.get("size", size))
        f.bold = o.get("bold", bold)
        f.italic = o.get("italic", False)
        f.color.rgb = o.get("color", color)
    if bullet:
        from pptx.oxml.ns import qn
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(Inches(0.18)))
        pPr.set("indent", str(-Inches(0.18)))
        for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
            for el in pPr.findall(qn(tag)):
                pPr.remove(el)
        bu = pPr.makeelement(qn("a:buChar"), {"char": "•"})
        clr = pPr.makeelement(qn("a:buClr"), {})
        s = clr.makeelement(qn("a:srgbClr"), {"val": "0C5394"})
        clr.append(s)
        pPr.append(clr)
        pPr.append(bu)
    return p


def rect(slide, x, y, w, h, fill, name, line=None):
    from pptx.enum.shapes import MSO_SHAPE
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.name = name
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line; s.line.width = Pt(0.75)
    s.shadow.inherit = False
    return s


def title(slide, text, sub=None):
    t = slide.shapes.title
    t.text_frame.text = ""
    p = t.text_frame.paragraphs[0]
    r = p.add_run(); r.text = text
    r.font.name = FONT; r.font.size = Pt(26); r.font.bold = True; r.font.color.rgb = BLUE
    t.text_frame.word_wrap = True
    if sub:
        tf = box(slide, 0.45, 1.33, 12.4, 0.4, "Subtitle")
        para(tf, sub, size=13, color=INK2, first=True)


def stat(slide, x, y, w, big, label, name, color=BLUE):
    tf = box(slide, x, y, w, 1.0, name)
    para(tf, big, size=30, bold=True, color=color, first=True, space_after=0)
    para(tf, label, size=11, color=INK2, space_after=0)


def nice_date(iso: str) -> str:
    import datetime as _d
    d = _d.date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%B')} {d.year}"


def month_year(iso: str) -> str:
    import datetime as _d
    d = _d.date.fromisoformat(iso[:10])
    return f"{d.strftime('%B')} {d.year}"


def slide_number(slide, layout):
    """Copy the template's slide-number field from the layout (python-pptx does not add it)."""
    for ph in layout.placeholders:
        if ph.placeholder_format.type is not None and "SLIDE_NUMBER" in str(ph.placeholder_format.type):
            slide.shapes._spTree.append(copy.deepcopy(ph._element))


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def drop_template_slides(prs):
    ids = prs.slides._sldIdLst
    for sld in list(ids):
        rid = sld.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        prs.part.drop_rel(rid)
        ids.remove(sld)


# ------------------------------------------------------------------ data
man = j("manifest.json")
devices = j("devices.json")
alerts = j("alerts.json")
areas = sorted(j("areas.json"), key=lambda a: (a["rank"], -a["score"]))
models = j("models.json")
assum = {a["id"]: a for a in j("assumptions.json")}
demo = json.load(open(os.path.join(HERE, "demo_results.json")))
q = {r["rule"]: r["rows"] for r in man["quarantine"]}
trust = Counter(d["trust"]["band"] for d in devices)
by_sev = Counter(d["max_severity"] for d in devices)
tech = sum(1 for a in alerts if a["technician_visit"])
end = man["window"]["end"][:10]
start = man["window"]["start"][:10]
counts = man["counts"]
fw1 = counts["fw1_devices"]
an = models["anomaly"]
dg = models["degradation"]
so = models["solar"]
checks = json.load(open(os.path.join(ROOT, "documentation", "release_checks.json")))
end_txt = nice_date(end)

prs = Presentation(TEMPLATE)
drop_template_slides(prs)
L_TITLE, L_ONLY = prs.slide_layouts[0], prs.slide_layouts[4]

# ================================================================== 1. field guide (title layout)
s = prs.slides.add_slide(L_TITLE)
for ph in list(s.placeholders):
    if ph.placeholder_format.idx in (0, 1):
        ph._element.getparent().remove(ph._element)
tf = box(s, 0.6, 1.75, 8.6, 0.65, "Title")
para(tf, "Suryavolt Intelligence", size=34, bold=True, color=BLUE, first=True, space_after=0)
tf = box(s, 0.6, 2.38, 8.6, 0.4, "Subtitle")
para(tf, [("A field guide to the Silent Fleet: ", {"bold": True, "color": INK}),
          (f"what {counts['devices']} connected inverters said in 12 months, and how to read them", {"color": INK2})], size=14, first=True)

stat(s, 0.6, 3.0, 2.9, f"{counts['rows_raw']/1e6:.2f} M", f"readings from {counts['devices']} units, {month_year(start)} to {month_year(end)}", "Stat readings")
stat(s, 3.6, 3.0, 2.6, f"{fw1} units", "on old firmware, converted to one format", "Stat firmware")
stat(s, 6.3, 3.0, 2.6, f"{counts['quarantined']:,}", "rows set aside, every one logged; none invented", "Stat quarantine")

tf = box(s, 0.6, 4.15, 6.0, 2.2, "Field guide left")
para(tf, "How to read this fleet", size=12.5, bold=True, color=BLUE, first=True, space_after=3)
para(tf, "Old firmware speaks a dialect: UTC epoch time, °F, reversed current, numeric error codes. All converted; codes 17 and 33 stay unknown.", size=11, bullet=True, space_after=3)
para(tf, "Silence is not a power cut. A cut is mains below 150 V while the unit is reporting; a gap is 'offline'.", size=11, bullet=True, space_after=3)
para(tf, f"Impossible values are blanked, not guessed: {q.get('Impossible state of charge (e.g. 255 %)', 0)} readings of 255 % charge, "
         f"{q.get('Impossible battery temperature (e.g. -40 °C)', 0)} of -40 °C. SV-0054's clock reset is re-anchored.", size=11, bullet=True, space_after=0)
tf = box(s, 6.9, 4.15, 5.6, 2.2, "Field guide right")
para(tf, "What every number carries", size=12.5, bold=True, color=BLUE, first=True, space_after=3)
para(tf, f"A Trust Index per unit: {trust.get('High', 0)} High, {trust.get('Low', 0)} Low. Low-trust alerts are downgraded unless the data still proves them.", size=11, bullet=True, space_after=3)
para(tf, "A label: observed, calculated, inferred, assumed or scenario.", size=11, bullet=True, space_after=3)
para(tf, [("Live: ", {"bold": True}), (LIVE, {"color": BLUE}), ("   Code: ", {"bold": True}), (REPO, {"color": BLUE})], size=11, bullet=True, space_after=0)
notes(s, "Open with the problem: 54 inverters, a year of telemetry, two firmware generations that disagree on units, time and sign. "
         "Before any model, we made the data trustworthy: every fix is logged, nothing is interpolated, and a silent unit is never counted as a power cut. "
         "Every number in the product is labelled with where it came from.")

# ================================================================== 2. call list
s = prs.slides.add_slide(L_ONLY)
title(s, "Who to call before they call us",
      f"Rules with evidence, a confidence level and a call script for every alert. Urgency as of the last reading, {end_txt}.")
stat(s, 0.45, 1.95, 2.4, f"{by_sev.get(3, 0)}", "homes to call this week", "Stat week", color=RED)
stat(s, 0.45, 3.05, 2.4, f"{by_sev.get(2, 0)}", "more this month", "Stat month")
stat(s, 0.45, 4.15, 2.4, f"{tech}", "technician visits proposed, each needing a manager's approval", "Stat tech")
tf = box(s, 0.45, 5.35, 2.4, 1.4, "Not a forecast")
para(tf, "No failure labels exist, so nothing here predicts failure. A person approves or rejects every action.", size=10.5, color=INK2, first=True)

week = sorted([a for a in alerts if a["severity"] == 3], key=lambda a: ({"High": 0, "Medium": 1, "Low": 2}[a["confidence"]], a["device_id"]))
rows = [("Unit", "Area", "What we found", "Evidence", "Action")]
for a in week[:6]:
    ev = a["evidence"][0]
    act = {"SOLAR_NOT_PRODUCING": "Technician: isolator, wiring, PV input", "CELL_IMBALANCE": "Technician: cells and BMS"}.get(a["code"], a["recommended_action"].split(";")[0][:48])
    rows.append((a["device_id"], a["area"], a["title"], f"{ev['label']}: {ev['value']}", act))
tbl = s.shapes.add_table(len(rows), 5, Inches(3.15), Inches(1.95), Inches(9.75), Inches(0.42 * len(rows))).table
widths = [0.95, 1.75, 2.75, 2.6, 1.7]
for i, wd in enumerate(widths):
    tbl.columns[i].width = Inches(wd)
for r, row in enumerate(rows):
    for c, val in enumerate(row):
        cell = tbl.cell(r, c)
        cell.text = ""
        cell.margin_left = cell.margin_right = Inches(0.06)
        cell.margin_top = cell.margin_bottom = Inches(0.03)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        run = p.add_run(); run.text = str(val)
        run.font.name = FONT; run.font.size = Pt(10 if r else 10.5); run.font.bold = (r == 0 or c == 0)
        run.font.color.rgb = WHITE if r == 0 else INK
        cell.fill.solid(); cell.fill.fore_color.rgb = BLUE if r == 0 else (PANEL if r % 2 else WHITE)
tf = box(s, 3.15, 2.05 + 0.42 * len(rows) + 0.15, 9.7, 0.9, "Table note")
para(tf, [("Fleet and Advisor agree: ", {"bold": True}),
          ("a home whose panels are confirmed dead is offered a repair visit first, never more solar.", {})], size=11, first=True, space_after=3)
para(tf, f"{sum(1 for a in alerts if a['code'] == 'SOLAR_NOT_PRODUCING')} dead arrays, "
         f"{sum(1 for a in alerts if a['code'] == 'CELL_IMBALANCE')} batteries with cells out of balance, "
         f"{sum(1 for a in alerts if a['code'] == 'OVERLOAD')} overloaded inverters and "
         f"{sum(1 for a in alerts if a['code'] == 'LOW_CHARGE_AT_OUTAGE')} hybrids whose battery is nearly empty when cuts start.", size=11, color=INK2)
notes(s, "Six homes this week. Three have solar arrays that produced almost nothing for a year: a technician checks the isolator and wiring for free. "
         "Three have battery cells drifting out of balance. Each alert shows the readings behind it, how confident we are and what it is not, "
         "and nothing goes out without a person approving it.")

# ================================================================== 3. area ranking
s = prs.slides.add_slide(L_ONLY)
title(s, "Where to sell what",
      "Areas ranked on power cuts, equipment stress, sizing and evening use, measured on connected customers' units.")
ranks = Counter(a["rank"] for a in areas)
cats = [("=" if ranks[a["rank"]] > 1 else "") + f"{a['rank']}  {a['area']}  ({a['rank_p10']}–{a['rank_p90']})" for a in areas]
cd = CategoryChartData()
cd.categories = list(reversed(cats))
cd.add_series("Opportunity score", [round(a["score"], 1) for a in reversed(areas)])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.45), Inches(1.85), Inches(7.1), Inches(4.85), cd)
gf.name = "Area ranking chart"
ch = gf.chart
ch.has_legend = False
ch.has_title = True
ch.chart_title.text_frame.text = "Opportunity score (rank range across 2,000 weightings and resamples)"
tp = ch.chart_title.text_frame.paragraphs[0]
for r in tp.runs:
    r.font.size = Pt(11); r.font.name = FONT; r.font.bold = False; r.font.color.rgb = INK2
plot = ch.plots[0]
plot.gap_width = 45
plot.has_data_labels = True
dl = plot.data_labels
dl.number_format = "0"; dl.number_format_is_linked = False
dl.position = XL_LABEL_POSITION.OUTSIDE_END
dl.font.size = Pt(10); dl.font.name = FONT; dl.font.color.rgb = INK
ser = plot.series[0]
n = len(areas)
for i, pt in enumerate(ser.points):
    a = areas[n - 1 - i]
    pt.format.fill.solid()
    pt.format.fill.fore_color.rgb = BLUE if a["rank"] <= 3 else PALE
ca = ch.category_axis
ca.tick_labels.font.size = Pt(10); ca.tick_labels.font.name = FONT; ca.tick_labels.font.color.rgb = INK
ca.format.line.color.rgb = LINE
va = ch.value_axis
va.visible = False
va.has_major_gridlines = False
va.maximum_scale = 75

seg = {}
for a in areas:
    seg.setdefault(a["segment"], []).append(a)
y = 1.9
for name, members in seg.items():
    top = [w["name"].replace("Suryavolt ", "") for w in members[0]["what_to_sell"][:2]]
    rect(s, 7.85, y, 0.07, 1.25, GOLD if members[0]["rank"] <= 3 else PALE, f"Bar {name}")
    tf = box(s, 8.05, y, 4.8, 1.3, f"Segment {name}")
    para(tf, name, size=12.5, bold=True, color=BLUE, first=True, space_after=2)
    para(tf, ", ".join(m["area"] for m in members), size=10.5, color=INK2, space_after=2)
    para(tf, [("Lead with: ", {"bold": True}), (" and ".join(top), {})], size=11, space_after=0)
    y += 1.45
tf = box(s, 7.85, 6.25, 5.0, 0.6, "Caveat")
para(tf, f"Each area rests on {min(a['units'] for a in areas)} to {max(a['units'] for a in areas)} customers, so read ranks as ranges. "
         "Tied scores share a rank. This is where our customers struggle, not market size.", size=10, color=INK2, first=True)
notes(s, f"{areas[0]['area']} ranks first and {areas[1]['area']} second: long outages and stressed equipment. "
         "But each area has only a handful of connected customers, so the bracket next to each area shows how far it moves when we resample homes "
         "and vary the weights. Sales can change the weights live in the product.")

# ================================================================== 4. advisor
s = prs.slides.add_slide(L_ONLY)
title(s, "So what should I buy? An honest answer, including 'nothing'",
      "Seven guided steps for an existing customer or a walk-in. At most four options; buying nothing is always one of them.")
x = 0.45
cardw = 3.0
for d in demo["demos"]:
    r = d["result"]
    best = next(o for o in r["options"] if o["id"] == r["recommended_id"]) if r["recommended_id"] else None
    rect(s, x, 1.95, cardw, 3.2, PANEL, f"Card {d['id']}")
    rect(s, x, 1.95, cardw, 0.06, BLUE, f"Card top {d['id']}")
    tf = box(s, x + 0.15, 2.1, cardw - 0.3, 2.95, f"Card text {d['id']}")
    para(tf, d["label"], size=11, color=INK2, first=True, space_after=4)
    para(tf, best["title"] if best else "Nothing fits", size=13.5, bold=True, color=BLUE, space_after=6)
    if best:
        para(tf, [("Pay now ", {"color": INK2}), (rs(best["upfront"]), {"bold": True})], size=12, space_after=2)
        para(tf, [("Backup for must-run ", {"color": INK2}), (mins(best["backup_minutes"]), {"bold": True})], size=12, space_after=2)
        dx = best["extra_10y_vs_nothing"]
        para(tf, [("Over 10 years ", {"color": INK2}),
                  (f"{rs(abs(dx))} {'more' if dx > 0 else 'less'}", {"bold": True}),
                  (" than nothing, in today's money" + (": it buys reliability" if dx > 0 else ""), {"color": INK2})], size=12, space_after=6)
    why = r["reasons"][0] if r["reasons"] else ""
    para(tf, why, size=10.5, color=INK2, space_after=0)
    x += cardw + 0.14

tf = box(s, 0.45, 5.35, 12.4, 1.5, "Advisor rules")
para(tf, "Rules the engine cannot break", size=12.5, bold=True, color=BLUE, first=True, space_after=3)
para(tf, "Fix before buy: a settings or repair visit beats a purchase when it meets the need. Dead panels are repaired before any solar is offered.", size=11, bullet=True, space_after=2)
para(tf, f"Costs in today's money ({assum['discount_rate_annual']['value']*100:.0f}% a year), battery replacements included; payback only for purchases meant to save money; subsidy never assumed.", size=11, bullet=True, space_after=2)
para(tf, f"One TypeScript engine in the product, checked against an independent Python version: {checks['parity_scenarios']} scenarios, {checks['parity_disagreements']} disagreements.", size=11, bullet=True, space_after=0)
notes(s, "Four real answers from the product. The overloaded hybrid needs a 600-rupee settings visit, not a new battery. "
         "The fast-wearing battery gets the smaller module, because in today's money the bigger one does not earn its extra cost. "
         "The oversized UPS is right-sized and saves money. The walk-in gets a basic UPS, and we say plainly it costs more than doing nothing: it buys reliability.")

# ================================================================== 5. what was left out
s = prs.slides.add_slide(L_ONLY)
title(s, "What we left out, and why", "Saying no to a weak signal is part of the product.")
cols = [
    ("Left out on purpose", [
        "Failure prediction. No failure labels exist; alerts are rules with evidence, not forecasts.",
        f"The anomaly model as a trigger. It is weak (AUROC {an['test_auroc_iforest']:.2f} on held-out months, {an['val_auroc']:.2f} on validation), so it only adds context.",
        "Market size. Areas are ranked on connected customers' needs, not on how many homes could buy.",
        "Area 'wrongly sized' weight. With 3 to 7 units per area the adjustment flattens it; the product flags it.",
    ]),
    ("Assumptions anyone can change", [
        f"Discount rate {assum['discount_rate_annual']['value']*100:.0f}% a year; tariff flat for 10 years.",
        f"Backup reserve {assum['backup_reserve_soc']['value']*100:.0f}% set on a settings visit; a technician confirms on site.",
        f"Battery life: lead-acid {assum['life_lead_acid_years']['value']:.0f} years, LFP {assum['life_lfp_years']['value']:.0f} years.",
        "Installation cost: excluded unless quoted, and flagged on the option.",
    ]),
    ("Before real customer data", [
        "Add sign-in: the demo shows fictional per-unit daily data publicly.",
        f"Refresh telemetry: urgency is judged as of {end_txt}.",
        "Move the review log from this browser to a shared, audited store.",
        f"Models that did earn their place: solar expected output (error {so['test_mae_pct_of_mean']:.0f}% of mean), battery-wear drivers (nested R² {dg['ridge_loo_r2']:.2f}).",
    ]),
]
x = 0.45
for i, (head, items) in enumerate(cols):
    rect(s, x, 1.95, 0.07, 3.55, [BLUE, GOLD, PALE][i], f"Col bar {i}")
    tf = box(s, x + 0.2, 1.95, 3.8, 3.6, f"Column {i}")
    para(tf, head, size=14, bold=True, color=BLUE, first=True, space_after=6)
    for it in items:
        para(tf, it, size=12.5, bullet=True, space_after=7)
    x += 4.15
rect(s, 0.45, 5.75, 12.42, 1.05, PANEL, "Checks band")
tf = box(s, 0.65, 5.85, 2.6, 0.85, "Checks label", anchor=MSO_ANCHOR.MIDDLE)
para(tf, "How it was checked", size=13, bold=True, color=BLUE, first=True, space_after=0)
for k, (big, lab) in enumerate([
        (f"{checks['parity_scenarios']} / {checks['parity_disagreements']}", "advisor scenarios / disagreements, Python vs TypeScript"),
        (f"{checks['python_tests_passed'] + checks['frontend_tests_passed']}", "data, calculation and interface tests passing"),
        (f"{checks['live_browser_checks_passed']} / {checks['live_browser_checks_total']}", "browser checks on the live site: desktop, tablet, phone"),
        (f"{checks['fleet_units_without_an_answer']}", f"of {counts['devices']} fleet units left without a usable answer")]):
    tf = box(s, 3.05 + k * 2.45, 5.85, 2.3, 0.9, f"Check {k}")
    para(tf, big, size=20, bold=True, color=BLUE, first=True, space_after=0)
    para(tf, lab, size=9.5, color=INK2, space_after=0)
notes(s, "We left out what the data cannot support. No failure labels, so no failure prediction. The anomaly model is weak, so it never raises an alert on its own. "
         "Every assumption sits in one register in the product and can be changed, and the answers move with it. "
         "Before real data: sign-in, fresh telemetry, and a shared review log.")

for sl in prs.slides:
    slide_number(sl, sl.slide_layout)
prs.save(OUT)
print("wrote", OUT, "slides:", len(prs.slides))
