// HouseStore (Fig. 8, Table 18 HouseStore.applyEvent): keeps one copy of each house color and the
// latest live events, so the map, the floor map and the charts always agree. Pages redraw only the
// changed pins, rooms and rows.
import { create } from "zustand";
import type { LiveEvent, Status } from "@/api/types";

export interface HouseLive { status?: Status; openAlertsDelta?: number; flashAt?: number }

interface HouseState {
  houses: Record<string, HouseLive>;
  /** device id -> live state */
  devices: Record<string, { state: string; signalDbm?: number; applyState?: string; at: number }>;
  /** latest events, newest first (for the bell and toasts) */
  events: LiveEvent[];
  liveStatus: "connecting" | "live" | "paused";
  unread: number;
  applyEvent: (ev: LiveEvent) => void;
  setLive: (s: HouseState["liveStatus"]) => void;
  markRead: () => void;
  upsert: (houseId: string, s: Status) => void;
}

export const useHouseStore = create<HouseState>((set) => ({
  houses: {},
  devices: {},
  events: [],
  liveStatus: "connecting",
  unread: 0,
  setLive: (liveStatus) => set({ liveStatus }),
  markRead: () => set({ unread: 0 }),
  upsert: (houseId, status) => set((s) => ({ houses: { ...s.houses, [houseId]: { ...s.houses[houseId], status } } })),
  applyEvent: (ev) => set((s) => {
    const d = ev.data as Record<string, any>;
    const houses = { ...s.houses };
    const devices = { ...s.devices };
    let unread = s.unread;
    if (ev.type === "house.status") {
      houses[d.houseId] = { ...houses[d.houseId], status: d.new, flashAt: Date.now() };
    } else if (ev.type === "alert.created") {
      houses[d.houseId] = { ...houses[d.houseId], openAlertsDelta: (houses[d.houseId]?.openAlertsDelta ?? 0) + 1, flashAt: Date.now() };
      unread += 1;
    } else if (ev.type === "device.state") {
      devices[d.deviceId] = { state: d.state, signalDbm: d.signalDbm, applyState: d.applyState, at: Date.now() };
    }
    return { houses, devices, unread, events: [ev, ...s.events].slice(0, 50) };
  }),
}));
