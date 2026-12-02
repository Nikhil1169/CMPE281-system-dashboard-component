// Daily routine (F3 L8, Table 46): how active the home is hour by hour today, against its usual 14-day pattern.
// A big change two days in a row, or no activity by noon, becomes a safety alert.
import * as React from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ScanSearch } from "lucide-react";
import { ApiError } from "@/api/ApiClient";
import { f3, usePatterns } from "@/api/f3";
import { Button, Card, CardHeader, Notice, PageHeader, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";
import { HousePicker, useHouseChoice } from "@/components/HousePicker";

const LIMIT = 0.8;           // Table 46: deviation above 0.8 counts as a changed routine
const hourLabel = (h: number) => (h === 0 ? "12 AM" : h < 12 ? `${h} AM` : h === 12 ? "12 PM" : `${h - 12} PM`);

function Verdict({ score }: { score: number }) {
  const changed = score > LIMIT;
  return (
    <span className="inline-flex items-center gap-2 text-[15px] font-medium text-ink">
      <Shape shape={changed ? "triangle" : "circle"} color={changed ? "var(--yellow)" : "var(--green)"} size={12} />
      {changed ? "Different from usual" : "Like a usual day"}
    </span>
  );
}

export default function RoutinePage() {
  const nav = useNavigate();
  const { houseId, setHouseId } = useHouseChoice();
  const { data, error, isLoading, refetch } = usePatterns(houseId);
  const [busy, setBusy] = React.useState(false);
  const [asTable, setAsTable] = React.useState(false);
  const run = async () => {
    if (!houseId) return;
    setBusy(true);
    try {
      const r = await f3.runPatterns(houseId);
      if (r.created.length) { toast.warning("The routine check raised an alert"); nav(`/alerts/${r.created[0].alertId}`); }
      else toast.success("Routine check done: nothing unusual");
      refetch();
    } catch (e) { toast.error(e instanceof ApiError ? e.message.replace(/^F3 alert monitor: /, "") : "Could not run the check"); }
    finally { setBusy(false); }
  };
  const rows = data ? data.today.map((t, h) => ({ hour: hourLabel(h), Usual: Math.round(data.baseline[h] * 10) / 10, Today: h <= data.localHour ? t : null })) : [];
  return (
    <Page>
      <PageHeader title="Daily routine" subtitle="Activity in the home by hour, today against its usual pattern. Every sound event counts."
        actions={<><HousePicker value={houseId} onChange={setHouseId} /><Button onClick={run} disabled={busy || !houseId}><ScanSearch size={18} />{busy ? "Checking…" : "Check the routine now"}</Button></>} />
      {!!error && <Notice tone="error">{error instanceof ApiError ? error.message : "The alert monitor is not reachable."}</Notice>}
      {isLoading && <Skeleton className="h-96" />}
      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Card className="p-5">
              <p className="text-sm text-muted">Today</p>
              <p className="mt-1 text-[32px] font-semibold tracking-tight tabular-nums text-ink">{data.deviationScore.toFixed(2)}</p>
              <Verdict score={data.deviationScore} />
            </Card>
            {data.recentScores.slice(0, 2).map((s) => (
              <Card key={s.day} className="p-5">
                <p className="text-sm text-muted">{s.day}</p>
                <p className="mt-1 text-[32px] font-semibold tracking-tight tabular-nums text-ink">{s.score.toFixed(2)}</p>
                <Verdict score={s.score} />
              </Card>
            ))}
            <Card className="p-5">
              <p className="text-sm text-muted">Usual pattern from</p>
              <p className="mt-1 text-[32px] font-semibold tracking-tight tabular-nums text-ink">{data.baselineDays} days</p>
              <p className="text-[15px] text-body">{data.baselineDays >= 7 ? "Enough to compare" : "Needs 7 days before it alerts"}</p>
            </Card>
          </div>
          <Card className="mt-4">
            <CardHeader title={`Today (${data.day}) against the usual day`} subtitle="Score 0 means the same as usual, 1 means completely different. Above 0.8 counts as changed."
              action={<Button variant="ghost" size="sm" onClick={() => setAsTable(!asTable)} aria-pressed={asTable}>{asTable ? "Show chart" : "Show as table"}</Button>} />
            <div className="px-5 pb-5">
              {asTable ? (
                <div className="max-h-[360px] overflow-y-auto">
                  <table className="w-full text-left text-[15px] tabular-nums">
                    <thead className="sticky top-0 bg-surface text-sm text-muted"><tr><th className="py-2 font-medium">Hour</th><th className="py-2 font-medium">Usual events</th><th className="py-2 font-medium">Today</th></tr></thead>
                    <tbody className="divide-y divide-hairline">{rows.map((r) => <tr key={r.hour}><th scope="row" className="py-1.5 font-normal text-body">{r.hour}</th><td>{r.Usual}</td><td>{r.Today ?? "—"}</td></tr>)}</tbody>
                  </table>
                </div>
              ) : (
                <div className="h-[320px]" role="img" aria-label="Bar chart of events per hour, usual against today">
                  <ResponsiveContainer>
                    <BarChart data={rows} barGap={2} margin={{ top: 22, right: 8, left: -12, bottom: 0 }}>
                      <CartesianGrid vertical={false} stroke="var(--hairline)" />
                      <XAxis dataKey="hour" interval="preserveStartEnd" minTickGap={28} tick={{ fill: "var(--muted)", fontSize: 13 }} axisLine={false} tickLine={false} />
                      <YAxis allowDecimals={false} tick={{ fill: "var(--muted)", fontSize: 13 }} axisLine={false} tickLine={false} />
                      <Tooltip cursor={{ fill: "var(--surface-2)" }} contentStyle={{ background: "var(--surface)", border: "1px solid var(--hairline)", borderRadius: 8, fontSize: 14 }} />
                      <Bar dataKey="Usual" fill="var(--hairline-strong)" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="Today" fill="var(--ink)" radius={[3, 3, 0, 0]} />
                      <ReferenceLine x={hourLabel(data.localHour)} stroke="var(--muted)" strokeDasharray="4 3" label={{ value: "now", fill: "var(--muted)", fontSize: 12, position: "top" }} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
              <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
                <span className="inline-flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm bg-hairline-strong" />Usual (average of {data.baselineDays} days)</span>
                <span className="inline-flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm bg-ink" />Today, up to now</span>
              </div>
              <p className="mt-3 text-sm text-muted">The alert monitor raises a safety alert when there is no activity by noon, or when the score is above 0.8 two days in a row. Otherwise it only learns.</p>
            </div>
          </Card>
        </>
      )}
    </Page>
  );
}
