// Alert and device charts (F1.9). One system: same color per alert type / severity everywhere, labeled axes,
// animated entry and updates, rich tooltips, hover highlights one series, legend toggles series,
// clicking a slice or a bar filters the alert list, brush zoom on the line chart, and a table view for
// screen readers (5.7). Recharts animates SVG attributes; the page itself stays still.
import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import { Area, Bar, BarChart, Brush, CartesianGrid, Cell, ComposedChart, Legend, Line, Pie, PieChart, ResponsiveContainer, Sector, Tooltip, XAxis, YAxis } from "recharts";
import type { AlertStats, DeviceStats, GroupBy, Period } from "@/api/types";
import { colorForKey, labelOf, SEVERITY, TYPE_SEVERITY, cn } from "@/lib/status";
import { NumberTicker } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";

const axis = { fill: "var(--muted)", fontSize: 12 };

export function bucketLabel(start: string, period: Period) {
  const d = new Date(start.length === 10 ? start + "T12:00:00Z" : start);
  if (period === "day") return d.toLocaleTimeString("en-US", { hour: "numeric", timeZone: "America/Los_Angeles" });
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "America/Los_Angeles" });
}

function keyLabel(groupBy: GroupBy, k: string, roomNames: Record<string, string>) {
  if (groupBy === "room") return roomNames[k] ?? k;
  if (groupBy === "severity") return (SEVERITY as any)[k]?.word ?? labelOf(k);
  return labelOf(k);
}

function shapeFor(groupBy: GroupBy, k: string): "octagon" | "triangle" | "diamond" | "circle" {
  if (groupBy === "severity") return (SEVERITY as any)[k]?.shape ?? "circle";
  if (groupBy === "type") return (SEVERITY as any)[TYPE_SEVERITY[k]]?.shape ?? "circle";
  return "circle";
}

function TipBox({ title, rows, foot }: { title: string; rows: { color: string; label: string; value: React.ReactNode; dim?: boolean; shape?: any }[]; foot?: string }) {
  return (
    <div className="min-w-44 rounded-xl border border-hairline bg-surface px-3.5 py-3 text-sm shadow-pop">
      <p className="mb-2 font-semibold text-ink">{title}</p>
      <ul className="space-y-1">
        {rows.map((r) => (
          <li key={r.label} className={cn("flex items-center gap-2", r.dim && "opacity-40")}>
            <Shape shape={r.shape ?? "circle"} color={r.color} size={10} />
            <span className="flex-1 text-body">{r.label}</span><span className="font-semibold tabular-nums text-ink">{r.value}</span>
          </li>
        ))}
      </ul>
      {foot && <p className="mt-2 border-t border-hairline pt-2 text-xs text-muted">{foot}</p>}
    </div>
  );
}

// ---------------- Pie ----------------
export function DistributionPie({ data, groupBy, roomNames, selected, onSelect }: {
  data: AlertStats; groupBy: GroupBy; roomNames: Record<string, string>; selected: string | null; onSelect: (k: string | null) => void;
}) {
  const [active, setActive] = React.useState<number | undefined>(undefined);
  const rows = data.distribution.map((d, i) => ({ ...d, name: keyLabel(groupBy, d.key, roomNames), fill: colorForKey(groupBy, d.key, i) }));
  const focus = active !== undefined ? rows[active] : rows.find((r) => r.key === selected);
  return (
    <div className="grid items-center gap-4 sm:grid-cols-[220px_1fr]">
      <div className="relative h-[220px]">
        <ResponsiveContainer>
          <PieChart>
            <Pie data={rows} dataKey="count" nameKey="name" innerRadius={62} outerRadius={96} paddingAngle={rows.length > 1 ? 1.5 : 0} stroke="var(--surface)" strokeWidth={2}
              activeIndex={active ?? (selected ? rows.findIndex((r) => r.key === selected) : undefined)}
              activeShape={(p: any) => <Sector {...p} outerRadius={p.outerRadius + 7} />}
              onMouseEnter={(_, i) => setActive(i)} onMouseLeave={() => setActive(undefined)}
              onClick={(_, i) => onSelect(rows[i].key === selected ? null : rows[i].key)}
              animationDuration={650} isAnimationActive className="cursor-pointer outline-none">
              {rows.map((r) => <Cell key={r.key} fill={r.fill} opacity={selected && selected !== r.key ? 0.35 : 1} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <AnimatePresence mode="wait">
            <motion.div key={focus?.key ?? "total"} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: 0.15 }}>
              <p className="text-[26px] font-semibold leading-none text-ink">{focus ? focus.count : <NumberTicker value={data.total} />}</p>
              <p className="mt-1 max-w-24 text-xs text-muted">{focus ? `${focus.name} · ${Math.round(focus.share * 100)}%` : "alerts"}</p>
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
      <ul className="space-y-1" aria-label="Legend: click to filter the alert list">
        {rows.map((r, i) => (
          <li key={r.key}>
            <button onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(undefined)} onClick={() => onSelect(r.key === selected ? null : r.key)} aria-pressed={selected === r.key}
              className={cn("flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[15px] transition hover:bg-surface-2 active:scale-[0.99] cursor-pointer", selected && selected !== r.key && "opacity-50")}>
              <Shape shape={shapeFor(groupBy, r.key)} color={r.fill} size={12} />
              <span className="flex-1 truncate text-ink">{r.name}</span>
              <span className="tabular-nums text-muted">{Math.round(r.share * 100)}%</span>
              <span className="w-8 text-right font-semibold tabular-nums text-ink">{r.count}</span>
            </button>
          </li>
        ))}
        {rows.length === 0 && <li className="text-sm text-muted">No alerts in this period.</li>}
      </ul>
    </div>
  );
}

