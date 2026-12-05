# The Silent Fleet: pitch and judge defence

Every number below comes from `outputs/` (run_summary.json, call_list.csv, area_ranking.csv, demo_results.json, hybrid_model_calibration.csv).

## Three-minute pitch (about 380 words)

Meera, Suryavolt has been collecting 5.66 million readings from 54 homes, and until today none of them turned into a decision.

We started by learning the machines. A home UPS, a solar hybrid and a grid-tie inverter are three different animals. Twelve of the older units speak a different data dialect: clocks in UTC, temperatures in Fahrenheit, current signs flipped. We translated them, removed seven thousand duplicates and a clock reset, and gave every unit a Telemetry Trust score. Low trust can never produce a "confirmed" problem.

Then we asked the fleet who is about to have a bad day. Six homes need a call this week. Three of them have solar panels that produced almost nothing for an entire year. That is Rohan's "we put panels on and the bill didn't move". Three have batteries raising cell-imbalance faults thousands of times. Twenty-three more need a call this month, mostly inverters being overloaded or small batteries being drained flat every day. That last one is Dinesh's mystery: the batteries losing health fastest are the smallest banks, not the unlucky ones.

Kavya is right. Bengaluru is not one market. Peenya loses power about 179 hours a year per home; Indiranagar about 3. That is a 55-fold difference. In the long-outage belt, Whitefield, Peenya and Electronic City, customers buy hours of backup. In the short-blip core, a 3,750 VA inverter sits idle: both of ours draw around 150 watts. There we sell small pure-sine units and solar for savings.

And when a customer asks "so what should I buy?", our advisor answers honestly. It always shows "buy nothing" first. A purchase only wins if it keeps the customer's must-run appliances on through their area's typical outage and pays back within seven years. For the overloaded Koramangala home, the answer is a 600-rupee installer visit to move the second AC off backup, not a new inverter. For the Whitefield home, its own log shows 15% of power cuts ended with the battery empty, so the answer is a battery module, not more panels. For the Gruha Jyothi home in Indiranagar, whose bill is already zero, the answer is to buy nothing.

What makes this different from a dashboard: every call has evidence, every rupee is calculated rather than generated, the data's own reliability limits our confidence, and a human approves every visit and every quote.

We are not here to sell more boxes. We are here to make the right intervention for the right household.

## Judge questions

**Why no supervised failure classifier?**
- **Answer:** There is nothing to train it on.
- **Evidence:** The export has no failure, claim or replacement records.
- **Reasoning:** Without labels, any accuracy figure would be invented. Instead we rank by evidence the unit itself recorded (fault codes, measured health loss, dead solar).
- **Limit:** The call list records what happened after each call, so labels start accumulating from day one.

**Why isn't Isolation Forest the main model?**
- **Answer:** A technician can't act on "anomaly score 0.83".
- **Evidence:** There are only 54 units, and each reason code maps to an action and a call script.
- **Reasoning:** Unsupervised scores are hard to explain and unstable at this size.
- **Limit:** It would be a reasonable cross-check to find patterns our rules miss. We left it out for time.

**How do you tell a power cut from a reporting gap?**
- **Answer:** A power cut is mains below 150 V while the unit is still reporting. A missing reading breaks the outage run.
- **Evidence:** Gaps of up to 104 hours are classed as offline, not as cuts.
- **Reasoning:** This follows Arjun's warning that a silent module is not an outage.
- **Limit:** If the module drops out during a real cut, we under-count outages. The 150 V threshold is our assumption.

**How do you handle the two gateway generations?**
- **Answer:** One adapter converts 1.x data into the 2.x schema, and a unit test pins every conversion.
- **Evidence:** After conversion, every 1.x timestamp lands on the 5-minute IST grid inside the study window. Unknown codes 17 and 33 are kept as unknown.
- **Reasoning:** Converted timestamps landing exactly on the grid is a good check that the conversion is right.
- **Limit:** We didn't use the platform parquet because it is identical to the 42 newer files and leaves out 12 units.

**How do you estimate lead-acid health?**
- **Answer:** With a voltage-sag proxy: the slope of voltage against discharge current at 50–90% charge, compared between the first and last quarter.
- **Evidence:** One unit (SV-0026) is flagged.
- **Reasoning:** Internal resistance rises as lead-acid batteries age.
- **Limit:** It is an estimate, so it is always marked "suspected" and sent for a technician check.

