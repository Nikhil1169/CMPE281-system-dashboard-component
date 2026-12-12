// ADDITION (not in the paper): the page a remote party opens from an SMS or e-mail link.
// One alert only, no login; the link expires after 24 hours. A family member's shared link is read-only; the care
// center's link from the alert monitor's escalation (F3, Table 13 "link") may also acknowledge the alert.
import { useParams } from "react-router-dom";
import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { motion } from "motion/react";
import { Check, Phone } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import type { Severity } from "@/api/types";
import { Logo } from "@/components/layout/AppShell";
import { SeverityBadge } from "@/components/status/StatusShape";
import { Button, Card, Empty, Skeleton } from "@/components/ui";
import { ALERT_STATUS_WORD, fmtTime, labelOf, timeAgo } from "@/lib/status";

interface LinkAlert { alertId: string; type: string; severity: Severity; status: string; time: string; room: string; houseName: string; city: string; clipUrl: string | null; clipLabel?: string | null; clipCredit?: string | null; callFirst: { name: string; phone: string } | null; expiresAt: number | null; readOnly: boolean; source: "family" | "care-center"; canAcknowledge: boolean }

export default function AlertLinkPage() {
  const { token } = useParams();
  const qc = useQueryClient();
  const { data: a, error, isLoading } = useQuery({ queryKey: ["link", token], queryFn: () => ApiClient.get<LinkAlert>(`/alert-link/${token}`), retry: false });
  const [busy, setBusy] = React.useState(false);
  const acknowledge = async () => {
    setBusy(true);
    try {
      await ApiClient.post(`/alert-link/${token}/acknowledge`);
      toast.success("Acknowledged. The family sees that the care center has it.");
      qc.invalidateQueries({ queryKey: ["link", token] });
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not acknowledge"); }
    finally { setBusy(false); }
  };
  return (
    <div className="min-h-full px-4 py-8">
      <div className="mx-auto max-w-lg space-y-5">
        <Logo />
        {isLoading && <Skeleton className="h-72" />}
        {error && <Empty title={(error as any).status === 410 ? "This link has expired" : "This link is not valid"}>{(error as Error).message}</Empty>}
        {a && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
            <Card className="p-6">
              <SeverityBadge severity={a.severity} />
              <h1 className="mt-3 text-[28px] font-semibold tracking-tight text-ink">{labelOf(a.type)}</h1>
              <p className="mt-1 text-[17px] text-body">{a.houseName}, {a.city} · {a.room}</p>
              <p className="text-muted">{fmtTime(a.time)} ({timeAgo(a.time)}) · {ALERT_STATUS_WORD[a.status] ?? a.status}</p>
              {a.clipUrl && <div className="mt-5">
                {a.clipLabel && <p className="mb-2 text-sm font-medium text-ink">{a.clipLabel}</p>}
                <audio controls src={a.clipUrl} className="w-full" preload="none" aria-label={a.clipLabel ?? "Audio clip"} />
                {a.clipCredit && <p className="mt-1 text-xs text-muted">{a.clipCredit}</p>}
              </div>}
              {a.source === "care-center" && <p className="mt-4 rounded-lg bg-surface-2 px-4 py-3 text-[15px] text-body">Nobody in the family acknowledged this alert, so it was escalated to the care center.</p>}
              {a.canAcknowledge && (
                <Button size="lg" className="mt-6 w-full" onClick={acknowledge} disabled={busy}><Check size={18} />{busy ? "Acknowledging…" : "Acknowledge"}</Button>
              )}
              {a.callFirst && (
                <Button asChild size="lg" variant={a.canAcknowledge ? "secondary" : "primary"} className="mt-3 w-full"><a href={`tel:${a.callFirst.phone.replace(/\s/g, "")}`}><Phone size={18} />Call {a.callFirst.name}</a></Button>
              )}
              <p className="mt-4 text-sm text-muted">You can only see this one alert{a.canAcknowledge ? " and acknowledge it" : ""}.{a.expiresAt ? ` The link stops working ${new Date(a.expiresAt * 1000).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}.` : ""}</p>
            </Card>
          </motion.div>
        )}
      </div>
    </div>
  );
}
