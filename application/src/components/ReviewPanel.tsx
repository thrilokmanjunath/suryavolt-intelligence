import { useId, useState } from "react";
import { ClipboardCheck } from "lucide-react";
import {
  createRecord, decisionPast, recordDecision, recordOutcome, ReviewError, storageAvailable,
  type Decision, type Outcome, type ReviewRecord, type ServiceStatus,
} from "@/lib/review";
import { useReviewRecords } from "@/lib/useReview";
import { Button, Field, Input, Select, StatusBadge, useToast } from "./ui";
import { dateTime } from "@/lib/format";

type Seed = Omit<ReviewRecord, "created_at" | "events" | "outcome" | "outcome_note" | "status"> & { status?: ServiceStatus };

export const LOCAL_NOTE = "Stored on this device only. It is not shared with your organisation.";

export function DecisionForm({ record }: { record: ReviewRecord }) {
  const toast = useToast();
  const [reviewer, setReviewer] = useState("");
  const [decision, setDecision] = useState<Decision>("Approve");
  const [reason, setReason] = useState("");
  const [status, setStatus] = useState<ServiceStatus | "">("");
  const [error, setError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Outcome>(record.outcome);
  const [note, setNote] = useState(record.outcome_note);
  const ids = { r: useId(), d: useId(), why: useId(), s: useId(), o: useId(), n: useId() };
  const needsReason = decision === "Modify" || decision === "Reject";

  const submit = () => {
    try {
      recordDecision(record.id, reviewer, decision, reason, status || undefined);
      setError(null); setReason(""); setStatus("");
      toast(`Decision recorded: ${decision}.`);
    } catch (e) {
      setError(e instanceof ReviewError ? e.message : "The decision could not be recorded.");
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Reviewer" htmlFor={ids.r} error={error && !reviewer.trim() ? error : null}>
          <Input id={ids.r} value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={80} placeholder="Name and role" autoComplete="name" />
        </Field>
        <Field label="Decision" htmlFor={ids.d}>
          <Select id={ids.d} value={decision} onChange={(e) => setDecision(e.target.value as Decision)}>
            {(["Approve", "Modify", "Reject", "Request more information"] as Decision[]).map((d) => <option key={d}>{d}</option>)}
          </Select>
        </Field>
      </div>
      <Field label={needsReason ? "Reason (required)" : "Reason or note"} htmlFor={ids.why} error={error && reviewer.trim() ? error : null}>
        <textarea id={ids.why} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} rows={3}
          className="w-full rounded-[var(--radius-control)] border border-control bg-panel px-3 py-2 text-[16px] focus:border-accent" />
      </Field>
      <Field label="Status after this decision" htmlFor={ids.s} hint="Leave as automatic unless the workflow needs a different status.">
        <Select id={ids.s} value={status} onChange={(e) => setStatus(e.target.value as ServiceStatus | "")}>
          <option value="">Automatic</option>
          {(["Open", "Under review", "Technician recommended", "Approved", "Rejected"] as ServiceStatus[]).map((s) => <option key={s}>{s}</option>)}
        </Select>
      </Field>
      <div><Button variant="primary" onClick={submit}><ClipboardCheck className="h-4 w-4" aria-hidden />Record decision</Button></div>

      <div className="border-t hairline pt-4">
        <p className="mb-2 text-sm font-semibold">Outcome, once known</p>
        <div className="grid gap-3 sm:grid-cols-[minmax(0,220px)_minmax(0,1fr)_auto] sm:items-end">
          <Field label="Outcome" htmlFor={ids.o}>
            <Select id={ids.o} value={outcome} onChange={(e) => setOutcome(e.target.value as Outcome)}>
              <option value="">Not known yet</option>
              {(["Visit completed", "Customer contacted", "Issue confirmed", "No fault found", "Quote accepted", "Quote declined", "Other"] as Outcome[]).map((o) => <option key={o}>{o}</option>)}
            </Select>
          </Field>
          <Field label="Note" htmlFor={ids.n}><Input id={ids.n} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} /></Field>
          <Button onClick={() => { recordOutcome(record.id, outcome, note); toast(outcome ? "Outcome recorded; the case is resolved." : "Outcome cleared."); }}>Save outcome</Button>
        </div>
        <p className="mt-2 text-[12.5px] text-ink-3">Outcomes become the labelled examples a future failure model would need.</p>
      </div>
    </div>
  );
}

export function Timeline({ record }: { record: ReviewRecord }) {
  return (
    <ol className="flex flex-col gap-2 text-sm">
      <li className="text-ink-2">Sent for review {dateTime(record.created_at)}{record.created_by ? ` by ${record.created_by}` : ""}.</li>
      {record.events.map((e, i) => (
        <li key={i} className="border-l-2 border-line-strong pl-3">
          <span className="font-semibold">{decisionPast[e.decision] ?? e.decision}</span> by {e.reviewer}, {dateTime(e.at)}. Status: {e.status_after}.
          {e.reason && <span className="block text-ink-2">“{e.reason}”</span>}
        </li>
      ))}
      {record.outcome && <li className="border-l-2 border-ok pl-3"><span className="font-semibold">Outcome:</span> {record.outcome}{record.outcome_note ? `: ${record.outcome_note}` : ""}</li>}
    </ol>
  );
}

export function ReviewPanel({ seed }: { seed: Seed }) {
  const records = useReviewRecords();
  const toast = useToast();
  const rec = records.find((r) => r.id === seed.id);
  return (
    <section aria-label="Human review" className="panel flex flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[1.3rem]">Human review</h2>
        <StatusBadge status={rec?.status ?? "Not reviewed"} />
      </div>
      {!rec ? (
        <>
          <p className="text-sm text-ink-2">Nothing has been reviewed yet. Send the proposed action to the review log; a service manager approves, changes or rejects it.</p>
          <div><Button variant="primary" onClick={() => { createRecord(seed); toast("Sent to Decision review."); }}>Send for review</Button></div>
        </>
      ) : (
        <>
          <Timeline record={rec} />
          <DecisionForm record={rec} />
        </>
      )}
      <p className="text-[12.5px] text-ink-3">{storageAvailable() ? LOCAL_NOTE : "This browser blocks local storage, so decisions last only until the page is closed."}</p>
    </section>
  );
}
