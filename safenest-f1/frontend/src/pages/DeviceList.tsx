// Device list (F1.11, Template 8): the devices of a home with their state; Add, Update and Delete call the
// device manager (F2). Live device.state events update a row in place.
import * as React from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import { LayoutGrid, Pencil, Plus, Trash2, Wifi } from "lucide-react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import type { Device } from "@/api/types";
import { useDevices, useFloorplan, useHouse, useMe } from "@/hooks/api";
import { useHouseStore } from "@/store/HouseStore";
import { Button, Card, Empty, Input, PageHeader, Select, Skeleton } from "@/components/ui";
import { Page } from "@/components/motion";
import { HousePicker, useHouseChoice } from "@/components/HousePicker";
import { DeleteDeviceDialog, DeviceFormDialog } from "@/components/DeviceForms";
import { cn, labelOf, timeAgo } from "@/lib/status";
import { ErrorState } from "@/pages/Forbidden";

export default function DeviceListPage() {
  const params = useParams();
  const nav = useNavigate();
  const { houseId: chosen } = useHouseChoice(params.houseId);
  const houseId = params.houseId ?? chosen;
  const { data: me } = useMe();
  const { data, isLoading, error } = useDevices(houseId);
  const { data: fp } = useFloorplan(houseId);
  const { data: house } = useHouse(houseId);
  const live = useHouseStore((s) => s.devices);
  const [form, setForm] = React.useState<{ open: boolean; device: Device | null }>({ open: false, device: null });
  const [del, setDel] = React.useState<Device | null>(null);
  const [q, setQ] = React.useState("");
  const [state, setState] = React.useState("all");
  const can = me?.role === "device_team" || me?.role === "staff";
  const rooms = fp?.rooms ?? [];
  const roomName = Object.fromEntries(rooms.map((r) => [r.roomId, r.name]));

  if (error) return <ErrorState error={error} />;
  const items = (data?.items ?? []).map((d) => ({ ...d, state: (live[d.deviceId]?.state as Device["state"]) ?? d.state, flash: live[d.deviceId]?.at }))
    .filter((d) => (state === "all" || d.state === state) && (!q || `${d.name} ${d.deviceId} ${d.type} ${roomName[d.roomId] ?? ""}`.toLowerCase().includes(q.toLowerCase())));
  const test = async (d: Device) => {
    try {
      const r = await ApiClient.post<{ ok: boolean; signalDbm: number; latencyMs: number }>(`/devices/${d.deviceId}/wifi-test`);
      r.ok ? toast.success(`${d.name}: connection OK`, { description: `${r.signalDbm} dBm · ${r.latencyMs} ms` }) : toast.error(`${d.name} did not answer`);
    } catch (e) { toast.error(e instanceof ApiError ? e.message : "Test failed"); }
  };

  return (
    <Page>
      <PageHeader title="Devices" subtitle={house ? `${house.name} · ${house.address}` : undefined}
        actions={<>
          <HousePicker value={houseId} onChange={(h) => nav(`/houses/${h}/devices`)} />
          <Button asChild variant="secondary"><Link to={`/houses/${houseId}/floor`}><LayoutGrid size={16} />Floor map</Link></Button>
          {can && <Button onClick={() => setForm({ open: true, device: null })} disabled={!rooms.length}><Plus size={16} />Add device</Button>}
        </>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search devices" aria-label="Search devices" className="w-full sm:w-72" />
        <Select value={state} onChange={(e) => setState(e.target.value)} aria-label="Filter by state">
          <option value="all">All states</option><option value="online">Online</option><option value="degraded">Weak signal</option><option value="offline">Offline</option>
        </Select>
      </div>
      <Card className="overflow-hidden">
        {isLoading ? <div className="space-y-2 p-4">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-12" />)}</div> : items.length === 0 ? (
          <Empty title="No devices yet" action={can ? <Button onClick={() => setForm({ open: true, device: null })}><Plus size={16} />Add the first device</Button> : undefined}>Add the first device.</Empty>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-hairline bg-surface-2 text-sm text-muted">
                <tr><th className="px-4 py-3 font-medium">Device</th><th className="px-4 py-3 font-medium">Room</th><th className="px-4 py-3 font-medium">State</th><th className="px-4 py-3 font-medium">Signal</th><th className="px-4 py-3 font-medium">Last seen</th><th className="px-4 py-3 font-medium">Firmware</th>{can && <th className="px-4 py-3"><span className="sr-only">Actions</span></th>}</tr>
              </thead>
              <tbody>
                <AnimatePresence initial={false}>
                  {items.map((d) => (
                    <motion.tr key={d.deviceId} layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="border-b border-hairline last:border-0 hover:bg-surface-2/60">
                      <td className="px-4 py-3"><span className="block font-medium text-ink">{d.name}</span><span className="text-xs font-mono text-muted">{d.deviceId} · {labelOf(d.type)}</span></td>
                      <td className="px-4 py-3 text-body">{roomName[d.roomId] ?? d.roomId}</td>
                      <td className="px-4 py-3"><StateChip state={d.state} key={`${d.deviceId}-${d.state}`} /></td>
                      <td className="px-4 py-3 tabular-nums text-body">{d.signalDbm ? `${d.signalDbm} dBm` : "—"}</td>
                      <td className="px-4 py-3 text-body">{timeAgo(d.lastSeen)}</td>
                      <td className="px-4 py-3 font-mono text-sm text-body">{d.firmware}</td>
                      {can && <td className="px-2 py-2 text-right whitespace-nowrap">
                        <Button size="icon" variant="ghost" onClick={() => test(d)} aria-label={`Test connection of ${d.name}`}><Wifi size={16} /></Button>
                        <Button size="icon" variant="ghost" onClick={() => setForm({ open: true, device: d })} aria-label={`Update ${d.name}`}><Pencil size={16} /></Button>
                        <Button size="icon" variant="ghost" onClick={() => setDel(d)} aria-label={`Delete ${d.name}`}><Trash2 size={16} /></Button>
                      </td>}
                    </motion.tr>
                  ))}
                </AnimatePresence>
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {houseId && <DeviceFormDialog open={form.open} onOpenChange={(v) => setForm((f) => ({ ...f, open: v }))} houseId={houseId} rooms={rooms} device={form.device} />}
      {houseId && <DeleteDeviceDialog open={!!del} onOpenChange={(v) => !v && setDel(null)} device={del} houseId={houseId} />}
    </Page>
  );
}

function StateChip({ state }: { state: string }) {
  const style = state === "online" ? "bg-st-green-soft text-st-green-ink" : state === "degraded" ? "bg-st-yellow-soft text-st-yellow-ink" : "bg-st-gray-soft text-st-gray-ink";
  return (
    <motion.span initial={{ scale: 0.85, opacity: 0.4 }} animate={{ scale: 1, opacity: 1 }} className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-sm font-medium", style)}>
      <span className={cn("h-2 w-2 rounded-full", state === "online" ? "bg-st-green" : state === "degraded" ? "bg-st-yellow" : "border-2 border-st-gray")} />
      {state === "degraded" ? "Weak signal" : labelOf(state)}
    </motion.span>
  );
}
