// Add, update and delete forms of the device manager (F1.11). Delete asks for a reason and a confirmation (5.1).
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiClient, ApiError } from "@/api/ApiClient";
import type { Device, Room } from "@/api/types";
import { Button, Dialog, Field, Input, Notice, Select } from "@/components/ui";
import { labelOf } from "@/lib/status";

export const DEVICE_TYPES = ["camera", "microphone", "motion", "door_sensor", "smoke_detector", "water_leak", "hub"];

export function DeviceFormDialog({ open, onOpenChange, houseId, rooms, device, defaultRoom }: {
  open: boolean; onOpenChange: (v: boolean) => void; houseId: string; rooms: Pick<Room, "roomId" | "name" | "x" | "y" | "w" | "h">[]; device?: Device | null; defaultRoom?: string;
}) {
  const qc = useQueryClient();
  const [type, setType] = React.useState(device?.type ?? "motion");
  const [name, setName] = React.useState(device?.name ?? "");
  const [roomId, setRoomId] = React.useState(device?.roomId ?? defaultRoom ?? rooms[0]?.roomId ?? "");
  const [err, setErr] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  React.useEffect(() => {
    if (open) { setType(device?.type ?? "motion"); setName(device?.name ?? ""); setRoomId(device?.roomId ?? defaultRoom ?? rooms[0]?.roomId ?? ""); setErr(null); }
  }, [open, device, defaultRoom, rooms]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    const room = rooms.find((r) => r.roomId === roomId);
    try {
      if (device) {
        const moved = room && device.roomId !== roomId ? { x: room.x + room.w / 2, y: room.y + room.h / 2 } : {};
        await ApiClient.put(`/devices/${device.deviceId}`, { name, type, roomId, ...moved });
        toast.success(`${name || labelOf(type)} updated`);
      } else {
        const d = await ApiClient.post<Device>(`/houses/${houseId}/devices`, { type, name: name || undefined, roomId, x: room ? room.x + room.w / 2 : 0.5, y: room ? room.y + room.h * 0.7 : 0.5 });
        toast.success(`${d.name} added`, { description: d.deviceId });
      }
      qc.invalidateQueries({ queryKey: ["devices", houseId] });
      qc.invalidateQueries({ queryKey: ["floorplan", houseId] });
      onOpenChange(false);
    } catch (e) { setErr(e instanceof ApiError ? e.message : "Could not save the device"); } finally { setBusy(false); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={device ? `Update ${device.name}` : "Add a device"} description={device ? device.deviceId : "The device manager registers it and it appears on the floor map."}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Type" htmlFor="dtype"><Select id="dtype" value={type} onChange={(e) => setType(e.target.value)} className="w-full">{DEVICE_TYPES.map((t) => <option key={t} value={t}>{labelOf(t)}</option>)}</Select></Field>
        <Field label="Name" htmlFor="dname" hint="Optional. For example: Kitchen mic."><Input id="dname" value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Room" htmlFor="droom"><Select id="droom" value={roomId} onChange={(e) => setRoomId(e.target.value)} className="w-full">{rooms.map((r) => <option key={r.roomId} value={r.roomId}>{r.name}</option>)}</Select></Field>
        {err && <Notice tone="error">{err}</Notice>}
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button type="submit" disabled={busy}>{device ? "Save changes" : "Add device"}</Button></div>
      </form>
    </Dialog>
  );
}

export function DeleteDeviceDialog({ open, onOpenChange, device, houseId }: { open: boolean; onOpenChange: (v: boolean) => void; device: Device | null; houseId: string }) {
  const qc = useQueryClient();
  const [reason, setReason] = React.useState("");
  const [confirm, setConfirm] = React.useState("");
  const [err, setErr] = React.useState<string | null>(null);
  React.useEffect(() => { if (open) { setReason(""); setConfirm(""); setErr(null); } }, [open]);
  if (!device) return null;
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={`Delete ${device.name}?`} description="The device stops reporting and leaves the floor map.">
      <form className="space-y-4" onSubmit={async (e) => {
        e.preventDefault();
        try {
          await ApiClient.del(`/devices/${device.deviceId}`, { reason });
          toast.success(`${device.name} deleted`);
          qc.invalidateQueries({ queryKey: ["devices", houseId] });
          qc.invalidateQueries({ queryKey: ["floorplan", houseId] });
          onOpenChange(false);
        } catch (e) { setErr(e instanceof ApiError ? e.message : "Could not delete"); }
      }}>
        <Field label="Reason" htmlFor="dreason" hint="At least 3 characters. It goes to the audit log."><Input id="dreason" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <Field label={`Type ${device.deviceId} to confirm`} htmlFor="dconf"><Input id="dconf" value={confirm} onChange={(e) => setConfirm(e.target.value)} /></Field>
        {err && <Notice tone="error">{err}</Notice>}
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" variant="danger" disabled={reason.trim().length < 3 || confirm !== device.deviceId}>Delete device</Button></div>
      </form>
    </Dialog>
  );
}
