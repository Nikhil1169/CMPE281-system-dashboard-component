// Room monitoring profile (F1.6, Template 5, Decision Table 2): audio on/off and sensitivity, camera on/off
// (never in a bathroom or bedroom: the switch is not shown), schedule. Apply shows Pending until the
// device confirms with a device.state event.
import * as React from "react";
import { Link, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import { ArrowLeft, CheckCircle2, Loader2, Lock, Mic, Video } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import { useHouse, useRoomProfile } from "@/hooks/api";
import { Button, Card, CardHeader, Input, Notice, PageHeader, Skeleton, Switch } from "@/components/ui";
import { Page } from "@/components/motion";
import { cn, labelOf } from "@/lib/status";
import { ErrorState } from "@/pages/Forbidden";

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

export default function RoomProfilePage() {
  const { houseId, roomId } = useParams();
  const qc = useQueryClient();
  const { data: p, error, isLoading } = useRoomProfile(houseId, roomId);
  const { data: house } = useHouse(houseId);
  const [audio, setAudio] = React.useState(false);
  const [sens, setSens] = React.useState(3);
  const [camera, setCamera] = React.useState(false);
  const [days, setDays] = React.useState<string[]>(DAYS);
  const [from, setFrom] = React.useState("00:00");
  const [to, setTo] = React.useState("23:59");
  const [busy, setBusy] = React.useState(false);
  const [err, setErr] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (!p) return;
    setAudio(p.audio.enabled); setSens(p.audio.sensitivity); setCamera(p.camera.enabled);
    const s = p.schedule?.[0]; if (s) { setDays(s.days); setFrom(s.from); setTo(s.to); }
  }, [p?.version]); // eslint-disable-line

  if (error) return <ErrorState error={error} />;
  if (isLoading || !p) return <Skeleton className="h-96" />;
  const audioSub = p.activeServices.includes("audio");
  const videoSub = p.activeServices.includes("video");
  const dirty = audio !== p.audio.enabled || sens !== p.audio.sensitivity || camera !== p.camera.enabled || JSON.stringify(days) !== JSON.stringify(p.schedule?.[0]?.days ?? DAYS) || from !== (p.schedule?.[0]?.from ?? "00:00") || to !== (p.schedule?.[0]?.to ?? "23:59");

  const apply = async () => {
    setBusy(true); setErr(null);
    try {
      await ApiClient.put(`/houses/${houseId}/rooms/${roomId}/monitoring`, { audio: { enabled: audio, sensitivity: sens }, camera: { enabled: camera }, schedule: [{ days, from, to }], version: p.version });
      toast.success("Profile sent to the devices", { description: "It shows Pending until they confirm." });
      qc.invalidateQueries({ queryKey: ["profile", houseId, roomId] });
      qc.invalidateQueries({ queryKey: ["floorplan", houseId] });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setErr("Someone else changed this room. We loaded the latest settings; please make your change again.");
        qc.invalidateQueries({ queryKey: ["profile", houseId, roomId] });
      } else setErr(e instanceof ApiError ? e.message : "Could not save");
    } finally { setBusy(false); }
  };

  return (
    <Page>
      <PageHeader title={`${p.name} monitoring`} subtitle={<>{house?.name} · {labelOf(p.type)} · version {p.version}</>}
        actions={<Button asChild variant="secondary"><Link to={`/houses/${houseId}/floor`}><ArrowLeft size={16} />Floor map</Link></Button>} />
      <div className="grid max-w-4xl gap-4">
        <Card>
          <CardHeader title="Apply state" subtitle="Devices confirm a new profile within a few seconds." action={<ApplyState state={p.applyState} />} />
          <div className="h-3" />
        </Card>
        <Card>
          <CardHeader title={<span className="inline-flex items-center gap-2"><Mic size={18} />Audio</span>} subtitle="Listens for falls, glass breaking, calls for help and coughing." />
          <div className="space-y-5 px-5 pb-5">
            <Row label="Listen in this room" hint={audioSub ? undefined : <>The audio service is not active. <Link className="text-accent underline" to={`/settings?house=${houseId}&tab=subscriptions`}>Subscribe</Link></>}>
              <Switch label="Audio" checked={audio && audioSub} onCheckedChange={setAudio} disabled={!audioSub} />
            </Row>
            <Row label="Sensitivity" hint="1 hears only loud events. 5 hears quiet ones too.">
              <div className="flex items-center gap-3">
                <input type="range" min={1} max={5} step={1} value={sens} onChange={(e) => setSens(Number(e.target.value))} disabled={!audio} aria-label="Sensitivity" className="w-48 accent-[var(--accent)]" />
                <span className="w-6 text-center font-semibold tabular-nums text-ink">{sens}</span>
              </div>
            </Row>
          </div>
        </Card>
        <Card>
          <CardHeader title={<span className="inline-flex items-center gap-2"><Video size={18} />Camera</span>} subtitle="Short clips are kept only when an alert happens." />
          <div className="px-5 pb-5">
            {p.camera.locked ? (
              <div className="flex items-start gap-3 rounded-lg bg-surface-2 p-4"><Lock size={18} className="mt-0.5 text-muted" />
                <div><p className="font-medium text-ink">Camera locked off</p><p className="text-sm text-muted">Cameras are never allowed in a {p.type}. This protects the privacy of the people who live here.</p></div></div>
            ) : (
              <Row label="Camera in this room" hint={videoSub ? undefined : <>The video service is not active. <Link className="text-accent underline" to={`/settings?house=${houseId}&tab=subscriptions`}>Subscribe</Link></>}>
                <Switch label="Camera" checked={camera && videoSub} onCheckedChange={setCamera} disabled={!videoSub} />
              </Row>
            )}
          </div>
        </Card>
        <Card>
          <CardHeader title="Schedule" subtitle="When monitoring is active." />
          <div className="space-y-4 px-5 pb-5">
            <div role="group" aria-label="Days" className="flex flex-wrap gap-2">
              {DAYS.map((d) => {
                const on = days.includes(d);
                return <button key={d} type="button" aria-pressed={on} onClick={() => setDays(on ? days.filter((x) => x !== d) : DAYS.filter((x) => x === d || days.includes(x)))}
                  className={cn("h-11 w-14 rounded-lg border text-[15px] font-medium transition active:scale-95 cursor-pointer", on ? "border-accent bg-accent-soft text-accent-deep" : "border-hairline-strong text-muted hover:text-ink")}>{labelOf(d)}</button>;
              })}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="text-sm text-ink" htmlFor="from">From</label><Input id="from" type="time" value={from} onChange={(e) => setFrom(e.target.value)} className="w-36" />
              <label className="text-sm text-ink" htmlFor="to">to</label><Input id="to" type="time" value={to} onChange={(e) => setTo(e.target.value)} className="w-36" />
            </div>
          </div>
        </Card>
        {err && <Notice tone="error">{err}</Notice>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" disabled={!dirty} onClick={() => { setAudio(p.audio.enabled); setSens(p.audio.sensitivity); setCamera(p.camera.enabled); }}>Undo changes</Button>
          <Button onClick={apply} disabled={busy || !dirty}>{busy ? "Applying…" : "Apply"}</Button>
        </div>
      </div>
    </Page>
  );
}

function Row({ label, hint, children }: { label: string; hint?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <div><p className="text-[15px] font-medium text-ink">{label}</p>{hint && <p className="text-sm text-muted">{hint}</p>}</div>
      {children}
    </div>
  );
}

function ApplyState({ state }: { state: "pending" | "applied" }) {
  return (
    <AnimatePresence mode="wait">
      <motion.span key={state} initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.9 }}
        className={cn("inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium", state === "pending" ? "bg-st-yellow-soft text-st-yellow-ink" : "bg-st-green-soft text-st-green-ink")}>
        {state === "pending" ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
        {state === "pending" ? "Pending" : "Applied"}
      </motion.span>
    </AnimatePresence>
  );
}
