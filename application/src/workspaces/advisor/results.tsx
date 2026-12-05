import { useMemo, useState } from "react";
import { AnimatePresence, LayoutGroup, motion, useReducedMotion } from "framer-motion";
import { AlertTriangle, Check, CircleAlert, Download, FileText, Printer, Save, Send, ShieldCheck, X } from "lucide-react";
import { Link } from "react-router";
import { OFFLINE } from "@/lib/mode";
import type { AdvisorOption, AdvisorResult } from "@/contracts/contract";
import type { AdvisorState } from "./Advisor";
import type { AdvisorData } from "./useAdvisorData";
import { AnimatedNumber, Button, Drawer, EvidenceChip, Modal, cx, useToast, Input, Field } from "@/components/ui";
import { bill, cleanText, minutes, monthlyChange, months, num, pct, rupees } from "@/lib/format";
import { createRecord, download } from "@/lib/review";

const PURPOSE: Record<string, string> = { none: "No purchase", savings: "Saves money", reliability: "Buys reliability", both: "Reliability and savings" };

function recommended(result: AdvisorResult) {
  return result.options.find((o) => o.id === result.recommended_id) ?? null;
}

function hash(s: string): string {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return (h >>> 0).toString(36).toUpperCase();
}

/* ---------------------------------------------------------------- validation messages */
function Problems({ result }: { result: AdvisorResult }) {
  if (result.valid && result.warnings.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      {!result.valid && (
        <div role="alert" className="rounded-[var(--radius-panel)] border border-sev3/30 bg-sev3-soft p-4 text-sm">
          <p className="mb-1 flex items-center gap-2 font-semibold text-sev3"><CircleAlert className="h-4 w-4" aria-hidden />No answer until these are fixed</p>
          <ul className="list-disc pl-5 text-ink">{result.errors.map((e) => <li key={e}>{e}</li>)}</ul>
        </div>
      )}
      {result.warnings.length > 0 && (
        <div className="rounded-[var(--radius-panel)] border border-sev2/30 bg-sev2-soft/60 p-3 text-sm">
          <ul className="flex flex-col gap-1">{result.warnings.map((w) => <li key={w} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-sev2" aria-hidden />{w}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

/** The engine headline sometimes repeats the option title; show it only when it adds something. */
function extraHeadline(result: AdvisorResult, title: string | undefined): string {
  const norm = (x: string) => x.trim().replace(/[.!]+$/, "").toLowerCase();
  const h = cleanText(result.headline);
  return h && (!title || norm(h) !== norm(title)) ? h : "";
}

/* ---------------------------------------------------------------- live answer (side panel) */
export function LiveAnswer({ result, state, onOpen, step }: { result: AdvisorResult; state: AdvisorState; onOpen: () => void; step: number }) {
  const rec = recommended(result);
  return (
    <aside aria-label="Current answer" className="no-print lg:sticky lg:top-6 lg:self-start">
      <div className="overflow-hidden rounded-[var(--radius-panel)] border border-navy bg-navy text-on-navy">
        <div className="border-b border-navy-3 px-4 py-3 text-[13px] text-on-navy-2">Answer for {state.scenarioLabel}</div>
        <div className="px-4 py-4" aria-live="polite">
          {!result.valid ? (
            <p className="text-sm">Some inputs need fixing before there is an answer. Nothing is shown until they are valid.</p>
          ) : (
            <>
              <AnimatePresence mode="wait">
                <motion.p key={rec?.id ?? "none"} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
                  className="font-display text-[1.45rem] font-semibold leading-tight text-white">
                  {rec ? rec.title : "Nothing fits both needs within this budget"}
                </motion.p>
              </AnimatePresence>
              {rec && (
                <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                  <div><dt className="text-on-navy-2">Pay now</dt><dd className="text-lg font-semibold text-white"><AnimatedNumber value={rec.upfront} format={rupees} /></dd></div>
                  <div><dt className="text-on-navy-2">Bill per month</dt><dd className="text-lg font-semibold text-white"><AnimatedNumber value={rec.monthly_bill} format={bill} /></dd></div>
                  <div><dt className="text-on-navy-2">Backup, must-run</dt><dd className="text-lg font-semibold text-white">{rec.backup_minutes === null ? "None" : minutes(rec.backup_minutes)}</dd></div>
                  <div><dt className="text-on-navy-2">10-year cost, today's money</dt><dd className="text-lg font-semibold text-white"><AnimatedNumber value={rec.cost_10y} format={rupees} /></dd></div>
                </dl>
              )}
              {extraHeadline(result, rec?.title) && <p className="mt-4 text-[13.5px] leading-snug text-on-navy">{extraHeadline(result, rec?.title)}</p>}
            </>
          )}
        </div>
        {step < 4 && <div className="border-t border-navy-3 px-4 py-3"><Button variant="primary" size="sm" className="w-full" onClick={onOpen}>See the full recommendation</Button></div>}
      </div>
    </aside>
  );
}

/* ---------------------------------------------------------------- option card */
function FitRow({ ok, label, bad }: { ok: boolean; label: string; bad: string }) {
  return (
    <li className={cx("flex items-start gap-2", ok ? "text-ink-2" : "text-sev3")}>
      {ok ? <Check className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden /> : <X className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />}
      <span>{ok ? label : bad}</span>
    </li>
  );
}

function money10(o: AdvisorOption) {
  if (o.kind === "nothing") return null;
  const d = o.extra_10y_vs_nothing;
  if (Math.abs(d) < 1) return "Same 10-year cost as doing nothing";
  return d > 0 ? `${rupees(d)} more over 10 years than doing nothing (today's money)` : `${rupees(-d)} less over 10 years than doing nothing (today's money)`;
}

export function OptionCard({ o, isRec, subsidyConfirmed, onDetails, need }: { o: AdvisorOption; isRec: boolean; subsidyConfirmed: boolean; onDetails: () => void; need: number }) {
  const reduce = useReducedMotion();
  const m10 = money10(o);
  return (
    <motion.article layout={!reduce} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.98 }}
      transition={{ type: "spring", stiffness: 400, damping: 34 }}
      aria-label={o.title}
      className={cx("flex min-w-0 flex-col gap-3 rounded-[var(--radius-panel)] border bg-panel p-4",
        isRec ? "border-accent ring-2 ring-accent/25" : "border-line")}>
      <div className="flex flex-wrap items-center gap-2">
        {isRec && <span className="inline-flex items-center gap-1 rounded-full bg-accent px-2 py-0.5 text-xs font-semibold text-white"><ShieldCheck className="h-3.5 w-3.5" aria-hidden />Recommended</span>}
        <span className="rounded-full border border-line-strong px-2 py-0.5 text-xs text-ink-2">{PURPOSE[o.purpose]}</span>
        {o.needs_subsidy && !subsidyConfirmed && <span className="rounded-full bg-sev2-soft px-2 py-0.5 text-xs font-medium text-sev2">Only if eligible</span>}
      </div>
      <div>
        <h3 className="text-[1.2rem]">{o.title}</h3>
        <p className="mt-1 text-sm text-ink-2">{o.summary}</p>
      </div>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
        <div><dt className="text-ink-3">Pay now</dt><dd className="num text-base font-semibold">{rupees(o.upfront)}{!o.install_known && <span className="block text-[12.5px] font-normal text-sev2">+ installation, not quoted</span>}</dd></div>
        <div><dt className="text-ink-3">Monthly bill</dt><dd className="num text-base font-semibold">{bill(o.monthly_bill)}<span className="block text-[12.5px] font-normal text-ink-2">{monthlyChange(o.monthly_change)}</span></dd></div>
        <div><dt className="text-ink-3">Backup for must-run</dt><dd className="num font-semibold">{o.backup_minutes === null ? "None" : minutes(o.backup_minutes)}
          {o.backup_minutes_worst !== null && o.backup_minutes !== null && <span className="block text-[12.5px] font-normal text-ink-2">worst 1 in 10 cuts: {minutes(o.backup_minutes_worst)}</span>}</dd></div>
        <div><dt className="text-ink-3">{o.payback_months !== null ? "Pays back in" : "10-year cost, today's money"}</dt><dd className="num font-semibold">{o.payback_months !== null ? months(o.payback_months) : rupees(o.cost_10y)}
          {o.outage_coverage !== null && <span className="block text-[12.5px] font-normal text-ink-2">covers {pct(o.outage_coverage)} of local cuts</span>}</dd></div>
      </dl>
      {m10 && <p className="text-[13.5px] text-ink-2">{m10}{o.replacement_10y > 0 ? `. Battery replacements in that time: ${rupees(o.replacement_10y)} as paid` : ""}.</p>}
      <ul className="flex flex-col gap-1 text-[13.5px]">
        <FitRow ok={o.power_ok} label="Carries the must-run load" bad="Cannot carry the load: the inverter would trip" />
        <FitRow ok={o.backup_ok} label={need > 0 ? `Lasts the ${Math.round(need)}-minute cut planned for` : "No backup duration required"} bad={o.backup_hours === null ? "Gives no backup during cuts" : "Backup runs out before most long cuts end"} />
        <FitRow ok={o.budget_ok} label="Within budget" bad="Over budget" />
        {o.compatibility.map((c) => <FitRow key={c.label} ok={c.ok} label={cleanText(`${c.label} (${c.note})`)} bad={cleanText(`${c.label}: ${c.note}`)} />)}
      </ul>
      {o.review_flags.length > 0 && (
        <ul className="flex flex-col gap-1 rounded-[var(--radius-control)] bg-sev2-soft/70 px-3 py-2 text-[13px] text-ink">
          {o.review_flags.map((f) => <li key={f} className="flex gap-2"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sev2" aria-hidden />{cleanText(f)}</li>)}
        </ul>
      )}
      {o.notes.length > 0 && <ul className="list-disc pl-5 text-[13px] text-ink-2">{o.notes.map((n) => <li key={n}>{cleanText(n)}</li>)}</ul>}
      <div className="mt-auto pt-1"><Button variant="quiet" size="sm" onClick={onDetails}>Show the calculation</Button></div>
    </motion.article>
  );
}

function BreakdownDrawer({ o, onClose }: { o: AdvisorOption | null; onClose: () => void }) {
  return (
    <Drawer open={!!o} onClose={onClose} title={o ? `How “${o.title}” is calculated` : ""}>
      {o && (
        <div className="flex flex-col gap-5">
          {o.items.length > 0 && (
            <section>
              <h3 className="mb-2">What is bought</h3>
              <table className="w-full text-sm">
                <thead className="text-left text-[13px] text-ink-3"><tr><th className="py-1 font-medium">Item</th><th className="py-1 text-right font-medium">Qty</th><th className="py-1 text-right font-medium">Price each</th></tr></thead>
                <tbody>{o.items.map((i) => <tr key={i.sku} className="border-t hairline"><td className="py-1.5">{i.name}<span className="block text-[12px] text-ink-3">{i.sku}</span></td><td className="num py-1.5 text-right">{i.qty}</td><td className="num py-1.5 text-right">{rupees(i.unit_price)}</td></tr>)}</tbody>
              </table>
              <p className="mt-1 flex items-center gap-2 text-[12.5px] text-ink-3"><EvidenceChip kind="EXTERNAL" compact />Catalogue prices including GST, before any subsidy.</p>
            </section>
          )}
          <section>
            <h3 className="mb-2">Calculation</h3>
            <table className="w-full text-sm">
              <tbody>
                {o.breakdown.map((r, i) => (
                  <tr key={`${r.label}-${i}`} className="border-t hairline">
                    <td className="py-2 pr-2">{r.label}</td>
                    <td className="num whitespace-nowrap py-2 text-right font-medium">{r.unit.startsWith("Rs") ? `${rupees(r.value)}${r.unit === "Rs/month" ? "/mo" : ""}` : `${num(r.value, 2)} ${r.unit}`}</td>
                    <td className="py-2 pl-2 text-right"><EvidenceChip kind={r.kind} compact /></td>
                  </tr>
                ))}
                <tr className="border-t-2 border-line-strong"><td className="py-2 font-semibold">Pay now</td><td className="num py-2 text-right font-semibold">{rupees(o.upfront)}</td><td /></tr>
                <tr className="border-t hairline"><td className="py-2">5-year cost, today's money (pay now, bills, replacements)</td><td className="num py-2 text-right">{rupees(o.cost_5y)}</td><td /></tr>
                <tr className="border-t hairline"><td className="py-2">10-year cost, today's money</td><td className="num py-2 text-right">{rupees(o.cost_10y)}</td><td /></tr>
              </tbody>
            </table>
          </section>
          <p className="text-[13px] text-ink-3">Tariff is held flat for 10 years. Future bills and battery replacements are discounted to today's money at the rate shown above (money today is worth more than money later). Electricity tax is excluded, so savings are conservative. Payback is simple (not discounted) and shown only for purchases made to save money.</p>
        </div>
      )}
    </Drawer>
  );
}

/* ---------------------------------------------------------------- 5. Recommendation */
export function StepRecommendation({ result, state, goTo }: { result: AdvisorResult; state: AdvisorState; goTo: (i: number) => void }) {
  const rec = recommended(result);
  const nothing = result.options.find((o) => o.kind === "nothing");
  const [detail, setDetail] = useState<AdvisorOption | null>(null);
  return (
    <div className="flex flex-col gap-5">
      <Problems result={result} />
      {result.valid && (
        <>
          <div className={cx("rounded-[var(--radius-panel)] border p-5", rec ? "border-accent/40 bg-accent-soft/60" : "border-sev3/30 bg-sev3-soft/50")}>
            <p className="text-sm font-medium text-ink-2">{rec ? "Our recommendation" : "No option meets the needs"}</p>
            <h2 className="mt-1 text-[1.9rem] md:text-[2.2rem]">{rec ? rec.title : "Nothing fits both needs within this budget"}</h2>
            {extraHeadline(result, rec?.title) && <p className="mt-2 max-w-[70ch] text-[15.5px]">{extraHeadline(result, rec?.title)}</p>}
            {result.reasons.length > 0 && (
              <ul className="mt-3 flex flex-col gap-1.5 text-[14.5px] text-ink-2">
                {result.reasons.map((r) => <li key={r} className="flex gap-2"><Check className="mt-1 h-4 w-4 shrink-0 text-accent" aria-hidden />{cleanText(r)}</li>)}
              </ul>
            )}
          </div>
          {rec && <div className="grid gap-4 md:grid-cols-2">
            <OptionCard o={rec} isRec subsidyConfirmed={state.input.subsidy_confirmed} onDetails={() => setDetail(rec)} need={state.input.backup_minutes_needed} />
            {nothing && nothing.id !== rec.id && <OptionCard o={nothing} isRec={false} subsidyConfirmed={state.input.subsidy_confirmed} onDetails={() => setDetail(nothing)} need={state.input.backup_minutes_needed} />}
          </div>}
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={() => goTo(5)}>Compare the alternatives</Button>
            <Button variant="secondary" onClick={() => goTo(6)}>Send for review or draft a quote</Button>
          </div>
        </>
      )}
      <BreakdownDrawer o={detail} onClose={() => setDetail(null)} />
    </div>
  );
}

/* ---------------------------------------------------------------- 6. Compare */
export function StepCompare({ result, state }: { result: AdvisorResult; state: AdvisorState }) {
  const [detail, setDetail] = useState<AdvisorOption | null>(null);
  const [all, setAll] = useState(false);
  const short = useMemo(() => result.shortlist.map((id) => result.options.find((o) => o.id === id)).filter((x): x is AdvisorOption => !!x), [result]);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <h2 className="text-[1.6rem]">The useful alternatives</h2>
        <p className="lede">At most four options, always including doing nothing. Reliability purchases show what they cost over 10 years in today's money, not a payback they do not have.</p>
      </div>
      <Problems result={result} />
      {result.valid && (
        <>
          <LayoutGroup>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-2">
              <AnimatePresence initial={false}>
                {short.map((o) => <OptionCard key={o.id} o={o} isRec={o.id === result.recommended_id} subsidyConfirmed={state.input.subsidy_confirmed} onDetails={() => setDetail(o)} need={state.input.backup_minutes_needed} />)}
              </AnimatePresence>
            </div>
          </LayoutGroup>
          <div><Button variant="secondary" onClick={() => setAll(true)}>See all {result.options.length} options</Button></div>
        </>
      )}
      <Drawer open={all} onClose={() => setAll(false)} title="Every option the advisor considered" width={760}>
        <ul className="flex flex-col divide-y divide-[var(--color-line)]">
          {result.options.map((o) => (
            <li key={o.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
              <div className="min-w-0">
                <p className="font-semibold">{o.title}{o.id === result.recommended_id && <span className="ml-2 text-xs font-semibold text-accent-ink">Recommended</span>}</p>
                <p className="text-[13px] text-ink-2">{[!o.power_ok && "cannot carry the load", !o.backup_ok && "backup too short", !o.budget_ok && "over budget", o.needs_subsidy && !state.input.subsidy_confirmed && "needs confirmed subsidy"].filter(Boolean).join(", ") || "Meets the needs"}</p>
              </div>
              <div className="num flex shrink-0 gap-4 text-sm">
                <span>{rupees(o.upfront)}</span><span className="text-ink-2">{bill(o.monthly_bill)}/mo</span>
                <button type="button" className="text-accent-ink underline" onClick={() => { setAll(false); setDetail(o); }}>Details</button>
              </div>
            </li>
          ))}
        </ul>
      </Drawer>
      <BreakdownDrawer o={detail} onClose={() => setDetail(null)} />
    </div>
  );
}

/* ---------------------------------------------------------------- 7. Next action */
const SAVED_KEY = "suryavolt.saved.v1";

export function StepNext({ result, state, data }: { result: AdvisorResult; state: AdvisorState; data: AdvisorData }) {
  const toast = useToast();
  const rec = recommended(result);
  const [quote, setQuote] = useState(false);
  const [by, setBy] = useState("");
  const id = `ADV-${hash(JSON.stringify(state.input))}`;
  const stamp = new Date().toISOString();
  const payload = () => ({ id, generated_at: stamp, engine_version: result.engine_version, scenario: state.scenarioLabel, household: state.household, input: state.input, result });

  const save = () => {
    try {
      const list = JSON.parse(localStorage.getItem(SAVED_KEY) ?? "[]");
      const next = [{ id, saved_at: stamp, scenario: state.scenarioLabel, recommendation: rec?.title ?? "No option fits", input: state.input }, ...(Array.isArray(list) ? list : []).filter((x: { id: string }) => x.id !== id)].slice(0, 50);
      localStorage.setItem(SAVED_KEY, JSON.stringify(next));
      toast("Recommendation saved on this device.");
    } catch {
      toast("This browser blocks local storage, so the recommendation could not be saved. Export it instead.", "error");
    }
  };
  const exportJSON = () => { download(`${id}.json`, JSON.stringify(payload(), null, 2), "application/json"); toast("Comparison exported as JSON."); };
  const exportCSV = () => {
    const cell = (v: unknown) => { let s = String(v ?? ""); if (/^[=+\-@]/.test(s)) s = `'${s}`; return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    const head = ["option", "purpose", "pay_now_rs", "installation_quoted", "monthly_bill_rs", "monthly_change_rs", "payback_months", "cost_5y_rs_today", "cost_10y_rs_today", "battery_replacements_10y_rs", "backup_minutes", "backup_minutes_worst", "outage_coverage", "carries_load", "backup_long_enough", "within_budget", "needs_subsidy", "recommended"];
    const rows = result.options.map((o) => [o.title, o.purpose, o.upfront, o.install_known, o.monthly_bill, o.monthly_change, o.payback_months ?? "", o.cost_5y, o.cost_10y, o.replacement_10y, o.backup_minutes ?? "", o.backup_minutes_worst ?? "", o.outage_coverage ?? "", o.power_ok, o.backup_ok, o.budget_ok, o.needs_subsidy, o.id === result.recommended_id].map(cell).join(","));
    download(`${id}.csv`, [head.join(","), ...rows].join("\n"), "text/csv");
    toast("Comparison exported as CSV.");
  };
  const requestReview = () => {
    if (!result.valid) return;
    const rec2 = rec;
    createRecord({
      id, source: "advisor", reference: state.scenarioLabel, created_by: by.trim().slice(0, 80),
      title: rec2 ? rec2.title : "No option fits the needs within budget",
      recommendation: result.headline,
      evidence: [
        ...result.reasons.map((r) => ({ label: "Reason", value: r, kind: "CALCULATED" })),
        { label: "Customer type", value: state.input.customer_type === "existing" ? "Existing connected customer" : "Walk-in customer", kind: "SCENARIO" },
        { label: "Area", value: state.input.area, kind: "SCENARIO" },
      ],
      indicators: rec2 ? [
        { label: "Pay now", value: rupees(rec2.upfront) + (rec2.install_known ? "" : " + installation") },
        { label: "Monthly bill", value: bill(rec2.monthly_bill) },
        { label: "Backup for must-run", value: rec2.backup_minutes === null ? "None" : minutes(rec2.backup_minutes) },
        { label: "10-year cost, today's money", value: rupees(rec2.cost_10y) },
      ] : [],
      confidence: state.input.customer_type === "existing" ? "Measured behaviour plus scenario inputs" : "Scenario inputs only",
    });
    toast("Sent to Decision review. A salesperson must confirm the inputs before quoting.");
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <h2 className="text-[1.6rem]">What happens next</h2>
        <p className="lede">The advisor never places an order. A salesperson confirms the bill, installation and eligibility, then the customer decides.</p>
      </div>
      <Problems result={result} />
      <div className="grid gap-4 md:grid-cols-2">
        <div className="panel flex flex-col gap-3 p-4">
          <h3>Send for salesperson review</h3>
          <p className="text-sm text-ink-2">Adds this recommendation, its evidence and the inputs to the decision log, with status Open.</p>
          <Field label="Your name (optional)" htmlFor="adv-by"><Input id="adv-by" value={by} onChange={(e) => setBy(e.target.value)} maxLength={80} placeholder="e.g. showroom advisor" /></Field>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={requestReview} disabled={!result.valid}><Send className="h-4 w-4" aria-hidden />Request review</Button>
            {OFFLINE
              ? <span className="inline-flex min-h-11 items-center px-2 text-[13px] text-ink-3">Offline copy: the log stays in this browser. Export JSON to share it.</span>
              : <Link to="/review" className="inline-flex h-11 items-center px-2 text-sm font-medium text-accent-ink underline">Open the review log</Link>}
          </div>
        </div>
        <div className="panel flex flex-col gap-3 p-4">
          <h3>Keep or share the comparison</h3>
          <p className="text-sm text-ink-2">Saved items stay on this device. Exports include every option, the inputs and the engine version.</p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={save} disabled={!result.valid}><Save className="h-4 w-4" aria-hidden />Save</Button>
            <Button onClick={exportJSON} disabled={!result.valid}><Download className="h-4 w-4" aria-hidden />JSON</Button>
            <Button onClick={exportCSV} disabled={!result.valid}><Download className="h-4 w-4" aria-hidden />CSV</Button>
            <Button onClick={() => window.print()} disabled={!result.valid}><Printer className="h-4 w-4" aria-hidden />Print</Button>
            <Button onClick={() => setQuote(true)} disabled={!result.valid || !rec || rec.items.length === 0}><FileText className="h-4 w-4" aria-hidden />Quote draft</Button>
          </div>
        </div>
      </div>
      <Modal open={quote} onClose={() => setQuote(false)} title="Quote draft">
        {rec && (
          <div className="flex flex-col gap-3 text-sm">
            <p className="rounded bg-sev2-soft px-3 py-2 text-[13px]">Draft for discussion, not a binding quote. Prices from the Suryavolt catalogue (incl. GST). Installation and eligibility must be confirmed by a salesperson.</p>
            <p><span className="text-ink-3">For:</span> {state.scenarioLabel}, {state.input.area}</p>
            <table className="w-full">
              <tbody>
                {rec.items.map((i) => <tr key={i.sku} className="border-t hairline"><td className="py-1.5">{i.qty} x {i.name}</td><td className="num py-1.5 text-right">{rupees(i.qty * i.unit_price)}</td></tr>)}
                {rec.breakdown.filter((b) => b.label.toLowerCase().includes("subsidy")).map((b) => <tr key={b.label} className="border-t hairline"><td className="py-1.5">{b.label}</td><td className="num py-1.5 text-right">{rupees(b.value)}</td></tr>)}
                <tr className="border-t-2 border-line-strong font-semibold"><td className="py-1.5">Total now</td><td className="num py-1.5 text-right">{rupees(rec.upfront)}{rec.install_known ? "" : " + installation"}</td></tr>
              </tbody>
            </table>
            <p className="text-ink-2">Expected monthly bill: {bill(rec.monthly_bill)} ({monthlyChange(rec.monthly_change).toLowerCase()}). Backup for must-run appliances: {rec.backup_minutes === null ? "none" : minutes(rec.backup_minutes)}.</p>
            <div className="flex gap-2"><Button onClick={() => window.print()}><Printer className="h-4 w-4" aria-hidden />Print</Button><Button variant="quiet" onClick={() => setQuote(false)}>Close</Button></div>
          </div>
        )}
      </Modal>
      <p className="text-[13px] text-ink-3">Engine {result.engine_version}. Catalogue of {data.ctx.catalogue.length} products. Same inputs always give the same answer.</p>
    </div>
  );
}
