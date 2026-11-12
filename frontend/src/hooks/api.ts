// Hooks: pages never call the REST API directly; they use these hooks, and hooks use ApiClient (Fig. 5).
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiClient, newIdempotencyKey } from "@/api/ApiClient";
import type {
  AdminStats, AlertPage, Alert, AlertStats, Billing, Contact, DeviceStats, Device, Floorplan, GroupBy, House, MarkerPage,
  Me, OwnerSummary, Period, Prefs, ReportJob, RoomProfile, Status, Subscription,
} from "@/api/types";

export const useMe = (enabled = true) =>
  useQuery({ queryKey: ["me"], queryFn: () => ApiClient.get<Me>("/auth/me"), enabled, staleTime: 60_000 });

export const useMarkers = (status: Status[], q: string) =>
  useQuery({
    queryKey: ["markers", status.join(","), q],
    queryFn: () => ApiClient.get<MarkerPage>("/map/houses", { status: status.join(","), q, size: 500 }),
    placeholderData: keepPreviousData,
  });

export const useHouse = (houseId?: string) =>
  useQuery({ queryKey: ["house", houseId], queryFn: () => ApiClient.get<House>(`/houses/${houseId}`), enabled: !!houseId });

export const useOwnerSummary = (houseId?: string) =>
  useQuery({ queryKey: ["owner", houseId], queryFn: () => ApiClient.get<OwnerSummary>(`/dashboard/owner/${houseId}`), enabled: !!houseId });

export const useAdminStats = (range: string) =>
  useQuery({ queryKey: ["admin", range], queryFn: () => ApiClient.get<AdminStats>("/dashboard/admin/stats", { range }), refetchInterval: 30_000 });

export const useFloorplan = (houseId?: string, floor = 1) =>
  useQuery({ queryKey: ["floorplan", houseId, floor], queryFn: () => ApiClient.get<Floorplan>(`/houses/${houseId}/floorplan`, { floor }), enabled: !!houseId });

export const useDevices = (houseId?: string) =>
  useQuery({ queryKey: ["devices", houseId], queryFn: () => ApiClient.get<{ items: Device[] }>(`/houses/${houseId}/devices`), enabled: !!houseId });

export const useRoomProfile = (houseId?: string, roomId?: string) =>
  useQuery({ queryKey: ["profile", houseId, roomId], queryFn: () => ApiClient.get<RoomProfile>(`/houses/${houseId}/rooms/${roomId}/monitoring`), enabled: !!houseId && !!roomId });

export interface AlertFilter { houseId?: string; status?: string; severity?: string; type?: string; roomId?: string; from?: string; to?: string; page?: number; size?: number }
export const useAlerts = (f: AlertFilter, enabled = true) =>
  useQuery({ queryKey: ["alerts", f], queryFn: () => ApiClient.get<AlertPage>("/alerts", f as Record<string, unknown>), enabled, placeholderData: keepPreviousData });

export const useAlert = (alertId?: string) =>
  useQuery({ queryKey: ["alert", alertId], queryFn: () => ApiClient.get<Alert>(`/alerts/${alertId}`), enabled: !!alertId });

export const useAlertStats = (houseId: string | undefined, period: Period, groupBy: GroupBy, enabled = true) =>
  useQuery({
    queryKey: ["alertStats", houseId, period, groupBy],
    queryFn: () => ApiClient.get<AlertStats>("/stats/alerts", { houseId, period, groupBy }),
    enabled, placeholderData: keepPreviousData,
  });

export const useDeviceStats = (houseId: string | undefined, period: Period, enabled = true) =>
  useQuery({ queryKey: ["deviceStats", houseId, period], queryFn: () => ApiClient.get<DeviceStats>("/stats/devices", { houseId, period }), enabled, placeholderData: keepPreviousData });

export const useReports = () =>
  useQuery({ queryKey: ["reports"], queryFn: () => ApiClient.get<{ items: ReportJob[] }>("/reports") });

export const useSubscriptions = (houseId?: string) =>
  useQuery({ queryKey: ["subs", houseId], queryFn: () => ApiClient.get<{ items: Subscription[] }>(`/houses/${houseId}/subscriptions`), enabled: !!houseId });
export const useContacts = (houseId?: string) =>
  useQuery({ queryKey: ["contacts", houseId], queryFn: () => ApiClient.get<{ items: Contact[] }>(`/houses/${houseId}/contacts`), enabled: !!houseId });
export const useBilling = (houseId?: string, month?: string) =>
  useQuery({ queryKey: ["billing", houseId, month], queryFn: () => ApiClient.get<Billing>(`/billing/${houseId}`, { month }), enabled: !!houseId });
export const usePrefs = () => useQuery({ queryKey: ["prefs"], queryFn: () => ApiClient.get<Prefs>("/users/me/preferences") });
export const useAlertRules = (houseId?: string) =>
  useQuery({ queryKey: ["rules", houseId], queryFn: () => ApiClient.get<Record<string, unknown>>(`/houses/${houseId}/alert-rules`), enabled: !!houseId });
export const useSystemHealth = () =>
  useQuery({ queryKey: ["syshealth"], queryFn: () => ApiClient.get<any>("/system/health"), refetchInterval: 15_000 });

/** Mutation helper that invalidates the given query keys on success. */
export function useAct<TVars, TOut = unknown>(fn: (v: TVars) => Promise<TOut>, invalidate: unknown[][] = []) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => invalidate.forEach((k) => qc.invalidateQueries({ queryKey: k })),
  });
}

export const alertAction = (alertId: string, action: "acknowledge" | "resolve" | "false_alarm") =>
  ApiClient.patch<Alert>(`/alerts/${alertId}`, { action });

export const createHouse = (body: unknown) => ApiClient.post<{ houseId: string }>("/houses", body, { "Idempotency-Key": newIdempotencyKey() });
