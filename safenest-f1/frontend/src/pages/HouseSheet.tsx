// Home data sheet (F1.5, Template 4): add, edit and close a home: address, owner, residents, contacts and
// place on the map. Validation (HouseSheetPage.validate): required fields, ZIP, e-mail, one emergency contact.
// Address: suggestions as you type fill city, state, ZIP and the pin; moving the pin (drag or click) looks up the
// address there. If nothing is picked, the server geocodes on save; if that fails the user places the pin.
import * as React from "react";
import { useNavigate, useParams } from "react-router-dom";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { MapPin, Plus, Trash2 } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import type { Contact } from "@/api/types";
import { createHouse, useHouse, useMe } from "@/hooks/api";
import { useAuthStore } from "@/store/AuthStore";
import { Button, Card, CardHeader, Dialog, Field, Input, Notice, PageHeader, Select, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { ErrorState } from "@/pages/Forbidden";
import { AddressSearch, geo, type GeoAddress } from "@/components/AddressSearch";

interface Resident { name: string; age?: number | string; notes?: string }
interface Form { name: string; addressLine: string; city: string; state: string; zip: string; timezone: string; ownerEmail: string; residents: Resident[]; contacts: Contact[]; lat: number | null; lng: number | null }
const EMPTY: Form = { name: "", addressLine: "", city: "San Jose", state: "CA", zip: "", timezone: "America/Los_Angeles", ownerEmail: "", residents: [{ name: "" }], contacts: [{ name: "", type: "emergency", phone: "", email: "", priority: 1 }], lat: null, lng: null };

export function validate(f: Form, isStaff: boolean): Record<string, string> {
  const e: Record<string, string> = {};
  if (!f.name.trim()) e.name = "Give the home a name";
  if (f.addressLine.trim().length < 3) e.addressLine = "Enter the street address";
  if (!f.city.trim()) e.city = "Enter the city";
  if (!/^[A-Za-z]{2}$/.test(f.state)) e.state = "Two letters, for example CA";
  if (!/^\d{5}(-\d{4})?$/.test(f.zip)) e.zip = "Five digits, for example 95112";
  if (isStaff && f.ownerEmail && !/^\S+@\S+\.\S+$/.test(f.ownerEmail)) e.ownerEmail = "Enter a valid e-mail";
  f.contacts.forEach((c, i) => {
    if (!c.name.trim()) e[`contacts.${i}.name`] = "Name needed";
    if (c.email && !/^\S+@\S+\.\S+$/.test(c.email)) e[`contacts.${i}.email`] = "Enter a valid e-mail";
  });
  if (!f.contacts.some((c) => c.type === "emergency")) e.contacts = "Add at least one emergency contact";
  return e;
}

const pinIcon = L.divIcon({ className: "sn-icon", html: '<svg width="28" height="28" viewBox="0 0 24 24"><path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7z" fill="var(--accent)" stroke="white" stroke-width="1.5"/><circle cx="12" cy="9" r="2.5" fill="white"/></svg>', iconSize: [28, 28], iconAnchor: [14, 28] });

function ClickToPlace({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click: (e) => onPick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6))) });
  return null;
}

/** Moves the map to a picked address (not when the user drags the pin: the map stays where they are). */
function FlyTo({ to }: { to: { lat: number; lng: number; n: number } | null }) {
  const map = useMap();
  React.useEffect(() => { if (to) map.flyTo([to.lat, to.lng], 17, { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 0.8 }); }, [to, map]);
  return null;
}

type PinNote = { tone: "info" | "warn"; text: string } | null;

