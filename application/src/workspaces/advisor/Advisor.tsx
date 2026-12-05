import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ChevronLeft, ChevronRight, Check } from "lucide-react";
import type { AdvisorInput } from "@/contracts/contract";
import { evaluate } from "@/engine";
import { useAdvisorData } from "./useAdvisorData";
import { Button, ErrorState, LoadingBlock, PageHeader, cx } from "@/components/ui";
import { StepCustomer, StepInstallation, StepNeeds, StepBill } from "./steps";
import { StepCompare, StepNext, StepRecommendation, LiveAnswer } from "./results";
import { walkInInput } from "@/lib/advisorInput";

export const STEPS = [
  { key: "customer", label: "Customer" },
  { key: "needs", label: "Energy needs" },
  { key: "installation", label: "Current setup" },
  { key: "bill", label: "Bill and solar" },
  { key: "recommendation", label: "Recommendation" },
  { key: "compare", label: "Compare" },
  { key: "next", label: "Next action" },
] as const;

export interface AdvisorState {
  input: AdvisorInput;
  household: string;
  scenarioLabel: string;   // e.g. "SV-0019, Whitefield" or "Walk-in customer"
  demoId: string | null;
}

export default function Advisor() {
  const { data, error, loading, retry } = useAdvisorData();
  const [params, setParams] = useSearchParams();
  const [step, setStep] = useState(0);
  const [state, setState] = useState<AdvisorState | null>(null);
  const reduce = useReducedMotion();

  // initial state: a demo from the URL, else a walk-in customer in the first area
  useEffect(() => {
    if (!data || state) return;
    const demoId = params.get("demo");
    const demo = data.demos.find((d) => d.id === demoId);
    if (demo) {
      setState({ input: structuredClone(demo.input), household: "Independent house", scenarioLabel: demo.label, demoId: demo.id });
      setStep(4);
      return;
    }
    const area = data.areas[0]?.area ?? Object.keys(data.ctx.areaOutageMinutes)[0];
    setState({ input: walkInInput(area, data.ctx.areaOutageMinutes), household: "Independent house", scenarioLabel: "Walk-in customer", demoId: null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  const result = useMemo(() => (data && state ? evaluate(state.input, data.ctx) : null), [data, state]);

  if (loading) return <LoadingBlock label="Loading catalogue, tariffs and outage history" />;
  if (error || !data) return <ErrorState error={error ?? "No data"} onRetry={retry} />;
  if (!state || !result) return <LoadingBlock />;

  const go = (i: number) => setStep(Math.max(0, Math.min(STEPS.length - 1, i)));
  const update = (patch: Partial<AdvisorInput>) => setState((s) => (s ? { ...s, input: { ...s.input, ...patch }, demoId: null } : s));
  const replace = (next: AdvisorState) => setState(next);

  const loadDemo = (id: string) => {
    const d = data.demos.find((x) => x.id === id);
    if (!d) return;
    setState({ input: structuredClone(d.input), household: state.household, scenarioLabel: d.label, demoId: d.id });
    setParams({ demo: d.id }, { replace: true });
    go(4);
  };

  const stepBody = (() => {
    switch (STEPS[step].key) {
      case "customer": return <StepCustomer data={data} state={state} replace={replace} update={update} />;
      case "needs": return <StepNeeds data={data} state={state} update={update} />;
      case "installation": return <StepInstallation data={data} state={state} />;
      case "bill": return <StepBill data={data} state={state} update={update} />;
      case "recommendation": return <StepRecommendation result={result} state={state} goTo={go} />;
      case "compare": return <StepCompare result={result} state={state} />;
      case "next": return <StepNext result={result} state={state} data={data} />;
    }
  })();

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Customer energy advisor"
        what="A guided answer to “So what should I buy?” for an existing Suryavolt customer or a walk-in, using our catalogue, Bengaluru tariffs and each area's measured power cuts."
        why="Buying nothing, or fixing what is already installed, is a successful answer when the evidence supports it. Every rupee is calculated, and every number is labelled with where it came from."
        next="Load a real household below or start with the customer. Inputs change the answer live; send the result for a salesperson's review before quoting."
      />

      {data.demos.length > 0 && (
        <section aria-label="Real households" className="flex flex-col gap-2">
          <p className="text-sm font-medium text-ink-2">Try a household from the dataset</p>
          <div className="flex flex-wrap gap-2">
            {data.demos.map((d) => (
              <button key={d.id} type="button" onClick={() => loadDemo(d.id)}
                className={cx("min-h-11 rounded-[var(--radius-control)] border px-3 py-2 text-left text-sm transition-colors",
                  state.demoId === d.id ? "border-accent bg-accent-soft text-accent-ink" : "border-line-strong bg-panel hover:border-ink-3")}>
                <span className="block font-semibold">{d.label}</span>
                <span className="block max-w-[34ch] text-[13px] text-ink-3">{d.why}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      <nav aria-label="Advisor steps" className="no-print -mx-1 pb-1">
        <div className="px-1 lg:hidden">
          <p className="text-sm"><span className="num text-ink-3">Step {step + 1} of {STEPS.length}.</span> <span className="font-semibold">{STEPS[step].label}</span></p>
          <ol className="grid gap-1" style={{ gridTemplateColumns: `repeat(${STEPS.length}, minmax(0, 1fr))` }}>
            {STEPS.map((s, i) => (
              <li key={s.key}>
                <button type="button" onClick={() => go(i)} aria-current={i === step ? "step" : undefined} aria-label={`Step ${i + 1}: ${s.label}`}
                  className="flex min-h-11 w-full items-center">
                  <span className={cx("block h-1.5 w-full rounded-full transition-colors", i < step ? "bg-accent" : i === step ? "bg-navy" : "bg-line-strong")} />
                </button>
              </li>
            ))}
          </ol>
        </div>
        <ol className="hidden flex-wrap items-center gap-1 px-1 lg:flex">
          {STEPS.map((s, i) => (
            <li key={s.key} className="flex items-center gap-1">
              <button type="button" onClick={() => go(i)} aria-current={i === step ? "step" : undefined}
                className={cx("flex min-h-10 items-center gap-2 rounded-full border px-3 text-sm font-medium transition-colors",
                  i === step ? "border-navy bg-navy text-white" : i < step ? "border-line-strong bg-panel text-ink" : "border-line bg-transparent text-ink-3 hover:text-ink")}>
                <span className={cx("num inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px]",
                  i === step ? "bg-white text-navy" : i < step ? "bg-accent text-white" : "bg-line text-ink-2")}>
                  {i < step ? <Check className="h-3 w-3" aria-hidden /> : i + 1}
                </span>
                {s.label}
              </button>
              {i < STEPS.length - 1 && <span aria-hidden className="h-px w-3 bg-line-strong" />}
            </li>
          ))}
        </ol>
      </nav>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0">
          <AnimatePresence mode="wait" initial={false}>
            <motion.section key={STEPS[step].key} aria-label={STEPS[step].label}
              initial={reduce ? { opacity: 0 } : { opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }}
              exit={reduce ? { opacity: 0 } : { opacity: 0, x: -16 }} transition={{ duration: 0.2 }}>
              {stepBody}
            </motion.section>
          </AnimatePresence>
          <div className="no-print mt-6 flex items-center justify-between gap-3 border-t hairline pt-4">
            <Button variant="secondary" onClick={() => go(step - 1)} disabled={step === 0}><ChevronLeft className="h-4 w-4" aria-hidden />Back</Button>
            <span className="num text-sm text-ink-3">Step {step + 1} of {STEPS.length}</span>
            <Button variant="primary" onClick={() => go(step + 1)} disabled={step === STEPS.length - 1}>
              {step === 3 ? "See the recommendation" : "Continue"}<ChevronRight className="h-4 w-4" aria-hidden />
            </Button>
          </div>
        </div>
        <LiveAnswer result={result} state={state} onOpen={() => go(4)} step={step} />
      </div>
    </div>
  );
}
