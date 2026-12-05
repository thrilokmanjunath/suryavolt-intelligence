import { AnimatePresence, motion, useReducedMotion, animate } from "framer-motion";
import {
  AlertTriangle, BookOpen, Calculator, Eye, Lightbulb, PencilLine, Ruler, X, RotateCw, Inbox,
} from "lucide-react";
import {
  createContext, useCallback, useContext, useEffect, useId, useRef, useState,
  type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes,
} from "react";
import type { Evidence } from "@/contracts/contract";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
export { cx };

/* ---------------------------------------------------------------- Button */
type Variant = "primary" | "secondary" | "quiet" | "danger";
export function Button({ variant = "secondary", size = "md", className, children, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" }) {
  const v = {
    primary: "bg-accent text-white hover:bg-accent-ink border-accent",
    secondary: "bg-panel text-ink border-control hover:border-ink-2",
    quiet: "bg-transparent text-accent-ink border-transparent hover:bg-accent-soft",
    danger: "bg-panel text-sev3 border-sev3/40 hover:bg-sev3-soft",
  }[variant];
  const s = size === "sm" ? "h-9 px-3 text-sm" : "h-11 px-4";
  return (
    <button
      {...rest}
      className={cx("inline-flex items-center justify-center gap-2 rounded-[var(--radius-control)] border font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50", v, s, className)}
    >
      {children}
    </button>
  );
}

/* ---------------------------------------------------------------- Field wrappers */
export function Field({ label, hint, error, children, htmlFor, kind }:
  { label: string; hint?: ReactNode; error?: string | null; children: ReactNode; htmlFor: string; kind?: Evidence }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="flex flex-wrap items-center gap-2 text-sm font-medium text-ink">
        {label}
        {kind && <EvidenceChip kind={kind} compact />}
      </label>
      {children}
      {hint && !error && <p className="text-[13px] text-ink-3">{hint}</p>}
      {error && <p className="text-[13px] font-medium text-sev3" role="alert">{error}</p>}
    </div>
  );
}

export function Input({ className, invalid, ...rest }: InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }) {
  return (
    <input
      {...rest}
      aria-invalid={invalid || undefined}
      className={cx(
        "h-11 w-full rounded-[var(--radius-control)] border bg-panel px-3 text-[16px] outline-none transition-colors",
        invalid ? "border-sev3" : "border-control hover:border-ink-2 focus:border-accent",
        className,
      )}
    />
  );
}

export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...rest}
      className={cx("h-11 w-full rounded-[var(--radius-control)] border border-control bg-panel px-3 text-[16px] hover:border-ink-2 focus:border-accent", className)}
    >
      {children}
    </select>
  );
}

export function Slider({ label, value, onChange, min = 0, max = 1, step = 0.05, display }:
  { label: string; value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number; display?: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <label htmlFor={id} className="font-medium">{label}</label>
        <span className="num text-ink-2">{display ?? value}</span>
      </div>
      <input id={id} type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-6 w-full cursor-pointer accent-[var(--color-accent)]" />
    </div>
  );
}

export function Toggle({ checked, onChange, label, id }: { checked: boolean; onChange: (v: boolean) => void; label: string; id?: string }) {
  const auto = useId();
  const tid = id ?? auto;
  return (
    <label htmlFor={tid} className="inline-flex min-h-11 cursor-pointer items-center gap-3 text-sm">
      <span className="relative inline-flex h-6 w-11 shrink-0 items-center">
        <input id={tid} type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer sr-only" />
        <span className="absolute inset-0 rounded-full bg-control transition-colors peer-checked:bg-accent peer-focus-visible:outline peer-focus-visible:outline-3 peer-focus-visible:outline-accent" />
        <span className="absolute left-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform peer-checked:translate-x-5" />
      </span>
      <span>{label}</span>
    </label>
  );
}

