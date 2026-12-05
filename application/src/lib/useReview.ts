import { useSyncExternalStore } from "react";
import { loadRecords, subscribe, type ReviewRecord } from "./review";

let snapshot: ReviewRecord[] = [];
let stamp = "";

function getSnapshot(): ReviewRecord[] {
  const next = loadRecords();
  const s = JSON.stringify(next);
  if (s !== stamp) {
    stamp = s;
    snapshot = next;
  }
  return snapshot;
}

export function useReviewRecords(): ReviewRecord[] {
  return useSyncExternalStore(subscribe, getSnapshot, () => []);
}
