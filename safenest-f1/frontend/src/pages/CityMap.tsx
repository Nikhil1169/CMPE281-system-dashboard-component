// City map (F1.3, Template 2): every home the user may see as a pin (red / yellow / green / gray,
// each with its own shape), filter by status, search by name or address, house card, add a home.
// Live: a house.status event changes only that pin; the color cross-fades and the pin pulses briefly;
// red pins keep a soft pulse.
import * as React from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { MapContainer, Marker, TileLayer, useMap } from "react-leaflet";
import L from "leaflet";
import { AnimatePresence, motion } from "motion/react";
import { LayoutGrid, Pencil, Plus, Search, X, House as HouseIcon, List } from "lucide-react";
import type { Marker as MarkerT, Status } from "@/api/types";
import { useMarkers, useMe } from "@/hooks/api";
import { useHouseStore } from "@/store/HouseStore";
import { STATUS, STATUS_ORDER, cn } from "@/lib/status";
import { Button, Card, Empty, Input, PageHeader, Skeleton } from "@/components/ui";
import { Shape, StatusBadge } from "@/components/status/StatusShape";
import { NumberTicker, Page } from "@/components/motion";
import { ErrorState } from "@/pages/Forbidden";

const SJ: [number, number] = [37.3290, -121.8880];

function pinHtml(status: Status, name: string) {
  const shapes = `
    <svg width="26" height="26" viewBox="0 0 20 20" aria-hidden="true">
      <g class="s s-red"><polygon points="6,1 14,1 19,6 19,14 14,19 6,19 1,14 1,6" fill="${STATUS.red.color}" stroke="white" stroke-width="1.5"/></g>
      <g class="s s-yellow"><polygon points="10,1 19.5,18.5 0.5,18.5" fill="${STATUS.yellow.color}" stroke="white" stroke-width="1.5"/></g>
      <g class="s s-green"><circle cx="10" cy="10" r="8" fill="${STATUS.green.color}" stroke="white" stroke-width="1.5"/></g>
      <g class="s s-gray"><circle cx="10" cy="10" r="7" fill="white" stroke="${STATUS.gray.color}" stroke-width="3"/></g>
    </svg>`;
  return `<div class="sn-pin" data-status="${status}" role="img" aria-label="${name}: ${STATUS[status].word}"><span class="sn-pulse"></span>${shapes}</div>`;
}

function useStyleOnce() {
  React.useEffect(() => {
    const id = "sn-pin-style";
    if (document.getElementById(id)) return;
    const s = document.createElement("style");
    s.id = id;
    s.textContent = `.sn-pin{position:relative;width:26px;height:26px;cursor:pointer}.sn-pin svg{position:relative}.sn-pin .s{opacity:0;transform:scale(.5);transform-origin:10px 10px;transition:opacity .45s ease,transform .45s cubic-bezier(.16,1,.3,1)}
    .sn-pin[data-status=red] .s-red,.sn-pin[data-status=yellow] .s-yellow,.sn-pin[data-status=green] .s-green,.sn-pin[data-status=gray] .s-gray{opacity:1;transform:scale(1)}
    .sn-pin svg{transition:transform .45s cubic-bezier(.16,1,.3,1)}
    .sn-pin[data-status=green] svg,.sn-pin[data-status=gray] svg{transform:scale(.62)}
    .sn-pin[data-status=yellow] svg{transform:scale(.95)}.sn-pin[data-status=red] svg{transform:scale(1.12)}
    .sn-pin.selected{transform:scale(1.3)}.sn-pin.selected svg{filter:drop-shadow(0 2px 6px rgb(0 0 0 / .35))}`;
    document.head.appendChild(s);
  }, []);
}

/** One pin. The icon element is created once; live changes only flip data-status so CSS animates the change. */
function Pin({ m, live, selected, onSelect }: { m: MarkerT; live?: { status?: Status; flashAt?: number }; selected: boolean; onSelect: (m: MarkerT) => void }) {
  const ref = React.useRef<L.Marker>(null);
  const icon = React.useMemo(() => L.divIcon({ className: "sn-icon", html: pinHtml(m.status, m.name), iconSize: [26, 26], iconAnchor: [13, 13] }), [m.houseId]); // eslint-disable-line
  const status = live?.status ?? m.status;
  React.useEffect(() => {
    const el = ref.current?.getElement()?.querySelector(".sn-pin") as HTMLElement | null;
    if (!el) return;
    el.dataset.status = status;
    el.setAttribute("aria-label", `${m.name}: ${STATUS[status].word}`);
    el.classList.toggle("selected", selected);
  }, [status, selected, m.name]);
  React.useEffect(() => {
    if (!live?.flashAt) return;
    const el = ref.current?.getElement()?.querySelector(".sn-pin") as HTMLElement | null;
    if (!el) return;
    el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash");
    const t = setTimeout(() => el.classList.remove("flash"), 2800);
    return () => clearTimeout(t);
  }, [live?.flashAt]);
  return (
    <Marker ref={ref} position={[m.lat, m.lng]} icon={icon} keyboard title={`${m.name} — ${STATUS[status].word}`} zIndexOffset={status === "red" ? 1000 : status === "yellow" ? 500 : 0}
      eventHandlers={{ click: () => onSelect(m), keypress: () => onSelect(m) }} />
  );
}

