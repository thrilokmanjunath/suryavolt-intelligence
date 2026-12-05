import { useMemo, useState } from "react";
import { Link } from "react-router";
import { LayoutGroup, motion, useReducedMotion } from "framer-motion";
import { ArrowDown, ArrowUp, Info, RotateCcw, AlertTriangle } from "lucide-react";
import type { AreaRecord, MarketModel } from "@/contracts/contract";
import { loadAreas, loadDevices, loadMarketModel, loadModelsRaw } from "@/data/load";
import { archetypeLabels } from "@/lib/models";
import { useLoad } from "@/data/useLoad";
import { defaultWeights, indicatorSpread, rankAreas, type Weights } from "@/lib/market";
import {
  Button, ConfidenceMark, Drawer, ErrorState, EvidenceChip, LoadingBlock, PageHeader, SectionTitle, Select, Slider, cx,
} from "@/components/ui";
import { HourBars } from "@/components/charts/Series";
import { cleanText, minutes, num, pct } from "@/lib/format";

export default function Market() {
  const { data, error, loading, retry } = useLoad(async () => {
    const [areas, model, devices, models] = await Promise.all([loadAreas(), loadMarketModel(), loadDevices(), loadModelsRaw()]);
    return { areas, model, devices, labels: archetypeLabels(models) };
  });
  if (loading) return <LoadingBlock label="Loading areas" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} onRetry={retry} />;
  return <MarketBody areas={data.areas} model={data.model} labels={data.labels} families={[...new Set(data.devices.map((d) => d.family))].sort()} />;
}

