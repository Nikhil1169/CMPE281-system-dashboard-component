// Alerts and charts (F1.9, F1.10, Template 7): pie, bar and line charts for a day, a week or a month,
// grouped by severity, type or room; the alert list with acknowledge, resolve and false alarm (Table 23);
// open the alert detail. A new alert slides into the list and is highlighted.
import * as React from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, CheckCheck, ChevronRight, Table2, X, Ban } from "lucide-react";
import { ApiError } from "@/api/ApiClient";
import type { Alert, GroupBy, Period } from "@/api/types";
import { alertAction, useAlertStats, useAlerts, useDeviceStats, useFloorplan, useMe } from "@/hooks/api";
import { useHouseStore } from "@/store/HouseStore";
import { ALERT_STATUS_WORD, cn, labelOf, timeAgo, fmtTime } from "@/lib/status";
import { Button, Card, CardHeader, Empty, PageHeader, Segmented, Select, Skeleton } from "@/components/ui";
import { SeverityBadge } from "@/components/status/StatusShape";
import { Page } from "@/components/motion";
import { HousePicker, useHouseChoice } from "@/components/HousePicker";
import { BucketBars, ChartTable, DistributionPie, TrendLine, bucketLabel } from "@/components/charts/AlertCharts";
import { ErrorState } from "@/pages/Forbidden";

const OPEN = "new,notified,escalated,acknowledged";

export default function AlertsPage() {
  const [sp, setSp] = useSearchParams();
  const { data: me } = useMe();
  const choice = useHouseChoice();
  const staffAll = me?.role === "staff" && (sp.get("house") ?? "all") === "all";
  const houseId = staffAll ? undefined : choice.houseId;
  const period = (sp.get("period") as Period) ?? (me?.preferences?.defaultPeriod as Period) ?? "week";
  const groupBy = (sp.get("group") as GroupBy) ?? "severity";
  const set = (k: string, v: string | null) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n, { replace: true }); };

  const [key, setKey] = React.useState<string | null>(null);
  const [bucket, setBucket] = React.useState<string | null>(null);
  const [hidden, setHidden] = React.useState<Set<string>>(new Set());
  const [statusF, setStatusF] = React.useState<string>(OPEN);
  const [tables, setTables] = React.useState(false);
  const [size, setSize] = React.useState(20);
  React.useEffect(() => { setKey(null); setBucket(null); setHidden(new Set()); }, [groupBy, period, houseId]);

  const enabled = !!me && (staffAll || !!houseId);
  const stats = useAlertStats(houseId, period, groupBy, enabled);
  const devs = useDeviceStats(houseId, period, enabled);
  const { data: fp } = useFloorplan(houseId);
  const roomNames = Object.fromEntries((fp?.rooms ?? []).map((r) => [r.roomId, r.name]));

  // chart selections become list filters
  const range = bucket ? bucketRange(bucket, period) : null;
  const filter = {
    houseId, status: bucket || key ? undefined : statusF || undefined, size,
    ...(key && groupBy === "severity" ? { severity: key } : {}), ...(key && groupBy === "type" ? { type: key } : {}), ...(key && groupBy === "room" ? { roomId: key } : {}),
    ...(range ?? {}),
  };
  const list = useAlerts(filter, enabled);
  if (stats.error) return <ErrorState error={stats.error} />;

  return (
    <Page>
      <PageHeader title="Alerts and charts" subtitle={staffAll ? "All homes" : undefined}
        actions={<>
          {me?.role !== "owner" || (me?.houseIds?.length ?? 0) > 1 ? <HousePicker value={staffAll ? "all" : houseId} onChange={(h) => set("house", h)} allowAll={me?.role === "staff"} /> : null}
        </>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Segmented id="period" label="Period" value={period} onChange={(v) => set("period", v)} options={[{ value: "day", label: "Day" }, { value: "week", label: "Week" }, { value: "month", label: "Month" }]} />
        <Segmented id="group" label="Group by" value={groupBy} onChange={(v) => set("group", v)} options={[{ value: "severity", label: "Severity" }, { value: "type", label: "Type" }, ...(houseId ? [{ value: "room" as GroupBy, label: "Room" }] : [])]} />
        <Button variant="ghost" onClick={() => setTables((t) => !t)} aria-pressed={tables}><Table2 size={16} />{tables ? "Show charts" : "Table view"}</Button>
        {(key || bucket) && (
          <motion.span initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} className="inline-flex h-9 items-center gap-2 rounded-full bg-accent-soft px-3 text-sm text-accent-deep">
            Filtered: {[key && (groupBy === "room" ? roomNames[key] ?? key : labelOf(key)), bucket && bucketLabel(bucket, period)].filter(Boolean).join(" · ")}
            <button onClick={() => { setKey(null); setBucket(null); }} aria-label="Clear chart filter" className="cursor-pointer rounded-full p-0.5 hover:bg-accent/10"><X size={14} /></button>
          </motion.span>
        )}
      </div>

      {!stats.data ? <div className="grid gap-4 xl:grid-cols-2"><Skeleton className="h-80" /><Skeleton className="h-80" /><Skeleton className="h-80 xl:col-span-2" /></div> : tables ? (
        <Card className="p-5"><ChartTable data={stats.data} period={period} groupBy={groupBy} roomNames={roomNames} /></Card>
      ) : (
        <motion.div key={`${period}-${groupBy}`} initial={{ opacity: 0.4 }} animate={{ opacity: 1 }} transition={{ duration: 0.3 }} className="grid gap-4 xl:grid-cols-[1fr_1.4fr]">
          <Card><CardHeader title={`Share by ${groupBy}`} subtitle="Click a slice to filter the list" />
            <div className="px-5 pb-5"><DistributionPie data={stats.data} groupBy={groupBy} roomNames={roomNames} selected={key} onSelect={setKey} /></div></Card>
          <Card><CardHeader title={`Alerts per ${period === "day" ? "hour" : "day"}`} subtitle="Click a bar to see those alerts; click the legend to hide a series" />
            <div className="px-3 pb-4"><BucketBars data={stats.data} period={period} groupBy={groupBy} roomNames={roomNames} hidden={hidden}
              onToggle={(k) => setHidden((h) => { const n = new Set(h); n.has(k) ? n.delete(k) : n.add(k); return n; })} onBucket={setBucket} selectedBucket={bucket} /></div></Card>
          <Card className="xl:col-span-2"><CardHeader title="Trend" subtitle={`Alerts and device health${devs.data ? ` · uptime ${devs.data.uptimePercent}%` : ""}. Drag the handles below the chart to zoom.`} />
            <div className="px-3 pb-4"><TrendLine alerts={stats.data} devices={devs.data} period={period} /></div></Card>
        </motion.div>
      )}

      <Card className="mt-4">
        <CardHeader title="Alerts" subtitle={list.data ? `${list.data.total} ${key || bucket ? "matching" : statusF === OPEN ? "open" : ""} alerts` : undefined}
          action={!key && !bucket && (
            <Select value={statusF} onChange={(e) => setStatusF(e.target.value)} aria-label="Filter by status" className="h-10">
              <option value={OPEN}>Open</option><option value="">All</option><option value="resolved">Resolved</option><option value="false_alarm">False alarms</option>
            </Select>
          )} />
        <AlertList items={list.data?.items ?? []} loading={list.isLoading} showHouse={!houseId} />
        {list.data && list.data.total > list.data.items.length && <div className="p-4 text-center"><Button variant="secondary" onClick={() => setSize((s) => s + 20)}>Show more</Button></div>}
      </Card>
    </Page>
  );
}

