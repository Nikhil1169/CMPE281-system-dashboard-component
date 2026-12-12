// ADDITION (not in the paper): the page a remote party opens from an SMS or e-mail link.
// Read-only, one alert only, no login; the link expires after 24 hours.
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Phone } from "lucide-react";
import { ApiClient } from "@/api/ApiClient";
import type { Severity } from "@/api/types";
import { Logo } from "@/components/layout/AppShell";
import { SeverityBadge } from "@/components/status/StatusShape";
import { Button, Card, Empty, Skeleton } from "@/components/ui";
import { ALERT_STATUS_WORD, fmtTime, labelOf, timeAgo } from "@/lib/status";

interface LinkAlert { alertId: string; type: string; severity: Severity; status: string; time: string; room: string; houseName: string; city: string; clipUrl: string | null; clipLabel?: string | null; clipCredit?: string | null; callFirst: { name: string; phone: string } | null; expiresAt: number }

export default function AlertLinkPage() {
  const { token } = useParams();
  const { data: a, error, isLoading } = useQuery({ queryKey: ["link", token], queryFn: () => ApiClient.get<LinkAlert>(`/alert-link/${token}`), retry: false });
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
                {a.clipLabel && <p className="mb-2 font-medium text-ink" data-testid="clip-label">{a.clipLabel}</p>}
                <audio controls src={a.clipUrl} className="w-full" preload="none" aria-label={a.clipLabel ?? "Audio clip"} />
                {a.clipCredit && <p className="mt-1 text-xs text-muted">{a.clipCredit}</p>}
              </div>}
              {a.callFirst && (
                <Button asChild size="lg" className="mt-6 w-full"><a href={`tel:${a.callFirst.phone.replace(/\s/g, "")}`}><Phone size={18} />Call {a.callFirst.name}</a></Button>
              )}
              <p className="mt-4 text-sm text-muted">You can only see this one alert. The link stops working {new Date(a.expiresAt * 1000).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}.</p>
            </Card>
          </motion.div>
        )}
      </div>
    </div>
  );
}
