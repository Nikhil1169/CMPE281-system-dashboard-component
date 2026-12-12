// Alert detail (F1.10): read the alert, play the clip or see the snapshot (signed link, 5 minutes),
// acknowledge / resolve / false alarm per Decision Table 3, and jump to the room on the floor map.
import * as React from "react";
import { Link, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { toast } from "sonner";
import { ArrowLeft, Ban, Check, CheckCheck, Copy, LayoutGrid, Share2 } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import { alertAction, useAlert, useMe } from "@/hooks/api";
import type { F3AlertFields } from "@/api/f3";
import { AlertEvidence, AlertResponse } from "@/pages/f3/AlertInsights";
import { ALERT_STATUS_WORD, fmtTime, labelOf, timeAgo } from "@/lib/status";
import { Button, Card, CardHeader, Input, PageHeader, Skeleton } from "@/components/ui";
import { copyText } from "@/lib/clipboard";
import { SeverityBadge } from "@/components/status/StatusShape";
import { Page } from "@/components/motion";
import { ErrorState } from "@/pages/Forbidden";

type F3Alert = F3AlertFields & { alertId: string; status: string; confidence?: number };

export default function AlertDetailPage() {
  const { alertId } = useParams();
  const qc = useQueryClient();
  const { data: a, error, isLoading } = useAlert(alertId);
  const { data: me } = useMe();
  const [link, setLink] = React.useState<string | null>(null);
  if (error) return <ErrorState error={error} />;
  if (isLoading || !a) return <Skeleton className="h-96" />;
  const act = async (action: "acknowledge" | "resolve" | "false_alarm") => {
    try {
      await alertAction(a.alertId, action);
      toast.success(action === "false_alarm" ? "Marked as false alarm" : action === "acknowledge" ? "Acknowledged" : "Resolved");
      qc.invalidateQueries({ queryKey: ["alert", alertId] });
      qc.invalidateQueries({ queryKey: ["alerts"] });
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not update"); }
  };
  return (
    <Page>
      <PageHeader title={<span className="inline-flex flex-wrap items-center gap-3">{labelOf(a.type)} <SeverityBadge severity={a.severity} /></span>}
        subtitle={<>{a.houseName} · {a.room} · {fmtTime(a.time)} ({timeAgo(a.time)})</>}
        actions={<Button asChild variant="secondary"><Link to="/alerts"><ArrowLeft size={16} />All alerts</Link></Button>} />
      <div className="grid items-start gap-4 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-4">
        <Card>
          <CardHeader title="What happened" subtitle={`Alert ${a.alertId} · detected with ${Math.round((a.confidence ?? 0) * 100)}% confidence`} />
          <div className="space-y-4 px-5 pb-5">
            <dl className="grid grid-cols-2 gap-3 text-[15px]">
              <div><dt className="text-sm text-muted">Status</dt><dd className="font-medium text-ink">{ALERT_STATUS_WORD[a.status]}</dd></div>
              <div><dt className="text-sm text-muted">Home</dt><dd className="font-medium text-ink">{a.houseName} ({a.houseId})</dd></div>
              <div><dt className="text-sm text-muted">Room</dt><dd className="font-medium text-ink">{a.room}</dd></div>
              <div><dt className="text-sm text-muted">Address</dt><dd className="font-medium text-ink">{a.address}</dd></div>
            </dl>
            {a.clipUrl && <div><p className="text-sm text-muted">Audio clip</p>
              {a.clipLabel && <p className="mb-2 font-medium text-ink" data-testid="clip-label">{a.clipLabel}</p>}
              <audio controls src={a.clipUrl} className="w-full" preload="none" aria-label={a.clipLabel ?? "Audio clip"}>Your browser cannot play this clip.</audio>
              <p className="mt-1 text-xs text-muted">The link is valid for 5 minutes. Reload the page for a new one.</p>
              {a.clipCredit && <p className="mt-1 text-xs text-muted">{a.clipCredit}</p>}</div>}
            {a.snapshotUrl && <div><p className="mb-2 text-sm font-medium text-ink">Snapshot</p><img src={a.snapshotUrl} alt={`Camera snapshot for ${labelOf(a.type)} in ${a.room}`} className="w-full rounded-lg border border-hairline" /></div>}
            <div className="flex flex-wrap gap-2 pt-2">
              {a.allowed?.acknowledge && <Button size="lg" onClick={() => act("acknowledge")}><Check size={18} />Acknowledge</Button>}
              {a.allowed?.resolve && <Button size="lg" variant={a.allowed.acknowledge ? "secondary" : "primary"} onClick={() => act("resolve")}><CheckCheck size={18} />Resolve</Button>}
              {a.allowed?.false_alarm && <Button size="lg" variant="ghost" onClick={() => act("false_alarm")}><Ban size={18} />Mark false alarm</Button>}
              <Button size="lg" variant="secondary" asChild><Link to={`/houses/${a.houseId}/floor`}><LayoutGrid size={18} />Show on floor map</Link></Button>
              {a.allowed && (a.allowed.acknowledge || a.allowed.resolve || a.status === "resolved" || a.status === "false_alarm") && (
                <Button size="lg" variant="ghost" onClick={async () => {
                  try {
                    const r = await ApiClient.post<{ url: string }>(`/alerts/${a.alertId}/link`);
                    const url = location.origin + r.url;
                    setLink(url);
                    if (await copyText(url)) toast.success("Read-only link copied", { description: "Valid for 24 hours. Shows only this alert." });
                    else toast.success("Read-only link ready", { description: "Copy it from the field below the buttons." });
                  } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not create a link"); }
                }}><Share2 size={18} />Share read-only link</Button>
              )}
            </div>
            {link && (
              <div>
                <label htmlFor="share-link" className="mb-1.5 block text-sm font-medium text-ink">Read-only link</label>
                <div className="flex gap-2">
                  <Input id="share-link" readOnly value={link} className="font-mono text-sm" onFocus={(e) => e.currentTarget.select()} />
                  <Button variant="secondary" aria-label="Copy the read-only link" onClick={async () => {
                    if (await copyText(link)) toast.success("Read-only link copied");
                    else toast.error("Copy was blocked. Select the link and press Ctrl+C or Cmd+C.");
                  }}><Copy size={16} />Copy</Button>
                </div>
                <p className="mt-1 text-sm text-muted">Valid for 24 hours. Shows only this alert, with no login.</p>
              </div>
            )}
            {!a.allowed?.acknowledge && !a.allowed?.resolve && !a.allowed?.false_alarm && <p className="text-sm text-muted">No actions are open for your role on this alert.</p>}
          </div>
        </Card>
        <AlertEvidence a={a as F3Alert} />
        </div>
        <div className="space-y-4">
        <AlertResponse a={a as F3Alert} staff={me?.role === "staff"} />
        <Card>
          <CardHeader title="Timeline" />
          <ol className="relative mx-5 mb-5 border-l border-hairline-strong pl-5">
            {(a.timeline ?? []).map((t, i) => (
              <motion.li key={i} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.06 }} className="mb-4 last:mb-0">
                <span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full bg-ink" />
                <p className="font-medium text-ink">{labelOf(t.event)}</p><p className="text-sm text-muted">{fmtTime(t.ts)} · by {t.by}</p>
              </motion.li>
            ))}
          </ol>
        </Card>
        </div>
      </div>
    </Page>
  );
}
