// Home floor map (F1.4, Template 3): rooms colored by status, devices as icons at their x and y,
// open a room to see its devices and alerts, add / update / delete devices, and (device team, staff)
// drag rooms and devices on a grid and save the layout (PUT /floorplan).
import * as React from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Camera, Cpu, DoorOpen, Droplets, Flame, Mic, Move, Pencil, Plus, Radar, SlidersHorizontal, Trash2, Wifi, X } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import type { Device, Room, Status } from "@/api/types";
import { useAlerts, useFloorplan, useHouse, useMe } from "@/hooks/api";
import { useHouseStore } from "@/store/HouseStore";
import { STATUS, labelOf, timeAgo, cn } from "@/lib/status";
import { Button, Card, Notice, PageHeader, Skeleton } from "@/components/ui";
import { SeverityBadge, Shape, StatusBadge } from "@/components/status/StatusShape";
import { Page } from "@/components/motion";
import { HousePicker, useHouseChoice } from "@/components/HousePicker";
import { DeleteDeviceDialog, DeviceFormDialog } from "@/components/DeviceForms";
import { ErrorState } from "@/pages/Forbidden";

const W = 1000, H = 620;
const DEV_ICON: Record<string, React.ElementType> = { camera: Camera, microphone: Mic, motion: Radar, door_sensor: DoorOpen, smoke_detector: Flame, water_leak: Droplets };

