import { Link } from "react-router";
import { motion, useReducedMotion } from "framer-motion";
import { ChevronRight } from "lucide-react";
import { loadAlerts, loadAreas, loadDemos, loadDevices, loadManifest, loadModelsRaw } from "@/data/load";
import { summariseModels } from "@/lib/models";
import { useLoad } from "@/data/useLoad";
import { useReviewRecords } from "@/lib/useReview";
import { ErrorState, EvidenceChip, EvidenceLegend, LoadingBlock, SectionTitle, cx } from "@/components/ui";
import { date, num } from "@/lib/format";

export default function Home() {
  const { data, error, loading, retry } = useLoad(async () => {
    const [manifest, devices, alerts, areas, demos, models] = await Promise.all([
      loadManifest(), loadDevices(), loadAlerts(), loadAreas(), loadDemos().catch(() => []), loadModelsRaw(),
    ]);
    return { manifest, devices, alerts, areas, demos, models: summariseModels(models) };
  });
  const records = useReviewRecords();
  const reduce = useReducedMotion();
  if (loading) return <LoadingBlock label="Loading the fleet" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} onRetry={retry} />;
  const { manifest, devices, alerts, areas, demos, models } = data;

  const alertedDevices = new Set(alerts.map((a) => a.device_id)).size;
  const week = new Set(alerts.filter((a) => a.severity === 3).map((a) => a.device_id)).size;
  const pending = records.filter((r) => ["Open", "Under review", "Technician recommended"].includes(r.status)).length;
  const outcomes = records.filter((r) => r.outcome).length;
  const topArea = [...areas].sort((a, b) => a.rank - b.rank)[0];
  const bands = { High: 0, Medium: 0, Low: 0 } as Record<string, number>;
  devices.forEach((d) => { bands[d.trust.band] = (bands[d.trust.band] ?? 0) + 1; });
  const quarantined = manifest.quarantine.reduce((s, q) => s + q.rows, 0);
  const millions = manifest.counts.rows_raw / 1e6;

  const loop = [
    { name: "Observe", value: `${num(millions, 2)}M`, text: `readings from ${devices.length} units, both gateway generations`, to: "/fleet" },
    { name: "Understand", value: num(alerts.length), text: `evidence-backed findings on ${alertedDevices} units`, to: "/fleet" },
    { name: "Decide", value: num(week), text: "homes to call this week, before they call us", to: "/fleet" },
    { name: "Act", value: num(pending), text: "actions waiting for a person's approval on this device", to: "/review" },
    { name: "Learn", value: num(outcomes), text: "outcomes recorded to judge the rules against", to: "/review" },
  ];

  return (
    <div className="flex flex-col gap-12">
      <section aria-labelledby="hero" className="flex flex-col gap-8 pt-2">
        <div className="flex max-w-[60rem] flex-col gap-4">
          <p className="font-display text-lg font-medium text-accent-ink">Suryavolt Intelligence</p>
          <h1 id="hero" className="text-[2.6rem] leading-[1.02] sm:text-[3.4rem] md:text-[4rem]">From energy telemetry to intelligent decisions.</h1>
          <p className="lede text-[1.08rem]">A year of five-minute readings from Suryavolt's connected inverters, turned into three decisions: who needs service, where the business should focus, and what a customer should actually buy. Every number shows where it came from, and a person approves every action.</p>
        </div>

        <ol aria-label="Decision loop" className="grid overflow-hidden rounded-[var(--radius-panel)] border border-navy bg-navy text-on-navy sm:grid-cols-5">
          {loop.map((s, i) => (
            <motion.li key={s.name}
              initial={reduce ? false : { opacity: 0.25 }} animate={{ opacity: 1 }} transition={{ delay: 0.15 + i * 0.18, duration: 0.35 }}
              className={cx("relative", i > 0 && "border-t border-navy-3 sm:border-l sm:border-t-0")}>
              <Link to={s.to} className="flex h-full flex-col gap-1 px-5 py-5 transition-colors hover:bg-navy-2">
                <span className="flex items-center gap-2 text-sm font-medium text-on-navy-2">
                  <span className="num inline-flex h-5 w-5 items-center justify-center rounded-full border border-[#5FC4B8] text-[11px] text-[#5FC4B8]">{i + 1}</span>{s.name}
                </span>
                <span className="num font-display text-[2.4rem] font-semibold leading-none text-white">{s.value}</span>
                <span className="text-[13.5px] leading-snug text-on-navy">{s.text}</span>
              </Link>
              {!reduce && <motion.span aria-hidden className="absolute bottom-0 left-0 h-[3px] bg-[#5FC4B8]" initial={{ width: 0 }} animate={{ width: "100%" }} transition={{ delay: 0.15 + i * 0.18, duration: 0.35 }} />}
            </motion.li>
          ))}
        </ol>
      </section>

      <section aria-label="Decisions" className="flex flex-col gap-3">
        <SectionTitle>Three decisions</SectionTitle>
        <ul className="flex flex-col divide-y divide-[var(--color-line)] border-y hairline">
          <Entry to="/fleet" title="Who needs service before they complain?"
            body={`${num(week)} homes this week and ${num(alertedDevices - week)} more on the list, each with the readings behind it, a confidence level and a call script.`} />
          <Entry to="/market" title="Where should the business focus, and with what?"
            body={topArea ? `${topArea.area} ranks first: ${topArea.segment.toLowerCase()}. Rankings come with their uncertainty, and small areas are flagged.` : "Area ranking with uncertainty."} />
          <Entry to="/advisor" title="So what should this customer buy?"
            body={`A guided, calculated answer for existing and walk-in customers, where buying nothing is a valid result. ${demos.length ? `Try it on ${demos.length} real households.` : ""}`} />
        </ul>
      </section>

      <section aria-label="Why the numbers can be trusted" className="grid gap-8 md:grid-cols-2">
        <div className="flex flex-col gap-3">
          <SectionTitle>Where the data comes from</SectionTitle>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4 text-sm">
            <div><dt className="text-ink-3">Period</dt><dd className="font-medium">{date(manifest.window.start)} to {date(manifest.window.end)}</dd></div>
            <div><dt className="text-ink-3">Units</dt><dd className="font-medium">{manifest.counts.devices}, of which {manifest.counts.fw1_devices} on the first-generation gateway</dd></div>
            <div><dt className="text-ink-3">Readings kept</dt><dd className="num font-medium">{num(manifest.counts.rows_clean)} of {num(manifest.counts.rows_raw)}</dd></div>
            <div><dt className="text-ink-3">Set aside or repaired</dt><dd className="num font-medium">{num(quarantined)} rows under {manifest.quarantine.length} recorded rules</dd></div>
            <div className="col-span-2"><dt className="text-ink-3">Telemetry trust</dt>
              <dd className="font-medium">{bands.High ?? 0} units high, {bands.Medium ?? 0} medium, {bands.Low ?? 0} low. Low trust caps a finding at “suspected”.</dd></div>
          </dl>
          {manifest.privacy?.length > 0 && <p className="text-[13px] text-ink-3">Privacy: {manifest.privacy.join("; ")}.</p>}
        </div>
        <div className="flex flex-col gap-3">
          <SectionTitle>How the patterns are found</SectionTitle>
          {models.length === 0 ? <p className="text-sm text-ink-2">Model documentation is not in this bundle.</p> : (
            <ul className="flex flex-col gap-3 text-sm">
              {models.map((m) => (
                <li key={m.name}>
                  <p className="flex items-center gap-2 font-semibold">{m.name}<EvidenceChip kind="INFERRED" compact /></p>
                  <p className="text-ink-2">{m.what}</p>
                  {m.check && <p className="mt-0.5 text-[13px] text-ink-3">{m.check}</p>}
                </li>
              ))}
            </ul>
          )}
          <p className="text-[13px] text-ink-3">No failure-prediction accuracy is claimed: the data has no recorded failures to test one against.</p>
        </div>
      </section>

      <section aria-label="Evidence labels" className="flex flex-col gap-3 border-t hairline pt-6">
        <SectionTitle>How to read the labels</SectionTitle>
        <EvidenceLegend />
      </section>
    </div>
  );
}

function Entry({ to, title, body }: { to: string; title: string; body: string }) {
  return (
    <li>
      <Link to={to} className="group flex items-center justify-between gap-4 py-5">
        <span className="min-w-0">
          <span className="block font-display text-[1.5rem] font-semibold group-hover:text-accent-ink">{title}</span>
          <span className="mt-1 block max-w-[70ch] text-[15px] text-ink-2">{body}</span>
        </span>
        <ChevronRight className="h-6 w-6 shrink-0 text-ink-3 transition-transform group-hover:translate-x-1 group-hover:text-accent-ink" aria-hidden />
      </Link>
    </li>
  );
}
