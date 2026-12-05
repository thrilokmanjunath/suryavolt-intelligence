import type { ReactNode } from "react";
import { Mark } from "@/components/Shell";
import { date } from "@/lib/format";

/** Minimal frame for the offline Advisor: no navigation to workspaces whose data is not inlined. */
export function OfflineShell({ children, generatedAt }: { children: ReactNode; generatedAt?: string }) {
  return (
    <div className="min-h-screen">
      <header className="no-print bg-navy text-on-navy">
        <div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-2 px-4 py-3 md:px-8">
          <span className="flex items-center gap-2.5">
            <Mark className="h-8 w-8" />
            <span className="leading-tight">
              <span className="block font-display text-[17px] font-semibold text-white">Suryavolt Intelligence</span>
              <span className="block text-[12px] text-on-navy-2">Customer energy advisor, offline copy</span>
            </span>
          </span>
          <span className="text-[12.5px] text-on-navy-2">Works without a connection.{generatedAt ? ` Data bundle of ${date(generatedAt)}.` : ""}</span>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-[1240px] px-4 py-6 md:px-8 md:py-8">{children}</main>
    </div>
  );
}