function MarketBody({ areas, model, families, labels }: { areas: AreaRecord[]; model: MarketModel; families: string[]; labels: Record<string, string> }) {
  const defaults = useMemo(() => defaultWeights(model), [model]);
  const [w, setW] = useState<Weights>(defaults);
  const [family, setFamily] = useState("");
  const [open, setOpen] = useState<AreaRecord | null>(null);
  const [cmp, setCmp] = useState<[string, string]>([areas[0]?.area ?? "", areas[1]?.area ?? ""]);
  const reduce = useReducedMotion();
  const ranked = useMemo(() => rankAreas(areas, w), [areas, w]);
  const changed = Object.keys(w).some((k) => Math.abs(w[k] - defaults[k]) > 1e-9);
  const top = [...areas].sort((a, b) => a.rank - b.rank)[0];
  const robust = areas.filter((a) => a.top3_share >= 0.8).map((a) => a.area);
  const maxOut = Math.max(...areas.map((a) => Math.max(a.observed.outage_hours_yr, a.adjusted.outage_hours_ci[1])));
  const units = (a: AreaRecord) => (family ? a.family_mix[family] ?? 0 : a.units);
  const unitCounts = areas.map((a) => a.units);
  const minU = Math.min(...unitCounts), maxU = Math.max(...unitCounts);
  const lowAreas = areas.filter((a) => a.confidence === "Low");
  const allLow = lowAreas.length === areas.length;
  const live = useMemo(() => Object.fromEntries(ranked.map((r) => [r.area.area, r])), [ranked]);

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Market intelligence"
        what={`How power cuts, equipment stress and sizing differ across ${areas.length} Bengaluru areas, measured on connected customers' units, with each area's opportunity score and how stable its rank is.`}
        why={`Bengaluru is not one market. ${top ? `${top.area} ranks first` : ""}${robust.length ? `; ${robust.join(" and ")} stay in the top three under almost any weighting` : ""}. ${allLow ? `Every area rests on ${minU} to ${maxU} units, so read ranks as ranges, not verdicts.` : lowAreas.length ? `${lowAreas.length} areas with few units are flagged as less certain.` : ""}`}
        next="Adjust the weights to your sales priorities, open an area for what to sell there and why, and compare two areas side by side."
      />

      <div className="flex items-start gap-3 rounded-[var(--radius-panel)] border border-sev1/30 bg-sev1-soft px-4 py-3 text-sm" role="note">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sev1" aria-hidden />
        <p><span className="font-semibold">Telemetry from connected customers, not market size.</span> These are the needs of {minU === maxU ? minU : `${minU} to ${maxU}`} existing customers per area. They show where our customers struggle, not how many homes could buy.</p>
      </div>

      <section aria-label="Area ranking" className="grid gap-8 lg:grid-cols-[300px_minmax(0,1fr)]">
        <div className="flex flex-col gap-5 lg:sticky lg:top-6 lg:self-start">
          <SectionTitle>Your priorities</SectionTitle>
          {model.indicators.map((i) => {
            const sp = indicatorSpread(areas, i.key);
            return (
              <div key={i.key} className={sp?.erased ? "opacity-60" : undefined}>
                <Slider label={i.label} value={w[i.key] ?? 0} min={0} max={1} step={0.05} onChange={(v) => setW({ ...w, [i.key]: v })}
                  display={`${Math.round(((w[i.key] ?? 0) / Math.max(1e-9, Object.values(w).reduce((s, x) => s + x, 0))) * 100)}%`} />
                <p className="mt-0.5 text-[12.5px] text-ink-3">{i.why}</p>
                {sp?.erased && (
                  <p className="mt-1 flex items-start gap-1.5 text-[12.5px] text-sev2"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                    Does not separate areas: observed {pct(sp.obsMin)} to {pct(sp.obsMax)}, but with 3 to 7 units per area the adjusted values are all {pct(sp.adjMin)} to {pct(sp.adjMax)}. Weighting it moves ranks by noise only.</p>
                )}
              </div>
            );
          })}
          <Button variant="secondary" size="sm" onClick={() => setW(defaults)} disabled={!changed}><RotateCcw className="h-4 w-4" aria-hidden />Reset to default weights</Button>
          <div>
            <label htmlFor="fam" className="mb-1 block text-sm font-medium">Show units of</label>
            <Select id="fam" value={family} onChange={(e) => setFamily(e.target.value)}>
              <option value="">All product families</option>
              {families.map((f) => <option key={f}>{f}</option>)}
            </Select>
            <p className="mt-1 text-[12.5px] text-ink-3">Filters the unit counts shown; the score always uses every unit in the area.</p>
          </div>
          <p className="text-[12.5px] text-ink-3">{model.method}</p>
        </div>

        <div className="min-w-0">
          <div className="mb-2 hidden grid-cols-[44px_minmax(0,1.3fr)_minmax(0,1.2fr)_minmax(0,1fr)_72px] gap-3 px-3 text-[12.5px] text-ink-3 md:grid">
            <span>Rank</span><span>Area</span><span>Power cuts a year (observed, adjusted range)</span><span>Rank range in {num(model.sensitivity_runs)} weightings</span><span className="text-right">Score</span>
          </div>
          {allLow && <p className="mb-2 flex items-start gap-2 px-1 text-[13px] text-sev2"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />Every area is a small sample. The rank range shows how far each area moves when homes are resampled and weights vary.</p>}
          <LayoutGroup>
            <ol className="flex flex-col gap-2">
              {ranked.map(({ area: a, score, rank, delta, tied }) => (
                <motion.li key={a.area} layout={!reduce} transition={{ type: "spring", stiffness: 500, damping: 40 }}>
                  <button type="button" onClick={() => setOpen(a)}
                    className={cx("grid w-full grid-cols-[44px_minmax(0,1fr)_64px] items-center gap-3 rounded-[var(--radius-panel)] border bg-panel px-3 py-3 text-left transition-colors hover:border-ink-3 md:grid-cols-[44px_minmax(0,1.3fr)_minmax(0,1.2fr)_minmax(0,1fr)_72px]",
                      a.confidence === "Low" && !allLow ? "border-dashed border-line-strong" : "border-line", family && units(a) === 0 && "opacity-50")}>
                    <span className="num flex items-center gap-1 font-display text-2xl font-semibold">
                      <span aria-label={tied ? `tied for rank ${rank}` : `rank ${rank}`}>{tied ? `=${rank}` : rank}</span>
                      {changed && delta !== 0 && !tied && (delta > 0 ? <ArrowUp className="h-3.5 w-3.5 text-ok" aria-label={`up ${delta}`} /> : <ArrowDown className="h-3.5 w-3.5 text-sev3" aria-label={`down ${-delta}`} />)}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate font-semibold">{a.area}</span>
                      <span className="block text-[13px] text-ink-3">{num(units(a))} {family ? family.toLowerCase() : ""} {units(a) === 1 ? "unit" : "units"}. {a.segment}</span>
                      <span className="num mt-0.5 block text-[12.5px] text-ink-2 md:hidden">{num(a.observed.outage_hours_yr)} h of cuts a year. Rank {a.rank_p10 === a.rank_p90 ? `always ${a.rank_p10}` : `${a.rank_p10} to ${a.rank_p90}`} across weightings.</span>
                      {a.confidence === "Low" && !allLow && <span className="mt-0.5 inline-flex items-center gap-1 text-[12px] font-medium text-sev2"><AlertTriangle className="h-3 w-3" aria-hidden />Small sample</span>}
                    </span>
                    <span className="hidden md:block"><OutageBar a={a} max={maxOut} /></span>
                    <span className="hidden md:block"><RankRange a={a} n={areas.length} /></span>
                    <span className="num text-right font-display text-xl font-semibold">{Math.round(score)}</span>
                  </button>
                </motion.li>
              ))}
            </ol>
          </LayoutGroup>
          <p className="mt-3 text-[12.5px] text-ink-3">Observed values are the raw averages for the area. Adjusted values pull small areas toward the fleet average (empirical Bayes), so three units cannot look as certain as seven. The bar shows the observed value; the bracket shows the adjusted 95% range from resampling homes.</p>
        </div>
      </section>

      <Compare areas={areas} cmp={cmp} setCmp={setCmp} live={live} />

      <Drawer open={!!open} onClose={() => setOpen(null)} title={open?.area ?? ""} width={640}>
        {open && <AreaDetail a={open} labels={labels} live={live[open.area]} changed={changed} />}
      </Drawer>
    </div>
  );
}

