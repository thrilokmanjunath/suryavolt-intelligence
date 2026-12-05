/**
 * Offline Advisor: one self-contained HTML file with the data bundle inlined at build time.
 * Opens from disk with no server and no network. Only the files the Advisor needs are included.
 */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter } from "react-router";
import { primeBundle } from "@/data/load";
import { ToastProvider } from "@/components/ui";
import Advisor from "@/workspaces/advisor/Advisor";
import { OfflineShell } from "./OfflineShell";
import "@/styles/index.css";

import manifest from "../../public/data/manifest.json";
import devices from "../../public/data/devices.json";
import alerts from "../../public/data/alerts.json";
import areas from "../../public/data/areas.json";
import catalogue from "../../public/data/catalogue.json";
import tariffs from "../../public/data/tariffs.json";
import assumptions from "../../public/data/assumptions.json";
import outageMinutes from "../../public/data/area_outage_minutes.json";
import demos from "../../public/data/demos.json";

primeBundle({ manifest, devices, alerts, areas, catalogue, tariffs, assumptions, outageMinutes, demos });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <HashRouter>
      <ToastProvider>
        <OfflineShell generatedAt={(manifest as { generated_at?: string }).generated_at}>
          <Advisor />
        </OfflineShell>
      </ToastProvider>
    </HashRouter>
  </StrictMode>,
);