**Are the area rankings reliable?**
- **Answer:** Partly, and we say how much.
- **Evidence:** We re-ranked under 2,000 random weightings. Whitefield stays top-3 in 96% of them, Peenya in 30%.
- **Reasoning:** A transparent score with a stability check, rather than clustering only 12 areas.
- **Limit:** Each area has 3–7 units. The ranking shows existing customers' needs, not market size.

**Why this scoring formula?**
- **Answer:** Each term is a reason to sell something.
- **Evidence:** The weights are outage hours (backup need) 40%, stressed units (service and upgrade) 25%, wrongly sized units (right-sizing) 20% and evening use 15%.
- **Reasoning:** Weights are shown on the slide, and the stability test shows which rankings depend on them.
- **Limit:** The weights are our judgement, which is exactly why we stress-tested them.

**How do you avoid recommending unnecessary equipment?**
- **Answer:** "Buy nothing" is the baseline, and a savings purchase must pay back within 7 years and cut the 10-year cost by at least 5%.
- **Evidence:** In the three demo homes:
  - one is told to buy nothing;
  - one is told to book a ₹600 visit instead of a new inverter;
  - one gets a battery module instead of more panels, because its own log shows 15% of cuts ended in a low-battery shutdown.
- **Reasoning:** Subsidised options are never recommended until eligibility is confirmed.
- **Limit:** The 7-year and 5% thresholds are our choices and can be changed in config.

**How do you calculate payback?**
- **Answer:** Upfront cost divided by monthly saving against the same household's bill with no purchase.
- **Evidence:** If there is no saving, the tool shows "never" and never divides by zero.
- **Reasoning:** The 10-year cost is the upfront cost plus 120 months of bills.
- **Limit:** The tariff is held flat, electricity tax and battery replacements are excluded, and installation for batteries and inverters needs a quote.

**How do you validate product compatibility?**
- **Answer:** The battery bank voltage must equal the inverter voltage, and chemistry stays within its family.
- **Evidence:** Inverters must carry 1.2× the must-run load, and solar must stay within the inverter's PV maximum.
- **Reasoning:** Adding an LFP module is flagged for a technician to confirm BMS pairing. These rules are enforced by tests.
- **Limit:** Charger profiles for switching a UPS from lead-acid to LFP weren't in the catalogue, so we don't offer that combination.

**What role does AI play?**
- **Answer:** Deterministic code does the analysis and every rupee.
- **Evidence:** There is no LLM in any calculation. Python and the web tool give identical results in 15 test cases.
- **Reasoning:** An LLM could later turn reason codes into friendlier call scripts after the numbers are fixed.
- **Limit:** Not built today.

**Where does human approval happen?**
- **Answer:** In three places:
  - the service head approves or rejects each call-list row;
  - a technician confirms BMS pairing and subsidy eligibility;
  - the salesperson reviews every quote with the customer.
- **Evidence:** The call list has reviewer, decision and outcome columns.
- **Limit:** The workflow is designed, not yet integrated with a CRM.

**Do your backup figures hold up in real life?**
- **Answer:** Only where the unit's own log agrees with them.
- **Evidence:** If more than 5% of a home's measured outages ended in a low-battery shutdown (E03), we don't count its current battery as covering outages, whatever the full-battery calculation says.
- **Reasoning:** The independent review found that a full-battery calculation over-promised for SV-0019, so the advisor now checks against the home's real outage history.
- **Limit:** Models that don't report faults can't be checked this way.

**What happens when telemetry is unreliable?**
- **Answer:** The Telemetry Trust Index caps confidence.
- **Evidence:** Four units score Low (long gaps or a clock reset). Their findings, such as SV-0054's 4,398 imbalance faults, are listed as "suspected", never "confirmed".
- **Reasoning:** A score of coverage × validity × continuity × integrity is simple and auditable.
- **Limit:** The penalty factors are our assumptions.

**What can this do that a dashboard can't?**
- **Answer:** It tells people who to call, what to say, where to sell, and what a customer should buy, with the evidence and the uncertainty attached.
- **Evidence:** It produces a call list with scripts, a ranked area plan and a working advisor.
- **Reasoning:** Meera asked for decisions, not charts.
- **Limit:** It is a prototype on 54 units.

## What not to claim

- Don't say "we predict failures with X% accuracy". There are no labels.
- Don't say "Whitefield has the biggest market". Say "existing customers there need the most backup".
- Don't say "the Koramangala customer will save Y". Their bill is a scenario input, not measured.
- Don't say the PM Surya Ghar subsidy applies. Eligibility has to be confirmed per customer.