export default function FloorMapPage() {
  const params = useParams();
  const nav = useNavigate();
  const { houseId: chosen } = useHouseChoice(params.houseId);
  const houseId = params.houseId ?? chosen;
  const { data: me } = useMe();
  const { data: fp, isLoading, error } = useFloorplan(houseId);
  const { data: house } = useHouse(houseId);
  const liveDevices = useHouseStore((s) => s.devices);
  const [sel, setSel] = React.useState<string | null>(null);
  const [edit, setEdit] = React.useState(false);
  const [draft, setDraft] = React.useState<{ rooms: Record<string, Room>; devices: Record<string, Device> } | null>(null);
  const [devForm, setDevForm] = React.useState<{ open: boolean; device: Device | null }>({ open: false, device: null });
  const [delDev, setDelDev] = React.useState<Device | null>(null);
  const qc = useQueryClient();
  const canEditLayout = me?.role === "device_team" || me?.role === "staff";
  const canDevices = me?.role === "device_team" || me?.role === "staff";

  React.useEffect(() => { if (!params.houseId && houseId) nav(`/houses/${houseId}/floor`, { replace: true }); }, [params.houseId, houseId, nav]);

  if (error) return <ErrorState error={error} />;
  if (isLoading || !fp) return <div className="space-y-4"><Skeleton className="h-9 w-72" /><Skeleton className="h-[520px]" /></div>;

  const rooms = draft ? Object.values(draft.rooms) : fp.rooms;
  const devices = (draft ? Object.values(draft.devices) : fp.devices).map((d) => ({ ...d, state: (liveDevices[d.deviceId]?.state as Device["state"]) ?? d.state }));
  const selected = rooms.find((r) => r.roomId === sel) ?? null;

  const startEdit = () => {
    setDraft({ rooms: Object.fromEntries(fp.rooms.map((r) => [r.roomId, { ...r }])), devices: Object.fromEntries(fp.devices.map((d) => [d.deviceId, { ...d }])) });
    setEdit(true);
  };
  const save = async () => {
    if (!draft) return;
    try {
      await ApiClient.put(`/houses/${houseId}/floorplan`, {
        floor: fp.floor,
        rooms: Object.values(draft.rooms).map(({ roomId, floor, x, y, w, h }) => ({ roomId, floor, x, y, w, h })),
        devices: Object.values(draft.devices).map(({ deviceId, x, y, roomId }) => ({ deviceId, x, y, roomId })),
      });
      toast.success("Layout saved");
      setEdit(false); setDraft(null);
      qc.invalidateQueries({ queryKey: ["floorplan", houseId] });
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Could not save the layout"); }
  };

  return (
    <Page>
      <PageHeader
        title={<span className="inline-flex flex-wrap items-center gap-3">{house?.name ?? houseId} <span className="text-base font-normal"><StatusBadge status={(house?.status === "closed" ? "gray" : house?.status ?? "gray") as Status} /></span></span>}
        subtitle={<>Floor {fp.floor} · {house?.address}</>}
        actions={<>
          {!params.houseId || me?.role !== "owner" ? <HousePicker value={houseId} onChange={(h) => nav(`/houses/${h}/floor`)} /> : null}
          {canDevices && !edit && <Button variant="secondary" asChild><Link to={`/houses/${houseId}/devices`}><Cpu size={16} />Device list</Link></Button>}
          {canEditLayout && !edit && <Button variant="secondary" onClick={startEdit}><Move size={16} />Edit layout</Button>}
          {edit && <><Button variant="secondary" onClick={() => { setEdit(false); setDraft(null); }}>Cancel</Button><Button onClick={save}>Save layout</Button></>}
        </>}
      />
      {fp.notice && <div className="mb-4"><Notice tone="warn">{fp.notice}</Notice></div>}
      {edit && <div className="mb-4"><Notice>Drag rooms and devices to move them. They snap to a grid. Rooms may not overlap.</Notice></div>}
      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <Card className="p-3">
          <Plan rooms={rooms} devices={devices} selected={sel} onSelect={(id) => setSel(id)} edit={edit}
            onMoveRoom={(id, x, y) => setDraft((d) => d && ({ ...d, rooms: { ...d.rooms, [id]: { ...d.rooms[id], x, y } } }))}
            onMoveDevice={(id, x, y) => setDraft((d) => {
              if (!d) return d;
              const inside = Object.values(d.rooms).find((r) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h);
              return { ...d, devices: { ...d.devices, [id]: { ...d.devices[id], x, y, roomId: inside?.roomId ?? d.devices[id].roomId } } };
            })} />
          <div className="mt-3 flex flex-wrap gap-4 px-2 text-[13px] text-body">
            {(["red", "yellow", "green", "gray"] as Status[]).map((s) => <span key={s} className="inline-flex items-center gap-1.5"><Shape shape={STATUS[s].shape} color={STATUS[s].color} size={11} />{STATUS[s].word}</span>)}
            <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-st-green" />Device online</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full border-2 border-st-gray" />Device offline</span>
          </div>
        </Card>
        <AnimatePresence mode="wait">
          {selected ? (
            <RoomPanel key={selected.roomId} houseId={houseId!} room={selected} devices={devices.filter((d) => d.roomId === selected.roomId)} canDevices={!!canDevices}
              onClose={() => setSel(null)} onAdd={() => setDevForm({ open: true, device: null })} onEdit={(d) => setDevForm({ open: true, device: d })} onDelete={setDelDev} />
          ) : (
            <motion.div key="hint" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <Card className="p-6">
                <p className="font-medium text-ink">Open a room</p>
                <p className="mt-1 text-sm text-muted">Click a room on the plan to see its devices, its open alerts and what it monitors.</p>
                <ul className="mt-4 space-y-1">
                  {rooms.map((r) => (
                    <li key={r.roomId}><button onClick={() => setSel(r.roomId)} className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left hover:bg-surface-2 cursor-pointer">
                      <Shape shape={STATUS[r.status].shape} color={STATUS[r.status].color} size={11} /><span className="flex-1 text-[15px] text-ink">{r.name}</span>
                      {r.openAlerts > 0 && <span className="text-sm text-st-red-ink">{r.openAlerts} open</span>}
                    </button></li>
                  ))}
                </ul>
              </Card>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <DeviceFormDialog open={devForm.open} onOpenChange={(v) => setDevForm((f) => ({ ...f, open: v }))} houseId={houseId!} rooms={fp.rooms} device={devForm.device} defaultRoom={sel ?? undefined} />
      <DeleteDeviceDialog open={!!delDev} onOpenChange={(v) => !v && setDelDev(null)} device={delDev} houseId={houseId!} />
    </Page>
  );
}

function Plan({ rooms, devices, selected, onSelect, edit, onMoveRoom, onMoveDevice }: {
  rooms: Room[]; devices: Device[]; selected: string | null; onSelect: (id: string) => void; edit: boolean;
  onMoveRoom: (id: string, x: number, y: number) => void; onMoveDevice: (id: string, x: number, y: number) => void;
}) {
  const svg = React.useRef<SVGSVGElement>(null);
  const drag = React.useRef<{ kind: "room" | "device"; id: string; dx: number; dy: number } | null>(null);
  const toUnit = (e: React.PointerEvent) => {
    const r = svg.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
  };
  const snap = (v: number) => Math.round(v * 100) / 100;
  return (
    <svg ref={svg} viewBox={`0 0 ${W} ${H}`} className="h-auto w-full touch-none select-none" role="group" aria-label="Floor plan"
      onPointerMove={(e) => {
        if (!drag.current) return;
        const p = toUnit(e);
        const d = drag.current;
        if (d.kind === "room") onMoveRoom(d.id, snap(Math.max(0, p.x - d.dx)), snap(Math.max(0, p.y - d.dy)));
        else onMoveDevice(d.id, snap(Math.min(1, Math.max(0, p.x))), snap(Math.min(1, Math.max(0, p.y))));
      }}
      onPointerUp={() => { drag.current = null; }} onPointerLeave={() => { drag.current = null; }}>
      {edit && <defs><pattern id="grid" width={W / 20} height={H / 20} patternUnits="userSpaceOnUse"><path d={`M ${W / 20} 0 L 0 0 0 ${H / 20}`} fill="none" stroke="var(--hairline)" strokeWidth="1" /></pattern></defs>}
      <rect width={W} height={H} rx="14" fill={edit ? "url(#grid)" : "var(--surface-2)"} />
      {rooms.map((r) => {
        const st = STATUS[r.status];
        const isSel = selected === r.roomId;
        return (
          <g key={r.roomId} tabIndex={0} role="button" aria-label={`${r.name}: ${st.word}${r.openAlerts ? `, ${r.openAlerts} open alerts` : ""}`}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect(r.roomId)}
            onClick={() => !edit && onSelect(r.roomId)}
            onPointerDown={(e) => { if (!edit) return; const p = toUnit(e); drag.current = { kind: "room", id: r.roomId, dx: p.x - r.x, dy: p.y - r.y }; }}
            className={cn("outline-none", edit ? "cursor-move" : "cursor-pointer")}>
            <motion.rect x={r.x * W + 4} y={r.y * H + 4} width={r.w * W - 8} height={r.h * H - 8} rx="10"
              initial={false}
              animate={{ fill: r.status === "green" ? "var(--surface)" : st.soft, stroke: isSel ? "var(--accent)" : r.status === "green" ? "var(--hairline-strong)" : st.color }}
              transition={{ duration: 0.45 }} strokeWidth={isSel ? 3 : 1.5} className="hover:brightness-[0.98]" />
            {r.status === "red" && <motion.rect x={r.x * W + 4} y={r.y * H + 4} width={r.w * W - 8} height={r.h * H - 8} rx="10" fill="none" stroke={st.color} strokeWidth="3"
              animate={{ opacity: [0.7, 0, 0.7] }} transition={{ duration: 1.8, repeat: Infinity }} />}
            <g transform={`translate(${r.x * W + 18}, ${r.y * H + 26})`}>
              <g transform="translate(0,-12)"><StatusGlyph status={r.status} /></g>
              <text x="22" y="0" fontSize="17" fontWeight="600" fill="var(--ink)">{r.name}</text>
              <text x="22" y="22" fontSize="14" fill="var(--muted)">{st.word}{r.openAlerts ? ` · ${r.openAlerts} open` : ""}{r.cameraLocked ? " · camera locked" : ""}</text>
            </g>
          </g>
        );
      })}
      {devices.map((d) => {
        const Icon = DEV_ICON[d.type] ?? Cpu;
        const off = d.state === "offline";
        return (
          <g key={d.deviceId} transform={`translate(${d.x * W}, ${d.y * H})`} className={edit ? "cursor-grab" : ""}
            onPointerDown={(e) => { if (!edit) return; e.stopPropagation(); drag.current = { kind: "device", id: d.deviceId, dx: 0, dy: 0 }; }}>
            <title>{`${d.name} (${d.deviceId}): ${d.state}`}</title>
            <motion.circle r="17" initial={false} animate={{ fill: off ? "var(--surface)" : "var(--surface)", stroke: off ? "var(--gray)" : d.state === "degraded" ? "var(--yellow)" : "var(--green)" }} strokeWidth="2.5" strokeDasharray={off ? "4 3" : undefined} transition={{ duration: 0.4 }} />
            <foreignObject x="-9" y="-9" width="18" height="18"><Icon size={18} color={off ? "var(--gray)" : "var(--ink)"} /></foreignObject>
          </g>
        );
      })}
    </svg>
  );
}

function StatusGlyph({ status }: { status: Status }) {
  const c = STATUS[status].color;
  if (status === "red") return <polygon points="5,0 11,0 16,5 16,11 11,16 5,16 0,11 0,5" fill={c} />;
  if (status === "yellow") return <polygon points="8,0 16,15 0,15" fill={c} />;
  if (status === "green") return <circle cx="8" cy="8" r="7" fill={c} />;
  return <circle cx="8" cy="8" r="6" fill="none" stroke={c} strokeWidth="2.5" />;
}

function RoomPanel({ houseId, room, devices, canDevices, onClose, onAdd, onEdit, onDelete }: {
  houseId: string; room: Room; devices: Device[]; canDevices: boolean; onClose: () => void; onAdd: () => void; onEdit: (d: Device) => void; onDelete: (d: Device) => void;
}) {
  const { data: alerts } = useAlerts({ houseId, roomId: room.roomId, status: "new,notified,escalated,acknowledged", size: 10 });
  const test = async (d: Device) => {
    try {
      const r = await ApiClient.post<{ ok: boolean; signalDbm: number; latencyMs: number }>(`/devices/${d.deviceId}/wifi-test`);
      r.ok ? toast.success(`${d.name}: connection OK`, { description: `${r.signalDbm} dBm · ${r.latencyMs} ms` }) : toast.error(`${d.name} did not answer`);
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Test failed"); }
  };
  return (
    <motion.div initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 12 }} transition={{ duration: 0.2 }}>
      <Card className="p-5">
        <div className="flex items-start justify-between">
          <div><p className="text-xs font-mono text-muted">{room.roomId} · {labelOf(room.type)}</p><h2 className="text-xl font-semibold text-ink">{room.name}</h2></div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close room"><X size={18} /></Button>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2"><StatusBadge status={room.status} />
          <span className="text-sm text-muted">Audio {room.audioOn ? "on" : "off"} · Camera {room.cameraLocked ? "locked off" : room.cameraOn ? "on" : "off"}{room.applyState === "pending" ? " · applying…" : ""}</span></div>
        <Button asChild variant="secondary" className="mt-4 w-full"><Link to={`/houses/${houseId}/rooms/${room.roomId}`}><SlidersHorizontal size={16} />Room monitoring profile</Link></Button>

        <h3 className="mt-6 text-sm font-semibold text-ink">Open alerts</h3>
        <ul className="mt-2 space-y-1">
          {(alerts?.items ?? []).map((a) => (
            <li key={a.alertId}><Link to={`/alerts/${a.alertId}`} className="flex items-center gap-2 rounded-lg px-2 py-2 hover:bg-surface-2">
              <SeverityBadge severity={a.severity} /><span className="flex-1 text-[15px] text-ink">{labelOf(a.type)}</span><span className="text-sm text-muted">{timeAgo(a.time)}</span></Link></li>
          ))}
          {alerts && alerts.items.length === 0 && <li className="px-2 text-sm text-muted">No open alerts in this room.</li>}
        </ul>

        <div className="mt-6 flex items-center justify-between"><h3 className="text-sm font-semibold text-ink">Devices ({devices.length})</h3>
          {canDevices && <Button size="sm" variant="secondary" onClick={onAdd}><Plus size={14} />Add device</Button>}</div>
        <ul className="mt-2 divide-y divide-hairline">
          {devices.map((d) => (
            <li key={d.deviceId} className="flex items-center gap-2 py-2.5">
              <span className={cn("h-2.5 w-2.5 rounded-full", d.state === "online" ? "bg-st-green" : d.state === "degraded" ? "bg-st-yellow" : "border-2 border-st-gray")} aria-hidden />
              <span className="min-w-0 flex-1"><span className="block truncate text-[15px] text-ink">{d.name}</span><span className="block text-xs text-muted">{d.deviceId} · {labelOf(d.state)}{d.signalDbm ? ` · ${d.signalDbm} dBm` : ""}</span></span>
              {canDevices && <>
                <Button size="icon" variant="ghost" onClick={() => test(d)} aria-label={`Test connection of ${d.name}`}><Wifi size={16} /></Button>
                <Button size="icon" variant="ghost" onClick={() => onEdit(d)} aria-label={`Update ${d.name}`}><Pencil size={16} /></Button>
                <Button size="icon" variant="ghost" onClick={() => onDelete(d)} aria-label={`Delete ${d.name}`}><Trash2 size={16} /></Button>
              </>}
            </li>
          ))}
          {devices.length === 0 && <li className="py-3 text-sm text-muted">No devices yet. {canDevices ? "Add the first device." : ""}</li>}
        </ul>
      </Card>
    </motion.div>
  );
}
