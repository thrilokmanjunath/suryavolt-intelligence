/** Fleet queue assembly (pure): groups alerts per device and applies filters. */
import type { Alert, Device } from "@/contracts/contract";

export interface QueueRow {
  device: Device;
  alerts: Alert[];          // sorted, most severe first
  top: Alert;
  severity: 1 | 2 | 3;
  categories: string[];
}

export function buildQueue(devices: Device[], alerts: Alert[]): QueueRow[] {
  const byDevice = new Map<string, Alert[]>();
  for (const a of alerts) {
    if (!byDevice.has(a.device_id)) byDevice.set(a.device_id, []);
    byDevice.get(a.device_id)!.push(a);
  }
  const rows: QueueRow[] = [];
  for (const d of devices) {
    const list = byDevice.get(d.device_id);
    if (!list?.length) continue;
    const sorted = [...list].sort((x, y) => y.severity - x.severity || (x.status_basis === "confirmed" ? -1 : 1) - (y.status_basis === "confirmed" ? -1 : 1));
    rows.push({ device: d, alerts: sorted, top: sorted[0], severity: sorted[0].severity, categories: [...new Set(sorted.map((a) => a.category))] });
  }
  return rows.sort((a, b) => b.severity - a.severity || b.alerts.length - a.alerts.length || a.device.device_id.localeCompare(b.device.device_id));
}

export interface QueueFilter { q: string; area: string; family: string; severity: string; category: string; status: string }
export const emptyFilter: QueueFilter = { q: "", area: "", family: "", severity: "", category: "", status: "" };

export function filterQueue(rows: QueueRow[], f: QueueFilter, statusOf: (deviceId: string) => string): QueueRow[] {
  const q = f.q.trim().toLowerCase();
  return rows.filter((r) => {
    if (f.area && r.device.area !== f.area) return false;
    if (f.family && r.device.family !== f.family) return false;
    if (f.severity && String(r.severity) !== f.severity) return false;
    if (f.category && !r.categories.includes(f.category)) return false;
    if (f.status && statusOf(r.device.device_id) !== f.status) return false;
    if (q) {
      const hay = [r.device.device_id, r.device.area, r.device.model, r.device.family, ...r.alerts.map((a) => a.title), ...r.alerts.map((a) => a.code)].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export const reviewIdFor = (deviceId: string) => `FLEET-${deviceId}`;
