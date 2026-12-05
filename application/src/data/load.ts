/**
 * Typed loaders for the data bundle in public/data (relative paths, so any static host works).
 * Every response is cached for the session. Files are validated for their basic shape so a
 * broken bundle shows a clear error state instead of a blank screen.
 */
import type {
  Manifest, Device, Alert, AreaRecord, MarketModel, Product, Tariff, Assumption, DailyFile, AdvisorInput,
} from "@/contracts/contract";

export interface DemoScenario {
  id: string;
  label: string;
  why: string;
  input: AdvisorInput;
}

export interface IndicatorDoc {
  key: string; name?: string; label?: string; definition?: string; formula?: string; threshold?: string;
  rationale?: string; limitations?: string; evidence?: string; use?: string; misuse?: string;
  [k: string]: unknown;
}

export interface ModelCard {
  name: string; purpose?: string; method?: string; validation?: string;
  metrics?: Record<string, number | string | null>; limitations?: string; use?: string; misuse?: string;
  [k: string]: unknown;
}

export const FILES = {
  manifest: "manifest.json",
  devices: "devices.json",
  alerts: "alerts.json",
  areas: "areas.json",
  market: "market_model.json",
  catalogue: "catalogue.json",
  tariffs: "tariffs.json",
  assumptions: "assumptions.json",
  outageMinutes: "area_outage_minutes.json",
  demos: "demos.json",
  indicators: "indicators.json",
  models: "models.json",
} as const;

export type FileKey = keyof typeof FILES;

const cache = new Map<string, Promise<unknown>>();

export class BundleError extends Error {
  constructor(public file: string, message: string) {
    super(`${file}: ${message}`);
  }
}

async function fetchJSON<T>(file: string, check?: (v: unknown) => boolean): Promise<T> {
  const url = `./data/${file}`;
  let res: Response;
  try {
    res = await fetch(url, { cache: "no-cache" });
  } catch {
    throw new BundleError(file, "the data file could not be reached. Check your connection and retry.");
  }
  if (!res.ok) throw new BundleError(file, `the server answered ${res.status}. The data bundle may not be deployed.`);
  let body: unknown;
  try {
    body = await res.json();
  } catch {
    throw new BundleError(file, "the file is not valid JSON.");
  }
  if (check && !check(body)) throw new BundleError(file, "the file does not match the data contract.");
  return body as T;
}

function cached<T>(file: string, check?: (v: unknown) => boolean): Promise<T> {
  if (!cache.has(file)) {
    const p = fetchJSON<T>(file, check);
    p.catch(() => cache.delete(file));
    cache.set(file, p);
  }
  return cache.get(file) as Promise<T>;
}

const isArray = (v: unknown) => Array.isArray(v);
const isObject = (v: unknown) => typeof v === "object" && v !== null && !Array.isArray(v);
const arrayOrWrapped = (key: string) => (v: unknown) => Array.isArray(v) || (isObject(v) && Array.isArray((v as Record<string, unknown>)[key]));

function unwrap<T>(v: unknown, key: string): T[] {
  if (Array.isArray(v)) return v as T[];
  const inner = (v as Record<string, unknown>)?.[key];
  return Array.isArray(inner) ? (inner as T[]) : [];
}

export const loadManifest = () => cached<Manifest>(FILES.manifest, isObject);
export const loadDevices = async () => unwrap<Device>(await cached(FILES.devices, arrayOrWrapped("devices")), "devices");
export const loadAlerts = async () => unwrap<Alert>(await cached(FILES.alerts, arrayOrWrapped("alerts")), "alerts");
export const loadAreas = async () => unwrap<AreaRecord>(await cached(FILES.areas, arrayOrWrapped("areas")), "areas");
export const loadMarketModel = () => cached<MarketModel>(FILES.market, isObject);
export const loadCatalogue = async () => unwrap<Product>(await cached(FILES.catalogue, arrayOrWrapped("products")), "products");
export const loadTariffs = () => cached<Tariff>(FILES.tariffs, isObject);
export const loadAssumptions = async () => unwrap<Assumption>(await cached(FILES.assumptions, arrayOrWrapped("assumptions")), "assumptions");
export const loadOutageMinutes = () => cached<Record<string, Record<string, number>>>(FILES.outageMinutes, isObject);
export const loadDemos = async () => unwrap<DemoScenario>(await cached(FILES.demos, arrayOrWrapped("demos")), "demos");
export const loadIndicators = async () => {
  const v = await cached<unknown>(FILES.indicators).catch(() => []);
  if (Array.isArray(v)) return v as IndicatorDoc[];
  if (isObject(v)) {
    const o = v as Record<string, unknown>;
    if (Array.isArray(o.indicators)) return o.indicators as IndicatorDoc[];
    return Object.entries(o).map(([key, val]) => ({ key, ...(isObject(val) ? (val as object) : { definition: String(val) }) })) as IndicatorDoc[];
  }
  return [];
};
export const loadModelsRaw = () => cached<unknown>(FILES.models).catch(() => ({}));
export const loadModels = async () => {
  const v = await cached<unknown>(FILES.models).catch(() => []);
  if (Array.isArray(v)) return v as ModelCard[];
  if (isObject(v)) {
    const o = v as Record<string, unknown>;
    if (Array.isArray(o.models)) return o.models as ModelCard[];
    return Object.entries(o).map(([name, val]) => ({ name, ...(isObject(val) ? (val as object) : {}) })) as ModelCard[];
  }
  return [];
};

const safeId = (id: string) => /^[A-Za-z0-9_-]{1,40}$/.test(id);

export const loadDaily = (deviceId: string) => {
  if (!safeId(deviceId)) return Promise.reject(new BundleError("daily", "invalid device identifier."));
  return cached<DailyFile>(`daily/${deviceId}.json`, (v) => isObject(v) && isArray((v as DailyFile).rows));
};

export function clearCache() {
  cache.clear();
}

/**
 * Offline single-file build only: seed the cache with data imported at build time, so the
 * page works when opened from disk (file:// cannot fetch). The values are the bundle itself.
 */
export function primeBundle(files: Partial<Record<FileKey, unknown>>) {
  for (const [key, value] of Object.entries(files)) {
    if (value !== undefined) cache.set(FILES[key as FileKey], Promise.resolve(value));
  }
}
