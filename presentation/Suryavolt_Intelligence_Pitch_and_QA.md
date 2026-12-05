# Suryavolt Intelligence: pitch and judge Q&A

Live product: https://suryavolt-intelligence.vercel.app
Code: https://github.com/thrilokmanjunath/suryavolt-intelligence
Deck: `Suryavolt_Intelligence_CHRIST.pptx` / `.pdf` (5 slides)

Every figure below comes from the product's data bundle or its engine (engine 2.1.0, data May 2025 to 30 April 2026). If the data is refreshed, rebuild the deck and re-check these lines.

---

## 20-second pitch

Suryavolt has 54 inverters talking and nobody listening. We turned a year of their telemetry into three answers: six homes to call this week before they call us; which Bengaluru areas need which products; and an advisor that tells a customer what to buy, and is just as willing to say "nothing" or "a ₹600 settings visit". Every number is labelled with where it came from.

## 45-second pitch

Suryavolt's fleet sent 5.66 million readings in a year, from two firmware generations that disagree on time, temperature and even the sign of the current. We fixed that first, logged every repair and invented nothing.

Then three answers. **Fleet:** 6 homes to call this week, among them three solar arrays that produced almost nothing for a year. **Market:** Peenya, Whitefield and Electronic City are long-outage belts that need bigger backup; the core areas need small units. **Advisor:** seven guided steps, at most four options, "buy nothing" always one of them, costs in today's money.

The advisor and Fleet agree. A home with dead panels gets a repair visit, never more solar.

## 90-second pitch

**The problem.** 54 connected inverters, 12 months, 5.66 million readings. Twelve units run old firmware: UTC epoch time, Fahrenheit, reversed current sign, numeric error codes. There are duplicates, 255 % battery readings, a clock that reset to the year 2000, and gaps where units went silent.

**Data first.** We converted, quarantined 7,394 rows with a log entry for each, and never treat silence as a power cut. Every unit has a Trust Index, and every number in the product carries a label: observed, calculated, inferred, assumed or scenario.

**Who to call.** Rules with evidence, not a black box: there are no failure labels, so we don't pretend to predict failure. Six homes this week: three dead solar arrays and three batteries with cells drifting apart. Seven technician visits proposed, each needing a manager's approval.

**Where to sell what.** Twelve areas scored on power cuts, equipment stress, sizing and evening use, with small-sample shrinkage. Peenya ranks first, but with 3 to 7 customers per area every rank is shown as a range. Sales can change the weights live.

**What to buy.** The advisor reads Fleet. The overloaded Koramangala hybrid needs a ₹600 visit to keep a backup reserve and move the second AC off backup: 48 minutes of backup against 30 needed. The fast-wearing battery gets the ₹54,000 module, not the ₹98,000 one, because in today's money the bigger one doesn't earn its cost. The oversized UPS is right-sized and saves ₹86,652 over 10 years. A walk-in gets a basic UPS, and we say plainly that it buys reliability, not savings.

**Why trust it.** One engine, checked against an independent Python version on 644 scenarios with zero disagreements. Tests pass. 39 out of 39 browser checks pass on the live site. All 54 fleet units get a usable answer.

---

## Judge Q&A

**Does the advisor read Fleet's alerts? Why would it sell panels to a home whose panels are dead?**
It reads them, and it won't. A home with an open "solar not producing" alert (SV-0002, SV-0018, SV-0021) gets its measured output counted, not its rating. Every solar purchase is removed, and a ₹600 diagnostic visit is offered first. An independent review caught the old behaviour; regression test 16 now locks it.

**The ₹600 settings visit: how many homes back the charge level you promise?**
None, and we no longer borrow one. The old version used a 2-home peer group, and one of those homes had dead panels. Now the visit sets a backup reserve: the battery stops running the house at 50 % and keeps that charge for cuts. That 50 % is a technician setting in the assumption register, labelled ASSUMED, and confirmed on site. For context, hybrids that let the grid charge but keep no reserve still start cuts at about 20 %. That is why the charger setting alone doesn't fix it.

**What discount rate changes your answers?**
We use 8 % a year, from the register. At 0 % (v2.0) a ₹171 gap made the ₹98,000 module win for SV-0019; above about 2.5 % the ₹54,000 module wins. Change the register value and the answers move with it (regression test 15).

**With 3 to 7 customers per area, which indicators actually separate areas?**
Power-cut hours do strongly, and equipment stress does partly. The "wrongly sized" share doesn't. The small-sample adjustment flattens it to 46 % in every area, and the product now says so beside that weight. Tied scores share a rank. Each area also shows its rank range across 2,000 resampled weightings: Peenya ranges from 1 to 9.

**The data ends on 30 April 2026. Is "call this week" still valid?**
Only as of 30 April 2026, and the Fleet page says so. In production the same pipeline runs on fresh telemetry; it took about two minutes here.

**Why not use the anomaly model to raise alerts?**
It is weak. AUROC is 0.66 on held-out months and 0.51 on the validation months, and a simple z-score beats it on two fault codes. It adds context on a unit's history and never raises an alert on its own. The models that earned their place: solar expected output (error 6 % of mean, 55 % better than the best baseline) and battery-wear drivers (nested leave-one-out R² 0.94 on 25 batteries; explanatory, not a forecast).

**Is the public demo safe?**
The data is fictional. The bundle has no coordinates, names or raw 5-minute telemetry, and the site runs under a strict content-security policy. With real customers, each unit's year of daily load and outage data would need sign-in. That's listed as the first step before production.

**What would you do next?**
1. Sign-in and a shared, audited decision log.
2. Run the pipeline on live telemetry every night.
3. Record technician outcomes, so alerts can learn from real failures.
4. Ask each customer for one recent bill, to replace the starting estimate.
