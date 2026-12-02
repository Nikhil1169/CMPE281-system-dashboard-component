// Page tests: a fetch stub that answers by "METHOD /path" and records every call, so the real ApiClient, hooks and
// role rules run; and a render helper with a fresh query client, a router and the current location on screen.
import { render } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
import type { ReactNode } from "react";
import { useAuthStore } from "@/store/AuthStore";

export interface Call { method: string; path: string; query: URLSearchParams; body: any }
type Answer = unknown | ((call: Call) => unknown);

/** A non-200 answer in the dashboard's error shape (paper Table 14). */
export class Reply {
  status: number; body: unknown;
  constructor(status: number, body: unknown) { this.status = status; this.body = body; }
}
export const fail = (status: number, message: string, code = "ERROR") => new Reply(status, { error: { code, message } });

export function mockApi(routes: Record<string, Answer>) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const u = new URL(url, "http://test");
    const call: Call = { method: init.method ?? "GET", path: u.pathname.replace(/^\/api\/v1/, ""), query: u.searchParams,
                         body: init.body ? JSON.parse(init.body as string) : undefined };
    calls.push(call);
    const key = `${call.method} ${call.path}`;
    const answer = key in routes ? routes[key] : fail(404, `no mock for ${key}`, "NOT_FOUND");
    const out = typeof answer === "function" ? (answer as (c: Call) => unknown)(call) : answer;
    const reply = out instanceof Reply ? out : new Reply(200, out);
    return new Response(JSON.stringify(reply.body), { status: reply.status, headers: { "content-type": "application/json" } });
  }));
  return {
    calls,
    /** Calls to one endpoint, e.g. sent("POST", "/db/backups"). */
    sent: (method: string, path: string) => calls.filter((c) => c.method === method && c.path === path),
  };
}

export function signIn(role: "owner" | "staff" | "device_team", houseIds: string[] = []) {
  useAuthStore.getState().setTokens("t", "rt", { id: "U-1", name: "Test User", role, houseIds });
}

function Where() {
  const l = useLocation();
  return <output data-testid="location">{l.pathname + l.search}</output>;
}

export function renderPage(ui: ReactNode, url = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}><MemoryRouter initialEntries={[url]}>{ui}<Where /></MemoryRouter></QueryClientProvider>,
  );
}
