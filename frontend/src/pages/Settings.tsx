// Settings (F1.14, F1.15, Template 11): subscriptions (needs an emergency contact first), contacts,
// billing and usage, alert rules, and the user's preferences (theme, default home, default period, notifications).
import * as React from "react";
import { useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Mic, Video, Waves } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import type { Prefs } from "@/api/types";
import { useAlertRules, useBilling, useContacts, useMe, usePrefs, useSubscriptions } from "@/hooks/api";
import { Button, Card, CardHeader, Field, Notice, PageHeader, Segmented, Select, Skeleton, Switch } from "@/components/ui";
import { Page } from "@/components/motion";
import { HousePicker, useHouseChoice } from "@/components/HousePicker";
import { applyTheme } from "@/lib/theme";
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

function Rules({ houseId }: { houseId: string }) {
  const qc = useQueryClient();
  const { data } = useAlertRules(houseId);
  const [r, setR] = React.useState<any>(null);
  React.useEffect(() => { if (data) setR(data); }, [data]);
  if (!r) return <Skeleton className="h-48" />;
  const chans = ["push", "email", "sms"];
  const toggle = (k: string, c: string) => setR({ ...r, [k]: r[k].includes(c) ? r[k].filter((x: string) => x !== c) : [...r[k], c] });
  return (
    <Card>
      <CardHeader title="Alert rules" subtitle="How the alert monitor tells your contacts." />
      <div className="space-y-4 px-5 pb-5">
        {[["notifyEmergency", "Emergency alerts"], ["notifySecurity", "Security alerts"], ["notifySafety", "Safety alerts"]].map(([k, label]) => (
          <div key={k} className="flex flex-wrap items-center justify-between gap-3"><span className="text-[15px] text-ink">{label}</span>
            <div className="flex gap-4">{chans.map((c) => <label key={c} className="flex items-center gap-2 text-sm"><Switch label={`${label} by ${c}`} checked={r[k]?.includes(c)} onCheckedChange={() => toggle(k, c)} />{c.toUpperCase()}</label>)}</div></div>
        ))}
        <div className="flex justify-end"><Button onClick={async () => { await ApiClient.put(`/houses/${houseId}/alert-rules`, r); toast.success("Alert rules saved"); qc.invalidateQueries({ queryKey: ["rules", houseId] }); }}>Save rules</Button></div>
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