function FlyTo({ target }: { target: MarkerT | null }) {
  const map = useMap();
  React.useEffect(() => { if (target) map.flyTo([target.lat, target.lng], Math.max(map.getZoom(), 14), { duration: 0.6 }); }, [target, map]);
  return null;
}

export default function CityMapPage() {
  useStyleOnce();
  const [sp, setSp] = useSearchParams();
  const nav = useNavigate();
  const { data: me } = useMe();
  const filter = (sp.get("status")?.split(",").filter(Boolean) ?? []) as Status[];
  const [q, setQ] = React.useState(sp.get("q") ?? "");
  const [query, setQuery] = React.useState(sp.get("q") ?? "");
  React.useEffect(() => { const t = setTimeout(() => setQuery(q), 250); return () => clearTimeout(t); }, [q]);
  React.useEffect(() => { setQ(sp.get("q") ?? ""); }, [sp]);
  const { data, isLoading, error } = useMarkers(filter, query);
  const live = useHouseStore((s) => s.houses);
  const [sel, setSel] = React.useState<MarkerT | null>(null);
  const [showList, setShowList] = React.useState(false);

  // live counts: start from the server counts and move houses whose color changed live
  const counts = React.useMemo(() => {
    const c = { ...(data?.counts ?? { red: 0, yellow: 0, green: 0, gray: 0 }) };
    for (const m of data?.items ?? []) {
      const ls = live[m.houseId]?.status;
      if (ls && ls !== m.status) { c[m.status] -= 1; c[ls] += 1; }
    }
    return c;
  }, [data, live]);

  const toggle = (s: Status) => {
    const next = filter.includes(s) ? filter.filter((x) => x !== s) : [...filter, s];
    const n = new URLSearchParams(sp);
    if (next.length) n.set("status", next.join(",")); else n.delete("status");
    setSp(n, { replace: true });
  };
  const items = (data?.items ?? []).filter((m) => !filter.length || filter.includes((live[m.houseId]?.status ?? m.status) as Status));
  const canAdd = me?.role === "owner" || me?.role === "staff";
  const selLive = sel ? { ...sel, status: (live[sel.houseId]?.status ?? sel.status) as Status } : null;

  if (error) return <ErrorState error={error} />;
  return (
    <Page>
      <PageHeader
        title="Homes in San Jose"
        subtitle={me?.role === "staff" ? "Every home on the platform" : me?.role === "device_team" ? "Homes assigned to you" : "Your homes"}
        actions={<>
          <Button variant="secondary" onClick={() => setShowList((v) => !v)} aria-pressed={showList}><List size={16} />{showList ? "Hide list" : "List view"}</Button>
          {canAdd && <Button onClick={() => nav("/houses/new")}><Plus size={16} />Add a home</Button>}
        </>}
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-80">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or address" aria-label="Search homes" className="pl-9" />
        </div>
        <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-2">
          {STATUS_ORDER.map((s) => {
            const on = filter.includes(s);
            return (
              <button key={s} onClick={() => toggle(s)} aria-pressed={on}
                className={cn("inline-flex h-11 items-center gap-2 rounded-full border px-4 text-[15px] transition-[background-color,border-color,transform] active:scale-95 cursor-pointer",
                  on ? "border-transparent" : "border-hairline-strong bg-surface hover:border-ink/30")}
                style={on ? { background: STATUS[s].soft, color: STATUS[s].ink } : undefined}>
                <Shape shape={STATUS[s].shape} color={STATUS[s].color} size={12} />
                {STATUS[s].word}
                <NumberTicker value={counts[s] ?? 0} className="font-semibold tabular-nums" />
              </button>
            );
          })}
          {filter.length > 0 && <Button variant="ghost" onClick={() => { const n = new URLSearchParams(sp); n.delete("status"); setSp(n); }}>Clear</Button>}
        </div>
      </div>

      <div className={cn("grid gap-4", showList ? "lg:grid-cols-[1fr_360px]" : "")}>
        <Card className="relative overflow-hidden">
          {isLoading && <Skeleton className="absolute inset-0 z-[500] rounded-xl" />}
          <MapContainer center={SJ} zoom={12} className="h-[calc(100vh-260px)] min-h-[440px] w-full" scrollWheelZoom aria-label="Map of homes">
            <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
            {items.map((m) => <Pin key={m.houseId} m={m} live={live[m.houseId]} selected={sel?.houseId === m.houseId} onSelect={setSel} />)}
            <FlyTo target={sel} />
          </MapContainer>
          {!isLoading && items.length === 0 && (
            <div className="absolute inset-x-0 top-6 z-[500] mx-auto w-fit rounded-xl bg-surface px-5 py-3 shadow-pop text-[15px]">
              No homes match. {filter.length ? "Clear the filter or search for another name." : canAdd ? "Add your first home." : ""}
            </div>
          )}
          <AnimatePresence>
            {selLive && <HouseCard key={selLive.houseId} m={selLive} role={me?.role} onClose={() => setSel(null)} />}
          </AnimatePresence>
          <Legend />
        </Card>
        {showList && (
          <Card className="max-h-[calc(100vh-260px)] overflow-y-auto">
            <ul aria-label="Homes" className="divide-y divide-hairline">
              {items.map((m) => {
                const st = (live[m.houseId]?.status ?? m.status) as Status;
                return (
                  <li key={m.houseId}>
                    <button onClick={() => setSel(m)} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-2 active:bg-surface-3 cursor-pointer">
                      <Shape shape={STATUS[st].shape} color={STATUS[st].color} size={14} />
                      <span className="min-w-0 flex-1"><span className="block truncate font-medium text-ink">{m.name}</span><span className="block truncate text-sm text-muted">{m.address}</span></span>
                      <span className="text-sm text-muted">{STATUS[st].word}</span>
                    </button>
                  </li>
                );
              })}
              {items.length === 0 && <Empty title="No homes match" />}
            </ul>
          </Card>
        )}
      </div>
    </Page>
  );
}

