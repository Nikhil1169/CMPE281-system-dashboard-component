// Settings (F1.14, F1.15, Template 11): subscriptions (needs an emergency contact first), contacts,
// billing and usage, alert rules, and the user's preferences (theme, default home, default period, notifications).
import * as React from "react";
import { useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Mic, Video, Waves } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import type { Prefs, Severity } from "@/api/types";
import { useAlertRules, useBilling, useContacts, useMe, usePrefs, useSubscriptions } from "@/hooks/api";
import { Button, Card, CardHeader, Field, Notice, PageHeader, Segmented, Select, Skeleton, Switch } from "@/components/ui";
import { Page } from "@/components/motion";
import { HousePicker, useHouseChoice } from "@/components/HousePicker";
import { applyTheme } from "@/lib/theme";
import { SeverityBadge } from "@/components/status/StatusShape";
import { labelOf } from "@/lib/status";

type Tab = "subscriptions" | "contacts" | "billing" | "rules" | "preferences";

export default function SettingsPage() {
  const [sp, setSp] = useSearchParams();
  const { houseId, setHouseId, me } = useHouseChoice();
  const tab = (sp.get("tab") as Tab) ?? "subscriptions";
  const setTab = (t: Tab) => { const n = new URLSearchParams(sp); n.set("tab", t); setSp(n, { replace: true }); };
  const ownerOrStaff = me?.role === "owner" || me?.role === "staff";
  return (
    <Page>
      <PageHeader title="Settings" actions={ownerOrStaff && tab !== "preferences" ? <HousePicker value={houseId} onChange={setHouseId} /> : undefined} />
      <div className="mb-5 overflow-x-auto">
        <Segmented id="settings" label="Settings sections" value={tab} onChange={setTab}
          options={[...(ownerOrStaff ? [{ value: "subscriptions" as Tab, label: "Subscriptions" }, { value: "contacts" as Tab, label: "Contacts" }, { value: "billing" as Tab, label: "Billing" }, { value: "rules" as Tab, label: "Alert rules" }] : []), { value: "preferences", label: "Preferences" }]} />
      </div>
      {tab === "subscriptions" && houseId && <Subscriptions houseId={houseId} goContacts={() => setTab("contacts")} />}
      {tab === "contacts" && houseId && <Contacts houseId={houseId} />}
      {tab === "billing" && houseId && <BillingTab houseId={houseId} />}
      {tab === "rules" && houseId && <Rules houseId={houseId} />}
      {tab === "preferences" && <Preferences houseIds={me?.houseIds ?? []} />}
    </Page>
  );
}

const SERVICES = [
  { type: "audio", icon: Mic, title: "Audio monitoring", text: "Hears falls, glass breaking, smoke alarms and calls for help." },
  { type: "video", icon: Video, title: "Video clips", text: "Short clips from hall and living-room cameras when an alert happens." },
  { type: "pattern", icon: Waves, title: "Daily patterns", text: "Learns daily routines and warns when something is unusual." },
] as const;

