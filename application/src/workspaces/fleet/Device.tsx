import { useMemo } from "react";
import { Link, useParams } from "react-router";
import { ArrowLeft, Wrench, Phone } from "lucide-react";
import type { Alert, Device as DeviceT, DailyRow } from "@/contracts/contract";
import { loadAlerts, loadDaily, loadDevices } from "@/data/load";
import { useLoad } from "@/data/useLoad";
import {
  ConfidenceMark, EmptyState, ErrorState, EvidenceChip, LoadingBlock, SectionTitle, SeverityBadge, Skeleton,
} from "@/components/ui";
import { ReviewPanel } from "@/components/ReviewPanel";
import { DailyArea, DailyBars, DailyLine } from "@/components/charts/Series";
import { date, minutes, num, pct, watts, cleanText, setting } from "@/lib/format";
import { reviewIdFor } from "@/lib/fleet";

export default function Device() {
  const { deviceId = "" } = useParams();
  const base = useLoad(async () => {
    const [devices, alerts] = await Promise.all([loadDevices(), loadAlerts()]);
    return { device: devices.find((d) => d.device_id === deviceId) ?? null, alerts: alerts.filter((a) => a.device_id === deviceId) };
  }, [deviceId]);
  const daily = useLoad(() => loadDaily(deviceId), [deviceId]);

  if (base.loading) return <LoadingBlock label="Loading unit" />;
  if (base.error) return <ErrorState error={base.error} onRetry={base.retry} />;
  if (!base.data?.device) return <EmptyState title={`No unit called ${deviceId}`} body="It may have been removed from the data bundle." action={<Link className="text-sm text-accent-ink underline" to="/fleet">Back to the fleet</Link>} />;
  const { device: d, alerts } = base.data;
  const sorted = [...alerts].sort((a, b) => b.severity - a.severity);

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3 border-b hairline pb-6">
        <Link to="/fleet" className="inline-flex w-fit items-center gap-1 text-sm font-medium text-accent-ink hover:underline"><ArrowLeft className="h-4 w-4" aria-hidden />Service queue</Link>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-[2.2rem]">{d.device_id}</h1>
            <p className="text-ink-2">{d.model} in {d.area}. {d.family}, gateway {d.gateway_fw}.</p>
          </div>
          <SeverityBadge severity={d.max_severity} />
        </div>
        <p className="lede">{sorted.length
          ? `${sorted.length} open ${sorted.length === 1 ? "alert" : "alerts"}. ${sorted[0].title}. Last valid reading ${date(d.last_valid_observation)}.`
          : `No open alerts. Last valid reading ${date(d.last_valid_observation)}.`}</p>
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_380px]">
          <section aria-label="Alerts and evidence" className="flex min-w-0 flex-col gap-4 lg:col-start-1 lg:row-start-1">
            <SectionTitle>What we found</SectionTitle>
            {sorted.length === 0 ? <EmptyState title="Nothing needs attention" body="This unit passed every rule and pattern check for the year." /> :
              sorted.map((a) => <AlertBlock key={a.alert_id} a={a} />)}
          </section>
        <aside className="flex flex-col gap-6 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start">
          <Config d={d} />
          <Trust d={d} />
          <div className="order-first lg:order-none"><ReviewPanel seed={{
            id: reviewIdFor(d.device_id), source: "fleet", reference: d.device_id,
            title: sorted[0]?.title ?? "Routine check",
            recommendation: sorted.map((a) => a.recommended_action).join(" "),
            evidence: sorted.flatMap((a) => a.evidence.slice(0, 3).map((e) => ({ label: `${a.title}: ${e.label}`, value: e.value, kind: e.kind }))),
            indicators: [
              { label: "Trust index", value: `${num(d.trust.tti)} (${d.trust.band})` },
              { label: "Outage hours a year", value: num(d.fingerprint.outage_hours_yr) },
              ...(d.fingerprint.soh_last !== null ? [{ label: "Battery health", value: `${num(d.fingerprint.soh_last, 1)}%` }] : []),
            ],
            confidence: sorted[0] ? `${sorted[0].confidence}: ${sorted[0].confidence_reason}` : "n/a",
            created_by: "",
            status: sorted.some((a) => a.technician_visit) ? "Technician recommended" : "Open",
          }} /></div>
        </aside>
          <section aria-label="Operating history" className="flex min-w-0 flex-col gap-4 lg:col-start-1 lg:row-start-2">
            <SectionTitle aside="One value per day, May 2025 to April 2026">Operating history</SectionTitle>
            {daily.loading ? <div className="grid gap-6 md:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-44" />)}</div>
              : daily.error ? <ErrorState title="History could not load" error={daily.error} onRetry={daily.retry} />
              : <History rows={daily.data!.rows} d={d} />}
          </section>
      </div>
    </div>
  );
}

