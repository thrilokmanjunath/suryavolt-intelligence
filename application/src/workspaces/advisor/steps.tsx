import { useEffect, useId, useMemo, useState } from "react";
import { Minus, Plus, Info } from "lucide-react";
import type { AdvisorInput, Appliance } from "@/contracts/contract";
import type { AdvisorData } from "./useAdvisorData";
import type { AdvisorState } from "./Advisor";
import { Button, EvidenceChip, Field, Input, Segmented, Select, Toggle, cx } from "@/components/ui";
import { deviceInput, mustRunWatts, needFor, walkInInput, allWatts } from "@/lib/advisorInput";
import { familyLabel, minutes, num, pct, watts, rupees } from "@/lib/format";

/* ---------------------------------------------------------------- shared number field */
export function NumberField({ label, value, onChange, min, max, step = 1, hint, kind, suffix }:
  { label: string; value: number; onChange: (v: number) => void; min: number; max: number; step?: number; hint?: string; kind?: "SCENARIO" | "CALCULATED" | "OBSERVED"; suffix?: string }) {
  const id = useId();
  const [draft, setDraft] = useState(Number.isFinite(value) ? String(value) : "");
  useEffect(() => { if (Number(draft) !== value || draft === "") setDraft(Number.isFinite(value) ? String(value) : ""); /* external change */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);
  const v = draft.trim() === "" ? NaN : Number(draft);
  const err = draft.trim() === "" ? "Enter a value." : !Number.isFinite(v) ? "Enter a number." : v < min || v > max ? `Enter a value from ${num(min)} to ${num(max)}.` : null;
  return (
    <Field label={label} htmlFor={id} hint={hint} error={err} kind={kind}>
      <div className="relative">
        <Input id={id} inputMode="decimal" type="number" min={min} max={max} step={step} value={draft} invalid={!!err}
          onChange={(e) => { setDraft(e.target.value); const n = e.target.value.trim() === "" ? NaN : Number(e.target.value); onChange(n); }}
          className={suffix ? "pr-14" : undefined} />
        {suffix && <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-sm text-ink-3">{suffix}</span>}
      </div>
    </Field>
  );
}

function StepIntro({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-col gap-1.5">
      <h2 className="text-[1.6rem]">{title}</h2>
      <p className="lede">{children}</p>
    </div>
  );
}

/* ---------------------------------------------------------------- 1. Customer */
export function StepCustomer({ data, state, replace, update }:
  { data: AdvisorData; state: AdvisorState; replace: (s: AdvisorState) => void; update: (p: Partial<AdvisorInput>) => void }) {
  const inp = state.input;
  const devicesByArea = useMemo(() => {
    const m = new Map<string, typeof data.devices>();
    for (const d of [...data.devices].sort((a, b) => a.device_id.localeCompare(b.device_id))) {
      if (!m.has(d.area)) m.set(d.area, []);
      m.get(d.area)!.push(d);
    }
    return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [data.devices]);
  const deviceId = inp.measured?.device_id ?? "";
  const areaId = useId(); const devId = useId(); const hhId = useId();

  const chooseType = (t: "existing" | "new") => {
    if (t === inp.customer_type) return;
    if (t === "new") replace({ ...state, input: walkInInput(inp.area, data.ctx.areaOutageMinutes), scenarioLabel: "Walk-in customer", demoId: null });
    else {
      const d = data.devices.find((x) => x.area === inp.area && x.system_type !== "grid_tie_solar") ?? data.devices[0];
      if (d) replace({ ...state, input: deviceInput(d, data.ctx.areaOutageMinutes), scenarioLabel: `${d.device_id}, ${d.area}`, demoId: null });
    }
  };
  const chooseDevice = (id: string) => {
    const d = data.devices.find((x) => x.device_id === id);
    if (d) replace({ ...state, input: deviceInput(d, data.ctx.areaOutageMinutes), scenarioLabel: `${d.device_id}, ${d.area}`, demoId: null });
  };
  const chooseArea = (area: string) => update({ area, backup_minutes_needed: needFor(area, data.ctx.areaOutageMinutes) });

  return (
    <div>
      <StepIntro title="Who is at the table?">An existing customer's unit tells us how their home really behaves. A walk-in customer starts from their bill and appliances.</StepIntro>
      <div className="flex flex-col gap-5">
        <Segmented label="Customer type" value={inp.customer_type} onChange={chooseType}
          options={[{ value: "existing", label: "Existing Suryavolt customer" }, { value: "new", label: "Walk-in customer" }]} />

        {inp.customer_type === "existing" ? (
          <Field label="Customer's unit" htmlFor={devId} kind="OBSERVED" hint="Choose the connected unit. Its telemetry fills in the measured values; ask the customer's consent before opening their data.">
            <Select id={devId} value={deviceId} onChange={(e) => chooseDevice(e.target.value)}>
              {devicesByArea.map(([area, ds]) => (
                <optgroup key={area} label={area}>
                  {ds.map((d) => <option key={d.device_id} value={d.device_id}>{d.device_id}: {d.model} ({familyLabel[d.system_type] ?? d.system_type})</option>)}
                </optgroup>
              ))}
            </Select>
          </Field>
        ) : (
          <Field label="Area" htmlFor={areaId} hint="Sets the power-cut pattern we plan backup around.">
            <Select id={areaId} value={inp.area} onChange={(e) => chooseArea(e.target.value)}>
              {data.areas.map((a) => <option key={a.area} value={a.area}>{a.area}</option>)}
            </Select>
          </Field>
        )}

        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Household" htmlFor={hhId} kind="SCENARIO">
            <Select id={hhId} value={state.household} onChange={(e) => replace({ ...state, household: e.target.value })}>
              {["Apartment", "Independent house", "Home with a shop", "Home office"].map((h) => <option key={h}>{h}</option>)}
            </Select>
          </Field>
          <NumberField label="Budget" value={inp.budget_rs} onChange={(v) => update({ budget_rs: v })} min={0} max={10_000_000} step={1000} kind="SCENARIO" suffix="₹" hint="What the customer is willing to spend now." />
        </div>
        {inp.customer_type === "existing" && (
          <p className="flex items-start gap-2 text-sm text-ink-2"><Info className="mt-0.5 h-4 w-4 shrink-0 text-ink-3" aria-hidden />
            Area: <strong className="font-semibold">{inp.area}</strong>. Backup is planned around this area's measured cuts.</p>
        )}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- 2. Energy needs */
export function StepNeeds({ data, state, update }: { data: AdvisorData; state: AdvisorState; update: (p: Partial<AdvisorInput>) => void }) {
  const inp = state.input;
  const area = data.areas.find((a) => a.area === inp.area);
  const areaNeed = needFor(inp.area, data.ctx.areaOutageMinutes);
  const apps = inp.appliances;
  const usingList = apps.length > 0;
  const mr = mustRunWatts(apps);
  const setApps = (next: Appliance[]) => update({ appliances: next, critical_load_w: mustRunWatts(next) });
  const change = (id: string, patch: Partial<Appliance>) => setApps(apps.map((a) => (a.id === id ? { ...a, ...patch } : a)));
  const measuredPeak = inp.measured?.peak_load_w ?? null;

  return (
    <div>
      <StepIntro title="What must keep running?">Tick the appliances that must never switch off. Their total sets the size of inverter needed; the area's power cuts set how long the battery must last.</StepIntro>

      {!usingList && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-[var(--radius-panel)] border border-line bg-panel p-4 text-sm">
          <span className="text-ink-2">This customer's must-run load is what their unit actually carried during power cuts (9 in 10 cut readings were at or below it), not their yearly peak.</span>
          <Button size="sm" onClick={() => setApps(walkInInput(inp.area, data.ctx.areaOutageMinutes).appliances)}>Build it from appliances instead</Button>
        </div>
      )}

      {usingList && (
        <div className="panel overflow-hidden">
          <table className="w-full text-sm">
            <caption className="sr-only">Appliances</caption>
            <thead className="bg-surface text-left text-[13px] text-ink-3">
              <tr><th className="px-3 py-2 font-medium">Appliance</th><th className="px-3 py-2 font-medium">Rating</th><th className="px-3 py-2 font-medium">How many</th><th className="px-3 py-2 font-medium">Must run</th></tr>
            </thead>
            <tbody>
              {apps.map((a) => (
                <tr key={a.id} className={cx("border-t hairline", a.qty === 0 && "text-ink-3")}>
                  <td className="px-3 py-1.5">{a.name}</td>
                  <td className="px-3 py-1.5">
                    <label className="sr-only" htmlFor={`w-${a.id}`}>{a.name} watts</label>
                    <div className="flex items-center gap-1">
                      <input id={`w-${a.id}`} type="number" min={1} max={20000} value={Number.isFinite(a.watts) ? a.watts : ""}
                        onChange={(e) => change(a.id, { watts: e.target.value === "" ? NaN : Number(e.target.value) })}
                        className="num h-9 w-20 rounded-[var(--radius-control)] border border-line-strong bg-panel px-2 text-[15px]" />
                      <span className="text-ink-3">W</span>
                    </div>
                  </td>
                  <td className="px-3 py-1.5">
                    <div className="inline-flex items-center rounded-[var(--radius-control)] border border-line-strong">
                      <button type="button" aria-label={`Fewer ${a.name}`} className="inline-flex h-9 w-9 items-center justify-center disabled:opacity-40" disabled={a.qty <= 0} onClick={() => change(a.id, { qty: Math.max(0, a.qty - 1) })}><Minus className="h-4 w-4" aria-hidden /></button>
                      <span className="num w-7 text-center" aria-live="polite">{a.qty}</span>
                      <button type="button" aria-label={`More ${a.name}`} className="inline-flex h-9 w-9 items-center justify-center disabled:opacity-40" disabled={a.qty >= 50} onClick={() => change(a.id, { qty: Math.min(50, a.qty + 1) })}><Plus className="h-4 w-4" aria-hidden /></button>
                    </div>
                  </td>
                  <td className="px-3 py-1.5"><Toggle label={a.must_run ? "Yes" : "No"} checked={a.must_run} onChange={(v) => change(a.id, { must_run: v })} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="border-t hairline bg-surface px-3 py-2 text-[13px] text-ink-3">Ratings are typical nameplate values to start from. Use the label on the customer's appliance when you can.</p>
        </div>
      )}

      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        <NumberField label="Must-run load" value={inp.critical_load_w} onChange={(v) => update({ critical_load_w: v })} min={1} max={50000} step={10} kind="SCENARIO" suffix="W"
          hint={usingList ? `Ticked appliances add up to ${watts(mr)}; everything listed is ${watts(allWatts(apps))}.` : measuredPeak !== null ? `Yearly peak on the backed-up circuits: ${watts(measuredPeak)}. Above the inverter rating means heavy appliances should come off backup.` : undefined} />
        <NumberField label="Backup needed" value={inp.backup_minutes_needed} onChange={(v) => update({ backup_minutes_needed: v })} min={0} max={1440} step={5}
          kind={inp.backup_minutes_needed === areaNeed ? "CALCULATED" : "SCENARIO"} suffix="min"
          hint={`9 in 10 power cuts in ${inp.area} were ${minutes(areaNeed)} or shorter.`} />
      </div>
      {area && (
        <p className="mt-4 text-sm text-ink-2">
          {inp.area}: about <strong className="num">{num(area.observed.outage_hours_yr, 0)} hours</strong> of power cuts a year per home, typically <strong className="num">{minutes(area.observed.outage_median_min)}</strong> each
          (measured on {area.units} connected {area.units === 1 ? "unit" : "units"}). <EvidenceChip kind="OBSERVED" compact />
        </p>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- 3. Current installation */
export function StepInstallation({ data, state }: { data: AdvisorData; state: AdvisorState }) {
  const inp = state.input;
  const ex = inp.customer_type === "existing" ? inp.existing : null;
  const m = inp.customer_type === "existing" ? inp.measured : null;
  const product = ex ? data.ctx.catalogue.find((p) => p.sku === ex.sku) : null;
  const alerts = m ? data.alerts.filter((a) => a.device_id === m.device_id) : [];

  if (!ex) {
    return (
      <div>
        <StepIntro title="Current setup">This customer has no Suryavolt system. Options will be complete systems sized for their must-run load and area.</StepIntro>
        <div className="rounded-[var(--radius-panel)] border border-dashed border-line-strong p-5 text-sm text-ink-2">
          No existing equipment recorded. If they own another brand's inverter, note its rating when you send this for review; the advisor does not assume compatibility with other brands.
        </div>
      </div>
    );
  }
  const rows: { label: string; value: string; kind: "OBSERVED" | "CALCULATED" | "INFERRED" }[] = [
    { label: "Product", value: product?.product_name ?? ex.sku, kind: "OBSERVED" },
    { label: "Inverter rating", value: watts(ex.rated_w), kind: "OBSERVED" },
    { label: "Battery", value: ex.battery_chemistry === "none" ? "None (grid-tie)" : `${ex.battery_chemistry === "lfp" ? "Lithium (LFP)" : "Lead-acid"}, ${num(ex.battery_capacity_ah)} Ah at ${num(ex.system_voltage_v)} V`, kind: "OBSERVED" },
    ...(ex.battery_age_years !== null ? [{ label: "Battery age", value: `${num(ex.battery_age_years, 1)} years`, kind: "CALCULATED" as const }] : []),
    ...(ex.soh_pct !== null ? [{ label: "Battery health (BMS)", value: `${num(ex.soh_pct, 1)}%`, kind: "OBSERVED" as const }] : []),
    { label: "Solar panels", value: ex.pv_capacity_wp ? `${num(ex.pv_capacity_wp / 1000, 1)} kWp` : "None", kind: "OBSERVED" },
    ...(m?.peak_load_w !== null && m?.peak_load_w !== undefined ? [{ label: "Peak use on backed-up circuits", value: watts(m.peak_load_w), kind: "CALCULATED" as const }] : []),
    ...(m?.circuit_kwh_month !== null && m?.circuit_kwh_month !== undefined ? [{ label: "Backed-up use per month", value: `${num(m.circuit_kwh_month)} kWh`, kind: "CALCULATED" as const }] : []),
    ...(m?.soc_at_outage_median !== null && m?.soc_at_outage_median !== undefined ? [{ label: "Battery charge when cuts start", value: `typically ${num(m.soc_at_outage_median)}%, worst 1 in 10 ${num(m.soc_at_outage_p10)}%`, kind: "CALCULATED" as const }] : []),
    ...(m?.outage_shutdown_share !== null && m?.outage_shutdown_share !== undefined ? [{ label: "Cuts that ended with the battery empty", value: pct(m.outage_shutdown_share), kind: "CALCULATED" as const }] : []),
  ];
  return (
    <div>
      <StepIntro title="What they have today">Read from the unit's 12 months of telemetry. These values drive the backup and bill calculations; they are not typed in.</StepIntro>
      <dl className="panel divide-y divide-[var(--color-line)]">
        {rows.map((r) => (
          <div key={r.label} className="grid gap-1 px-4 py-3 sm:grid-cols-[minmax(0,240px)_minmax(0,1fr)_auto] sm:items-center sm:gap-4">
            <dt className="text-sm text-ink-3">{r.label}</dt>
            <dd className="num font-medium">{r.value}</dd>
            <dd><EvidenceChip kind={r.kind} compact /></dd>
          </div>
        ))}
      </dl>
      {alerts.length > 0 && (
        <div className="mt-5">
          <h3 className="mb-2">Known limitations from the fleet</h3>
          <ul className="flex flex-col gap-2">
            {alerts.map((a) => (
              <li key={a.alert_id} className="rounded-[var(--radius-control)] border border-line bg-panel px-3 py-2 text-sm">
                <span className="font-semibold">{a.title}.</span> <span className="text-ink-2">{a.recommended_action}</span>
                <span className="ml-2 text-[12.5px] text-ink-3">({a.status_basis})</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- 4. Bill and solar */
export function StepBill({ data, state, update }: { data: AdvisorData; state: AdvisorState; update: (p: Partial<AdvisorInput>) => void }) {
  const inp = state.input;
  const t = data.ctx.tariffs;
  const gjOn = inp.gj_entitlement > 0;
  const quoteId = useId();
  return (
    <div>
      <StepIntro title="Their bill, roof and eligibility">Copy these from the customer's BESCOM bill. Savings are only counted where the tariff and rules say they apply.</StepIntro>
      <div className="grid gap-5 sm:grid-cols-2">
        <NumberField label="Units on the bill per month" value={inp.monthly_units} onChange={(v) => update({ monthly_units: v })} min={0} max={10000} kind="SCENARIO" suffix="kWh"
          hint={inp.customer_type === "existing" ? "Prefilled from the unit's backed-up use; the real bill is usually higher. Replace it with the bill's figure." : "Monthly units from the latest bill."} />
        <NumberField label="Sanctioned load" value={inp.sanctioned_kw} onChange={(v) => update({ sanctioned_kw: v })} min={1} max={50} kind="SCENARIO" suffix="kW" hint="Printed on the bill. Rooftop solar is capped at this size." />
        <div className="flex flex-col gap-2">
          <Toggle label="Gruha Jyothi beneficiary" checked={gjOn} onChange={(v) => update({ gj_entitlement: v ? Math.min(200, Math.max(1, inp.gj_entitlement || 100)) : 0 })} />
          {gjOn && <NumberField label="Free units per month" value={inp.gj_entitlement} onChange={(v) => update({ gj_entitlement: v })} min={1} max={200} kind="SCENARIO" hint="The entitlement printed on the bill. Above 200 units the whole bill becomes payable." />}
        </div>
        <NumberField label="Free roof space" value={inp.roof_kwp} onChange={(v) => update({ roof_kwp: v })} min={0} max={50} kind="SCENARIO" suffix="kWp" hint="About 100 sq ft of shade-free roof per kWp." />
        <div className="flex flex-col gap-2">
          <Toggle label="Subsidy eligibility confirmed" checked={inp.subsidy_confirmed} onChange={(v) => update({ subsidy_confirmed: v })} />
          <p className="text-[13px] text-ink-3">Only switch on after checking PM Surya Ghar rules for this home. Until then, subsidised prices are shown but never recommended.</p>
        </div>
        <Field label="Installation quote (optional)" htmlFor={quoteId} kind="SCENARIO" hint="Leave blank if not quoted; installation for batteries and inverters is then excluded and flagged.">
          <Input id={quoteId} type="number" min={0} max={1000000} value={inp.install_quote_rs ?? ""} onChange={(e) => update({ install_quote_rs: e.target.value === "" ? null : Number(e.target.value) })} />
        </Field>
      </div>

      <div className="mt-6 panel p-4">
        <h3 className="mb-2">Tariff used</h3>
        <ul className="grid gap-1.5 text-sm sm:grid-cols-2">
          <li className="flex items-center gap-2"><EvidenceChip kind="EXTERNAL" compact /> Energy ₹{t.energy_rs_per_kwh.toFixed(2)} + surcharge ₹{t.surcharge_rs_per_kwh.toFixed(2)} per unit</li>
          <li className="flex items-center gap-2"><EvidenceChip kind="EXTERNAL" compact /> Fixed charge {rupees(t.fixed_rs_per_kw_month)} per kW per month</li>
          <li className="flex items-center gap-2"><EvidenceChip kind="EXTERNAL" compact /> Rooftop export {`₹${t.export_rs_per_kwh_no_subsidy.toFixed(2)}`} per unit (no subsidy)</li>
          <li className="flex items-center gap-2"><EvidenceChip kind="EXTERNAL" compact /> Subsidy up to {rupees(t.subsidy.cap)}</li>
        </ul>
        {t.sources?.length > 0 && (
          <details className="mt-3 text-[13px] text-ink-2">
            <summary className="cursor-pointer font-medium text-ink">Sources</summary>
            <ul className="mt-2 flex flex-col gap-1">
              {t.sources.map((s, i) => <li key={i}><span className="font-medium">{s.item}:</span> {s.source}{s.effective ? `, effective ${s.effective}` : ""}{s.url ? <> (<a className="text-accent-ink underline" href={s.url} target="_blank" rel="noreferrer noopener">link</a>)</> : null}</li>)}
            </ul>
          </details>
        )}
        {t.excluded?.length > 0 && <p className="mt-2 text-[13px] text-ink-3">Not included, so savings are conservative: {t.excluded.join("; ")}</p>}
      </div>
    </div>
  );
}
