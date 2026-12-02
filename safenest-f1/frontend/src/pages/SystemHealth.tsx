// System health (F1.16, staff): dependency health (A9), circuit breakers, database, live connections, audit log.
import { useSystemHealth } from "@/hooks/api";
import { Card, CardHeader, PageHeader, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";
import { fmtTime, labelOf } from "@/lib/status";
import { ErrorState } from "@/pages/Forbidden";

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