export function Segmented<T extends string>({ value, onChange, options, label }:
  { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap rounded-[var(--radius-control)] border border-control bg-panel p-1">
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx("min-h-9 rounded-[5px] px-3 text-sm font-medium transition-colors",
            value === o.value ? "bg-navy text-on-navy" : "text-ink-2 hover:text-ink")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- Evidence chips */
const EVIDENCE: Record<Evidence, { label: string; icon: typeof Eye; cls: string; desc: string }> = {
  OBSERVED: { label: "Observed", icon: Eye, cls: "text-ev-observed bg-ev-observed-bg border-ev-observed/25", desc: "Read directly from telemetry or the device list" },
  CALCULATED: { label: "Calculated", icon: Calculator, cls: "text-ev-calculated bg-ev-calculated-bg border-ev-calculated/25", desc: "Derived arithmetically from observed data" },
  INFERRED: { label: "Inferred", icon: Lightbulb, cls: "text-ev-inferred bg-ev-inferred-bg border-ev-inferred/25", desc: "An interpretation or model output" },
  ASSUMED: { label: "Assumed", icon: Ruler, cls: "text-ev-assumed bg-ev-assumed-bg border-ev-assumed/30", desc: "A documented assumption" },
  SCENARIO: { label: "Scenario", icon: PencilLine, cls: "text-ev-scenario bg-ev-scenario-bg border-ev-scenario/40 border-dashed", desc: "Typed in for a what-if" },
  EXTERNAL: { label: "External", icon: BookOpen, cls: "text-ev-external bg-ev-external-bg border-ev-external/25", desc: "From a published, cited source" },
};

export function EvidenceChip({ kind, compact }: { kind: Evidence | string; compact?: boolean }) {
  const e = EVIDENCE[(kind as Evidence)] ?? EVIDENCE.CALCULATED;
  const Icon = e.icon;
  return (
    <span title={e.desc} className={cx("inline-flex shrink-0 items-center gap-1 rounded-full border font-medium", compact ? "px-1.5 py-0 text-[11.5px]" : "px-2 py-0.5 text-xs", e.cls)}>
      <Icon aria-hidden className={compact ? "h-3 w-3" : "h-3.5 w-3.5"} />
      {e.label}
    </span>
  );
}

export function EvidenceLegend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-2" aria-label="Evidence categories">
      {(Object.keys(EVIDENCE) as Evidence[]).map((k) => (
        <li key={k} className="flex items-center gap-2 text-[13px] text-ink-2"><EvidenceChip kind={k} compact /> {EVIDENCE[k].desc}</li>
      ))}
    </ul>
  );
}

/* ---------------------------------------------------------------- Status + severity */
const SEV = {
  3: { label: "This week", cls: "bg-sev3-soft text-sev3 border-sev3/30" },
  2: { label: "This month", cls: "bg-sev2-soft text-sev2 border-sev2/30" },
  1: { label: "Next contact", cls: "bg-sev1-soft text-sev1 border-sev1/30" },
  0: { label: "No issue", cls: "bg-ok-soft text-ok border-ok/30" },
} as const;

export function SeverityBadge({ severity }: { severity: 0 | 1 | 2 | 3 | number }) {
  const s = SEV[(severity as 0 | 1 | 2 | 3)] ?? SEV[0];
  return <span className={cx("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-semibold", s.cls)}>
    <span aria-hidden className="inline-block h-1.5 w-1.5 rounded-full bg-current" />{s.label}</span>;
}

const STATUS_CLS: Record<string, string> = {
  "Not reviewed": "bg-surface text-ink-2 border-line-strong",
  Open: "bg-surface text-ink-2 border-line-strong",
  "Under review": "bg-sev1-soft text-sev1 border-sev1/30",
  "Technician recommended": "bg-sev2-soft text-sev2 border-sev2/30",
  Approved: "bg-ok-soft text-ok border-ok/30",
  Rejected: "bg-sev3-soft text-sev3 border-sev3/30",
  Resolved: "bg-navy text-on-navy border-navy",
};
export function StatusBadge({ status }: { status: string }) {
  return <span className={cx("inline-flex whitespace-nowrap rounded-[5px] border px-2 py-0.5 text-xs font-medium", STATUS_CLS[status] ?? STATUS_CLS.Open)}>{status}</span>;
}