export default function HouseSheetPage() {
  const { houseId } = useParams();
  const editing = !!houseId;
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const { data: house, error, isLoading } = useHouse(houseId);
  const [f, setF] = React.useState<Form>(EMPTY);
  const [errs, setErrs] = React.useState<Record<string, string>>({});
  const [notice, setNotice] = React.useState<{ tone: "error" | "warn" | "info"; text: string } | null>(null);
  const [needPin, setNeedPin] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [closing, setClosing] = React.useState(false);
  const [flyTo, setFlyTo] = React.useState<{ lat: number; lng: number; n: number } | null>(null);
  const [pinNote, setPinNote] = React.useState<PinNote>(null);
  const pinSeq = React.useRef(0);
  const formRef = React.useRef(f);
  formRef.current = f;
  const isStaff = me?.role === "staff";

  React.useEffect(() => {
    if (house) setF({ name: house.name, addressLine: house.addressLine, city: house.city, state: house.state, zip: house.zip, timezone: house.timezone, ownerEmail: "",
      residents: house.residents.length ? house.residents : [{ name: "" }], contacts: house.contacts.length ? house.contacts : EMPTY.contacts, lat: house.lat, lng: house.lng });
  }, [house]);

  if (error) return <ErrorState error={error} />;
  if (editing && (isLoading || !house)) return <Skeleton className="h-96" />;
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((x) => ({ ...x, [k]: v }));
  const fillFrom = (a: GeoAddress) => setF((x) => ({ ...x, addressLine: a.addressLine, city: a.city || x.city, state: a.state || x.state, zip: a.zip || x.zip }));

  const pickAddress = (a: GeoAddress) => {
    fillFrom(a);
    set("lat", a.lat); set("lng", a.lng);
    setFlyTo((t) => ({ lat: a.lat, lng: a.lng, n: (t?.n ?? 0) + 1 }));
    setNeedPin(false); setErrs((e) => ({ ...e, addressLine: "", city: "", state: "", zip: "" }));
    setPinNote(a.exact ? { tone: "info", text: "Pin placed at this address. Drag it if the home is somewhere else on the lot." }
      : { tone: "warn", text: "The map knows this street but not the house number. Drag the pin to the home." });
  };

  // the pin moved (drag or click): keep the point, then write the address found there into the form
  const movePin = async (lat: number, lng: number) => {
    setF((x) => ({ ...x, lat, lng })); setNeedPin(false);
    const n = ++pinSeq.current;
    setPinNote({ tone: "info", text: "Looking up the address at the pin…" });
    try {
      const { item } = await geo.reverse(lat, lng);
      if (n !== pinSeq.current) return;
      if (item) {
        // the map often knows only the street: moving along the same street keeps the house number that was typed
        const m = /^(\d+[A-Za-z]?)\s+(\S+)/.exec(formRef.current.addressLine);
        const line = !item.exact && m && item.addressLine.toLowerCase().includes(m[2].toLowerCase()) ? `${m[1]} ${item.addressLine}` : item.addressLine;
        fillFrom({ ...item, addressLine: line });
        setPinNote({ tone: "info", text: `Address updated from the pin: ${[line, item.city, `${item.state} ${item.zip}`.trim()].filter(Boolean).join(", ")}.` });
      }
      else setPinNote({ tone: "warn", text: "No street address at this spot. The pin is kept; type the address above." });
    } catch { if (n === pinSeq.current) setPinNote({ tone: "warn", text: "Could not look up the address here. The pin is kept; check the address above." }); }
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const v = validate(f, isStaff);
    setErrs(v); setNotice(null);
    if (Object.keys(v).length) { setNotice({ tone: "error", text: "Please fix the marked fields." }); return; }
    setBusy(true);
    const residents = f.residents.filter((r) => r.name.trim()).map((r) => ({ ...r, age: r.age ? Number(r.age) : undefined }));
    try {
      if (editing) {
        await ApiClient.put(`/houses/${houseId}`, { version: house!.version, name: f.name, addressLine: f.addressLine, city: f.city, state: f.state.toUpperCase(), zip: f.zip, timezone: f.timezone, residents, lat: f.lat, lng: f.lng });
        await ApiClient.put(`/houses/${houseId}/contacts`, { contacts: f.contacts.map((c, i) => ({ ...c, priority: i + 1 })) });
        toast.success("Home saved");
        qc.invalidateQueries({ queryKey: ["house", houseId] });
        qc.invalidateQueries({ queryKey: ["markers"] });
        nav(-1);
      } else {
        const body = { ...f, state: f.state.toUpperCase(), residents, contacts: f.contacts.map((c, i) => ({ ...c, priority: i + 1 })), ownerEmail: f.ownerEmail || undefined, lat: f.lat ?? undefined, lng: f.lng ?? undefined };
        const r = await createHouse(body);
        toast.success(`${f.name} added`, { description: `${r.houseId}. Next: set up its rooms.` });
        // refresh the session so the new home is in the user's list, then go to room setup (Table 16: Add a home)
        try {
          const t = await ApiClient.post<{ accessToken: string; refreshToken: string; user: any }>("/auth/refresh", { refreshToken: useAuthStore.getState().refreshToken });
          useAuthStore.getState().setTokens(t.accessToken, t.refreshToken, t.user);
        } catch { /* keep going */ }
        qc.invalidateQueries();
        nav(`/houses/${r.houseId}/floor`);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "GEOCODE_FAILED") { setNeedPin(true); setNotice({ tone: "warn", text: "We could not find this address. Click the home on the map below, then save again." }); }
        else if (err.status === 409) { setNotice({ tone: "error", text: editing ? "Someone else changed this home. We reloaded it; please make your change again." : err.message }); if (editing) qc.invalidateQueries({ queryKey: ["house", houseId] }); }
        else { setErrs(err.fields); setNotice({ tone: "error", text: err.message }); }
      } else setNotice({ tone: "error", text: "Could not save. Check your connection." });
    } finally { setBusy(false); }
  };

  return (
    <Page>
      <PageHeader title={editing ? `Edit ${house?.name}` : "Add a home"} subtitle={editing ? `${houseId} · version ${house?.version}` : "Address, the people who live there and who to call in an emergency."}
        actions={editing && isStaff ? <Button variant="danger" onClick={() => setClosing(true)}><Trash2 size={16} />Close home</Button> : undefined} />
      <form onSubmit={save} noValidate className="grid max-w-5xl gap-4 lg:grid-cols-2">
        <Card className="lg:col-span-2">
          <CardHeader title="Home" />
          <div className="grid gap-4 px-5 pb-5 sm:grid-cols-6">
            <div className="sm:col-span-3"><Field label="Name" htmlFor="name" error={errs.name}><Input id="name" value={f.name} onChange={(e) => set("name", e.target.value)} invalid={!!errs.name} placeholder="Lopez home" /></Field></div>
            {isStaff && !editing && <div className="sm:col-span-3"><Field label="Owner e-mail" htmlFor="owner" error={errs.ownerEmail} hint="The owner's account gets this home."><Input id="owner" type="email" value={f.ownerEmail} onChange={(e) => set("ownerEmail", e.target.value)} invalid={!!errs.ownerEmail} /></Field></div>}
            <div className="sm:col-span-6"><Field label="Street address" htmlFor="addr" error={errs.addressLine} hint="Start typing, then pick the address. City, state, ZIP and the map fill in."><AddressSearch id="addr" value={f.addressLine} onChange={(v) => set("addressLine", v)} onPick={pickAddress} invalid={!!errs.addressLine} placeholder="500 Story Rd" /></Field></div>
            <div className="sm:col-span-3"><Field label="City" htmlFor="city" error={errs.city}><Input id="city" value={f.city} onChange={(e) => set("city", e.target.value)} invalid={!!errs.city} /></Field></div>
            <div className="sm:col-span-1"><Field label="State" htmlFor="st" error={errs.state}><Input id="st" value={f.state} maxLength={2} onChange={(e) => set("state", e.target.value)} invalid={!!errs.state} /></Field></div>
            <div className="sm:col-span-2"><Field label="ZIP" htmlFor="zip" error={errs.zip}><Input id="zip" inputMode="numeric" value={f.zip} onChange={(e) => set("zip", e.target.value)} invalid={!!errs.zip} placeholder="95112" /></Field></div>
          </div>
        </Card>
        <Card>
          <CardHeader title="Residents" action={<Button type="button" size="sm" variant="secondary" onClick={() => set("residents", [...f.residents, { name: "" }])}><Plus size={14} />Add</Button>} />
          <div className="space-y-3 px-5 pb-5">
            {f.residents.map((r, i) => (
              <div key={i} className="grid grid-cols-[1fr_80px_auto] items-end gap-2">
                <Field label={`Resident ${i + 1}`} htmlFor={`rn${i}`}><Input id={`rn${i}`} value={r.name} onChange={(e) => set("residents", f.residents.map((x, k) => k === i ? { ...x, name: e.target.value } : x))} /></Field>
                <Field label="Age" htmlFor={`ra${i}`}><Input id={`ra${i}`} inputMode="numeric" value={r.age ?? ""} onChange={(e) => set("residents", f.residents.map((x, k) => k === i ? { ...x, age: e.target.value } : x))} /></Field>
                <Button type="button" variant="ghost" size="icon" aria-label={`Remove resident ${i + 1}`} onClick={() => set("residents", f.residents.filter((_, k) => k !== i))}><Trash2 size={16} /></Button>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardHeader title="Contacts" subtitle="At least one emergency contact." action={<Button type="button" size="sm" variant="secondary" onClick={() => set("contacts", [...f.contacts, { name: "", type: "family", phone: "", email: "", priority: f.contacts.length + 1 }])}><Plus size={14} />Add</Button>} />
          <div className="space-y-4 px-5 pb-5">
            {errs.contacts && <p className="text-sm text-st-red-ink" role="alert">{errs.contacts}</p>}
            {f.contacts.map((c, i) => (
              <div key={i} className="grid gap-2 rounded-lg border border-hairline p-3 sm:grid-cols-2">
                <Field label="Name" htmlFor={`cn${i}`} error={errs[`contacts.${i}.name`]}><Input id={`cn${i}`} value={c.name} invalid={!!errs[`contacts.${i}.name`]} onChange={(e) => set("contacts", f.contacts.map((x, k) => k === i ? { ...x, name: e.target.value } : x))} /></Field>
                <Field label="Type" htmlFor={`ct${i}`}><Select id={`ct${i}`} value={c.type} className="w-full" onChange={(e) => set("contacts", f.contacts.map((x, k) => k === i ? { ...x, type: e.target.value } : x))}>
                  {["emergency", "family", "caregiver", "doctor", "neighbor"].map((t) => <option key={t} value={t}>{t[0].toUpperCase() + t.slice(1)}</option>)}</Select></Field>
                <Field label="Phone" htmlFor={`cp${i}`}><Input id={`cp${i}`} value={c.phone} onChange={(e) => set("contacts", f.contacts.map((x, k) => k === i ? { ...x, phone: e.target.value } : x))} /></Field>
                <Field label="E-mail" htmlFor={`ce${i}`} error={errs[`contacts.${i}.email`]}><Input id={`ce${i}`} value={c.email} invalid={!!errs[`contacts.${i}.email`]} onChange={(e) => set("contacts", f.contacts.map((x, k) => k === i ? { ...x, email: e.target.value } : x))} /></Field>
                {f.contacts.length > 1 && <div className="sm:col-span-2"><Button type="button" size="sm" variant="ghost" onClick={() => set("contacts", f.contacts.filter((_, k) => k !== i))}><Trash2 size={14} />Remove contact</Button></div>}
              </div>
            ))}
          </div>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title={<span className="inline-flex items-center gap-2"><MapPin size={18} />Place on the map</span>} subtitle={f.lat ? "Drag the pin or click the map to move it. The address follows the pin." : "Pick an address above, or click the home on the map."} />
          <div className="px-5 pb-5">
            {needPin && <div className="mb-3"><Notice tone="warn">Click the home on the map.</Notice></div>}
            {pinNote && !needPin && <div className="mb-3" aria-live="polite"><Notice tone={pinNote.tone}>{pinNote.text}</Notice></div>}
            <div className="overflow-hidden rounded-lg border border-hairline">
              <MapContainer center={[f.lat ?? 37.329, f.lng ?? -121.888]} zoom={f.lat ? 15 : 12} className="h-72 w-full" aria-label="Click to place the home">
                <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                <ClickToPlace onPick={movePin} />
                <FlyTo to={flyTo} />
                {f.lat && f.lng && <Marker position={[f.lat, f.lng]} icon={pinIcon} draggable title="Home location: drag to move"
                  eventHandlers={{ dragend: (e) => { const p = e.target.getLatLng(); movePin(Number(p.lat.toFixed(6)), Number(p.lng.toFixed(6))); } }} />}
              </MapContainer>
            </div>
            {f.lat && f.lng && <p className="mt-2 font-mono text-sm tabular-nums text-muted">{f.lat}, {f.lng}</p>}
          </div>
        </Card>
        <div className="lg:col-span-2 space-y-3">
          {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => nav(-1)}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy ? "Saving…" : editing ? "Save home" : "Add home"}</Button>
          </div>
        </div>
      </form>
      {editing && <CloseHomeDialog open={closing} onOpenChange={setClosing} houseId={houseId!} name={house?.name ?? ""} />}
    </Page>
  );
}

function CloseHomeDialog({ open, onOpenChange, houseId, name }: { open: boolean; onOpenChange: (v: boolean) => void; houseId: string; name: string }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const [reason, setReason] = React.useState("");
  const [confirm, setConfirm] = React.useState("");
  const [err, setErr] = React.useState<string | null>(null);
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={`Close ${name}?`} description="Devices are deactivated. Data stay until the retention time ends.">
      <form className="space-y-4" onSubmit={async (e) => {
        e.preventDefault();
        try { await ApiClient.del(`/houses/${houseId}`, { reason }); toast.success(`${name} closed`); qc.invalidateQueries(); nav("/map"); }
        catch (e) { setErr(e instanceof ApiError ? e.message : "Could not close"); }
      }}>
        <Field label="Reason" htmlFor="creason"><Input id="creason" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <Field label={`Type ${houseId} to confirm`} htmlFor="cconf"><Input id="cconf" value={confirm} onChange={(e) => setConfirm(e.target.value)} /></Field>
        {err && <Notice tone="error">{err}</Notice>}
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" variant="danger" disabled={reason.trim().length < 3 || confirm !== houseId}>Close home</Button></div>
      </form>
    </Dialog>
  );
}
