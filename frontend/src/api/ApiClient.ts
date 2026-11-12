// ApiClient (paper Fig. 8, Table 18): adds the token, reads the error body (Table 14),
// and on 401 refreshes the token once and repeats the call.
import { useAuthStore } from "@/store/AuthStore";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  retryAfter: number | null;
  constructor(status: number, code: string, message: string, details: unknown, retryAfter: number | null) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.retryAfter = retryAfter;
  }
  /** Field errors for forms: { field: message } */
  get fields(): Record<string, string> {
    const out: Record<string, string> = {};
    if (Array.isArray(this.details)) for (const d of this.details as { field: string; message: string }[]) if (d?.field) out[d.field] = d.message;
    return out;
  }
}

const BASE = "/api/v1";
let refreshing: Promise<boolean> | null = null;

async function refreshOnce(): Promise<boolean> {
  const { refreshToken, setTokens, clear } = useAuthStore.getState();
  if (!refreshToken) return false;
  refreshing ??= fetch(BASE + "/auth/refresh", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ refreshToken }),
  }).then(async (r) => {
    if (!r.ok) { clear(); return false; }
    const j = await r.json();
    setTokens(j.accessToken, j.refreshToken, j.user);
    return true;
  }).finally(() => { refreshing = null; });
  return refreshing;
}

async function request<T>(method: string, path: string, body?: unknown, opts: { query?: Record<string, unknown>; headers?: Record<string, string>; retry?: boolean } = {}): Promise<T> {
  const q = opts.query ? "?" + new URLSearchParams(Object.entries(opts.query).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => [k, String(v)])).toString() : "";
  const token = useAuthStore.getState().accessToken;
  const res = await fetch(BASE + path + q, {
    method,
    headers: { ...(body !== undefined ? { "content-type": "application/json" } : {}), ...(token ? { authorization: `Bearer ${token}` } : {}), ...opts.headers },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && opts.retry !== false && !path.startsWith("/auth/login")) {
    if (await refreshOnce()) return request<T>(method, path, body, { ...opts, retry: false });
    useAuthStore.getState().clear();
  }
  if (!res.ok) {
    let err = { code: "ERROR", message: res.statusText, details: null as unknown };
    try { err = (await res.json()).error ?? err; } catch { /* not json */ }
    const ra = res.headers.get("retry-after");
    throw new ApiError(res.status, err.code, err.message, err.details, ra ? Number(ra) : null);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const ApiClient = {
  get: <T>(path: string, query?: Record<string, unknown>) => request<T>("GET", path, undefined, { query }),
  post: <T>(path: string, body?: unknown, headers?: Record<string, string>) => request<T>("POST", path, body ?? {}, { headers }),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
  del: <T>(path: string, query?: Record<string, unknown>) => request<T>("DELETE", path, undefined, { query }),
};

export const newIdempotencyKey = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());