export function ConfidenceMark({ level, reason }: { level: string; reason?: string }) {
  const bars = level === "High" ? 3 : level === "Medium" ? 2 : 1;
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-ink-2" title={reason}>
      <span aria-hidden className="inline-flex items-end gap-[2px]">
        {[1, 2, 3].map((b) => <span key={b} className={cx("w-[3px] rounded-sm", b <= bars ? "bg-ink-2" : "bg-line-strong")} style={{ height: 4 + b * 3 }} />)}
      </span>
      {level} confidence
    </span>
  );
}

/* ---------------------------------------------------------------- Page header: what / why / next */
export function PageHeader({ title, what, why, next, actions }:
  { title: string; what: ReactNode; why: ReactNode; next: ReactNode; actions?: ReactNode }) {
  return (
    <header className="flex flex-col gap-4 border-b hairline pb-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-[2rem] md:text-[2.4rem]">{title}</h1>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
      <dl className="grid gap-3 text-[14.5px] md:grid-cols-3 md:gap-6">
        <div><dt className="font-semibold text-ink">What this shows</dt><dd className="mt-0.5 text-ink-2">{what}</dd></div>
        <div><dt className="font-semibold text-ink">Why it matters</dt><dd className="mt-0.5 text-ink-2">{why}</dd></div>
        <div><dt className="font-semibold text-ink">What to do next</dt><dd className="mt-0.5 text-ink-2">{next}</dd></div>
      </dl>
    </header>
  );
}

/* ---------------------------------------------------------------- States */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cx("animate-pulse rounded-md bg-line/70", className)} />;
}

export function LoadingBlock({ label = "Loading data" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="flex flex-col gap-3 py-6">
      <span className="sr-only">{label}</span>
      <Skeleton className="h-8 w-1/3" />
      <Skeleton className="h-4 w-2/3" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}

export function ErrorState({ title = "This view could not load", error, onRetry }: { title?: string; error: Error | string; onRetry?: () => void }) {
  return (
    <div role="alert" className="panel flex flex-col items-start gap-3 border-sev3/30 bg-sev3-soft/40 p-5">
      <div className="flex items-center gap-2 font-semibold text-sev3"><AlertTriangle className="h-5 w-5" aria-hidden />{title}</div>
      <p className="text-sm text-ink-2">{typeof error === "string" ? error : error.message}</p>
      {onRetry && <Button variant="secondary" size="sm" onClick={onRetry}><RotateCw className="h-4 w-4" aria-hidden />Try again</Button>}
    </div>
  );
}

export function EmptyState({ title, body, action }: { title: string; body: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-[var(--radius-panel)] border border-dashed border-line-strong p-6">
      <Inbox className="h-6 w-6 text-ink-3" aria-hidden />
      <p className="font-semibold">{title}</p>
      <div className="max-w-prose text-sm text-ink-2">{body}</div>
      {action}
    </div>
  );
}

/* ---------------------------------------------------------------- Drawer / Modal */
function useEscape(open: boolean, onClose: () => void) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
}

function useFocusOnOpen(open: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const t = setTimeout(() => ref.current?.focus(), 30);
    return () => { clearTimeout(t); prev?.focus?.(); };
  }, [open]);
  return ref;
}

