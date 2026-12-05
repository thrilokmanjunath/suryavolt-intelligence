import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Search, ChevronRight } from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import { loadAlerts, loadDevices, loadManifest } from "@/data/load";
import { useLoad } from "@/data/useLoad";
import { buildQueue, emptyFilter, filterQueue, reviewIdFor, type QueueFilter } from "@/lib/fleet";
import { useReviewRecords } from "@/lib/useReview";
import {
  ConfidenceMark, EmptyState, ErrorState, Input, LoadingBlock, Metric, PageHeader, Select, SectionTitle, SeverityBadge, StatusBadge, cx,
} from "@/components/ui";
import { date, num, plural, cleanText } from "@/lib/format";

export default function Fleet() {
  const { data, error, loading, retry } = useLoad(async () => {
    const [devices, alerts, manifest] = await Promise.all([loadDevices(), loadAlerts(), loadManifest()]);
    return { devices, alerts, manifest };
  });
  const records = useReviewRecords();
  const [f, setF] = useState<QueueFilter>(emptyFilter);
  const navigate = useNavigate();
  const reduce = useReducedMotion();

  const queue = useMemo(() => (data ? buildQueue(data.devices, data.alerts) : []), [data]);
  const statusOf = (id: string) => records.find((r) => r.id === reviewIdFor(id))?.status ?? "Not reviewed";
  const rows = useMemo(() => filterQueue(queue, f, statusOf), [queue, f, records]); // eslint-disable-line react-hooks/exhaustive-deps

  if (loading) return <LoadingBlock label="Loading fleet" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} onRetry={retry} />;
  const { devices, alerts } = data;

  const devWith = (pred: (c: string) => boolean) => new Set(alerts.filter((a) => pred(a.category)).map((a) => a.device_id)).size;
  const sev3 = queue.filter((r) => r.severity === 3).length;
  const sev2 = queue.filter((r) => r.severity === 2).length;
  const lowTrust = devices.filter((d) => d.trust.band === "Low").length;
  const healthy = devices.length - queue.length;
  const fleetRecords = records.filter((r) => r.source === "fleet");
  const pending = fleetRecords.filter((r) => ["Open", "Under review", "Technician recommended"].includes(r.status)).length;
  const resolved = new Set(fleetRecords.filter((r) => r.status === "Resolved").map((r) => r.reference));
  const unresolved = queue.filter((r) => !resolved.has(r.device.device_id)).length;
  const tech = queue.filter((r) => r.alerts.some((a) => a.technician_visit)).length;

  const areas = [...new Set(devices.map((d) => d.area))].sort();
  const families = [...new Set(devices.map((d) => d.family))].sort();
  const categories = [...new Set(alerts.map((a) => a.category))].sort();
  const dist = [
    { label: "Call this week", n: sev3, cls: "bg-sev3" },
    { label: "Call this month", n: sev2, cls: "bg-sev2" },
    { label: "Next contact", n: queue.filter((r) => r.severity === 1).length, cls: "bg-sev1" },
    { label: "No open issue", n: healthy, cls: "bg-ok" },
  ];

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Fleet intelligence"
        what={`${plural(devices.length, "connected unit")} across ${areas.length} areas, checked against engineering rules, each home's own baseline and a pattern model. Every alert lists the readings behind it.`}
        why={`${plural(sev3, "home")} should be called this week, before the customer notices. ${tech} need a technician; the rest can be handled by phone. Urgency is judged as of the last reading, ${dataEnd(data?.manifest)}: refresh the telemetry before acting on it later.`}
        next="Work down the queue. Open a unit to see its 12-month history and evidence, then approve, change or reject the proposed action."
      />

      <section aria-label="Fleet overview" className="flex flex-col gap-5">
        <div className="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-4">
          <Metric label="Call this week" value={num(sev3)} sub={`${num(sev2)} more this month`} tone="sev3" />
          <Metric label="Technician visits proposed" value={num(tech)} sub="Need a manager's approval" />
          <Metric label="Unresolved" value={num(unresolved)} sub={`${num(pending)} awaiting a decision`} />
          <Metric label="Low-trust telemetry" value={num(lowTrust)} sub="Findings capped at suspected" />
        </div>
        <div>
          <div className="flex h-3 w-full overflow-hidden rounded-full bg-line" role="img"
            aria-label={dist.map((d) => `${d.label}: ${d.n}`).join(", ")}>
            {dist.map((d) => d.n > 0 && (
              <motion.span key={d.label} className={d.cls} initial={reduce ? false : { width: 0 }} animate={{ width: `${(100 * d.n) / devices.length}%` }} transition={{ duration: 0.6, ease: "easeOut" }} />
            ))}
          </div>
          <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-ink-2">
            {dist.map((d) => <li key={d.label} className="flex items-center gap-1.5"><span aria-hidden className={cx("h-2.5 w-2.5 rounded-full", d.cls)} />{d.label} <span className="num font-semibold text-ink">{d.n}</span></li>)}
          </ul>
        </div>
        <div className="grid gap-x-6 gap-y-1 text-sm text-ink-2 sm:grid-cols-2 md:grid-cols-4">
          <p>Battery concerns: <span className="num font-semibold text-ink">{devWith((c) => c === "Battery" || c === "Backup")}</span> units</p>
          <p>Overload: <span className="num font-semibold text-ink">{devWith((c) => c === "Overload")}</span> units</p>
          <p>Solar under-performing: <span className="num font-semibold text-ink">{devWith((c) => c === "Solar")}</span> units</p>
          <p>Configuration: <span className="num font-semibold text-ink">{devWith((c) => c === "Configuration")}</span> units</p>
        </div>
      </section>

      <section aria-label="Service queue" className="flex flex-col gap-4">
        <SectionTitle aside={`${rows.length} of ${queue.length} units with open alerts`}>Service queue</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.4fr)_repeat(5,minmax(0,1fr))]">
          <div className="relative sm:col-span-2 lg:col-span-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-3" aria-hidden />
            <label htmlFor="q" className="sr-only">Search units, areas or issues</label>
            <Input id="q" placeholder="Search unit, area or issue" className="pl-9" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
          </div>
          <FilterSelect label="Area" value={f.area} onChange={(v) => setF({ ...f, area: v })} options={areas} />
          <FilterSelect label="Product" value={f.family} onChange={(v) => setF({ ...f, family: v })} options={families} />
          <FilterSelect label="Urgency" value={f.severity} onChange={(v) => setF({ ...f, severity: v })} options={["3", "2", "1"]} labels={{ 3: "This week", 2: "This month", 1: "Next contact" }} />
          <FilterSelect label="Issue" value={f.category} onChange={(v) => setF({ ...f, category: v })} options={categories} />
          <FilterSelect label="Review" value={f.status} onChange={(v) => setF({ ...f, status: v })} options={["Not reviewed", "Open", "Under review", "Technician recommended", "Approved", "Rejected", "Resolved"]} />
        </div>

        {rows.length === 0 ? (
          <EmptyState title="No units match these filters" body="Clear a filter or search term to see the rest of the queue." />
        ) : (
          <>
            {/* desktop table */}
            <div className="panel hidden overflow-hidden lg:block">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-surface text-left text-[13px] text-ink-3">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Unit</th>
                    <th className="px-3 py-2.5 font-medium">Urgency</th>
                    <th className="px-3 py-2.5 font-medium">Issue and evidence</th>
                    <th className="px-3 py-2.5 font-medium">Next action</th>
                    <th className="px-3 py-2.5 font-medium">Confidence</th>
                    <th className="px-3 py-2.5 font-medium">Review</th>
                    <th className="w-8" />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.device.device_id} className="cursor-pointer border-t hairline align-top hover:bg-surface/70" onClick={() => navigate(`/fleet/${r.device.device_id}`)}>
                      <td className="px-4 py-3">
                        <Link to={`/fleet/${r.device.device_id}`} className="font-semibold text-ink hover:underline" onClick={(e) => e.stopPropagation()}>{r.device.device_id}</Link>
                        <div className="text-[13px] text-ink-3">{r.device.area}</div>
                        <div className="text-[13px] text-ink-3">{r.device.family}</div>
                      </td>
                      <td className="px-3 py-3"><SeverityBadge severity={r.severity} /></td>
                      <td className="max-w-[420px] px-3 py-3">
                        <div className="font-medium">{r.top.title}{r.alerts.length > 1 && <span className="font-normal text-ink-3"> and {r.alerts.length - 1} more</span>}</div>
                        <div className="mt-0.5 line-clamp-2 text-[13px] text-ink-2">{r.top.evidence[0] ? `${r.top.evidence[0].label}: ${r.top.evidence[0].value}` : ""}</div>
                        <div className="mt-1 text-[12.5px] text-ink-3">{r.top.status_basis === "confirmed" ? "Confirmed by the unit's own readings." : "Suspected from derived signals."} Last valid reading {date(r.device.last_valid_observation)}.</div>
                      </td>
                      <td className="max-w-[260px] px-3 py-3 text-[13.5px]">{cleanText(r.top.recommended_action)}{r.alerts.some((a) => a.technician_visit) && <div className="mt-1 text-[12.5px] font-medium text-sev2">Technician visit proposed</div>}</td>
                      <td className="px-3 py-3"><ConfidenceMark level={r.top.confidence} reason={r.top.confidence_reason} /></td>
                      <td className="px-3 py-3"><StatusBadge status={statusOf(r.device.device_id)} /></td>
                      <td className="px-2 py-3 text-ink-3"><ChevronRight className="h-4 w-4" aria-hidden /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {/* card list for tablet and phone */}
            <ul className="flex flex-col gap-3 lg:hidden">
              {rows.map((r) => (
                <li key={r.device.device_id}>
                  <Link to={`/fleet/${r.device.device_id}`} className="panel flex flex-col gap-2 p-4 hover:border-ink-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">{r.device.device_id} <span className="font-normal text-ink-3">{r.device.area}</span></span>
                      <SeverityBadge severity={r.severity} />
                    </div>
                    <p className="font-medium">{r.top.title}{r.alerts.length > 1 && <span className="font-normal text-ink-3"> and {r.alerts.length - 1} more</span>}</p>
                    <p className="text-[13.5px] text-ink-2">{cleanText(r.top.recommended_action)}</p>
                    <div className="flex flex-wrap items-center gap-3 text-[12.5px]">
                      <ConfidenceMark level={r.top.confidence} />
                      <StatusBadge status={statusOf(r.device.device_id)} />
                      <span className="text-ink-3">{r.device.family}</span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
        <p className="text-[13px] text-ink-3">Severity reflects how soon to act, not a probability of failure: there are no recorded failures to train or test a failure predictor. Units with no open alert are not shown.</p>
      </section>
    </div>
  );
}

function FilterSelect({ label, value, onChange, options, labels }: { label: string; value: string; onChange: (v: string) => void; options: string[]; labels?: Record<string, string> }) {
  const id = `f-${label}`;
  return (
    <div>
      <label htmlFor={id} className="sr-only">{label}</label>
      <Select id={id} value={value} onChange={(e) => onChange(e.target.value)} className="text-[15px]">
        <option value="">{`${label}: all`}</option>
        {options.map((o) => <option key={o} value={o}>{labels?.[o] ?? o}</option>)}
      </Select>
    </div>
  );
}

/** Last day of telemetry, e.g. "30 April 2026" (urgency is relative to this, not to today). */
function dataEnd(m: unknown): string {
  const end = (m as { window?: { end?: string } } | undefined)?.window?.end;
  const d = end ? new Date(end.replace(" ", "T")) : null;
  return d && !Number.isNaN(d.getTime()) ? d.toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" }) : "the end of the data";
}
