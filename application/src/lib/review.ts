/**
 * Decision review log (human-in-the-loop). Stored in this browser's localStorage only.
 * Nothing is pre-filled: a record exists only after a person sends something for review,
 * and a decision exists only after a named reviewer records it.
 */

export type ServiceStatus = "Open" | "Under review" | "Technician recommended" | "Approved" | "Rejected" | "Resolved";
export type Decision = "Approve" | "Modify" | "Reject" | "Request more information";
export type Outcome = "" | "Visit completed" | "Customer contacted" | "Issue confirmed" | "No fault found" | "Quote accepted" | "Quote declined" | "Other";

export interface ReviewEvent {
  at: string;              // ISO time
  reviewer: string;
  decision: Decision;
  reason: string;          // required for Modify / Reject
  status_after: ServiceStatus;
}

export interface ReviewRecord {
  id: string;                         // recommendation id, e.g. ALERT:SV-0019-FAST_DEGRADATION or ADV:<hash>
  source: "fleet" | "advisor";
  reference: string;                  // device id or scenario title
  title: string;                      // the recommendation in plain words
  recommendation: string;
  evidence: { label: string; value: string; kind: string }[];
  indicators: { label: string; value: string }[];
  confidence: string;
  created_at: string;
  created_by: string;                 // who sent it for review ("" if not given)
  status: ServiceStatus;
  events: ReviewEvent[];
  outcome: Outcome;
  outcome_note: string;
}

const KEY = "suryavolt.review.v1";

function storage(): Storage | null {
  try {
    const s = window.localStorage;
    const probe = "__sv_probe__";
    s.setItem(probe, "1");
    s.removeItem(probe);
    return s;
  } catch {
    return null;
  }
}

export function storageAvailable(): boolean {
  return storage() !== null;
}

let memory: ReviewRecord[] = [];
const listeners = new Set<() => void>();

export function loadRecords(): ReviewRecord[] {
  const s = storage();
  if (!s) return memory;
  try {
    const raw = s.getItem(KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as ReviewRecord[]) : [];
  } catch {
    return [];
  }
}

function save(records: ReviewRecord[]) {
  const s = storage();
  memory = records;
  if (s) {
    try { s.setItem(KEY, JSON.stringify(records)); } catch { /* quota: keep in memory */ }
  }
  listeners.forEach((l) => l());
}

export function subscribe(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function findRecord(id: string): ReviewRecord | undefined {
  return loadRecords().find((r) => r.id === id);
}

export function createRecord(r: Omit<ReviewRecord, "created_at" | "events" | "outcome" | "outcome_note" | "status"> & { status?: ServiceStatus }): ReviewRecord {
  const records = loadRecords();
  const existing = records.find((x) => x.id === r.id);
  if (existing) return existing;
  const rec: ReviewRecord = { ...r, status: r.status ?? "Open", created_at: new Date().toISOString(), events: [], outcome: "", outcome_note: "" };
  save([rec, ...records]);
  return rec;
}

export const statusAfter: Record<Decision, ServiceStatus> = {
  Approve: "Approved",
  Modify: "Under review",
  Reject: "Rejected",
  "Request more information": "Under review",
};

export class ReviewError extends Error {}

export function validateDecision(reviewer: string, decision: Decision, reason: string): string | null {
  if (!reviewer.trim()) return "Enter the reviewer's name so the decision can be traced.";
  if (reviewer.trim().length > 80) return "Keep the reviewer name under 80 characters.";
  if ((decision === "Modify" || decision === "Reject") && reason.trim().length < 5) return "Give a reason for changing or rejecting the recommendation.";
  if (reason.length > 1000) return "Keep the reason under 1,000 characters.";
  return null;
}

export function recordDecision(id: string, reviewer: string, decision: Decision, reason: string, status?: ServiceStatus): ReviewRecord {
  const err = validateDecision(reviewer, decision, reason);
  if (err) throw new ReviewError(err);
  const records = loadRecords();
  const i = records.findIndex((r) => r.id === id);
  if (i < 0) throw new ReviewError("This record no longer exists on this device.");
  const status_after = status ?? statusAfter[decision];
  const ev: ReviewEvent = { at: new Date().toISOString(), reviewer: reviewer.trim(), decision, reason: reason.trim(), status_after };
  const updated = { ...records[i], status: status_after, events: [...records[i].events, ev] };
  const next = [...records];
  next[i] = updated;
  save(next);
  return updated;
}

export function setStatus(id: string, status: ServiceStatus) {
  const records = loadRecords();
  save(records.map((r) => (r.id === id ? { ...r, status } : r)));
}

export function recordOutcome(id: string, outcome: Outcome, note: string) {
  const records = loadRecords();
  save(records.map((r) => (r.id === id ? { ...r, outcome, outcome_note: note.slice(0, 1000), status: outcome ? "Resolved" : r.status } : r)));
}

export function removeAll() {
  save([]);
}

function csvCell(v: unknown): string {
  let s = v === null || v === undefined ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;           // neutralise spreadsheet formulas
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCSV(records: ReviewRecord[]): string {
  const header = ["id", "source", "reference", "title", "recommendation", "confidence", "status", "created_at", "last_decision", "last_reviewer", "last_decision_at", "last_reason", "outcome", "outcome_note", "evidence"];
  const rows = records.map((r) => {
    const last = r.events[r.events.length - 1];
    return [r.id, r.source, r.reference, r.title, r.recommendation, r.confidence, r.status, r.created_at,
      last?.decision ?? "", last?.reviewer ?? "", last?.at ?? "", last?.reason ?? "", r.outcome, r.outcome_note,
      r.evidence.map((e) => `${e.label}: ${e.value} [${e.kind}]`).join(" | ")].map(csvCell).join(",");
  });
  return [header.join(","), ...rows].join("\n");
}

export function download(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Past-tense wording for the log: "Rejected by Asha", not "Reject by Asha". */
export const decisionPast: Record<Decision, string> = {
  Approve: "Approved", Modify: "Modified", Reject: "Rejected", "Request more information": "More information requested",
};
