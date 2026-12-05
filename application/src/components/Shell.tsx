import { NavLink, useLocation } from "react-router";
import { useEffect, useState, type ReactNode } from "react";
import { Menu, X, Gauge, MapPinned, Calculator, ClipboardCheck, House } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { cx } from "./ui";
import { useReviewRecords } from "@/lib/useReview";

const NAV = [
  { to: "/", label: "Overview", icon: House, end: true },
  { to: "/fleet", label: "Fleet", icon: Gauge },
  { to: "/market", label: "Market", icon: MapPinned },
  { to: "/advisor", label: "Advisor", icon: Calculator },
  { to: "/review", label: "Decision review", icon: ClipboardCheck },
];

export function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <path d="M7 17a9 9 0 0 1 18 0" fill="none" stroke="#5FC4B8" strokeWidth="2.6" strokeLinecap="round" />
      <rect x="8" y="20" width="16" height="3" rx="1.5" fill="#E7EEF1" />
      <rect x="8" y="24.5" width="10" height="3" rx="1.5" fill="#5FC4B8" />
    </svg>
  );
}

function NavItems({ onNavigate, pending }: { onNavigate?: () => void; pending: number }) {
  return (
    <ul className="flex flex-col gap-1">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <li key={to}>
          <NavLink to={to} end={end} onClick={onNavigate}
            className={({ isActive }) => cx(
              "relative flex min-h-11 items-center gap-3 rounded-[var(--radius-control)] px-3 text-[15px] font-medium transition-colors",
              isActive ? "bg-navy-3 text-white" : "text-on-navy-2 hover:bg-navy-2 hover:text-on-navy",
            )}>
            {({ isActive }) => (
              <>
                {isActive && <motion.span layoutId="nav-pill" className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full bg-[#5FC4B8]" />}
                <Icon className="h-[18px] w-[18px]" aria-hidden />
                <span className="flex-1">{label}</span>
                {to === "/review" && pending > 0 && (
                  <span className="num rounded-full bg-[#5FC4B8] px-2 text-xs font-semibold text-navy" aria-label={`${pending} awaiting review`}>{pending}</span>
                )}
              </>
            )}
          </NavLink>
        </li>
      ))}
    </ul>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const records = useReviewRecords();
  const pending = records.filter((r) => r.status === "Open" || r.status === "Under review" || r.status === "Technician recommended").length;
  useEffect(() => { setOpen(false); window.scrollTo({ top: 0 }); }, [loc.pathname]);

  return (
    <div className="min-h-screen md:grid md:grid-cols-[232px_minmax(0,1fr)] md:bg-[linear-gradient(to_right,var(--color-navy)_232px,transparent_232px)]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>

      {/* Desktop rail */}
      <aside className="no-print sticky top-0 hidden h-screen flex-col bg-navy px-3 py-5 md:flex">
        <div className="mb-8 flex items-center gap-2.5 px-2">
          <Mark className="h-8 w-8" />
          <div className="leading-tight">
            <div className="font-display text-[17px] font-semibold text-white">Suryavolt</div>
            <div className="text-[12.5px] text-on-navy-2">Intelligence</div>
          </div>
        </div>
        <nav aria-label="Workspaces"><NavItems pending={pending} /></nav>
        <div className="mt-auto px-2 text-[12px] leading-relaxed text-on-navy-2">
          Built on 12 months of telemetry from 54 connected units. Calculations are deterministic; people approve every action.
        </div>
      </aside>

      {/* Mobile top bar */}
      <div className="no-print sticky top-0 z-40 flex h-14 items-center justify-between bg-navy px-4 md:hidden">
        <div className="flex items-center gap-2"><Mark className="h-7 w-7" /><span className="font-display text-[17px] font-semibold text-white">Suryavolt Intelligence</span></div>
        <button type="button" className="inline-flex h-11 w-11 items-center justify-center rounded text-white" aria-expanded={open} aria-controls="mobile-nav" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen((o) => !o)}>
          {open ? <X aria-hidden /> : <Menu aria-hidden />}
        </button>
      </div>
      <AnimatePresence>
        {open && (
          <motion.nav id="mobile-nav" aria-label="Workspaces" className="no-print fixed inset-x-0 top-14 z-40 bg-navy px-3 pb-4 shadow-xl md:hidden"
            initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}>
            <NavItems pending={pending} onNavigate={() => setOpen(false)} />
          </motion.nav>
        )}
      </AnimatePresence>

      <main id="main" className="min-w-0 px-4 pb-16 pt-6 sm:px-6 md:px-10 md:pt-10">
        <div className="mx-auto max-w-[1240px]">{children}</div>
      </main>
    </div>
  );
}
