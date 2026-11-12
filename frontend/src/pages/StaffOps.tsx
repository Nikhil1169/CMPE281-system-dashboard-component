// Staff operations view (F1.8, Template 9): houses by status, devices online and offline, alerts per hour,
// AI latency and server load. stats.tick refreshes the counts every 10 seconds.
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useAdminStats } from "@/hooks/api";
import { Button, Card, CardHeader, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { NumberTicker, Page, Rise, SpotlightCard, Stagger } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";
import { SEVERITY, SEVERITY_ORDER, STATUS, STATUS_ORDER } from "@/lib/status";
import * as React from "react";
import { ErrorState } from "@/pages/Forbidden";

export default function StaffOpsPage() {
  const [range, setRange] = React.useState<"24h" | "7d" | "30d">("24h");
  const { data: s, error } = useAdminStats(range);
  const { data: tick } = useQuery<any>({ queryKey: ["tick"], enabled: false });
  if (error) return <ErrorState error={error} />;
  if (!s) return <div className="space-y-4"><Skeleton className="h-9 w-64" /><div className="grid gap-4 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-32" />)}</div><Skeleton className="h-80" /></div>;
  const by = tick?.houses?.byStatus ?? s.houses.byStatus;
  const devices = tick?.devices ?? s.devices;
  const hours = s.alertsPerHour.map((h) => ({ hour: new Date(h.start).toLocaleTimeString("en-US", { hour: "numeric", timeZone: "America/Los_Angeles" }), count: h.count }));
  return (
    <Page>
      <PageHeader title="Operations" subtitle="Every home on the platform, live." actions={<Segmented id="range" label="Range" value={range} onChange={setRange} options={[{ value: "24h", label: "24 h" }, { value: "7d", label: "7 days" }, { value: "30d", label: "30 days" }]} />} />
      <Stagger className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {STATUS_ORDER.map((k) => (
          <Rise key={k}>
            <Link to={`/map?status=${k}`} className="block rounded-xl">
              <SpotlightCard glow={STATUS[k].color} className="rounded-xl bg-surface p-5 shadow-card transition-transform hover:-translate-y-0.5 active:scale-[0.99]">
                <p className="flex items-center gap-2 text-sm text-muted"><Shape shape={STATUS[k].shape} color={STATUS[k].color} size={12} />{STATUS[k].word}</p>
                <p className="mt-2 text-[34px] font-semibold tracking-tight" style={{ color: k === "green" || k === "gray" ? "var(--ink)" : STATUS[k].ink }}><NumberTicker value={by[k] ?? 0} /></p>
                <p className="text-sm text-muted">homes</p>
              </SpotlightCard>
            </Link>
          </Rise>
        ))}
      </Stagger>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <Card>
          <CardHeader title="Alerts per hour" subtitle="Last 24 hours, all homes" />
          <div className="h-64 px-2 pb-4">
            <ResponsiveContainer><BarChart data={hours} margin={{ left: -12, right: 12, top: 8 }}>
              <CartesianGrid stroke="var(--hairline)" vertical={false} />
              <XAxis dataKey="hour" tick={{ fill: "var(--muted)", fontSize: 12 }} tickLine={false} axisLine={false} interval={3} />
              <YAxis allowDecimals={false} tick={{ fill: "var(--muted)", fontSize: 12 }} tickLine={false} axisLine={false} label={{ value: "alerts", angle: -90, position: "insideLeft", offset: 20, fill: "var(--muted)", fontSize: 12 }} />
              <Tooltip cursor={{ fill: "var(--surface-2)" }} contentStyle={{ background: "var(--surface)", border: "1px solid var(--hairline)", borderRadius: 10 }} />
              <Bar dataKey="count" name="Alerts" fill="var(--accent)" radius={[4, 4, 0, 0]} animationDuration={600}>{hours.map((_, i) => <Cell key={i} />)}</Bar>
            </BarChart></ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardHeader title="Alerts by severity" subtitle={`Last ${range}`} />
          <ul className="space-y-3 px-5 pb-5">
            {SEVERITY_ORDER.map((k) => {
              const n = s.alertsBySeverity[k] ?? 0;
              const max = Math.max(1, ...SEVERITY_ORDER.map((x) => s.alertsBySeverity[x] ?? 0));
              return (
                <li key={k}>
                  <div className="flex items-center justify-between text-[15px]"><span className="inline-flex items-center gap-2 text-ink"><Shape shape={SEVERITY[k].shape} color={SEVERITY[k].color} size={11} />{SEVERITY[k].word}</span><span className="font-semibold tabular-nums text-ink">{n}</span></div>
                  <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-2"><div className="h-full origin-left rounded-full transition-transform duration-700" style={{ background: SEVERITY[k].color, transform: `scaleX(${n / max})` }} /></div>
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="p-5"><p className="text-sm text-muted">Devices</p><p className="mt-2 text-[28px] font-semibold text-ink"><NumberTicker value={devices.online} /> <span className="text-base font-normal text-muted">online</span></p><p className="text-sm text-muted">{devices.offline} offline</p></Card>
        <Card className="p-5"><p className="text-sm text-muted">AI detection latency</p><p className="mt-2 text-[28px] font-semibold text-ink">{s.ai.latencyMs ?? "—"} <span className="text-base font-normal text-muted">ms</span></p><p className="text-sm text-muted">Error rate {s.ai.errorRate != null ? (s.ai.errorRate * 100).toFixed(2) + "%" : "—"}</p></Card>
        <Card className="p-5"><p className="text-sm text-muted">Server load</p>
          <ul className="mt-2 space-y-2">{(tick?.servers ?? s.servers).map((sv: any) => (
            <li key={sv.name} className="text-sm"><div className="flex justify-between"><span className="font-mono text-ink">{sv.name}</span><span className="tabular-nums text-ink">{sv.cpu}%</span></div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-2"><div className="h-full origin-left rounded-full bg-ink/70 transition-transform duration-700" style={{ transform: `scaleX(${sv.cpu / 100})` }} /></div></li>
          ))}</ul>
        </Card>
      </div>
      <div className="mt-4 flex gap-2"><Button asChild variant="secondary"><Link to="/map">Open the map</Link></Button><Button asChild variant="secondary"><Link to="/health">System health</Link></Button></div>
    </Page>
  );
}
