// System health (F1.16, staff): dependency health (A9), circuit breakers, database, live connections, audit log.
import { useSystemHealth } from "@/hooks/api";
import { Card, CardHeader, PageHeader, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";
import { fmtTime, labelOf } from "@/lib/status";
import { ErrorState } from "@/pages/Forbidden";

const mb = (b?: number) => (b == null ? "—" : `${(b / 1e6).toFixed(1)} MB`);

/** Database health from the data service (F4, paper P17): PostgreSQL and MongoDB. */
function DatabaseCard({ db }: { db: any }) {
  if (!db) return <Card className="mt-4 p-5"><p className="text-[15px] text-muted">Database health is not available: the data service did not answer.</p></Card>;
  const pg = typeof db.postgres === "object" ? db.postgres : null;
  const mg = typeof db.mongo === "object" ? db.mongo : null;
  const facts: [string, string][] = pg || mg ? [
    ["PostgreSQL connections", String(pg?.connections ?? "—")], ["PostgreSQL size", mb(pg?.size_bytes)], ["Tables", String(pg?.tables ?? "—")],
    ["Slow queries", String(pg?.slow_queries?.length ?? 0)], ["MongoDB storage", mb(mg?.storage_bytes)],
    ["Collections", String(mg?.collections ?? "—")], ["Documents", (mg?.objects ?? 0).toLocaleString("en-US")],
  ] : [["Engine", String(db.engine ?? "—")], ["Homes", String(db.houses ?? "—")]];
  return (
    <Card className="mt-4">
      <CardHeader title="Databases" subtitle={pg || mg ? "Reported by the data service (F4)" : "F4 stub"} />
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 px-5 pb-5 sm:grid-cols-4">
        {facts.map(([k, v]) => <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="text-xl font-semibold tabular-nums text-ink">{v}</dd></div>)}
      </dl>
    </Card>
  );
}

export default function SystemHealthPage() {
  const { data: h, error } = useSystemHealth();
  if (error) return <ErrorState error={error} />;
  if (!h) return <Skeleton className="h-96" />;
  const names: Record<string, string> = { redis: "Redis (cache, live)", f2: "F2 Device manager", f3: "F3 Alert monitor", f4: "F4 Data management" };
  return (
    <Page>
      <PageHeader title="System health" subtitle={`Dashboard ${h.version} · ${h.liveConnections} live connections · ${h.redisMode} event bus`} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Object.entries(h.deps as Record<string, string>).map(([k, v]) => (
          <Card key={k} className="p-5">
            <p className="text-sm text-muted">{names[k] ?? k}</p>
            <p className="mt-2 flex items-center gap-2 text-xl font-semibold text-ink"><Shape shape={v === "up" ? "circle" : "octagon"} color={v === "up" ? "var(--green)" : "var(--red)"} size={14} />{v === "up" ? "Up" : "Down"}</p>
            {k !== "redis" && <p className="mt-1 text-sm text-muted">Breaker {h.breakers[k]} · <span className="font-mono">{h.neighbors[k]}</span></p>}
          </Card>
        ))}
      </div>
      <DatabaseCard db={h.database} />
      <Card className="mt-4">
        <CardHeader title="Audit log" subtitle="Logins, exports, configuration changes and refused attempts" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[15px]">
            <thead className="border-b border-hairline bg-surface-2 text-sm text-muted"><tr><th className="px-5 py-2.5 font-medium">Time</th><th className="px-5 py-2.5 font-medium">User</th><th className="px-5 py-2.5 font-medium">Action</th><th className="px-5 py-2.5 font-medium">Target</th><th className="px-5 py-2.5 font-medium">Detail</th></tr></thead>
            <tbody>{h.audit.map((a: any, i: number) => (
              <tr key={i} className="border-b border-hairline last:border-0"><td className="px-5 py-2.5 text-body">{fmtTime(a.ts)}</td><td className="px-5 py-2.5 font-mono text-sm">{a.userId ?? "—"}</td><td className="px-5 py-2.5 text-ink">{labelOf(a.action.replace(".", " "))}</td><td className="px-5 py-2.5 font-mono text-sm">{a.target ?? ""}</td><td className="px-5 py-2.5 text-sm text-muted">{a.detail ?? ""}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
