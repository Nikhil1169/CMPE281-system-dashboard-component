// Simulator (staff): stands in for the home gateway of the Lopez home (H-1042). It sends the alert monitor (F3) what
// an on-device audio front end would report, a short description of the sound, and shows what F3 decided.
import * as React from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Send, WifiOff } from "lucide-react";
import { ApiError } from "@/api/ApiClient";
import { f3, type SimResult, useMonitorStatus } from "@/api/f3";
import { useDevices } from "@/hooks/api";
import { Button, Card, CardHeader, Field, Notice, PageHeader, Select, Switch } from "@/components/ui";
import { Page } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";
import { fmtTime, labelOf } from "@/lib/status";

const HOUSE = "H-1042";
const SCENARIOS: { id: string; title: string; what: string }[] = [
  { id: "glass", title: "Glass breaks", what: "Kitchen, 92 dB. An emergency: the family is told at once." },
  { id: "fall", title: "A fall", what: "Bathroom. Nobody answers, so it escalates to the next contact and the care center." },
  { id: "duplicate", title: "Same event twice", what: "A gateway retry. The second copy has no effect." },
  { id: "coughs", title: "Ten coughs", what: "Merged into one alert that counts them." },
  { id: "cough_night", title: "Cough at 2 AM", what: "Inside quiet hours, if the home has them on: not sent." },
  { id: "ambiguous", title: "Furniture and laughing", what: "Ordinary sound. The AI says why it is not an alert." },
  { id: "fail_loud", title: "Loud bang, AI down", what: "The classifier fails, but a loud sound still raises a warning." },
];

function Outcome({ r }: { r: SimResult }) {
  if (r.first && r.second) return <p className="text-[15px] text-body">Sent event <span className="font-mono text-[13px]">{r.eventId}</span> twice. The second was recognised as a repeat ({String(r.second.duplicate)}), so there is still one alert, counting <strong className="text-ink">{r.alertCount}</strong>.</p>;
  if (r.count != null && r.label) return <p className="text-[15px] text-body">Ten cough events became one alert that counts <strong className="text-ink tabular-nums">{r.count}</strong>.</p>;
  if ("alert" in r) return <p className="text-[15px] text-body">{r.alert ? `Device warning raised: ${r.alert.reason ?? r.alert.alertId}` : r.message}</p>;
  return (
    <div className="space-y-1 text-[15px] text-body">
      <p>The AI heard <strong className="text-ink">{r.label ? labelOf(r.label) : "nothing it could classify"}</strong>
        {r.confidence != null && <> with {Math.round(r.confidence * 100)}% confidence</>}{r.latencyMs != null && <> in {r.latencyMs} ms</>}{r.modelVersion && <> ({r.modelVersion})</>}.</p>
      {r.reason && <p className="text-muted">“{r.reason}”</p>}
      <p className="font-medium text-ink">{r.alertId ? <>Alert {r.alertId} raised.</> : "No alert: ignored or held back by the home's rules."}</p>
    </div>
  );
}

