// Domain objects of paper Fig. 9 and the API shapes of Tables 7-10.
export type Role = "owner" | "device_team" | "staff";
export type Status = "red" | "yellow" | "green" | "gray";
export type Severity = "emergency" | "security" | "safety" | "info";
export type AlertStatus = "new" | "notified" | "escalated" | "acknowledged" | "resolved" | "false_alarm";

export interface User { id: string; name: string; email?: string; role: Role; houseIds: string[] }
export interface MenuItem { key: string; label: string; path: string }
export interface Prefs { theme: "light" | "dark"; defaultHouseId: string | null; defaultPeriod: Period; notify: Record<string, boolean> }
export interface Me { user: User; role: Role; houseIds: string[]; menu: MenuItem[]; preferences: Prefs; landing: string }

export interface Marker {
  houseId: string; name: string; address: string; lat: number; lng: number; status: Status;
  openAlerts: number; devicesOnline: number; devicesTotal: number; note?: string | null;
}
export interface MarkerPage { items: Marker[]; counts: Record<Status, number>; page: number; size: number; total: number }

export interface Contact { name: string; type: string; phone: string; email: string; priority: number }
export interface House {
  houseId: string; name: string; addressLine: string; city: string; state: string; zip: string; address: string;
  lat: number; lng: number; timezone: string; residents: { name: string; age?: number; notes?: string }[];
  status: Status | "closed"; statusReason?: string | null; version: number; lifecycle: string;
  contacts: Contact[]; subscription: { active: string[]; count: number };
}

export interface Room {
  roomId: string; name: string; type: string; floor: number; x: number; y: number; w: number; h: number;
  status: Status; openAlerts: number; audioOn: boolean; cameraOn: boolean; cameraLocked: boolean; applyState: string;
}
export interface Device {
  deviceId: string; type: string; name: string; roomId: string; x: number; y: number;
  state: "online" | "offline" | "degraded"; signalDbm: number | null; lastSeen?: string; firmware?: string; houseId?: string;
}
export interface Floorplan { houseId: string; floor: number; floors: number[]; rooms: Room[]; devices: Device[]; partial: boolean; notice?: string | null }

export interface Alert {
  alertId: string; houseId: string; roomId: string; room?: string; type: string; severity: Severity; status: AlertStatus;
  time: string; confidence?: number; acknowledgedBy?: string | null; resolvedAt?: string | null;
  allowed?: { acknowledge: boolean; resolve: boolean; false_alarm: boolean; hide: boolean };
  clipUrl?: string | null; clipLabel?: string | null; clipCredit?: string | null;
  snapshotUrl?: string | null; houseName?: string; address?: string;
  timeline?: { ts: string; event: string; by: string }[];
}
export interface AlertPage { items: Alert[]; page: number; size: number; total: number }

export type Period = "day" | "week" | "month";
export type GroupBy = "severity" | "type" | "room";
export interface AlertStats {
  period: Period; groupBy: GroupBy; total: number;
  buckets: { start: string; counts: Record<string, number> }[];
  distribution: { key: string; count: number; share: number }[];
}
export interface DeviceStats {
  period: Period; uptimePercent: number;
  series: { start: string; online: number; offline: number }[];
  worstDevices: { deviceId: string; houseId: string; name: string; state: string; signalDbm: number | null }[];
}
export interface OwnerSummary {
  houseId: string; name: string; address: string; status: Status; statusReason: string | null;
  devices: { online: number; total: number }; alertsToday: Record<Severity, number>; lastActivity: string | null;
  activity24h: number[];
  recentAlerts: { alertId: string; type: string; severity: Severity; room: string; roomId: string; status: AlertStatus; time: string }[];
  partial: boolean;
}
export interface AdminStats {
  range: string; houses: { total: number; byStatus: Record<Status, number> }; devices: { online: number; offline: number };
  alertsPerHour: { start: string; count: number }[]; alertsBySeverity: Record<Severity, number>; openAlerts: number;
  ai: { latencyMs: number | null; errorRate: number | null; models: { name: string; state: string; latencyMs: number; errorRate: number; version: string }[] };
  servers: { name: string; cpu: number }[]; partial: boolean;
}
export interface RoomProfile {
  roomId: string; name: string; type: string; audio: { enabled: boolean; sensitivity: number };
  camera: { enabled: boolean; locked: boolean }; schedule: { days: string[]; from: string; to: string }[];
  version: number; applyState: "pending" | "applied"; activeServices: string[];
}
export interface ReportJob { jobId: string; type: string; houseId: string; from: string; to: string; format: "csv" | "pdf"; status: string; progress: number; createdAt: string; downloadUrl?: string | null }
export interface Subscription { subId: string; serviceType: "audio" | "video" | "pattern"; plan: string; status: string; start: string; end: string | null }
export interface Billing { plan: string; month: string; usage: { clips: number; alerts: number; storageMb: number }; amount: number; invoices: { invoiceId: string; month: string; amount: number; status: string }[] }

export interface LiveEvent<T = Record<string, unknown>> { seq?: number; ts?: string; topic?: string; type: string; data: T }