function AlertBlock({ a }: { a: Alert }) {
  return (
    <article className="panel flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <SeverityBadge severity={a.severity} />
        <span className="rounded-full border border-line-strong px-2 py-0.5 text-xs text-ink-2">{a.category}</span>
        <span className="text-xs font-medium text-ink-2">{a.status_basis === "confirmed" ? "Confirmed" : "Suspected"}</span>
        <span className="ml-auto"><ConfidenceMark level={a.confidence} reason={a.confidence_reason} /></span>
      </div>
      <h3 className="text-[1.2rem]">{a.title}</h3>
      <ul className="flex flex-col gap-1.5">
        {a.evidence.map((e, i) => (
          <li key={i} className="grid gap-1 text-sm sm:grid-cols-[minmax(0,1fr)_auto] sm:gap-3">
            <span><span className="text-ink-2">{e.label}:</span> <span className="num font-medium">{cleanText(e.value)}</span></span>
            <EvidenceChip kind={e.kind} compact />
          </li>
        ))}
      </ul>
      <p className="text-[13px] text-ink-3">{a.confidence_reason} {a.persistence_days > 0 && `Seen on ${a.persistence_days} days${a.first_seen ? ` between ${date(a.first_seen)} and ${date(a.last_seen)}` : ""}.`}</p>
      {a.what_it_is_not && <p className="rounded-[var(--radius-control)] bg-surface px-3 py-2 text-[13.5px] text-ink-2"><span className="font-semibold text-ink">What this is not: </span>{a.what_it_is_not}</p>}
      <div className="grid gap-3 border-t hairline pt-3 md:grid-cols-2">
        <div className="text-sm"><p className="mb-1 flex items-center gap-1.5 font-semibold">{a.technician_visit ? <Wrench className="h-4 w-4" aria-hidden /> : <Phone className="h-4 w-4" aria-hidden />}Recommended action</p>
          <p className="text-ink-2">{cleanText(a.recommended_action)}</p><p className="mt-1 text-[12.5px] text-ink-3">Owner: {a.owner}{a.technician_visit ? ". Technician visit needs approval." : "."}</p></div>
        <div className="text-sm"><p className="mb-1 font-semibold">What to say</p><p className="text-ink-2">“{cleanText(a.call_script)}”</p></div>
      </div>
    </article>
  );
}

function Config({ d }: { d: DeviceT }) {
  const f = d.fingerprint;
  const rows: [string, string][] = [
    ["Rating", `${watts(d.rated_w)} (${num(d.rated_va)} VA)`],
    ["Battery", d.battery_chemistry === "none" ? "None" : `${d.battery_chemistry === "lfp" ? "Lithium (LFP)" : "Lead-acid"}, ${num(d.battery_capacity_ah)} Ah, ${num(d.system_voltage_v)} V`],
    ...(d.bank_usable_kwh !== null ? [["Usable energy", `${num(d.bank_usable_kwh, 2)} kWh`] as [string, string]] : []),
    ...(d.battery_age_years !== null ? [["Battery age", `${num(d.battery_age_years, 1)} years`] as [string, string]] : []),
    ["Solar", d.pv_capacity_wp ? `${num(d.pv_capacity_wp / 1000, 1)} kWp` : "None"],
    ...(d.output_priority || d.charger_priority ? [["Settings recorded", `${setting(d.output_priority)}, charge from ${setting(d.charger_priority)}`] as [string, string]] : []),
    ["Installed", date(d.install_date)],
    ["Peak use (99th pct)", watts(f.load_p99_w)],
    ["Power cuts a year", `${num(f.outage_hours_yr)} h, typically ${minutes(f.outage_median_min)}`],
    ...(f.yield_kwh_per_kwp !== null ? [["Solar yield", `${num(f.yield_kwh_per_kwp)} kWh per kWp`] as [string, string]] : []),
    ...(d.archetype ? [["Usage pattern", `${d.archetype.label} (${pct(d.archetype.confidence)} fit)`] as [string, string]] : []),
  ];
  return (
    <section aria-label="Configuration" className="panel p-4">
      <h2 className="mb-3 text-[1.3rem]">The unit</h2>
      <dl className="flex flex-col divide-y divide-[var(--color-line)] text-sm">
        {rows.map(([k, v]) => <div key={k} className="flex justify-between gap-3 py-2"><dt className="text-ink-3">{k}</dt><dd className="num text-right font-medium">{v}</dd></div>)}
      </dl>
      {d.archetype && <p className="mt-2 flex items-center gap-2 text-[12.5px] text-ink-3"><EvidenceChip kind="INFERRED" compact />Usage pattern comes from clustering daily load shapes.</p>}
    </section>
  );
}

