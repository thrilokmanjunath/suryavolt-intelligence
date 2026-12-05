// 1:1 port of silent_fleet/advisor.py. Parity is checked by tests/test_parity.py.
// D = advisor_data.json (catalogue, tariff, subsidy, advisor constants).
(function (root) {
  const LEAD_F = 0.96 / 1.2, LFP_F = 4.86 / 4.8;
  const round = (x) => Math.round(x);
  const r1 = (x) => Math.round(x * 10) / 10;
  const r3 = (x) => Math.round(x * 1000) / 1000;

  function make(D) {
    const T = D.tariff, S = D.subsidy, A = D.advisor;
    function monthlyBill(units, kw, gj, solarKw = 0) {
      const rate = T.energy_rs_per_kwh + T.surcharge_rs_per_kwh;
      units = Math.max(0, units);
      if (gj > 0 && units <= T.gruha_jyothi_cap_units) return Math.max(0, units - gj) * rate;
      const fixed = T.fixed_rs_per_kw_month * kw;
      const rebate = T.solar_fixed_rebate_rs_per_kw * Math.min(solarKw, 10);
      return units * rate + Math.max(0, fixed - rebate);
    }
    function exportRate(kwp, sub) {
      if (!sub) return T.export_rs_per_kwh_no_subsidy;
      for (const [upto, r] of T.export_rs_per_kwh_subsidy) if (kwp <= upto) return r;
      return T.export_rs_per_kwh_subsidy[T.export_rs_per_kwh_subsidy.length - 1][1];
    }
    function pmSuryaGhar(kwp) {
      const s = S.per_kw_first2 * Math.min(kwp, 2) + S.per_kw_third * Math.max(0, Math.min(kwp, 3) - 2);
      return Math.min(s, S.cap);
    }
    function bankUsable(v, ah, chem, soh) {
      if (!v || !ah || chem === "none") return 0;
      const f = chem === "lead_acid" ? LEAD_F : LFP_F;
      return v * ah / 1000 * f * (soh ? soh / 100 : 1);
    }
    function backupHours(usable, crit) { return crit <= 0 ? Infinity : usable * A.inverter_efficiency / (crit / 1000); }
    function outageCoverage(hours, dur) {
      let tot = 0, ok = 0;
      for (const [m, c] of Object.entries(dur)) { tot += c; if (parseFloat(m) <= hours * 60) ok += c; }
      return tot ? ok / tot : 1;
    }
    function batteryConfigs(cat, v, chem) {
      const out = [];
      for (const p of cat) {
        if (p.category !== "battery" || !p.system_voltage_v) continue;
        const lfp = p.sku.includes("LFP");
        if (chem === "lead_acid" && !lfp && v % p.system_voltage_v === 0) {
          const n = Math.floor(v / p.system_voltage_v);
          out.push({ skus: Array(n).fill(p.sku), price: n * p.price_inr, usable_kwh: n * p.usable_kwh });
        }
        if (chem === "lfp" && lfp && p.system_voltage_v === v) out.push({ skus: [p.sku], price: p.price_inr, usable_kwh: p.usable_kwh });
      }
      return out.sort((a, b) => a.price - b.price);
    }
    function selfUse(genM, circuitM, dshare, batt) {
      const dg = genM / 30, dl = circuitM / 30;
      return Math.min(dg, dl * dshare + Math.min(batt, dl * (1 - dshare))) * 30;
    }

    function evaluate(c, durations) {
      const cat = D.catalogue, Y = D.yield_kwh_per_kwp;
      const units = c.monthly_units, kw = c.sanctioned_kw, gj = c.gj_entitlement, crit = c.critical_load_w;
      const peak = Math.max(crit, c.measured_peak_w || 0);
      const shut = c.outage_shutdown_share || 0;
      const need = c.backup_minutes_needed, ex = c.existing;
      let baseBill = monthlyBill(units, kw, gj);
      const circuit = c.circuit_kwh_month, dshare = c.daytime_load_share || A.daytime_load_share_default;
      const bySku = Object.fromEntries(cat.map((p) => [p.sku, p]));
      const gpk = Y / 12, opts = [];

      function add(name, kind, upfront, nb, ratedW, usable, notes, review = null, items = [], loadW = null, subsidy = false, sameBattery = false) {
        loadW = loadW === null ? peak : loadW;
        const hrs = ratedW ? backupHours(usable, crit) : 0;
        const saving = baseBill - nb;
        const o = {
          name, kind, items, upfront: round(upfront), monthly_bill: round(nb), monthly_saving: round(saving),
          annual_saving: round(12 * saving),
          payback_months: saving > 0 && upfront > 0 ? r1(upfront / saving) : (upfront === 0 ? 0 : null),
          cost_5y: round(upfront + 60 * nb), cost_10y: round(upfront + 120 * nb),
          backup_hours: Number.isFinite(hrs) ? r1(hrs) : null,
          outage_coverage: ratedW ? r3(outageCoverage(hrs, durations)) : 0,
          power_ok: !!(ratedW && ratedW >= loadW), needs_subsidy: subsidy, backup_ok: !!(ratedW && hrs * 60 >= need),
          budget_ok: upfront <= c.budget, notes, human_review: review,
        };
        if (sameBattery && shut > A.max_shutdown_share) {
          o.backup_ok = false;
          o.notes += ` In reality ${Math.round(100 * shut)}% of this home's cuts ended in a low-battery shutdown.`;
        }
        if (gj > 0 && kind === "solar") o.human_review = (o.human_review ? o.human_review + "; " : "") + "Confirm export payment for a Gruha Jyothi home";
        o.meets_needs = o.power_ok && o.backup_ok;
        opts.push(o);
      }

      const exUsable = bankUsable(ex.system_voltage_v, ex.battery_capacity_ah, ex.battery_chemistry, ex.soh_pct);
      const exPv = (ex.pv_capacity_wp || 0) / 1000, isHy = ex.system_type === "solar_hybrid";
      const exSelf = isHy ? selfUse(exPv * gpk, circuit, dshare, exUsable) : 0;
      const gross = units + exSelf, billNow = baseBill;
      add("Buy nothing (keep what you have)", "nothing", 0, billNow, ex.rated_w, exUsable,
        "Your current system, as measured." + (ex.battery_chemistry === "lead_acid" ? " Lead-acid health cannot be measured; real backup may be shorter." : ""), null, [], null, false, true);

      if (peak > ex.rated_w && ex.rated_w >= crit) {
        add("Installer visit: move heavy appliances (e.g. 2nd AC) off backup", "config", bySku["SVC-CONFIG"].price_inr, billNow, ex.rated_w, exUsable,
          `Measured peak ${Math.round(peak)} W is above the ${Math.round(ex.rated_w)} W rating; your must-run load (${Math.round(crit)} W) fits. Stops the overload trips.` +
          (isHy ? " Moving daytime load off the inverter can reduce solar self-use." : ""), null, ["SVC-CONFIG"], crit, false, true);
      }

      if (ex.battery_chemistry === "lead_acid" || ex.battery_chemistry === "lfp") {
        for (const b of batteryConfigs(cat, ex.system_voltage_v, ex.battery_chemistry)) {
          let usable, label, rev = null;
          if (ex.battery_chemistry === "lfp") { usable = exUsable + b.usable_kwh; label = "Add battery: " + b.skus.join(" + "); rev = "Technician to confirm BMS pairing with the existing LFP module"; }
          else { usable = b.usable_kwh; label = `Replace battery: ${b.skus.length} x ${b.skus[0]}`; if (usable <= exUsable) continue; }
          const nb = isHy ? monthlyBill(gross - selfUse(exPv * gpk, circuit, dshare, usable), kw, gj) : billNow;
          add(label, "battery", b.price, nb, ex.rated_w, usable, "Longer backup" + (isHy ? " and less wasted solar" : "") + ". Installation not included.", rev, b.skus);
        }
      }

      const fam = isHy ? "solar_hybrid" : "home_ups";
      if (ex.system_type === "home_ups" || isHy) {
        for (const p of cat) {
          if (ex.rated_w >= A.inverter_headroom * crit) break;
          if (p.category !== fam || p.rated_w <= ex.rated_w || p.rated_w < A.inverter_headroom * crit) continue;
          if (isHy && p.max_pv_wp < (ex.pv_capacity_wp || 0)) continue;
          let price = p.price_inr, usable = exUsable, skus = [p.sku];
          let note = "Carries your must-run load with 20% headroom.";
          if (p.system_voltage_v !== ex.system_voltage_v) {
            const bcs = batteryConfigs(cat, p.system_voltage_v, ex.battery_chemistry);
            if (!bcs.length) continue;
            const b = bcs.find((x) => backupHours(x.usable_kwh, crit) * 60 >= need) || bcs[bcs.length - 1];
            price += b.price; usable = b.usable_kwh; skus = skus.concat(b.skus);
            note += ` Battery voltage changes (${ex.system_voltage_v}V -> ${p.system_voltage_v}V), so the battery is replaced too.`;
          }
          const nb = isHy ? monthlyBill(gross - selfUse(exPv * gpk, circuit, dshare, usable), kw, gj) : billNow;
          add("Upgrade inverter: " + p.product_name, "inverter", price, nb, p.rated_w, usable, note + " Installation not included.", null, skus, crit);
          break;
        }
      }

      const pvPrice = bySku["PV-KIT-1KW"].price_inr;
      for (let kwp = 1; kwp <= Math.floor(Math.min(c.roof_kwp, kw, 6)); kwp++) {
        const inv = cat.find((p) => p.category === "grid_tie_solar" && p.max_pv_wp >= kwp * 1000);
        if (!inv) continue;
        for (const sub of (c.show_subsidy !== false ? [false, true] : [false])) {
          const gen = kwp * gpk, net = units - gen;
          const nb = monthlyBill(Math.max(0, net), kw, gj, kwp) - Math.max(0, -net) * exportRate(kwp, sub);
          const up = kwp * pvPrice + inv.price_inr - (sub ? pmSuryaGhar(kwp) : 0);
          add(`Rooftop solar ${kwp} kWp (grid-tie)${sub ? " with PM Surya Ghar subsidy" : ""}`, "solar", up, nb, ex.rated_w, exUsable,
            `About ${Math.round(gen)} kWh/month at the fleet's measured ${Math.round(Y)} kWh/kWp/yr. No extra backup.` +
            (sub ? " Subsidy only if the customer qualifies (national portal, DCR panels, DISCOM approval)." : ""),
            sub ? "Confirm subsidy eligibility" : null, [inv.sku].concat(Array(kwp).fill("PV-KIT-1KW")), null, sub, true);
        }
      }

      if (isHy && ex.max_pv_wp) {
        const room = Math.floor((ex.max_pv_wp - ex.pv_capacity_wp) / 1000);
        for (let k = 1; k <= Math.min(room, Math.floor(c.roof_kwp)); k++) {
          const s = selfUse((exPv + k) * gpk, circuit, dshare, exUsable);
          add(`Add ${k} kWp panels to your hybrid`, "solar_expand", k * pvPrice, monthlyBill(gross - s, kw, gj), ex.rated_w, exUsable,
            "Hybrid cannot export: extra panels only help if the home can use the power.", null, Array(k).fill("PV-KIT-1KW"), null, false, true);
        }
      }

      if (ex.system_type === "home_ups") {
        for (const p of cat) {
          if (p.category !== "solar_hybrid" || p.rated_w < A.inverter_headroom * crit || p.sku === "HELIOS-8750") continue;
          const bcs = batteryConfigs(cat, p.system_voltage_v, "lfp");
          if (!bcs.length) continue;
          const kwp = Math.floor(Math.min(c.roof_kwp, p.max_pv_wp / 1000));
          if (kwp < 1) continue;
          const b = bcs[0];
          const s = selfUse(kwp * gpk, circuit, dshare, b.usable_kwh);
          add(`Switch to solar hybrid: ${p.product_name} + ${kwp} kWp + ${b.skus[0]}`, "hybrid", p.price_inr + b.price + kwp * pvPrice,
            monthlyBill(gross - s, kw, gj), p.rated_w, b.usable_kwh,
            "Solar + backup in one box. No export, so savings are limited to what the home uses.", null,
            [p.sku, b.skus[0]].concat(Array(kwp).fill("PV-KIT-1KW")), crit);
          break;
        }
      }

      const subOk = !!c.subsidy_confirmed, nothing = opts[0];
      const ok = (o) => o.meets_needs && o.budget_ok && (subOk || !o.needs_subsidy);
      const worth = (o) => o.kind === "config" || (o.payback_months !== null && o.payback_months <= A.max_payback_months &&
        nothing.cost_10y - o.cost_10y >= 0.05 * Math.max(1, nothing.cost_10y));
      const minBy = (arr) => arr.reduce((a, b) => (b.cost_10y < a.cost_10y || (b.cost_10y === a.cost_10y && b.upfront < a.upfront) ? b : a));
      const cands = opts.filter(ok);
      const pick = (lst) => { const m = Math.min(...lst.map((o) => o.cost_10y));
        return lst.filter((o) => o.cost_10y <= m * 1.02 + 1).reduce((a, b) => (b.upfront < a.upfront || (b.upfront === a.upfront && b.cost_10y < a.cost_10y) ? b : a)); };
      let best = null, why;
      if (cands.includes(nothing)) {
        const better = cands.filter((o) => o !== nothing && worth(o));
        best = better.length ? pick(better) : nothing;
      } else if (cands.length) best = pick(cands);
      if (best === nothing) why = "Your current system already keeps your must-run appliances on through your area's typical outages, and no purchase pays for itself fast enough.";
      else if (best) why = `Lowest-cost way to keep your must-run appliances (${Math.round(crit)} W) on through ${Math.round(need)}-minute outages` +
        (best.payback_months ? `; pays back in ${Math.round(best.payback_months)} months.` : ".");
      else why = "No option meets both needs within the budget. Show the closest options and the extra budget needed.";
      const outside = opts.filter((o) => o.meets_needs && !o.budget_ok && o.payback_months && o.payback_months <= A.max_payback_months);
      const stretch = outside.length ? minBy(outside) : null;
      return { base_bill: round(baseBill), options: opts, recommended: best ? best.name : null, why, stretch_option: stretch ? stretch.name : null };
    }
    return { evaluate, monthlyBill };
  }
  root.SilentFleetEngine = { make };
  if (typeof module !== "undefined") module.exports = { make };
})(typeof window !== "undefined" ? window : globalThis);
