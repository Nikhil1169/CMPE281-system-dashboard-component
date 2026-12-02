// Backups (staff): the data service's (F4) backup and restore jobs (paper P18, F4.6). A backup dumps PostgreSQL
// (pg_dump) or MongoDB (mongodump) in the background; a restore is recorded by the data service, which in this demo
// does not replay the database (the real point-in-time restore runs on the database host).
import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { DatabaseBackup, History } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import { noRetryOnForbidden } from "@/api/f3";
import { Button, Card, CardHeader, Dialog, Field, Notice, PageHeader, Select, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";
import { fmtTime } from "@/lib/status";

interface Job { jobId: string; status: string; target: string; startedAt?: string; finishedAt?: string; size?: string; path?: string; error?: string; pointInTime?: string; note?: string }
const TARGETS = [{ value: "postgres", label: "PostgreSQL (homes, users, alerts)" }, { value: "mongo", label: "MongoDB (events, rollups)" }];
const RUNNING = ["queued", "running"];
/** The data service stores job times in UTC without a zone; make that explicit for the browser. */
const utc = (s: string) => (/[zZ]$|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`);

function JobState({ status }: { status: string }) {
  const look = status === "done" ? { shape: "circle" as const, color: "var(--green)", word: "Done" }
    : status === "failed" ? { shape: "octagon" as const, color: "var(--red)", word: "Failed" }
    : status === "simulated" ? { shape: "ring" as const, color: "var(--gray)", word: "Recorded" }
    : { shape: "ring" as const, color: "var(--gray)", word: status === "running" ? "Running…" : "Queued" };
  return <span className="inline-flex items-center gap-1.5 text-[15px] text-ink"><Shape shape={look.shape} color={look.color} size={10} />{look.word}</span>;
}

const size = (b?: string) => {
  const n = Number(b);
  return !b || !n || Number.isNaN(n) ? "—" : n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} kB`;
};

export default function BackupsPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["backups"],
    queryFn: () => ApiClient.get<{ items: Job[] }>("/db/backups").then((r) => r.items),
    retry: noRetryOnForbidden,
    refetchInterval: (q) => (q.state.error ? false : (q.state.data ?? []).some((j) => RUNNING.includes(j.status)) ? 1_500 : 15_000),
  });
  const [busy, setBusy] = React.useState("");
  const [restoring, setRestoring] = React.useState(false);
  const [target, setTarget] = React.useState("postgres");
  const [when, setWhen] = React.useState("");
  const [confirm, setConfirm] = React.useState("");
  const backup = async (t: string) => {
    setBusy(t);
    try {
      const j = await ApiClient.post<Job>("/db/backups", { target: t });
      toast.success(`Backup ${j.jobId} started`);
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not start the backup"); }
    finally { setBusy(""); qc.invalidateQueries({ queryKey: ["backups"] }); }
  };
  const restore = async () => {
    try {
      const j = await ApiClient.post<Job>("/db/restore", { target, pointInTime: when ? new Date(when).toISOString() : undefined });
      toast.success(`Restore request ${j.jobId} recorded`);
      setRestoring(false); setConfirm(""); setWhen("");
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not record the restore"); }
    finally { qc.invalidateQueries({ queryKey: ["backups"] }); }
  };
  return (
    <Page>
      <PageHeader title="Backups" subtitle="Copies of the platform's databases, made by the data service. Each runs in the background." />
      {!!error && <Notice tone="error">{error instanceof ApiError ? error.message : "The data service is not reachable."}</Notice>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Back up now" subtitle="The usual schedule is nightly for PostgreSQL and weekly for MongoDB." />
          <div className="flex flex-wrap gap-3 px-5 pb-5">
            <Button onClick={() => backup("postgres")} disabled={!!busy}><DatabaseBackup size={18} />{busy === "postgres" ? "Starting…" : "Back up PostgreSQL"}</Button>
            <Button variant="secondary" onClick={() => backup("mongo")} disabled={!!busy}><DatabaseBackup size={18} />{busy === "mongo" ? "Starting…" : "Back up MongoDB"}</Button>
          </div>
        </Card>
        <Card>
          <CardHeader title="Restore" subtitle="Bring a database back to an earlier point in time." />
          <div className="space-y-3 px-5 pb-5">
            <p className="text-[15px] text-body">In this demo the data service records the request; the replay itself runs on the database host in production.</p>
            <Button variant="secondary" onClick={() => setRestoring(true)}><History size={18} />Request a restore…</Button>
          </div>
        </Card>
      </div>
      <Card className="mt-4">
        <CardHeader title="Jobs" subtitle="Newest first. Updates while a job runs." />
        {isLoading ? <div className="px-5 pb-5"><Skeleton className="h-40" /></div> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-[15px]">
              <thead className="border-y border-hairline bg-surface-2 text-sm text-muted">
                <tr>{["Job", "Database", "State", "Started", "Finished", "Size"].map((h) => <th key={h} scope="col" className="px-5 py-2.5 font-medium">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {(data ?? []).map((j) => (
                  <tr key={j.jobId}>
                    <th scope="row" className="whitespace-nowrap px-5 py-3 font-mono text-[13px] font-normal text-ink">{j.jobId}</th>
                    <td className="px-5 py-3 text-body">{j.target === "mongo" ? "MongoDB" : "PostgreSQL"}{j.pointInTime ? <span className="block text-sm text-muted">to {j.pointInTime === "latest" ? "latest" : fmtTime(j.pointInTime)}</span> : null}</td>
                    <td className="px-5 py-3"><JobState status={j.status} />{j.error && <span className="block text-sm text-st-red-ink">{j.error}</span>}</td>
                    <td className="px-5 py-3 tabular-nums text-body">{j.startedAt ? fmtTime(utc(j.startedAt)) : "—"}</td>
                    <td className="px-5 py-3 tabular-nums text-body">{j.finishedAt ? fmtTime(utc(j.finishedAt)) : "—"}</td>
                    <td className="px-5 py-3 tabular-nums text-body">{size(j.size)}</td>
                  </tr>
                ))}
                {!data?.length && <tr><td colSpan={6} className="px-5 py-6 text-[15px] text-muted">No backups yet. Start one above.</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Dialog open={restoring} onOpenChange={setRestoring} title="Request a restore" description="Restoring replaces newer data. Type RESTORE to confirm.">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); restore(); }}>
          <Field label="Database" htmlFor="rs-target"><Select id="rs-target" className="w-full" value={target} onChange={(e) => setTarget(e.target.value)}>{TARGETS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}</Select></Field>
          <Field label="Point in time (empty = latest backup)" htmlFor="rs-when">
            <input id="rs-when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)}
              className="h-11 w-full rounded-lg border border-hairline-strong bg-surface px-3 text-base text-ink outline-none focus:border-accent focus:ring-3 focus:ring-accent/15" />
          </Field>
          <Field label="Type RESTORE" htmlFor="rs-confirm">
            <input id="rs-confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off"
              className="h-11 w-full rounded-lg border border-hairline-strong bg-surface px-3 font-mono text-base text-ink outline-none focus:border-accent focus:ring-3 focus:ring-accent/15" />
          </Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setRestoring(false)}>Cancel</Button>
            <Button type="submit" variant="danger" disabled={confirm !== "RESTORE"}>Restore</Button></div>
        </form>
      </Dialog>
    </Page>
  );
}
