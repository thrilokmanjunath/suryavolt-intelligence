import type { EngineContext } from "@/engine";
import type { AreaRecord, Device, Alert } from "@/contracts/contract";
import {
  loadAlerts, loadAreas, loadAssumptions, loadCatalogue, loadDemos, loadDevices, loadOutageMinutes, loadTariffs,
  type DemoScenario,
} from "@/data/load";
import { useLoad } from "@/data/useLoad";

export interface AdvisorData {
  ctx: EngineContext;
  areas: AreaRecord[];
  demos: DemoScenario[];
  devices: Device[];
  alerts: Alert[];
}

export function useAdvisorData() {
  return useLoad<AdvisorData>(async () => {
    const [catalogue, tariffs, assumptions, areaOutageMinutes, areas, demos, devices, alerts] = await Promise.all([
      loadCatalogue(), loadTariffs(), loadAssumptions(), loadOutageMinutes(), loadAreas(),
      loadDemos().catch(() => [] as DemoScenario[]), loadDevices(), loadAlerts().catch(() => [] as Alert[]),
    ]);
    return { ctx: { catalogue, tariffs, assumptions, areaOutageMinutes }, areas, demos, devices, alerts };
  });
}