function OutageBar({ a, max }: { a: AreaRecord; max: number }) {
  const s = (v: number) => `${Math.max(0, Math.min(100, (100 * v) / Math.max(1, max)))}%`;
  return (
    <span className="flex flex-col gap-1">
      <span className="relative block h-3 rounded-full bg-line" aria-hidden>
        <span className="absolute inset-y-0 left-0 rounded-full bg-navy-3" style={{ width: s(a.observed.outage_hours_yr) }} />
        <span className="absolute -inset-y-1 border-x-2 border-sev2" style={{ left: s(a.adjusted.outage_hours_ci[0]), width: `calc(${s(a.adjusted.outage_hours_ci[1])} - ${s(a.adjusted.outage_hours_ci[0])})` }} />
      </span>
      <span className="num text-[12.5px] text-ink-2">{num(a.observed.outage_hours_yr)} h observed, {num(a.adjusted.outage_hours_ci[0])} to {num(a.adjusted.outage_hours_ci[1])} h adjusted</span>
    </span>
  );
}

function RankRange({ a, n }: { a: AreaRecord; n: number }) {
  const x = (r: number) => `${((r - 1) / Math.max(1, n - 1)) * 100}%`;
  return (
    <span className="flex flex-col gap-1">
      <span className="relative block h-3" aria-hidden>
        <span className="absolute inset-x-0 top-1/2 h-px bg-line-strong" />
        <span className="absolute top-0.5 h-2 rounded-full bg-accent/70" style={{ left: x(a.rank_p10), width: `calc(${x(a.rank_p90)} - ${x(a.rank_p10)} + 8px)` }} />
      </span>
      <span className="num text-[12.5px] text-ink-2">{a.rank_p10 === a.rank_p90 ? `always ${num(a.rank_p10)}` : `${num(a.rank_p10)} to ${num(a.rank_p90)}`}, top three {pct(a.top3_share)}</span>
    </span>
  );
}