function bucketRange(start: string, period: Period) {
  const s = new Date(start.length === 10 ? start + "T00:00:00Z" : start);
  const e = new Date(s.getTime() + (period === "day" ? 3600_000 : 86400_000));
  return { from: s.toISOString().replace(".000", ""), to: e.toISOString().replace(".000", "") };
}

export function AlertList({ items, loading, showHouse }: { items: Alert[]; loading: boolean; showHouse?: boolean }) {
  const qc = useQueryClient();
  const recent = useHouseStore((s) => s.events);
  const fresh = new Set(recent.filter((e) => e.type === "alert.created" && Date.now() - new Date(e.ts ?? 0).getTime() < 10_000).map((e) => (e.data as any).alertId));
  const act = async (a: Alert, action: "acknowledge" | "resolve" | "false_alarm") => {
    try {
      await alertAction(a.alertId, action);
      toast.success(`${labelOf(a.type)}: ${action === "false_alarm" ? "marked as false alarm" : action === "acknowledge" ? "acknowledged" : "resolved"}`);
      qc.invalidateQueries({ queryKey: ["alerts"] });
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not update the alert"); }
  };
  if (loading) return <div className="space-y-2 p-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-14" />)}</div>;
  if (!items.length) return <Empty title="No alerts here">Nothing matches. Try another period or clear the filter.</Empty>;
  return (
    <ul className="divide-y divide-hairline" aria-live="polite">
      <AnimatePresence initial={false}>
        {items.map((a) => {
          const isFresh = fresh.has(a.alertId);
          return (
            <motion.li key={a.alertId} layout="position" initial={{ opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ type: "spring", stiffness: 380, damping: 34 }}
              className="relative">
              {isFresh && <motion.span aria-hidden className="absolute inset-0" style={{ background: a.severity === "emergency" ? "var(--red-soft)" : "var(--yellow-soft)" }} initial={{ opacity: 1 }} animate={{ opacity: 0 }} transition={{ duration: 4, ease: "easeOut" }} />}
              <div className="relative flex flex-wrap items-center gap-3 px-4 py-3 sm:flex-nowrap">
                <SeverityBadge severity={a.severity} className="w-28 justify-center" />
                <Link to={`/alerts/${a.alertId}`} className="group min-w-0 flex-1 rounded">
                  <span className="block truncate font-medium text-ink group-hover:underline">{labelOf(a.type)}{isFresh && <span className="ml-2 rounded bg-st-red px-1.5 py-0.5 text-[11px] font-semibold text-white align-middle">NEW</span>}</span>
                  <span className="block truncate text-sm text-muted">{showHouse ? `${a.houseId} · ` : ""}{a.room ?? a.roomId} · {fmtTime(a.time)} · {timeAgo(a.time)}</span>
                </Link>
                <span className="w-28 text-sm text-body">{ALERT_STATUS_WORD[a.status]}</span>
                <div className="flex flex-wrap justify-end gap-1 sm:w-[420px] sm:flex-nowrap">
                  {a.allowed?.acknowledge && <Button size="sm" variant="secondary" onClick={() => act(a, "acknowledge")}><Check size={14} />Acknowledge</Button>}
                  {a.allowed?.resolve && <Button size="sm" variant={a.allowed?.acknowledge ? "ghost" : "secondary"} onClick={() => act(a, "resolve")}><CheckCheck size={14} />Resolve</Button>}
                  {a.allowed?.false_alarm && <Button size="sm" variant="ghost" onClick={() => act(a, "false_alarm")}><Ban size={14} />False alarm</Button>}
                  <Button size="icon" variant="ghost" asChild aria-label={`Open alert ${a.alertId}`}><Link to={`/alerts/${a.alertId}`}><ChevronRight size={18} /></Link></Button>
                </div>
              </div>
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ul>
  );
}