// ---------------- Bar ----------------
export function BucketBars({ data, period, groupBy, roomNames, hidden, onToggle, onBucket, selectedBucket }: {
  data: AlertStats; period: Period; groupBy: GroupBy; roomNames: Record<string, string>; hidden: Set<string>; onToggle: (k: string) => void;
  onBucket: (start: string | null) => void; selectedBucket: string | null;
}) {
  const keys = data.distribution.map((d) => d.key);
  const [hover, setHover] = React.useState<string | null>(null);
  const rows = data.buckets.map((b) => ({ start: b.start, label: bucketLabel(b.start, period), ...Object.fromEntries(keys.map((k) => [k, b.counts[k] ?? 0])) }));
  return (
    <div className="h-[300px]">
      <ResponsiveContainer>
        <BarChart data={rows} margin={{ top: 8, right: 8, left: -8, bottom: 0 }} onClick={(s: any) => s?.activePayload && onBucket(s.activePayload[0].payload.start === selectedBucket ? null : s.activePayload[0].payload.start)}>
          <CartesianGrid stroke="var(--hairline)" vertical={false} />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={{ stroke: "var(--hairline)" }} interval="preserveStartEnd" minTickGap={12}
            label={{ value: period === "day" ? "hour" : "day", position: "insideBottomRight", offset: -2, fill: "var(--muted)", fontSize: 12 }} />
          <YAxis allowDecimals={false} tick={axis} tickLine={false} axisLine={false} label={{ value: "alerts", angle: -90, position: "insideLeft", offset: 22, fill: "var(--muted)", fontSize: 12 }} />
          <Tooltip cursor={{ fill: "var(--surface-2)" }} content={({ active, payload, label }) => active && payload?.length ? (
            <TipBox title={String(label)} foot="Click to show these alerts below"
              rows={payload.filter((p) => Number(p.value) > 0).map((p) => ({ color: p.color as string, label: keyLabel(groupBy, String(p.dataKey), roomNames), value: p.value as number, dim: !!hover && hover !== p.dataKey, shape: shapeFor(groupBy, String(p.dataKey)) }))} />
          ) : null} />
          <Legend content={() => (
            <div className="mt-2 flex flex-wrap justify-center gap-1.5">
              {keys.map((k, i) => (
                <button key={k} onClick={() => onToggle(k)} onMouseEnter={() => setHover(k)} onMouseLeave={() => setHover(null)} aria-pressed={!hidden.has(k)}
                  className={cn("inline-flex h-8 items-center gap-1.5 rounded-full border border-hairline px-2.5 text-[13px] transition hover:bg-surface-2 active:scale-95 cursor-pointer", hidden.has(k) && "opacity-40 line-through")}>
                  <Shape shape={shapeFor(groupBy, k)} color={colorForKey(groupBy, k, i)} size={10} />{keyLabel(groupBy, k, roomNames)}
                </button>
              ))}
            </div>
          )} />
          {keys.filter((k) => !hidden.has(k)).map((k, i) => (
            <Bar key={k} dataKey={k} stackId="a" fill={colorForKey(groupBy, k, keys.indexOf(k))} radius={i === keys.filter((x) => !hidden.has(x)).length - 1 ? [4, 4, 0, 0] : 0}
              onMouseEnter={() => setHover(k)} onMouseLeave={() => setHover(null)} animationDuration={600} className="cursor-pointer">
              {rows.map((r) => <Cell key={r.start} fillOpacity={(hover && hover !== k) || (selectedBucket && selectedBucket !== r.start) ? 0.3 : 1} />)}
            </Bar>
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---------------- Line ----------------
export function TrendLine({ alerts, devices, period }: { alerts: AlertStats; devices?: DeviceStats; period: Period }) {
  const [hidden, setHidden] = React.useState<Set<string>>(new Set());
  const dev = new Map((devices?.series ?? []).map((s) => [s.start.slice(0, period === "day" ? 13 : 10), s]));
  const rows = alerts.buckets.map((b) => {
    const total = Object.values(b.counts).reduce((a, c) => a + c, 0);
    const emergency = groupTotal(alerts, b, "emergency");
    const d = dev.get(b.start.slice(0, period === "day" ? 13 : 10));
    return { label: bucketLabel(b.start, period), alerts: total, emergency, online: d?.online ?? null, offline: d?.offline ?? null };
  });
  const series = [
    { key: "alerts", name: "All alerts", color: "var(--accent)" },
    { key: "offline", name: "Devices offline", color: "var(--gray)" },
  ];
  return (
    <div className="h-[320px]">
      <ResponsiveContainer>
        <ComposedChart data={rows} margin={{ top: 16, right: 8, left: -8, bottom: 0 }}>
          <defs>
            <linearGradient id="g-alerts" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--accent)" stopOpacity={0.3} /><stop offset="100%" stopColor="var(--accent)" stopOpacity={0} /></linearGradient>
            <linearGradient id="g-off" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--gray)" stopOpacity={0.25} /><stop offset="100%" stopColor="var(--gray)" stopOpacity={0} /></linearGradient>
          </defs>
          <CartesianGrid stroke="var(--hairline)" vertical={false} />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={{ stroke: "var(--hairline)" }} minTickGap={16} />
          <YAxis yAxisId="l" allowDecimals={false} tickCount={5} domain={[0, "dataMax + 1"]} tick={axis} tickLine={false} axisLine={false} label={{ value: "alerts", angle: -90, position: "insideLeft", offset: 22, fill: "var(--muted)", fontSize: 12 }} />
          <YAxis yAxisId="r" orientation="right" allowDecimals={false} tick={axis} tickLine={false} axisLine={false} label={{ value: "devices offline", angle: 90, position: "insideRight", offset: 10, fill: "var(--muted)", fontSize: 12 }} />
          <Tooltip content={({ active, payload, label }) => active && payload?.length ? (
            <TipBox title={String(label)} rows={payload.map((p) => ({ color: p.color as string, label: series.find((s) => s.key === p.dataKey)?.name ?? String(p.dataKey), value: p.value as number }))} />
          ) : null} />
          <Legend content={() => (
            <div className="mt-2 flex justify-center gap-2">
              {series.map((s) => (
                <button key={s.key} aria-pressed={!hidden.has(s.key)} onClick={() => setHidden((h) => { const n = new Set(h); n.has(s.key) ? n.delete(s.key) : n.add(s.key); return n; })}
                  className={cn("inline-flex h-8 items-center gap-1.5 rounded-full border border-hairline px-2.5 text-[13px] hover:bg-surface-2 active:scale-95 cursor-pointer", hidden.has(s.key) && "opacity-40 line-through")}>
                  <span className="h-0.5 w-4 rounded" style={{ background: s.color }} />{s.name}
                </button>
              ))}
            </div>
          )} />
          {!hidden.has("alerts") && <Area yAxisId="l" type="linear" dataKey="alerts" stroke="var(--accent)" strokeWidth={2} fill="url(#g-alerts)" animationDuration={700} dot={{ r: 3, fill: "var(--surface)", stroke: "var(--accent)", strokeWidth: 2 }} activeDot={{ r: 5 }} />}
          {!hidden.has("alerts") && <Line yAxisId="l" type="monotone" dataKey="emergency" stroke="var(--red)" strokeWidth={0} dot={(p: any) => p.payload.emergency ? <polygon key={p.index} points={octagon(p.cx, p.cy, 5)} fill="var(--red)" /> : <g key={p.index} />} activeDot={false} legendType="none" isAnimationActive={false} />}
          {!hidden.has("offline") && <Area yAxisId="r" type="stepAfter" dataKey="offline" stroke="var(--gray)" strokeWidth={1.8} strokeDasharray="5 4" fill="url(#g-off)" animationDuration={700} connectNulls />}
          <Brush dataKey="label" height={26} stroke="var(--hairline-strong)" fill="var(--surface-2)" travellerWidth={10} tickFormatter={() => ""} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function groupTotal(a: AlertStats, b: AlertStats["buckets"][number], sev: string) {
  return a.groupBy === "severity" ? b.counts[sev] ?? 0 : 0;
}
function octagon(cx: number, cy: number, r: number) {
  return Array.from({ length: 8 }, (_, i) => { const t = Math.PI / 8 + (i * Math.PI) / 4; return `${cx + r * Math.cos(t)},${cy + r * Math.sin(t)}`; }).join(" ");
}

/** Table view of the chart data for screen readers and keyboard users. */
export function ChartTable({ data, period, groupBy, roomNames }: { data: AlertStats; period: Period; groupBy: GroupBy; roomNames: Record<string, string> }) {
  const keys = data.distribution.map((d) => d.key);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Alerts per {period === "day" ? "hour" : "day"} by {groupBy}</caption>
        <thead><tr className="border-b border-hairline text-left text-muted"><th className="py-2 pr-3 font-medium">{period === "day" ? "Hour" : "Day"}</th>{keys.map((k) => <th key={k} className="py-2 pr-3 font-medium">{keyLabel(groupBy, k, roomNames)}</th>)}<th className="py-2 font-medium">Total</th></tr></thead>
        <tbody>
          {data.buckets.map((b) => (
            <tr key={b.start} className="border-b border-hairline"><td className="py-1.5 pr-3 text-ink">{bucketLabel(b.start, period)}</td>{keys.map((k) => <td key={k} className="py-1.5 pr-3 tabular-nums">{b.counts[k] ?? 0}</td>)}<td className="py-1.5 font-semibold tabular-nums">{Object.values(b.counts).reduce((a, c) => a + c, 0)}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
