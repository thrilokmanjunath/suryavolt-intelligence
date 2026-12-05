import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";
import type { ReactNode } from "react";

const AXIS = { fontSize: 11.5, fill: "#5a6974" };
/** One tick per calendar month (its first day in the data), so labels never repeat. */
function monthStarts(rows: readonly object[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const r of rows) {
    const d = (r as { d?: unknown }).d;
    if (typeof d !== "string") continue;
    const m = d.slice(0, 7);
    if (!seen.has(m)) { seen.add(m); out.push(d); }
  }
  return out;
}
const monthTick = (d: string) => {
  const t = new Date(`${d}T00:00:00`);
  return Number.isNaN(t.getTime()) ? d : t.toLocaleDateString("en-IN", { month: "short" });
};

export interface SeriesSpec { key: string; label: string; color: string; dashed?: boolean }

function Frame({ title, caption, children, height = 180 }: { title: string; caption?: ReactNode; children: ReactNode; height?: number }) {
  return (
    <figure className="m-0 flex min-w-0 flex-col gap-2">
      <figcaption className="flex flex-col">
        <span className="text-sm font-semibold">{title}</span>
        {caption && <span className="text-[12.5px] text-ink-3">{caption}</span>}
      </figcaption>
      <div style={{ height }} className="min-w-0">{children}</div>
    </figure>
  );
}

const tooltipStyle = { borderRadius: 6, border: "1px solid #dde4e2", fontSize: 12.5 };

export function DailyLine<T extends object>({ data, series, title, caption, unit, domain }:
  { data: T[]; series: SeriesSpec[]; title: string; caption?: ReactNode; unit?: string; domain?: [number | "auto", number | "auto"] }) {
  return (
    <Frame title={title} caption={caption}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -12 }}>
          <CartesianGrid stroke="#e8edec" vertical={false} />
          <XAxis dataKey="d" tick={AXIS} tickFormatter={monthTick} ticks={monthStarts(data)} interval="preserveStartEnd" minTickGap={20} tickLine={false} axisLine={{ stroke: "#c3cdca" }} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={44} domain={domain ?? ["auto", "auto"]} />
          <Tooltip contentStyle={tooltipStyle} formatter={(v: unknown) => [`${typeof v === "number" ? v.toFixed(1) : v}${unit ? ` ${unit}` : ""}`]} labelFormatter={(l) => String(l)} />
          {series.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} iconType="plainline" />}
          {series.map((s) => (
            <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={1.6} dot={false} connectNulls={false}
              strokeDasharray={s.dashed ? "4 3" : undefined} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </Frame>
  );
}

export function DailyArea<T extends object>({ data, k, title, caption, color, unit }:
  { data: T[]; k: string; title: string; caption?: ReactNode; color: string; unit?: string }) {
  return (
    <Frame title={title} caption={caption}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -12 }}>
          <CartesianGrid stroke="#e8edec" vertical={false} />
          <XAxis dataKey="d" tick={AXIS} tickFormatter={monthTick} ticks={monthStarts(data)} interval="preserveStartEnd" minTickGap={20} tickLine={false} axisLine={{ stroke: "#c3cdca" }} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={44} />
          <Tooltip contentStyle={tooltipStyle} formatter={(v: unknown) => [`${typeof v === "number" ? v.toFixed(1) : v}${unit ? ` ${unit}` : ""}`]} />
          <Area type="stepAfter" dataKey={k} stroke={color} fill={color} fillOpacity={0.18} strokeWidth={1.2} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </Frame>
  );
}

export function DailyBars<T extends object>({ data, series, title, caption, stacked = true }:
  { data: T[]; series: SeriesSpec[]; title: string; caption?: ReactNode; stacked?: boolean }) {
  return (
    <Frame title={title} caption={caption}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -12 }} barCategoryGap={0}>
          <CartesianGrid stroke="#e8edec" vertical={false} />
          <XAxis dataKey="d" tick={AXIS} tickFormatter={monthTick} ticks={monthStarts(data)} interval="preserveStartEnd" minTickGap={20} tickLine={false} axisLine={{ stroke: "#c3cdca" }} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={44} allowDecimals={false} />
          <Tooltip contentStyle={tooltipStyle} />
          {series.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
          {series.map((s) => <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} stackId={stacked ? "a" : undefined} isAnimationActive={false} />)}
        </BarChart>
      </ResponsiveContainer>
    </Frame>
  );
}

export function HourBars({ values, title, caption }: { values: number[]; title: string; caption?: ReactNode }) {
  const data = values.map((v, h) => ({ h: `${String(h).padStart(2, "0")}:00`, v: Math.round(v * 1000) / 10 }));
  return (
    <Frame title={title} caption={caption} height={150}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: -18 }}>
          <CartesianGrid stroke="#e8edec" vertical={false} />
          <XAxis dataKey="h" tick={AXIS} interval={5} tickLine={false} axisLine={{ stroke: "#c3cdca" }} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={40} unit="%" />
          <Tooltip contentStyle={tooltipStyle} formatter={(v: unknown) => [`${v}% of outage minutes`]} />
          <Bar dataKey="v" fill="#24506a" isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </Frame>
  );
}