export default function SimulatorPage() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: st, error } = useMonitorStatus();
  const { data: devs } = useDevices(HOUSE);
  const mics = (devs?.items ?? []).filter((d) => d.type === "microphone");
  const [follow, setFollow] = React.useState(false);
  const [running, setRunning] = React.useState("");
  const [result, setResult] = React.useState<SimResult | null>(null);
  const [text, setText] = React.useState("someone is dragging furniture and laughing");
  const [level, setLevel] = React.useState(70);
  const [device, setDevice] = React.useState("");
  const [missed, setMissed] = React.useState("");
  const resultRef = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    if (!result) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    resultRef.current?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, [result]);
  React.useEffect(() => { if (!device && mics[0]) setDevice(mics[0].deviceId); }, [mics, device]);
  React.useEffect(() => { if (!missed && devs?.items[0]) setMissed(devs.items[0].deviceId); }, [devs, missed]);

  const run = async (id: string, fn: () => Promise<SimResult>) => {
    setRunning(id); setResult(null);
    try {
      const r = await fn();
      setResult(r);
      const alertId = r.alertId ?? r.created?.[0]?.alertId ?? r.alert?.alertId;
      if (follow && alertId) nav(`/alerts/${alertId}`);
    } catch (e) { toast.error(e instanceof ApiError ? e.message.replace(/^F3 alert monitor: /, "") : "The alert monitor did not answer"); }
    finally { setRunning(""); qc.invalidateQueries({ queryKey: ["monitor-status"] }); }
  };
  const outage = async (on: boolean) => {
    try { await f3.outage(on); toast.success(on ? "AI outage simulated: events come back unclassified" : "AI back to normal"); }
    catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not switch"); }
    qc.invalidateQueries({ queryKey: ["monitor-status"] });
  };
  const aiUp = st ? st.health.ollama && !st.health.aiOutage : false;

  return (
    <Page>
      <PageHeader title="Simulator" subtitle="Acts as the home gateway of the Lopez home (H-1042). It sends the alert monitor a description of each sound, the way an on-device audio front end would."
        actions={<label className="flex items-center gap-3 text-[15px] text-body"><Switch label="Open the alert after sending" checked={follow} onCheckedChange={setFollow} />Open the alert after sending</label>} />
      {!!error && <Notice tone="error">{error instanceof ApiError ? error.message : "The alert monitor is not reachable."}</Notice>}
      <div className="grid gap-4 xl:grid-cols-[1.5fr_1fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader title="Scenarios" subtitle="Each one sends real events through the alert monitor's pipeline." />
            <ul className="grid gap-px overflow-hidden border-t border-hairline bg-hairline sm:grid-cols-2">
              {SCENARIOS.map((s, i) => (
                <li key={s.id} className={i === SCENARIOS.length - 1 && SCENARIOS.length % 2 ? "bg-surface sm:col-span-2" : "bg-surface"}>
                  <button type="button" disabled={!!running} onClick={() => run(s.id, () => f3.scenario(s.id))}
                    className="flex h-full min-h-[88px] w-full flex-col items-start gap-1 px-5 py-4 text-left transition-colors hover:bg-surface-2 disabled:cursor-wait disabled:opacity-60 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent">
                    <span className="text-[15px] font-semibold text-ink">{running === s.id ? "Sending…" : s.title}</span>
                    <span className="text-sm text-muted">{s.what}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardHeader title="Your own sound" subtitle="Describe a sound; the AI labels it and the home's rules decide." />
            <div className="space-y-3 px-5 pb-5">
              <Field label="What the microphone heard" htmlFor="sim-text">
                <textarea id="sim-text" rows={2} value={text} onChange={(e) => setText(e.target.value)} maxLength={300}
                  className="w-full rounded-lg border border-hairline-strong bg-surface px-3 py-2.5 text-base text-ink outline-none focus:border-accent focus:ring-3 focus:ring-accent/15" />
              </Field>
              <div className="flex flex-wrap items-end gap-3">
                <Field label="Microphone" htmlFor="sim-dev">
                  <Select id="sim-dev" value={device} onChange={(e) => setDevice(e.target.value)} className="w-72 max-w-full">
                    {mics.map((d) => <option key={d.deviceId} value={d.deviceId}>{d.name} · {d.deviceId}</option>)}
                  </Select>
                </Field>
                <Field label="Loudness (dB)" htmlFor="sim-db">
                  <input id="sim-db" type="number" min={0} max={140} value={level} onChange={(e) => setLevel(Number(e.target.value))}
                    className="h-11 w-28 rounded-lg border border-hairline-strong bg-surface px-3 text-base tabular-nums text-ink outline-none focus:border-accent focus:ring-3 focus:ring-accent/15" />
                </Field>
                <Button disabled={!!running || !device || text.trim().length < 3}
                  onClick={() => run("custom", () => f3.custom({ description: text.trim(), deviceId: device, levelDb: level, houseId: HOUSE }))}>
                  <Send size={18} />{running === "custom" ? "Sending…" : "Send"}</Button>
              </div>
            </div>
          </Card>
          <div ref={resultRef} aria-live="polite">
            {result && (
              <Card className="p-5">
                <h2 className="mb-2 text-[15px] font-semibold text-ink">What the alert monitor did</h2>
                <Outcome r={result} />
              </Card>
            )}
          </div>
        </div>
        <div className="space-y-4">
          <Card>
            <CardHeader title="AI service" />
            <div className="space-y-4 px-5 pb-5">
              <p className="inline-flex items-center gap-2 text-[15px] font-medium text-ink">
                <Shape shape={aiUp ? "circle" : "octagon"} color={aiUp ? "var(--green)" : "var(--red)"} size={12} />{st ? (aiUp ? "Classifying" : "Not classifying") : "—"}
              </p>
              <dl className="grid grid-cols-2 gap-3 text-[15px]">
                <div><dt className="text-sm text-muted">Classifier</dt><dd className="text-ink">{st?.features.MODEL_ADAPTER === "mock" ? "Mock (keywords)" : st?.features.MODEL_ADAPTER ?? "—"}</dd></div>
                <div><dt className="text-sm text-muted">Active model</dt><dd className="font-mono text-[13px] text-ink">{st?.health.activeModel ?? "—"}</dd></div>
                <div><dt className="text-sm text-muted">Escalation after</dt><dd className="tabular-nums text-ink">{st ? `${st.features.escalationTimeoutSec} s` : "—"}</dd></div>
                <div><dt className="text-sm text-muted">Cloud deploy</dt><dd className="text-ink">{st?.features.ENABLE_CLOUD_DEPLOY ? "On" : "Built, switched off"}</dd></div>
              </dl>
              <label className="flex items-start gap-3 text-[15px] text-body">
                <Switch label="Simulate an AI outage" checked={!!st?.features.aiOutage} onCheckedChange={outage} />
                <span>Simulate an AI outage<span className="block text-sm text-muted">Events come back unclassified; sounds above 85 dB still raise a warning.</span></span>
              </label>
            </div>
          </Card>
          <Card>
            <CardHeader title="A device stops reporting" subtitle="As the device manager would report it (device.missed)." />
            <div className="flex flex-wrap items-end gap-3 px-5 pb-5">
              <Field label="Device" htmlFor="sim-missed">
                <Select id="sim-missed" value={missed} onChange={(e) => setMissed(e.target.value)} className="w-72 max-w-full">
                  {(devs?.items ?? []).map((d) => <option key={d.deviceId} value={d.deviceId}>{d.name} · {d.deviceId}</option>)}
                </Select>
              </Field>
              <Button variant="secondary" disabled={!!running || !missed} onClick={() => run("missed", () => f3.deviceMissed(missed))}><WifiOff size={18} />Report missed</Button>
            </div>
          </Card>
          <Card>
            <CardHeader title="Alert monitor log" subtitle="Its latest actions, newest first." />
            <ol className="max-h-[360px] divide-y divide-hairline overflow-y-auto px-5 pb-3">
              {(st?.audit ?? []).map((a, i) => (
                <li key={i} className="py-2.5">
                  <p className="text-[15px] text-ink">{labelOf(a.action)} <span className="font-mono text-[13px] text-muted">{a.entityId}</span></p>
                  <p className="text-sm text-muted">{fmtTime(a.ts)} · {a.actor}{a.detail ? ` · ${a.detail}` : ""}</p>
                </li>
              ))}
              {st && !st.audit.length && <li className="py-3 text-sm text-muted">Nothing yet.</li>}
            </ol>
          </Card>
        </div>
      </div>
    </Page>
  );
}