export function Drawer({ open, onClose, title, children, width = 560 }:
  { open: boolean; onClose: () => void; title: string; children: ReactNode; width?: number }) {
  useEscape(open, onClose);
  const ref = useFocusOnOpen(open);
  const reduce = useReducedMotion();
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50">
          <motion.div className="absolute inset-0 bg-navy/40" onClick={onClose}
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
            className="absolute right-0 top-0 flex h-full w-full flex-col bg-panel shadow-2xl outline-none"
            style={{ maxWidth: width }}
            initial={reduce ? { opacity: 0 } : { x: 48, opacity: 0 }} animate={{ x: 0, opacity: 1 }}
            exit={reduce ? { opacity: 0 } : { x: 48, opacity: 0 }} transition={{ type: "spring", stiffness: 380, damping: 36 }}>
            <div className="flex items-center justify-between gap-3 border-b hairline px-5 py-4">
              <h2 className="text-xl">{title}</h2>
              <Button variant="quiet" size="sm" onClick={onClose} aria-label="Close"><X className="h-5 w-5" aria-hidden /></Button>
            </div>
            <div className="flex-1 overflow-y-auto px-5 py-5">{children}</div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

export function Modal({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  useEscape(open, onClose);
  const ref = useFocusOnOpen(open);
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <motion.div className="absolute inset-0 bg-navy/40" onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
            className="relative w-full max-w-lg rounded-[var(--radius-panel)] bg-panel p-5 shadow-2xl outline-none"
            initial={{ y: 12, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 12, opacity: 0 }}>
            <div className="mb-3 flex items-center justify-between"><h2 className="text-xl">{title}</h2>
              <Button variant="quiet" size="sm" onClick={onClose} aria-label="Close"><X className="h-5 w-5" aria-hidden /></Button></div>
            {children}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

/* ---------------------------------------------------------------- Toast */
interface ToastMsg { id: number; text: string; tone: "ok" | "info" | "error" }
const ToastCtx = createContext<(text: string, tone?: ToastMsg["tone"]) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastMsg[]>([]);
  const push = useCallback((text: string, tone: ToastMsg["tone"] = "ok") => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, text, tone }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 4200);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed bottom-4 left-1/2 z-[60] flex w-[min(92vw,420px)] -translate-x-1/2 flex-col gap-2 md:left-[256px] md:translate-x-0">
        <AnimatePresence>
          {items.map((t) => (
            <motion.div key={t.id} layout initial={{ y: 16, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 16, opacity: 0 }}
              className={cx("pointer-events-auto rounded-[var(--radius-control)] px-4 py-3 text-sm font-medium shadow-lg",
                t.tone === "error" ? "bg-sev3 text-white" : t.tone === "info" ? "bg-navy text-on-navy" : "bg-ink text-white")}>
              {t.text}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  );
}

/* ---------------------------------------------------------------- Numbers */
export function AnimatedNumber({ value, format }: { value: number; format: (n: number) => string }) {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(value);
  const prev = useRef(value);
  useEffect(() => {
    if (reduce || !Number.isFinite(value) || !Number.isFinite(prev.current)) { setShown(value); prev.current = value; return; }
    const c = animate(prev.current, value, { duration: 0.45, ease: "easeOut", onUpdate: (v) => setShown(v) });
    prev.current = value;
    return () => c.stop();
  }, [value, reduce]);
  return <span className="num">{format(shown)}</span>;
}

export function Metric({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "sev3" | "sev2" | "ok" | "accent" }) {
  const toneCls = tone === "sev3" ? "text-sev3" : tone === "sev2" ? "text-sev2" : tone === "ok" ? "text-ok" : tone === "accent" ? "text-accent-ink" : "text-ink";
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <span className="text-[13px] text-ink-3">{label}</span>
      <span className={cx("num font-display text-[1.9rem] font-semibold leading-none", toneCls)}>{value}</span>
      {sub && <span className="text-[13px] text-ink-2">{sub}</span>}
    </div>
  );
}

export function SectionTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h2 className="text-[1.35rem]">{children}</h2>
      {aside && <div className="text-sm text-ink-3">{aside}</div>}
    </div>
  );
}