function HouseCard({ m, role, onClose }: { m: MarkerT; role?: string; onClose: () => void }) {
  return (
    <motion.div initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 16 }} transition={{ duration: 0.2 }}
      className="absolute right-3 top-3 z-[600] w-[min(340px,calc(100%-24px))] rounded-xl bg-surface p-5 shadow-pop" role="dialog" aria-label={`House card: ${m.name}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs font-mono text-muted">{m.houseId}</p>
          <h3 className="truncate text-lg font-semibold text-ink">{m.name}</h3>
          <p className="text-sm text-muted">{m.address}</p>
        </div>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close house card"><X size={18} /></Button>
      </div>
      <div className="mt-3"><StatusBadge status={m.status} /></div>
      {m.note && <p className="mt-2 text-sm text-st-gray-ink">{m.note}</p>}
      <dl className="mt-4 grid grid-cols-2 gap-3">
        <div className="rounded-lg bg-surface-2 p-3"><dt className="text-xs text-muted">Open alerts</dt><dd className="text-xl font-semibold text-ink">{m.openAlerts}</dd></div>
        <div className="rounded-lg bg-surface-2 p-3"><dt className="text-xs text-muted">Devices online</dt><dd className="text-xl font-semibold text-ink">{m.devicesOnline} / {m.devicesTotal}</dd></div>
      </dl>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button asChild><Link to={`/houses/${m.houseId}/floor`}><LayoutGrid size={16} />Open floor map</Link></Button>
        {(role === "owner" || role === "staff") && <Button asChild variant="secondary"><Link to={`/houses/${m.houseId}/edit`}><Pencil size={16} />Edit</Link></Button>}
        {(role === "owner" || role === "staff") && <Button asChild variant="ghost"><Link to={`/home/${m.houseId}`}><HouseIcon size={16} />Summary</Link></Button>}
      </div>
    </motion.div>
  );
}

function Legend() {
  return (
    <div className="absolute bottom-3 left-3 z-[500] flex flex-wrap gap-3 rounded-lg bg-surface/95 px-3 py-2 text-[13px] shadow-card">
      {STATUS_ORDER.map((s) => (
        <span key={s} className="inline-flex items-center gap-1.5 text-body"><Shape shape={STATUS[s].shape} color={STATUS[s].color} size={11} />{STATUS[s].word}</span>
      ))}
    </div>
  );
}