type Live = { rank: number; score: number };
function AreaDetail({ a, labels, live, changed }: { a: AreaRecord; labels: Record<string, string>; live?: Live; changed: boolean }) {
  const rows: [string, string, string][] = [
    ["Power cuts per home a year", `${num(a.observed.outage_hours_yr)} h`, `${num(a.adjusted.outage_hours_yr)} h (${num(a.adjusted.outage_hours_ci[0])} to ${num(a.adjusted.outage_hours_ci[1])})`],
    ["Typical cut length", minutes(a.observed.outage_median_min), "–"],
    ["9 in 10 cuts end within", minutes(a.observed.outage_p90_min), "–"],
    ["Cuts per home a year", num(a.observed.outage_events_yr), "–"],
    ["Units under stress", pct(a.observed.stress_share), pct(a.adjusted.stress_share)],
    ["Units wrongly sized", pct(a.observed.mismatch_share), pct(a.adjusted.mismatch_share)],
    ["Use in the evening peak", pct(a.observed.evening_peak_share), "–"],
  ];
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-display text-xl font-semibold">Rank {live?.rank ?? a.rank}, score {Math.round(live?.score ?? a.score)}</span>
        {changed && live && <span className="text-[13px] text-ink-3">with your weights (default rank {a.rank})</span>}
        <ConfidenceMark level={a.confidence} />
        <span className="text-sm text-ink-2">{a.units} units</span>
      </div>
      {a.warnings.length > 0 && <ul className="flex flex-col gap-1 rounded-[var(--radius-control)] bg-sev2-soft px-3 py-2 text-[13.5px]">{a.warnings.map((x) => <li key={x} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-sev2" aria-hidden />{x}</li>)}</ul>}
      <section>
        <h3 className="mb-2">What to sell here, and why</h3>
        <p className="mb-2 text-sm text-ink-2">{a.segment}</p>
        <ul className="flex flex-col gap-2">{a.what_to_sell.map((s) => <li key={s.sku} className="rounded-[var(--radius-control)] border border-line px-3 py-2 text-sm"><span className="font-semibold">{s.name}</span><span className="block text-ink-2">{cleanText(s.why)}</span></li>)}</ul>
      </section>
      <section>
        <h3 className="mb-2">Observed against adjusted</h3>
        <table className="w-full text-sm">
          <thead className="text-left text-[12.5px] text-ink-3"><tr><th className="py-1 font-medium">Measure</th><th className="py-1 font-medium"><EvidenceChip kind="OBSERVED" compact /></th><th className="py-1 font-medium"><EvidenceChip kind="CALCULATED" compact /> adjusted</th></tr></thead>
          <tbody>{rows.map(([k, o, ad]) => <tr key={k} className="border-t hairline"><td className="py-1.5 pr-2">{k}</td><td className="num py-1.5">{o}</td><td className="num py-1.5">{ad}</td></tr>)}</tbody>
        </table>
      </section>
      {a.outage_by_hour?.length === 24 && <HourBars values={a.outage_by_hour} title="When power cuts start" caption="Share of outage minutes by starting hour" />}
      <section className="grid gap-4 sm:grid-cols-2">
        <MixList title="Products installed" mix={a.family_mix} />
        <MixList title="Household usage patterns" mix={Object.fromEntries(Object.entries(a.archetype_mix ?? {}).map(([k, v]) => [labels[k] ?? k, v]))} chip />
      </section>
      <p className="text-sm"><span className="font-semibold">{num(a.open_alerts)}</span> open service alerts in this area. <Link to="/fleet" className="text-accent-ink underline">Open the fleet queue</Link></p>
    </div>
  );
}

function MixList({ title, mix, chip }: { title: string; mix: Record<string, number>; chip?: boolean }) {
  const entries = Object.entries(mix ?? {}).sort((a, b) => b[1] - a[1]);
  const total = entries.reduce((s, [, v]) => s + v, 0);
  return (
    <div>
      <h3 className="mb-2 flex items-center gap-2">{title}{chip && <EvidenceChip kind="INFERRED" compact />}</h3>
      {entries.length === 0 ? <p className="text-sm text-ink-3">No data.</p> : (
        <ul className="flex flex-col gap-1.5 text-sm">
          {entries.map(([k, v]) => (
            <li key={k} className="grid grid-cols-[minmax(0,1fr)_40px] items-center gap-2">
              <span className="min-w-0"><span className="block truncate">{k}</span><span className="block h-1.5 rounded-full bg-line"><span className="block h-full rounded-full bg-navy-3" style={{ width: `${total ? (100 * v) / total : 0}%` }} /></span></span>
              <span className="num text-right">{num(v, v < 1 ? 2 : 0)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Compare({ areas, cmp, setCmp, live }: { areas: AreaRecord[]; cmp: [string, string]; setCmp: (c: [string, string]) => void; live: Record<string, Live> }) {
  const A = areas.find((a) => a.area === cmp[0]);
  const B = areas.find((a) => a.area === cmp[1]);
  const rows: [string, (a: AreaRecord) => string][] = [
    ["Units observed", (a) => `${a.units} (${a.confidence.toLowerCase()} confidence)`],
    ["Rank and score", (a) => `${live[a.area]?.rank ?? a.rank}, score ${Math.round(live[a.area]?.score ?? a.score)}`],
    ["Rank range", (a) => `${a.rank_p10} to ${a.rank_p90}`],
    ["Power cuts a year, observed", (a) => `${num(a.observed.outage_hours_yr)} h`],
    ["Power cuts a year, adjusted", (a) => `${num(a.adjusted.outage_hours_yr)} h`],
    ["Typical cut", (a) => minutes(a.observed.outage_median_min)],
    ["9 in 10 cuts end within", (a) => minutes(a.observed.outage_p90_min)],
    ["Units under stress, observed", (a) => pct(a.observed.stress_share)],
    ["Units under stress, adjusted (scored)", (a) => pct(a.adjusted.stress_share)],
    ["Units wrongly sized, adjusted (scored)", (a) => pct(a.adjusted.mismatch_share)],
    ["Segment", (a) => a.segment],
    ["Lead product", (a) => a.what_to_sell[0]?.name ?? "–"],
  ];
  return (
    <section aria-label="Compare two areas" className="flex flex-col gap-4">
      <SectionTitle>Compare two areas</SectionTitle>
      <div className="grid grid-cols-2 gap-3">
        {[0, 1].map((i) => (
          <div key={i}>
            <label htmlFor={`cmp-${i}`} className="sr-only">Area {i + 1}</label>
            <Select id={`cmp-${i}`} value={cmp[i]} onChange={(e) => setCmp(i === 0 ? [e.target.value, cmp[1]] : [cmp[0], e.target.value])}>
              {areas.map((a) => <option key={a.area}>{a.area}</option>)}
            </Select>
          </div>
        ))}
      </div>
      {A && B && (
        <div className="panel" role="table" aria-label={`${A.area} compared with ${B.area}`}>
          <div role="row" className="grid grid-cols-2 gap-x-3 bg-surface px-4 py-2 text-[13px] font-medium text-ink-3 sm:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_minmax(0,1fr)]">
            <span role="columnheader" className="hidden sm:block">Measure</span>
            <span role="columnheader">{A.area}</span><span role="columnheader">{B.area}</span>
          </div>
          {rows.map(([k, f]) => (
            <div role="row" key={k} className="grid grid-cols-2 gap-x-3 border-t hairline px-4 py-2 text-sm sm:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_minmax(0,1fr)]">
              <span role="rowheader" className="col-span-2 text-[12.5px] text-ink-3 sm:col-span-1 sm:text-sm sm:text-ink-2">{k}</span>
              <span role="cell" className="num min-w-0">{f(A)}</span><span role="cell" className="num min-w-0">{f(B)}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
