// AI models (F3 L10, L11; staff): the classifier versions of the alert monitor. Evaluate never touches live traffic,
// deploy is health-checked before traffic switches, and roll back restores the previous version.
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { FlaskConical, RefreshCw, RotateCcw, Rocket } from "lucide-react";
import { ApiError } from "@/api/ApiClient";
import { f3, type AiModel, useModels } from "@/api/f3";
import { Button, Card, CardHeader, Dialog, Empty, Field, Notice, PageHeader, Select, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { Shape } from "@/components/status/StatusShape";
import { cn, labelOf } from "@/lib/status";

const pct = (v?: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`);
const ms = (v?: number | null) => (v ? `${Math.round(v)} ms` : "—");
const msg = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message.replace(/^F3 alert monitor: /, "") : fallback);

/** Model state with a shape and a word (color is never alone). */
function State({ status }: { status: string }) {
  const look = status === "Active" ? { shape: "circle" as const, color: "var(--green)" }
    : status === "Failed" ? { shape: "octagon" as const, color: "var(--red)" }
    : { shape: "ring" as const, color: "var(--gray)" };
  return <span className="inline-flex items-center gap-1.5 text-[15px] text-ink"><Shape shape={look.shape} color={look.color} size={10} />{status === "Deploying" ? "Deploying…" : status}</span>;
}

function Progress({ value }: { value: number }) {
  return (
    <div className="flex items-center gap-2" aria-label={`Evaluating, ${value}%`}>
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-surface-3"><div className="h-full origin-left rounded-full bg-accent transition-transform duration-300" style={{ transform: `scaleX(${value / 100})` }} /></div>
      <span className="text-sm tabular-nums text-muted">{value}%</span>
    </div>
  );
}

function EvalDialog({ m, onClose }: { m: AiModel; onClose: () => void }) {
  const e = m.eval!;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} wide title={`Evaluation of ${m.name}`}
      description={`${pct(m.accuracy)} correct on ${e.items} labelled sound descriptions · ${e.avgLatencyMs} ms on average · ${pct(e.errorRate)} errors`}>
      <table className="w-full text-left text-[15px] tabular-nums">
        <caption className="sr-only">Precision and recall for each sound</caption>
        <thead className="border-b border-hairline text-sm text-muted"><tr><th scope="col" className="py-2 font-medium">Sound</th><th scope="col" className="py-2 text-right font-medium">Precision</th><th scope="col" className="py-2 text-right font-medium">Recall</th></tr></thead>
        <tbody className="divide-y divide-hairline">
          {e.labels.map((row) => (
            <tr key={row}><th scope="row" className="py-2 font-normal text-ink">{labelOf(row)}</th><td className="py-2 text-right text-body">{pct(e.perLabel[row]?.precision)}</td><td className="py-2 text-right text-body">{pct(e.perLabel[row]?.recall)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-sm text-muted">Precision: when it says this sound, how often it is right. Recall: how many of these sounds it finds.</p>
      <h3 className="mt-5 text-[15px] font-semibold text-ink">Confusion table</h3>
      <div className="relative mt-2 overflow-x-auto rounded-lg border border-hairline">
        <table className="w-full min-w-[620px] text-sm tabular-nums">
          <caption className="sr-only">Expected label (rows) against the label the model gave (columns)</caption>
          <thead className="bg-surface-2 text-muted">
            <tr><th scope="col" className="px-3 py-2 text-left font-medium">Expected ↓ · Got →</th>{e.columns.map((c) => <th key={c} scope="col" className="px-1.5 py-2 text-right font-medium">{labelOf(c)}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {e.labels.map((row) => (
              <tr key={row}>
                <th scope="row" className="px-3 py-2 text-left font-medium text-ink">{labelOf(row)}</th>
                {e.columns.map((col) => {
                  const v = e.confusion[row]?.[col] ?? 0;
                  return <td key={col} className={cn("px-1.5 text-right", v ? (row === col ? "font-semibold text-ink" : "font-semibold text-st-red-ink") : "text-muted/50")}>{v || "·"}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-sm text-muted">Bold black: correct. Bold red: a mistake.</p>
      {!!e.mistakes?.length && (
        <div className="mt-4">
          <h3 className="text-[15px] font-semibold text-ink">Examples it got wrong</h3>
          <ul className="mt-2 space-y-2 text-[15px] text-body">
            {e.mistakes.map((x, i) => <li key={i}>“{x.description}”: expected <strong className="text-ink">{labelOf(x.expected)}</strong>, got <strong className="text-ink">{labelOf(x.got)}</strong></li>)}
          </ul>
        </div>
      )}
    </Dialog>
  );
}

function DeployDialog({ models, onClose }: { models: AiModel[]; onClose: () => void }) {
  const qc = useQueryClient();
  const candidates = models.filter((m) => !m.isActive && m.status !== "Deploying");
  const active = models.find((m) => m.isActive);
  const [id, setId] = React.useState(candidates[0]?.id ?? "");
  const [busy, setBusy] = React.useState(false);
  const go = async () => {
    setBusy(true);
    try {
      const r = await f3.deploy(id, "deploy");
      if (r.status === "Failed") toast.error(`${r.name} failed its health check. ${active?.name ?? "The current model"} is still serving.`);
      else toast.success(`${r.name} is now serving alerts`);
      onClose();
    } catch (e) { toast.error(msg(e, "Could not deploy")); }
    finally { setBusy(false); qc.invalidateQueries({ queryKey: ["ai-models"] }); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Deploy a model version" description="The new version takes over only after it passes its health check.">
      {!candidates.length ? <p className="text-[15px] text-body">Every registered version is already active or deploying. Register a new one first.</p> : (
        <div className="space-y-4">
          <Field label="Version" htmlFor="dep-model">
            <Select id="dep-model" className="w-full" value={id} onChange={(e) => setId(e.target.value)}>
              {candidates.map((m) => <option key={m.id} value={m.id}>{m.name} · {m.ollamaTag} · prompt {m.promptVersion} ({m.status})</option>)}
            </Select>
          </Field>
          <ol className="list-decimal space-y-1 pl-5 text-[15px] text-body">
            <li>The model must exist in Ollama.</li>
            <li>A warm-up prompt must return valid JSON.</li>
            <li>Only then does traffic switch. {active?.name ?? "The current model"} is kept for roll back.</li>
          </ol>
          <p className="text-sm text-muted">If a step fails, the version is marked Failed and nothing changes for live alerts.</p>
          <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={go} disabled={!id || busy}><Rocket size={18} />{busy ? "Deploying…" : "Deploy"}</Button></div>
        </div>
      )}
    </Dialog>
  );
}

export default function ModelsPage() {
  const qc = useQueryClient();
  const [watchUntil, setWatchUntil] = React.useState(0);
  const [, tick] = React.useState(0);
  const watching = Date.now() < watchUntil;
  React.useEffect(() => { if (!watching) return; const t = setTimeout(() => tick((n) => n + 1), watchUntil - Date.now()); return () => clearTimeout(t); }, [watching, watchUntil]);
  const { data: models, isLoading, error } = useModels(watching);
  const [deploying, setDeploying] = React.useState(false);
  const [showEval, setShowEval] = React.useState<AiModel | null>(null);
  const [tag, setTag] = React.useState("");
  const [tags, setTags] = React.useState<{ tag: string; registered: boolean }[] | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["ai-models"] });
  const act = async (fn: () => Promise<unknown>, ok: string, fail: string) => {
    setWatchUntil(Date.now() + 20_000);
    try { await fn(); toast.success(ok); } catch (e) { toast.error(msg(e, fail)); } finally { refresh(); }
  };
  if (error) return <Page><PageHeader title="AI models" /><Notice tone="error">{msg(error, "The alert monitor is not reachable.")}</Notice></Page>;
  if (isLoading || !models) return <Skeleton className="h-96" />;
  const active = models.find((m) => m.isActive);
  const canRollBack = models.some((m) => m.status === "Retired");
  return (
    <Page>
      <PageHeader title="AI models" subtitle="The classifiers the alert monitor uses to label sounds. A version is an Ollama model plus a prompt version."
        actions={<>
          <Button variant="secondary" disabled={!canRollBack} onClick={() => act(() => f3.deploy("current", "rollback"), "Rolled back to the previous version", "Could not roll back")}><RotateCcw size={18} />Roll back</Button>
          <Button onClick={() => setDeploying(true)}><Rocket size={18} />Deploy a version</Button>
        </>} />
      {active && (
        <Card className="mb-4 p-5">
          <p className="text-sm text-muted">Serving live alerts</p>
          <p className="mt-1 flex flex-wrap items-baseline gap-x-3 text-xl font-semibold tracking-tight text-ink">{active.name}<span className="font-mono text-sm font-normal text-muted">{active.ollamaTag} · prompt {active.promptVersion}</span></p>
          <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-[15px]">
            {[["Average", ms(active.avgLatencyMs)], ["95th percentile", ms(active.p95LatencyMs)], ["Errors", pct(active.errorRate)], ["Accuracy", pct(active.accuracy)]].map(([k, v]) => (
              <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="font-medium tabular-nums text-ink">{v}</dd></div>
            ))}
          </dl>
        </Card>
      )}
      <Card>
        <CardHeader title="Versions" subtitle="Evaluate runs a labelled test set and never touches live alerts." />
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-[15px]">
            <thead className="border-y border-hairline bg-surface-2 text-sm text-muted">
              <tr>{["Model", "Version", "Live speed", "Errors", "Accuracy", "State", ""].map((h, i) => <th key={i} scope="col" className="px-5 py-2.5 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {models.map((m) => {
                const evaluating = m.evalProgress > 0 && m.evalProgress < 100;
                return (
                  <tr key={m.id}>
                    <th scope="row" className="px-5 py-3 font-medium text-ink">{m.name}</th>
                    <td className="px-5 py-3"><span className="font-mono text-[13px] text-body">{m.ollamaTag} · {m.promptVersion}</span><span className="block text-sm text-muted">{m.task}</span></td>
                    <td className="px-5 py-3 tabular-nums text-body">{ms(m.avgLatencyMs)}</td>
                    <td className="px-5 py-3 tabular-nums text-body">{pct(m.errorRate)}</td>
                    <td className="px-5 py-3">{evaluating ? <Progress value={m.evalProgress} /> : m.eval
                      ? <button type="button" onClick={() => setShowEval(m)} className="tabular-nums text-accent underline-offset-4 hover:underline cursor-pointer">{pct(m.accuracy)} · details</button>
                      : <span className="text-sm text-muted">Not evaluated</span>}</td>
                    <td className="px-5 py-3"><State status={m.status} /></td>
                    <td className="px-5 py-3 text-right"><Button size="sm" variant="secondary" disabled={evaluating}
                      onClick={() => act(() => f3.evaluate(m.id), `Evaluating ${m.name}`, "Could not start the evaluation")}><FlaskConical size={16} />Evaluate</Button></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {!models.length && <Empty title="No models registered">Register an Ollama model below.</Empty>}
      </Card>
      <Card className="mt-4">
        <CardHeader title="Register a version" subtitle="Add a model that Ollama can serve. It starts as Registered and serves nothing until deployed." />
        <div className="space-y-3 px-5 pb-5">
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Ollama model tag" htmlFor="reg-tag">
              <input id="reg-tag" value={tag} onChange={(e) => setTag(e.target.value.trim())} placeholder="llama3.2:3b"
                className="h-11 w-64 rounded-lg border border-hairline-strong bg-surface px-3 font-mono text-[15px] text-ink outline-none focus:border-accent focus:ring-3 focus:ring-accent/15" />
            </Field>
            <Button disabled={tag.length < 2} onClick={() => act(() => f3.register(tag).then(() => setTag("")), `Registered ${tag}`, "Could not register the tag")}>Register</Button>
            <Button variant="secondary" onClick={() => act(() => f3.sync(), "Registry matches Ollama", "Could not read Ollama")}><RefreshCw size={18} />Sync from Ollama</Button>
            <Button variant="ghost" onClick={() => f3.tags().then((r) => setTags(r.items)).catch((e) => toast.error(msg(e, "Could not read Ollama")))}>Show Ollama's models</Button>
          </div>
          {tags && <p className="text-[15px] text-body">{tags.length ? <>Ollama has: {tags.map((t, i) => <span key={t.tag}>{i ? ", " : ""}<span className="font-mono text-[13px]">{t.tag}</span>{t.registered ? " (registered)" : ""}</span>)}</> : "Ollama has no models pulled, or it is not running (the mock classifier is in use)."}</p>}
          <p className="text-sm text-muted">To show a safe failure, register a tag that is not pulled (for example <span className="font-mono">llama9:70b</span>) and deploy it: it ends Failed and the current model keeps serving.</p>
        </div>
      </Card>
      {deploying && <DeployDialog models={models} onClose={() => setDeploying(false)} />}
      {showEval?.eval && <EvalDialog m={showEval} onClose={() => setShowEval(null)} />}
    </Page>
  );
}
