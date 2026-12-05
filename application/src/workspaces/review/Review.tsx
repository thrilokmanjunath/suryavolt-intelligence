import { useMemo, useState } from "react";
import { Link } from "react-router";
import { Download, HardDrive, Trash2 } from "lucide-react";
import { download, removeAll, storageAvailable, toCSV, type ReviewRecord, decisionPast } from "@/lib/review";
import { useReviewRecords } from "@/lib/useReview";
import { DecisionForm, LOCAL_NOTE, Timeline } from "@/components/ReviewPanel";
import { Button, Drawer, EmptyState, EvidenceChip, Metric, Modal, PageHeader, Select, StatusBadge, useToast } from "@/components/ui";
import { dateTime, num } from "@/lib/format";

const STATUSES = ["Open", "Under review", "Technician recommended", "Approved", "Rejected", "Resolved"];

export default function Review() {
  const records = useReviewRecords();
  const toast = useToast();
  const [status, setStatus] = useState("");
  const [source, setSource] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const rows = useMemo(() => records.filter((r) => (!status || r.status === status) && (!source || r.source === source)), [records, status, source]);
  const current = records.find((r) => r.id === open) ?? null;
  const pending = records.filter((r) => ["Open", "Under review", "Technician recommended"].includes(r.status)).length;
  const decided = records.filter((r) => r.events.length > 0).length;
  const overridden = records.filter((r) => r.events.some((e) => e.decision === "Modify" || e.decision === "Reject")).length;
  const outcomes = records.filter((r) => r.outcome).length;
  const stamp = new Date().toISOString().slice(0, 10);

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Decision review"
        what="Every recommendation a person has sent for review, with its evidence, the decision taken, who took it and why, and what happened afterwards."
        why="The system proposes; people decide. Technician visits, overrides and quotes are traceable, and recorded outcomes become the labelled examples a future failure model needs."
        next={pending ? `Decide the ${pending} open ${pending === 1 ? "item" : "items"}. Changing or rejecting a recommendation needs a reason.` : "Send an alert from a unit's page or a recommendation from the advisor to start the log."}
        actions={<>
          <Button size="sm" onClick={() => { download(`suryavolt-review-${stamp}.csv`, toCSV(records), "text/csv"); toast("Review log exported as CSV."); }} disabled={!records.length}><Download className="h-4 w-4" aria-hidden />CSV</Button>
          <Button size="sm" onClick={() => { download(`suryavolt-review-${stamp}.json`, JSON.stringify(records, null, 2), "application/json"); toast("Review log exported as JSON."); }} disabled={!records.length}><Download className="h-4 w-4" aria-hidden />JSON</Button>
        </>}
      />

      <div className="flex items-start gap-3 rounded-[var(--radius-panel)] border border-line-strong bg-panel px-4 py-3 text-sm" role="note">
        <HardDrive className="mt-0.5 h-4 w-4 shrink-0 text-ink-3" aria-hidden />
        <p><span className="font-semibold">{LOCAL_NOTE}</span> {storageAvailable() ? "Export the log to share it. A shared deployment would store decisions in an authenticated database instead." : "This browser blocks local storage, so the log lasts only until the page is closed."}</p>
      </div>

      <section aria-label="Summary" className="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-4">
        <Metric label="Awaiting a decision" value={num(pending)} tone={pending ? "sev2" : undefined} />
        <Metric label="Decided" value={num(decided)} />
        <Metric label="Changed or rejected" value={num(overridden)} sub="Each with a recorded reason" />
        <Metric label="Outcomes recorded" value={num(outcomes)} />
      </section>

      {records.length === 0 ? (
        <EmptyState title="No decisions yet"
          body={<>Nothing is pre-filled. Records appear when someone sends an alert from a unit in <Link className="text-accent-ink underline" to="/fleet">Fleet</Link> or a recommendation from the <Link className="text-accent-ink underline" to="/advisor">Advisor</Link>.</>} />
      ) : (
        <section aria-label="Review log" className="flex flex-col gap-3">
          <div className="flex flex-wrap gap-3">
            <div className="w-full sm:w-56"><label htmlFor="rs" className="sr-only">Status</label>
              <Select id="rs" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Status: all</option>{STATUSES.map((s) => <option key={s}>{s}</option>)}</Select></div>
            <div className="w-full sm:w-56"><label htmlFor="rsrc" className="sr-only">Source</label>
              <Select id="rsrc" value={source} onChange={(e) => setSource(e.target.value)}><option value="">Source: all</option><option value="fleet">Fleet alerts</option><option value="advisor">Advisor recommendations</option></Select></div>
          </div>
          <ul className="flex flex-col gap-2">
            {rows.map((r) => <Row key={r.id} r={r} onOpen={() => setOpen(r.id)} />)}
          </ul>
          <div className="pt-2"><Button variant="danger" size="sm" onClick={() => setConfirm(true)}><Trash2 className="h-4 w-4" aria-hidden />Clear the log on this device</Button></div>
        </section>
      )}

      <Drawer open={!!current} onClose={() => setOpen(null)} title={current?.title ?? ""} width={640}>
        {current && (
          <div className="flex flex-col gap-5">
            <div className="flex flex-wrap items-center gap-2 text-sm"><StatusBadge status={current.status} /><span className="text-ink-2">{current.source === "fleet" ? "Fleet alert" : "Advisor recommendation"} for {current.reference}</span>
              {current.source === "fleet" && <Link className="text-accent-ink underline" to={`/fleet/${current.reference}`}>Open the unit</Link>}</div>
            <section><h3 className="mb-1">Recommendation</h3><p className="text-sm text-ink-2">{current.recommendation}</p><p className="mt-1 text-[13px] text-ink-3">Confidence: {current.confidence}</p></section>
            {current.indicators.length > 0 && <section><h3 className="mb-1">Indicators</h3><dl className="grid grid-cols-2 gap-2 text-sm">{current.indicators.map((i) => <div key={i.label}><dt className="text-ink-3">{i.label}</dt><dd className="num font-medium">{i.value}</dd></div>)}</dl></section>}
            <section><h3 className="mb-1">Evidence</h3><ul className="flex flex-col gap-1.5 text-sm">{current.evidence.map((e, i) => <li key={i} className="flex flex-wrap items-start justify-between gap-2"><span><span className="text-ink-2">{e.label}:</span> {e.value}</span><EvidenceChip kind={e.kind} compact /></li>)}</ul></section>
            <section><h3 className="mb-2">History</h3><Timeline record={current} /></section>
            <section className="border-t hairline pt-4"><h3 className="mb-3">Record a decision</h3><DecisionForm record={current} /></section>
          </div>
        )}
      </Drawer>

      <Modal open={confirm} onClose={() => setConfirm(false)} title="Clear the review log?">
        <p className="text-sm text-ink-2">This deletes all {records.length} records stored in this browser. Export them first if you need them. It cannot be undone.</p>
        <div className="mt-4 flex gap-2"><Button variant="danger" onClick={() => { removeAll(); setConfirm(false); toast("Review log cleared on this device.", "info"); }}>Delete all records</Button><Button variant="quiet" onClick={() => setConfirm(false)}>Keep them</Button></div>
      </Modal>
    </div>
  );
}

function Row({ r, onOpen }: { r: ReviewRecord; onOpen: () => void }) {
  const last = r.events[r.events.length - 1];
  return (
    <li>
      <button type="button" onClick={onOpen} className="panel grid w-full gap-2 p-4 text-left hover:border-ink-3 md:grid-cols-[minmax(0,1fr)_200px_180px] md:items-center">
        <span className="min-w-0">
          <span className="block font-semibold">{r.title}</span>
          <span className="block text-[13px] text-ink-3">{r.source === "fleet" ? "Fleet" : "Advisor"}: {r.reference}. Sent {dateTime(r.created_at)}.</span>
        </span>
        <span className="text-[13px] text-ink-2">{last ? `${decisionPast[last.decision] ?? last.decision} by ${last.reviewer}` : "No decision yet"}</span>
        <span className="md:text-right"><StatusBadge status={r.status} /></span>
      </button>
    </li>
  );
}