function Trust({ d }: { d: DeviceT }) {
  const t = d.trust;
  const parts: [string, number][] = [["Coverage", t.coverage], ["Validity", t.validity], ["Continuity", t.continuity], ["Integrity", t.integrity]];
  return (
    <section aria-label="Telemetry trust" className="panel p-4">
      <div className="mb-2 flex items-baseline justify-between"><h2 className="text-[1.3rem]">Telemetry trust</h2><span className="num font-display text-2xl font-semibold">{num(t.tti)}</span></div>
      <p className="text-sm text-ink-2">{t.band} trust. Trust index = 100 × coverage × validity × continuity × integrity. Low trust caps every finding at “suspected”.</p>
      <ul className="mt-3 flex flex-col gap-2 text-sm">
        {parts.map(([k, v]) => (
          <li key={k} className="grid grid-cols-[90px_minmax(0,1fr)_48px] items-center gap-2">
            <span className="text-ink-3">{k}</span>
            <span className="h-2 overflow-hidden rounded-full bg-line"><span className="block h-full bg-navy-3" style={{ width: `${Math.max(0, Math.min(100, v * 100))}%` }} /></span>
            <span className="num text-right">{(v * 100).toFixed(1)}</span>
          </li>
        ))}
      </ul>
      {t.notes.length > 0 && <ul className="mt-3 list-disc pl-5 text-[13px] text-ink-2">{t.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
    </section>
  );
}

function History({ rows, d }: { rows: DailyRow[]; d: DeviceT }) {
  const data = useMemo(() => rows, [rows]);
  const hasBattery = d.battery_chemistry !== "none";
  const hasSolar = d.pv_capacity_wp > 0;
  const hasSoh = rows.some((r) => r.soh !== null);
  return (
    <div className="grid gap-x-8 gap-y-8 md:grid-cols-2">
      {d.system_type !== "grid_tie_solar" && <DailyLine data={data} title="Energy used on backed-up circuits" caption="kWh per day" unit="kWh" series={[{ key: "load_kwh", label: "Used", color: "#24506a" }]} />}
      {hasSolar && <DailyLine data={data} title="Solar output per kWp" caption="Actual against what the fleet's healthy units produced that day" unit="kWh/kWp"
        series={[{ key: "pv_per_kwp", label: "This unit", color: "#0b7a70" }, { key: "pv_expected_per_kwp", label: "Expected", color: "#8a97a0", dashed: true }]} />}
      {hasBattery && <DailyLine data={data} title="Lowest battery charge each day" caption="Percent. Deep daily discharge wears batteries" unit="%" domain={[0, 100]} series={[{ key: "soc_min", label: "Lowest charge", color: "#9a5200" }]} />}
      {hasBattery && <DailyLine data={data} title="Battery temperature" caption="Daily maximum, °C" unit="°C" series={[{ key: "temp_max", label: "Max", color: "#b3261e" }]} />}
      {hasSoh && <DailyLine data={data} title="Battery health (BMS)" caption="Percent of original capacity" unit="%" series={[{ key: "soh", label: "Health", color: "#6a3fc0" }]} />}
      <DailyArea data={data} k="out_min" title="Power-cut minutes" caption="Minutes per day with mains below 150 V while the unit was reporting" color="#24506a" unit="min" />
      <DailyBars data={data} title="Fault codes raised by the unit" caption="Readings per day"
        series={[{ key: "e01", label: "Overload", color: "#9a5200" }, { key: "e03", label: "Low battery", color: "#b3261e" }, { key: "e04", label: "Cell imbalance", color: "#6a3fc0" }, { key: "e05", label: "Mains out of range", color: "#8a97a0" }]} />
      {rows.some((r) => r.anomaly !== null) && <DailyLine data={data} title="Pattern anomaly score" caption="0 to 1. How unusual the day was for this home (a secondary signal, not a verdict)" series={[{ key: "anomaly", label: "Score", color: "#6a3fc0" }]} domain={[0, 1]} />}
      <DailyArea data={data} k="cov" title="Reporting coverage" caption="Share of the day's 288 readings received" color="#5a6974" />
    </div>
  );
}
