// Alert monitor (F3) parts of the alert detail page: what was heard and why the AI decided (L2), the escalation
// countdown, staff escalation by hand (L4) and the notification log (L9).
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowUpRight, Megaphone } from "lucide-react";
import { ApiError } from "@/api/ApiClient";
import { f3, type F3AlertFields, useNotifications } from "@/api/f3";
import { Button, Card, CardHeader, Field, Notice, Select } from "@/components/ui";
import { fmtTime, labelOf } from "@/lib/status";

const pct = (v?: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`);
const UNACKED = ["new", "notified", "escalated"];

export function AlertEvidence({ a }: { a: F3AlertFields & { confidence?: number; status: string } }) {
  const ev = a.event;
  const conf = a.confidence ?? 0;
  return (
    <Card>
      <CardHeader title="What the alert monitor heard" subtitle={ev ? `Sound event ${ev.eventId} from device ${ev.deviceId}` : "Raised by the alert monitor itself (no sound event)"} />
      <div className="space-y-5 px-5 pb-5">
        {ev && (
          <figure>
            <blockquote className="text-[17px] leading-relaxed text-ink">“{ev.description}”</blockquote>
            <figcaption className="mt-1 text-sm text-muted tabular-nums">{ev.levelDb} dB · {ev.durationSec} s · {fmtTime(ev.ts)}</figcaption>
          </figure>
        )}
        {(a.count ?? 1) > 1 && <p className="text-[15px] text-body">Merged <strong className="text-ink tabular-nums">{a.count}</strong> events of the same kind within 10 minutes into this alert.</p>}
        <div>
          <div className="flex items-baseline justify-between text-sm"><span className="font-medium text-ink">Confidence</span><span className="tabular-nums text-body">{pct(conf)}</span></div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-surface-3" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(conf * 100)} aria-label="Confidence">
            <div className="h-full rounded-full bg-ink/70 origin-left transition-transform duration-500" style={{ transform: `scaleX(${conf})` }} />
          </div>
        </div>
        <div className="rounded-lg bg-surface-2 p-4">
          <p className="text-sm font-medium text-ink">Why the AI decided this</p>
          <p className="mt-1 text-[15px] text-body">{a.reason || "No explanation was recorded."}</p>
          {a.modelVersion && (
            <p className="mt-2 text-sm text-muted">Model <span className="font-mono text-[13px]">{a.modelVersion}</span> · prompt {a.promptVersion} · {a.latencyMs ?? "—"} ms</p>
          )}
          <p className="mt-2 text-xs text-muted">The model's confidence is not calibrated. The home's alert rules decide what becomes an alert.</p>
        </div>
        {ev?.status === "unclassified" && (
          <Notice tone="warn">The AI could not classify this sound. Because it was loud, the alert monitor raised a warning anyway.</Notice>
        )}
      </div>
    </Card>
  );
}

function Countdown({ seconds, next }: { seconds: number; next?: string | null }) {
  const [left, setLeft] = React.useState(seconds);
  React.useEffect(() => {
    setLeft(seconds);
    const t = setInterval(() => setLeft((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(t);
  }, [seconds]);
  return (
    <Notice tone="warn">
      <span role="timer" aria-live="off">Nobody has acknowledged this alert. {next ? <><strong>{next}</strong> is told</> : "The next contact is told"} in <strong className="whitespace-nowrap tabular-nums">{left} s</strong>.</span>
    </Notice>
  );
}

const TARGETS = [
  { value: "family", label: "Next family contact" },
  { value: "careCenter", label: "Care center" },
  { value: "emergency", label: "Care center and emergency services" },
];

export function AlertResponse({ a, staff }: { a: F3AlertFields & { alertId: string; status: string }; staff: boolean }) {
  const qc = useQueryClient();
  const { data: notes } = useNotifications(a.alertId, staff);
  const [target, setTarget] = React.useState("family");
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const canEscalate = staff && ["new", "notified", "acknowledged"].includes(a.status);
  const escalate = async () => {
    setBusy(true);
    try {
      await f3.escalate(a.alertId, target, note);
      toast.success(`Escalated to ${TARGETS.find((t) => t.value === target)?.label.toLowerCase()}`);
      setNote("");
      qc.invalidateQueries({ queryKey: ["alert", a.alertId] });
      qc.invalidateQueries({ queryKey: ["notifications", a.alertId] });
    } catch (e) { toast.error(e instanceof ApiError ? e.message.replace(/^F3 alert monitor: /, "") : "Could not escalate"); }
    finally { setBusy(false); }
  };
  const countdown = a.escalateRemainingSec != null && UNACKED.includes(a.status);
  if (!countdown && !staff) return null;
  return (
    <Card>
      <CardHeader title="Response" subtitle={staff ? "Who has been told, and escalation by hand" : undefined} />
      <div className="space-y-4 px-5 pb-5">
        {countdown && <Countdown seconds={a.escalateRemainingSec!} next={a.nextContact} />}
        {canEscalate && (
          <div className="space-y-3">
            <Field label="Escalate to" htmlFor="esc-target">
              <Select id="esc-target" className="w-full" value={target} onChange={(e) => setTarget(e.target.value)}>
                {TARGETS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
              </Select>
            </Field>
            <Field label="Note (optional)" htmlFor="esc-note">
              <input id="esc-note" value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} placeholder="For example: no answer from Maria"
                className="h-11 w-full rounded-lg border border-hairline-strong bg-surface px-3 text-base text-ink outline-none focus:border-accent focus:ring-3 focus:ring-accent/15" />
            </Field>
            <Button variant="secondary" onClick={escalate} disabled={busy}><Megaphone size={18} />{busy ? "Escalating…" : "Escalate now"}</Button>
          </div>
        )}
        {staff && (
          <div>
            <h3 className="mb-2 text-[15px] font-semibold text-ink">Notifications</h3>
            {!notes?.length ? <p className="text-sm text-muted">No one has been notified yet.</p> : (
              <ol className="divide-y divide-hairline">
                {notes.map((n) => (
                  <li key={n.id} className="py-2.5">
                    <p className="text-[15px] text-ink"><span className="font-medium">{n.channel.toUpperCase()}</span> to {n.contact}{n.priority ? <span className="text-muted"> · contact {n.priority}</span> : null}
                      <span className={n.status === "failed" ? " ml-2 font-medium text-st-red-ink" : " ml-2 text-muted"}>{labelOf(n.status)}</span></p>
                    <p className="text-sm text-muted">{fmtTime(n.sentAt)}{n.detail ? ` · ${n.detail}` : ""}</p>
                    {n.link && <a href={n.link} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-sm text-accent underline-offset-4 hover:underline">Care-center link (this alert only)<ArrowUpRight size={14} /></a>}
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
