// Owner home (F1.7, Template 6): one screen with the house color, devices online, alerts of today,
// last activity, 24-hour activity and the latest alerts. Live: counters animate, rows slide in.
import { Link, useParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, ChartPie, LayoutGrid, FileText, Settings } from "lucide-react";
import { useOwnerSummary } from "@/hooks/api";
import { SEVERITY, SEVERITY_ORDER, STATUS, ALERT_STATUS_WORD, labelOf, timeAgo } from "@/lib/status";
import { Button, Card, CardHeader, Notice, PageHeader, Skeleton } from "@/components/ui";
import { SeverityBadge, Shape } from "@/components/status/StatusShape";
import { NumberTicker, Page, Rise, SpotlightCard, Stagger } from "@/components/motion";
import { ErrorState } from "@/pages/Forbidden";

export default function OwnerHomePage() {
  const { houseId } = useParams();
  const { data: s, isLoading, error } = useOwnerSummary(houseId);
  if (error) return <ErrorState error={error} />;
  if (isLoading || !s) return <SummarySkeleton />;
  const st = STATUS[s.status];
  const today = SEVERITY_ORDER.reduce((n, k) => n + (s.alertsToday[k] ?? 0), 0);
  const start = new Date(Date.now() - 23 * 3600_000);
  const series = s.activity24h.map((v, i) => {
    const t = new Date(start.getTime() + i * 3600_000);
    return { hour: t.toLocaleTimeString("en-US", { hour: "numeric" }), events: v };
  });
  return (
    <Page>
      <PageHeader title={`Welcome home`} subtitle={<>{s.name} · {s.address}</>}
        actions={<>
          <Button asChild variant="secondary"><Link to={`/houses/${houseId}/floor`}><LayoutGrid size={16} />Floor map</Link></Button>
          <Button asChild><Link to={`/alerts?house=${houseId}`}><ChartPie size={16} />Alerts and charts</Link></Button>
        </>} />
      {s.partial && <div className="mb-4"><Notice tone="warn">Some data is unavailable right now. The page shows what it has.</Notice></div>}
      <Stagger className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Rise>
          <SpotlightCard glow={st.color} className="h-full rounded-xl bg-surface p-5 shadow-card">
            <p className="text-sm text-muted">House status</p>
            <AnimatePresence mode="wait">
              <motion.p key={s.status} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
                className="mt-2 flex items-center gap-2 text-[28px] font-semibold tracking-tight" style={{ color: st.ink }}>
                <Shape shape={st.shape} color={st.color} size={22} />{st.word}
              </motion.p>
            </AnimatePresence>
            <p className="mt-1 text-sm text-muted">{s.statusReason ? labelOf(s.statusReason) : st.long}</p>
          </SpotlightCard>
        </Rise>
        <Rise>
          <SpotlightCard className="h-full rounded-xl bg-surface p-5 shadow-card">
            <p className="text-sm text-muted">Devices online</p>
            <p className="mt-2 text-[28px] font-semibold tracking-tight text-ink"><NumberTicker value={s.devices.online} /> <span className="text-muted">/ {s.devices.total}</span></p>
            <p className="mt-1 text-sm text-muted">{s.devices.total - s.devices.online === 0 ? "All devices are reporting" : `${s.devices.total - s.devices.online} not reporting`}</p>
          </SpotlightCard>
        </Rise>
        <Rise>
          <SpotlightCard className="h-full rounded-xl bg-surface p-5 shadow-card">
            <p className="text-sm text-muted">Alerts today</p>
            <p className="mt-2 text-[28px] font-semibold tracking-tight text-ink"><NumberTicker value={today} /></p>
            <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted">
              {SEVERITY_ORDER.map((k) => <span key={k} className="inline-flex items-center gap-1"><Shape shape={SEVERITY[k].shape} color={SEVERITY[k].color} size={9} />{SEVERITY[k].word} {s.alertsToday[k]}</span>)}
            </div>
          </SpotlightCard>
        </Rise>
        <Rise>
          <SpotlightCard className="h-full rounded-xl bg-surface p-5 shadow-card">
            <p className="text-sm text-muted">Last activity</p>
            <p className="mt-2 text-[28px] font-semibold tracking-tight text-ink">{timeAgo(s.lastActivity)}</p>
            <p className="mt-1 text-sm text-muted">{s.lastActivity ? new Date(s.lastActivity).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : "No activity yet"}</p>
          </SpotlightCard>
        </Rise>
      </Stagger>

      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <Card>
          <CardHeader title="Activity over 24 hours" subtitle="Events detected in the home each hour" />
          <div className="h-64 px-2 pb-4" role="img" aria-label={`Activity over 24 hours: ${s.activity24h.reduce((a, b) => a + b, 0)} events`}>
            <ResponsiveContainer>
              <AreaChart data={series} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                <defs><linearGradient id="act" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--accent)" stopOpacity={0.28} /><stop offset="100%" stopColor="var(--accent)" stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid stroke="var(--hairline)" vertical={false} />
                <XAxis dataKey="hour" tick={{ fill: "var(--muted)", fontSize: 12 }} tickLine={false} axisLine={false} interval={3} />
                <YAxis allowDecimals={false} tick={{ fill: "var(--muted)", fontSize: 12 }} tickLine={false} axisLine={false} label={{ value: "events", angle: -90, position: "insideLeft", offset: 20, fill: "var(--muted)", fontSize: 12 }} />
                <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--hairline)", borderRadius: 10 }} labelStyle={{ color: "var(--ink)" }} />
                <Area type="monotone" dataKey="events" stroke="var(--accent)" strokeWidth={2} fill="url(#act)" animationDuration={700} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardHeader title="Latest alerts" action={<Button asChild variant="link"><Link to={`/alerts?house=${houseId}`}>See all <ArrowRight size={14} /></Link></Button>} />
          <ul className="px-2 pb-3">
            <AnimatePresence initial={false}>
              {s.recentAlerts.map((a) => (
                <motion.li key={a.alertId} layout initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                  <Link to={`/alerts/${a.alertId}`} className="flex items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-surface-2 active:bg-surface-3">
                    <SeverityBadge severity={a.severity} />
                    <span className="min-w-0 flex-1"><span className="block truncate font-medium text-ink">{labelOf(a.type)}</span><span className="block text-sm text-muted">{a.room} · {timeAgo(a.time)}</span></span>
                    <span className="text-sm text-muted">{ALERT_STATUS_WORD[a.status]}</span>
                  </Link>
                </motion.li>
              ))}
            </AnimatePresence>
            {s.recentAlerts.length === 0 && <p className="px-3 py-6 text-sm text-muted">No alerts yet.</p>}
          </ul>
        </Card>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button asChild variant="secondary"><Link to="/reports"><FileText size={16} />Reports</Link></Button>
        <Button asChild variant="secondary"><Link to={`/settings?house=${houseId}`}><Settings size={16} />Contacts and services</Link></Button>
      </div>
    </Page>
  );
}

function SummarySkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-9 w-72" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-32" />)}</div>
      <div className="grid gap-4 xl:grid-cols-[1.6fr_1fr]"><Skeleton className="h-72" /><Skeleton className="h-72" /></div>
    </div>
  );
}
