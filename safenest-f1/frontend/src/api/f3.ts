// Alert monitor (F3) screens: types and hooks. Pages use these hooks; the hooks call the dashboard's API, which
// checks the role and house and then calls F3 (the browser never calls F3 directly).
import { useQuery } from "@tanstack/react-query";
import { ApiClient, ApiError } from "@/api/ApiClient";

/** A refused request (403) is final: do not retry it or keep polling. */
export const noRetryOnForbidden = (n: number, e: unknown) => !(e instanceof ApiError && e.status === 403) && n < 2;

export interface F3Event {
  eventId: string; deviceId: string; description: string; levelDb: number; durationSec: number; ts: string;
  label: string | null; confidence: number | null; status: "pending" | "classified" | "unclassified"; error?: string | null;
}
/** The alert monitor's own fields of an alert (L2), next to the dashboard's. */
export interface F3AlertFields {
  reason?: string; modelVersion?: string | null; promptVersion?: string | null; latencyMs?: number | null; count?: number;
  escalateStep?: number; escalateRemainingSec?: number | null; nextContact?: string | null; ackBy?: string | null;
  event?: F3Event | null; version?: number;
}
export interface Notification { id: number; channel: string; status: string; sentAt: string; contact: string; priority: number | null; detail: string; link: string | null }

export interface EvalResult {
  items: number; avgLatencyMs: number; errorRate: number; labels: string[]; columns: string[];
  confusion: Record<string, Record<string, number>>; perLabel: Record<string, { precision: number | null; recall: number | null }>;
  mistakes?: { description: string; expected: string; got: string }[];
}
export interface AiModel {
  id: string; name: string; ollamaTag: string; promptVersion: string; version: string; task: string; status: string;
  avgLatencyMs: number; p95LatencyMs: number; errorRate: number; accuracy: number | null; evalProgress: number;
  isActive: boolean; eval: EvalResult | null;
}
export interface Patterns {
  houseId: string; day: string; localHour: number; baselineDays: number; baseline: number[]; today: number[];
  deviationScore: number; recentScores: { day: string; score: number }[]; enough?: boolean;
}
export interface SimResult {
  eventId?: string; status?: string; label?: string | null; confidence?: number | null; reason?: string; alertId?: string | null;
  modelVersion?: string | null; latencyMs?: number | null; duplicate?: boolean;
  first?: SimResult; second?: SimResult; alertCount?: number; count?: number; created?: { alertId: string; type: string }[];
  alert?: { alertId: string; reason?: string } | null; message?: string;
}
export interface MonitorStatus {
  health: { status: string; ollama: boolean; adapter: string; activeModel: string | null; aiOutage: boolean; queueDepth: number | null };
  features: { MODEL_ADAPTER: string; aiOutage: boolean; ENABLE_CLOUD_DEPLOY: boolean; NOTIFIER: string; escalationTimeoutSec: number; promptVersion: string };
  audit: { ts: string; actor: string; action: string; entity: string; entityId: string; detail: string }[];
}

export const useNotifications = (alertId: string | undefined, enabled: boolean) =>
  useQuery({
    queryKey: ["notifications", alertId], enabled: !!alertId && enabled, refetchInterval: 5_000,
    queryFn: () => ApiClient.get<{ items: Notification[] }>(`/alerts/${alertId}/notifications`).then((r) => r.items),
  });

/** Refreshes every second while a model is being evaluated or deployed (or just after the user started one,
 *  because a fresh evaluation reports 0% at first), so progress shows without a reload. */
export const useModels = (watching = false) =>
  useQuery({
    queryKey: ["ai-models"],
    queryFn: () => ApiClient.get<{ items: AiModel[] }>("/ai/models").then((r) => r.items),
    retry: noRetryOnForbidden,
    refetchInterval: (q) => (q.state.error ? false : watching || (q.state.data ?? []).some((m) => m.status === "Deploying" || (m.evalProgress > 0 && m.evalProgress < 100)) ? 1_000 : 15_000),
  });

export const usePatterns = (houseId?: string) =>
  useQuery({ queryKey: ["patterns", houseId], enabled: !!houseId, retry: noRetryOnForbidden,
             refetchInterval: (q) => (q.state.error ? false : 30_000),
             queryFn: () => ApiClient.get<Patterns>(`/houses/${houseId}/patterns`) });

export const useMonitorStatus = () =>
  useQuery({ queryKey: ["monitor-status"], queryFn: () => ApiClient.get<MonitorStatus>("/simulator/status"),
             retry: noRetryOnForbidden, refetchInterval: (q) => (q.state.error ? false : 10_000) });

export const f3 = {
  escalate: (alertId: string, target: string, note?: string) => ApiClient.post(`/alerts/${alertId}/escalate`, { target, note: note || undefined }),
  evaluate: (id: string) => ApiClient.post(`/ai/models/${id}/evaluate`),
  deploy: (id: string, action: "deploy" | "rollback") => ApiClient.post<AiModel>(`/ai/models/${id}/deploy`, { action }),
  register: (tag: string) => ApiClient.post<AiModel>("/ai/models", { tag }),
  sync: () => ApiClient.post<{ items: AiModel[] }>("/ai/models/sync"),
  tags: () => ApiClient.get<{ items: { tag: string; registered: boolean }[] }>("/ai/ollama-tags"),
  runPatterns: (houseId: string) => ApiClient.post<{ created: { alertId: string; type: string }[] }>(`/houses/${houseId}/patterns/run`),
  scenario: (name: string) => ApiClient.post<SimResult>(`/simulator/scenarios/${name}`),
  custom: (body: { description: string; deviceId: string; levelDb: number; houseId: string }) => ApiClient.post<SimResult>("/simulator/custom", body),
  outage: (on: boolean) => ApiClient.post<{ aiOutage: boolean }>("/simulator/outage", { on }),
  deviceMissed: (deviceId: string) => ApiClient.post<SimResult>(`/simulator/devices/${deviceId}/missed`),
};
