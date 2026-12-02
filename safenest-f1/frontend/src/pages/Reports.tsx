// Reports (F1.12, Template 10): daily, weekly, monthly or custom; CSV or PDF; progress until report.ready;
// download through a signed link (valid 5 minutes).
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import { Download, FileText, Loader2 } from "lucide-react";
import { ApiClient, ApiError, newIdempotencyKey } from "@/api/ApiClient";
import type { ReportJob } from "@/api/types";
import { useMe, useReports } from "@/hooks/api";
import { Button, Card, CardHeader, Empty, Field, Input, Notice, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { HousePicker, useHouseChoice } from "@/components/HousePicker";
import { cn, labelOf, timeAgo } from "@/lib/status";

type RType = "daily" | "weekly" | "monthly" | "custom";
const day = (d: Date) => d.toISOString().slice(0, 10);
function rangeFor(t: RType): [string, string] {
  const now = new Date();
  const back = t === "daily" ? 0 : t === "weekly" ? 6 : t === "monthly" ? 29 : 13;
  return [day(new Date(now.getTime() - back * 86400_000)), day(now)];
}

export default function ReportsPage() {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const { houseId: defHouse } = useHouseChoice();
  const [house, setHouse] = React.useState<string | undefined>(undefined);
  const houseId = house ?? (me?.role === "staff" ? "all" : defHouse);
  const [type, setType] = React.useState<RType>("weekly");
  const [[from, to], setRange] = React.useState<[string, string]>(rangeFor("weekly"));
  const [format, setFormat] = React.useState<"csv" | "pdf">("pdf");
  const [err, setErr] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const { data, isLoading } = useReports();
  const key = React.useRef(newIdempotencyKey());

  const generate = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await ApiClient.post<{ jobId: string; status: string }>("/reports", { type, houseId, from, to, format }, { "Idempotency-Key": key.current });
      toast.message(`Report ${r.jobId} is being built`);
      key.current = newIdempotencyKey();
      qc.invalidateQueries({ queryKey: ["reports"] });
    } catch (e) { setErr(e instanceof ApiError ? e.message : "Could not start the report"); } finally { setBusy(false); }
  };

  return (
    <Page>
      <PageHeader title="Reports" subtitle="Alerts of a home for a day, a week, a month or any range, as CSV or PDF." />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[420px_minmax(0,1fr)]">
        <Card>
          <CardHeader title="New report" />
          <div className="space-y-4 px-5 pb-5">
            <Field label="Home"><HousePicker value={houseId} onChange={setHouse} allowAll={me?.role === "staff"} />
              {me?.role === "owner" && (me.houseIds?.length ?? 0) <= 1 && <p className="text-[15px] text-ink">{houseId}</p>}</Field>
            <Field label="Type"><Segmented id="rtype" label="Report type" value={type} onChange={(t) => { setType(t); setRange(rangeFor(t)); }}
              options={[{ value: "daily", label: "Daily" }, { value: "weekly", label: "Weekly" }, { value: "monthly", label: "Monthly" }, { value: "custom", label: "Custom" }]} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="From" htmlFor="rf"><Input id="rf" type="date" value={from} disabled={type !== "custom"} onChange={(e) => setRange([e.target.value, to])} /></Field>
              <Field label="To" htmlFor="rt"><Input id="rt" type="date" value={to} disabled={type !== "custom"} onChange={(e) => setRange([from, e.target.value])} /></Field>
            </div>
            <Field label="Format"><Segmented id="rfmt" label="Format" value={format} onChange={setFormat} options={[{ value: "pdf", label: "PDF" }, { value: "csv", label: "CSV" }]} /></Field>
            {err && <Notice tone="error">{err}</Notice>}
            <Button size="lg" className="w-full" onClick={generate} disabled={busy || !houseId}><FileText size={18} />{busy ? "Starting…" : "Generate"}</Button>
          </div>
        </Card>
        <Card>
          <CardHeader title="Your reports" subtitle="Files are kept for 24 hours." />
          {isLoading ? <div className="space-y-2 p-4"><Skeleton className="h-14" /><Skeleton className="h-14" /></div> : !data?.items.length ? <Empty title="No reports yet">Generate your first report on the left.</Empty> : (
            <ul className="divide-y divide-hairline">
              <AnimatePresence initial={false}>
                {data.items.map((j) => <JobRow key={j.jobId} job={j} />)}
              </AnimatePresence>
            </ul>
          )}
        </Card>
      </div>
    </Page>
  );
}

function JobRow({ job }: { job: ReportJob }) {
  const qc = useQueryClient();
  const building = job.status === "queued" || job.status === "building";
  React.useEffect(() => {
    if (!building) return;
    const t = setInterval(() => qc.invalidateQueries({ queryKey: ["reports"] }), 1500); // fallback if the live event is missed
    return () => clearInterval(t);
  }, [building, qc]);
  const download = async () => {
    try {
      const s = await ApiClient.get<ReportJob>(`/reports/${job.jobId}`);
      if (s.downloadUrl) { window.location.href = s.downloadUrl; await ApiClient.get("/reports"); }
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not download"); }
  };
  return (
    <motion.li layout initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-3 px-5 py-3">
      <span className={cn("grid h-10 w-10 place-items-center rounded-lg text-xs font-semibold uppercase", job.format === "pdf" ? "bg-st-red-soft text-st-red-ink" : "bg-st-green-soft text-st-green-ink")}>{job.format}</span>
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium text-ink">{labelOf(job.type)} report · {job.houseId === "all" ? "All homes" : job.houseId}</p>
        <p className="text-sm text-muted">{job.from} to {job.to} · {job.jobId} · {timeAgo(job.createdAt)}</p>
        {building && <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surface-3"><motion.div className="h-full origin-left rounded-full bg-accent" initial={{ scaleX: 0 }} animate={{ scaleX: Math.max(0.1, job.progress / 100) }} transition={{ duration: 0.5 }} /></div>}
      </div>
      {building ? <span className="inline-flex items-center gap-1.5 text-sm text-muted"><Loader2 size={14} className="animate-spin" />{labelOf(job.status)}</span>
        : job.status === "ready" ? <Button variant="secondary" onClick={download}><Download size={16} />Download</Button>
        : <span className="text-sm text-st-red-ink">{labelOf(job.status)}</span>}
    </motion.li>
  );
}