function Subscriptions({ houseId, goContacts }: { houseId: string; goContacts: () => void }) {
  const qc = useQueryClient();
  const { data, isLoading } = useSubscriptions(houseId);
  const [err, setErr] = React.useState<string | null>(null);
  if (isLoading || !data) return <Skeleton className="h-64" />;
  const active = (t: string) => data.items.find((s) => s.serviceType === t && s.status === "active");
  const subscribe = async (t: string) => {
    setErr(null);
    try { await ApiClient.post(`/houses/${houseId}/subscriptions`, { serviceType: t, plan: "standard" }); toast.success(`${labelOf(t)} subscribed`); qc.invalidateQueries({ queryKey: ["subs", houseId] }); qc.invalidateQueries({ queryKey: ["profile"] }); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Could not subscribe"); }
  };
  const cancel = async (subId: string) => {
    try { await ApiClient.del(`/houses/${houseId}/subscriptions/${subId}`); toast.success("Cancelled. The service ends at the end of the billing month."); qc.invalidateQueries({ queryKey: ["subs", houseId] }); }
    catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not cancel"); }
  };
  return (
    <div className="space-y-4">
      {err && <Notice tone="error">{err} {err.includes("emergency") && <button className="underline" onClick={goContacts}>Add an emergency contact</button>}</Notice>}
      <div className="grid gap-4 lg:grid-cols-3">
        {SERVICES.map(({ type, icon: Icon, title, text }) => {
          const s = active(type);
          const ended = data.items.find((x) => x.serviceType === type && x.status === "cancelled");
          return (
            <Card key={type} className="flex flex-col p-5">
              <Icon size={22} className="text-ink" />
              <h3 className="mt-3 font-semibold text-ink">{title}</h3>
              <p className="mt-1 flex-1 text-sm text-muted">{text}</p>
              <p className="mt-3 text-sm">{s ? <span className="text-st-green-ink">Active · {s.plan} plan since {s.start}</span> : ended ? <span className="text-muted">Ends {ended.end}</span> : <span className="text-muted">Not subscribed</span>}</p>
              <div className="mt-4">{s ? <Button variant="secondary" onClick={() => cancel(s.subId)}>Cancel</Button> : <Button onClick={() => subscribe(type)}>Subscribe</Button>}</div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}

function Contacts({ houseId }: { houseId: string }) {
  const qc = useQueryClient();
  const { data } = useContacts(houseId);
  const [rows, setRows] = React.useState(data?.items ?? []);
  const [err, setErr] = React.useState<string | null>(null);
  React.useEffect(() => { if (data) setRows(data.items); }, [data]);
  const save = async () => {
    setErr(null);
    try { await ApiClient.put(`/houses/${houseId}/contacts`, { contacts: rows.map((c, i) => ({ ...c, priority: i + 1 })) }); toast.success("Contacts saved"); qc.invalidateQueries({ queryKey: ["contacts", houseId] }); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Could not save"); }
  };
  return (
    <Card>
      <CardHeader title="Contacts" subtitle="Called in this order when an alert is not acknowledged. At least one must be an emergency contact."
        action={<Button size="sm" variant="secondary" onClick={() => setRows([...rows, { name: "", type: "family", phone: "", email: "", priority: rows.length + 1 }])}>Add contact</Button>} />
      <div className="space-y-3 px-5 pb-5">
        {rows.map((c, i) => (
          <div key={i} className="grid items-end gap-2 sm:grid-cols-[1.2fr_150px_1fr_1.2fr_auto]">
            <Field label="Name" htmlFor={`n${i}`}><input id={`n${i}`} className="h-11 w-full rounded-lg border border-hairline-strong bg-surface px-3" value={c.name} onChange={(e) => setRows(rows.map((x, k) => k === i ? { ...x, name: e.target.value } : x))} /></Field>
            <Field label="Type" htmlFor={`t${i}`}><Select id={`t${i}`} className="w-full" value={c.type} onChange={(e) => setRows(rows.map((x, k) => k === i ? { ...x, type: e.target.value } : x))}>{["emergency", "family", "caregiver", "doctor", "neighbor"].map((t) => <option key={t} value={t}>{labelOf(t)}</option>)}</Select></Field>
            <Field label="Phone" htmlFor={`p${i}`}><input id={`p${i}`} className="h-11 w-full rounded-lg border border-hairline-strong bg-surface px-3" value={c.phone} onChange={(e) => setRows(rows.map((x, k) => k === i ? { ...x, phone: e.target.value } : x))} /></Field>
            <Field label="E-mail" htmlFor={`e${i}`}><input id={`e${i}`} className="h-11 w-full rounded-lg border border-hairline-strong bg-surface px-3" value={c.email} onChange={(e) => setRows(rows.map((x, k) => k === i ? { ...x, email: e.target.value } : x))} /></Field>
            <Button variant="ghost" onClick={() => setRows(rows.filter((_, k) => k !== i))} aria-label={`Remove ${c.name || "contact"}`}>Remove</Button>
          </div>
        ))}
        {err && <Notice tone="error">{err}</Notice>}
        <div className="flex justify-end"><Button onClick={save}>Save contacts</Button></div>
      </div>
    </Card>
  );
}

function BillingTab({ houseId }: { houseId: string }) {
  const { data } = useBilling(houseId);
  if (!data) return <Skeleton className="h-64" />;
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
      <Card className="p-5">
        <p className="text-sm text-muted">This month ({data.month})</p>
        <p className="mt-1 text-[32px] font-semibold tracking-tight text-ink">${data.amount.toFixed(2)}</p>
        <p className="text-sm text-muted">Plan: {data.plan}</p>
        <dl className="mt-4 grid grid-cols-3 gap-3">
          {[["Alerts", data.usage.alerts], ["Clips", data.usage.clips], ["Storage", `${data.usage.storageMb} MB`]].map(([k, v]) => (
            <div key={k} className="rounded-lg bg-surface-2 p-3"><dt className="text-xs text-muted">{k}</dt><dd className="text-lg font-semibold text-ink">{v}</dd></div>
          ))}
        </dl>
      </Card>
      <Card>
        <CardHeader title="Invoices" />
        <ul className="divide-y divide-hairline">
          {data.invoices.map((i) => <li key={i.invoiceId} className="flex justify-between px-5 py-3 text-[15px]"><span className="text-ink">{i.month} · <span className="font-mono text-sm text-muted">{i.invoiceId}</span></span><span className="text-ink">${i.amount.toFixed(2)} · <span className="text-st-green-ink">{labelOf(i.status)}</span></span></li>)}
        </ul>
      </Card>
    </div>
  );
}

// Alert rules come from the alert monitor (F3, paper L6/L7): one rule per sound, a version for safe saving,
// and F3's service limits (emergency rules stay on, at most 5 minutes to acknowledge, confidence at least 50%).
interface AlertRule { label: string; severity: Severity; enabled: boolean; minConfidence: number; channels: string[]; ackTimeoutSec: number }
interface RuleSet { version: number; quietStart: string; quietEnd: string; quietHoursEnabled: boolean; rules: AlertRule[] }
const CHANNELS: [string, string][] = [["push", "Push"], ["sms", "SMS"], ["email", "E-mail"]];
const CONFIDENCE = [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95];
const WAIT_SEC = [60, 120, 180, 300, 600, 900, 1800];
const minutes = (s: number) => `${s / 60} min`;

function Rules({ houseId }: { houseId: string }) {
  const qc = useQueryClient();
  const { data } = useAlertRules(houseId);
  const [r, setR] = React.useState<RuleSet | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [saving, setSaving] = React.useState(false);
  React.useEffect(() => { if (data) { setR(data as unknown as RuleSet); setErr(null); } }, [data]);
  if (!r) return <Skeleton className="h-96" />;
  const setRule = (i: number, patch: Partial<AlertRule>) => setR({ ...r, rules: r.rules.map((x, k) => k === i ? { ...x, ...patch } : x) });
  const save = async () => {
    setSaving(true); setErr(null);
    try {
      const saved = await ApiClient.put<RuleSet>(`/houses/${houseId}/alert-rules`, r);
      setR(saved);
      qc.setQueryData(["rules", houseId], saved);
      toast.success("Alert rules saved");
    } catch (e) {
      const msg = e instanceof ApiError ? e.message.replace(/^F3 alert monitor: /, "") : "Could not save the rules";
      setErr(e instanceof ApiError && e.status === 409 ? `${msg} The latest rules are loaded now.` : msg);
      if (e instanceof ApiError && e.status === 409) qc.invalidateQueries({ queryKey: ["rules", houseId] });
    } finally { setSaving(false); }
  };
  return (
    <Card>
      <CardHeader title="Alert rules" subtitle="Which sounds become alerts, and how the alert monitor tells your contacts." />
      <div className="space-y-6 px-5 pb-5">
        <section aria-labelledby="quiet-h" className="space-y-3 pt-2">
          <div className="flex items-start gap-3">
            <Switch label="Quiet hours" checked={r.quietHoursEnabled} onCheckedChange={(v) => setR({ ...r, quietHoursEnabled: v })} />
            <div>
              <h3 id="quiet-h" className="text-[15px] font-semibold text-ink">Quiet hours</h3>
              <p className="text-sm text-muted">Safety and info alerts are not sent in this window. Emergency and security alerts always go out.</p>
            </div>
          </div>
          <div className="flex flex-wrap gap-4 pl-[60px]">
            <Field label="From" htmlFor="qs"><input id="qs" type="time" disabled={!r.quietHoursEnabled} value={r.quietStart} onChange={(e) => setR({ ...r, quietStart: e.target.value })}
              className="h-11 w-36 rounded-lg border border-hairline-strong bg-surface px-3 text-base text-ink tabular-nums outline-none focus:border-accent focus:ring-3 focus:ring-accent/15 disabled:opacity-50" /></Field>
            <Field label="Until" htmlFor="qe"><input id="qe" type="time" disabled={!r.quietHoursEnabled} value={r.quietEnd} onChange={(e) => setR({ ...r, quietEnd: e.target.value })}
              className="h-11 w-36 rounded-lg border border-hairline-strong bg-surface px-3 text-base text-ink tabular-nums outline-none focus:border-accent focus:ring-3 focus:ring-accent/15 disabled:opacity-50" /></Field>
          </div>
        </section>
        <section aria-labelledby="rules-h" className="space-y-2">
          <h3 id="rules-h" className="text-[15px] font-semibold text-ink">Sounds</h3>
          <div className="-mx-5 overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-[15px]">
              <thead className="border-y border-hairline bg-surface-2 text-sm text-muted">
                <tr>
                  <th scope="col" className="px-5 py-2.5 font-medium">Sound</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Severity</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">On</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Tell contacts by</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Alert when at least</th>
                  <th scope="col" className="px-5 py-2.5 font-medium">Next contact after</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {r.rules.map((x, i) => {
                  const emergency = x.severity === "emergency";
                  const name = labelOf(x.label);
                  return (
                    <tr key={x.label} className={x.enabled ? "" : "text-muted"}>
                      <th scope="row" className="px-5 py-3 font-medium text-ink">{name}</th>
                      <td className="px-3 py-3"><SeverityBadge severity={x.severity} /></td>
                      <td className="px-3 py-3">
                        <Switch label={emergency ? `${name}: emergency sounds are always on` : `${name} on`} checked={x.enabled} disabled={emergency}
                          onCheckedChange={(v) => setRule(i, { enabled: v })} />
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex gap-1.5" role="group" aria-label={`${name}: channels`}>
                          {CHANNELS.map(([c, word]) => {
                            const on = x.channels.includes(c);
                            return (
                              <button key={c} type="button" aria-pressed={on} disabled={!x.enabled}
                                onClick={() => setRule(i, { channels: on ? x.channels.filter((y) => y !== c) : [...x.channels, c] })}
                                className={"h-11 min-w-[64px] rounded-lg border px-3 text-sm font-medium transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-50 " +
                                  (on ? "border-accent bg-accent-soft text-accent-deep" : "border-hairline-strong bg-surface text-muted hover:text-ink")}>
                                {word}
                              </button>
                            );
                          })}
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <Select aria-label={`${name}: lowest confidence`} disabled={!x.enabled} value={x.minConfidence} className="w-36 tabular-nums"
                          onChange={(e) => setRule(i, { minConfidence: Number(e.target.value) })}>
                          {CONFIDENCE.map((c) => <option key={c} value={c}>{Math.round(c * 100)}% sure</option>)}
                        </Select>
                      </td>
                      <td className="px-5 py-3">
                        <Select aria-label={`${name}: wait before the next contact`} disabled={!x.enabled} value={x.ackTimeoutSec} className="w-32 tabular-nums"
                          onChange={(e) => setRule(i, { ackTimeoutSec: Number(e.target.value) })}>
                          {WAIT_SEC.filter((s) => !emergency || s <= 300).map((s) => <option key={s} value={s}>{minutes(s)}</option>)}
                        </Select>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="text-sm text-muted">If nobody acknowledges an alert in time, the alert monitor tells the next contact, and then the care center. Emergency sounds are always on and wait at most 5 minutes.</p>
        </section>
        {err && <Notice tone="error">{err}</Notice>}
        <div className="flex justify-end"><Button onClick={save} disabled={saving}>{saving ? "Saving…" : "Save rules"}</Button></div>
      </div>
    </Card>
  );
}

function Preferences({ houseIds }: { houseIds: string[] }) {
  const qc = useQueryClient();
  const { data } = usePrefs();
  const { data: me } = useMe();
  const [p, setP] = React.useState<Prefs | null>(null);
  React.useEffect(() => { if (data) setP(data); }, [data]);
  if (!p) return <Skeleton className="h-64" />;
  const save = async () => {
    try {
      await ApiClient.put("/users/me/preferences", p);
      applyTheme(p.theme);
      try { sessionStorage.setItem("safenest.sound", JSON.stringify(!!p.notify.sound)); } catch { /* ignore */ }
      toast.success("Preferences saved");
      qc.invalidateQueries({ queryKey: ["prefs"] }); qc.invalidateQueries({ queryKey: ["me"] });
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not save"); }
  };
  return (
    <Card className="max-w-2xl">
      <CardHeader title="Preferences" subtitle={me?.user.email} />
      <div className="space-y-5 px-5 pb-5">
        <Field label="Theme"><Segmented id="theme" label="Theme" value={p.theme} onChange={(t) => { setP({ ...p, theme: t }); applyTheme(t); }} options={[{ value: "light", label: "Light" }, { value: "dark", label: "Dark" }]} /></Field>
        {houseIds.length > 0 && <Field label="Default home" htmlFor="dh"><Select id="dh" value={p.defaultHouseId ?? ""} onChange={(e) => setP({ ...p, defaultHouseId: e.target.value || null })}><option value="">None</option>{houseIds.map((h) => <option key={h} value={h}>{h}</option>)}</Select></Field>}
        <Field label="Default chart period"><Segmented id="dp" label="Default period" value={p.defaultPeriod} onChange={(v) => setP({ ...p, defaultPeriod: v })} options={[{ value: "day", label: "Day" }, { value: "week", label: "Week" }, { value: "month", label: "Month" }]} /></Field>
        <div className="space-y-3">
          <p className="text-sm font-medium text-ink">Notifications</p>
          {[["push", "Push notifications"], ["email", "E-mail"], ["sms", "Text messages (SMS)"], ["sound", "Play a sound for red alerts"]].map(([k, label]) => (
            <div key={k} className="flex items-center justify-between"><span className="text-[15px] text-ink">{label}</span><Switch label={label} checked={!!p.notify[k]} onCheckedChange={(v) => setP({ ...p, notify: { ...p.notify, [k]: v } })} /></div>
          ))}
        </div>
        <div className="flex justify-end"><Button onClick={save}>Save preferences</Button></div>
      </div>
    </Card>
  );
}
