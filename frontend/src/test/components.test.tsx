// Frontend component tests (Vitest + Testing Library): status system, form validation, live store,
// API client token refresh, alert list actions (Decision Table 3 buttons) and chart legend filtering.
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { StatusBadge, SeverityBadge } from "@/components/status/StatusShape";
import { STATUS, colorForKey, labelOf, timeAgo } from "@/lib/status";
import { validate } from "@/pages/HouseSheet";
import { useHouseStore } from "@/store/HouseStore";
import { useAuthStore } from "@/store/AuthStore";
import { ApiClient, ApiError } from "@/api/ApiClient";
import { AlertList } from "@/pages/Alerts";
import { DistributionPie } from "@/components/charts/AlertCharts";
import type { Alert, AlertStats } from "@/api/types";

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>);
}

describe("status system (paper 5.1: color is never alone)", () => {
  it("every status has a word and a distinct shape", () => {
    const shapes = new Set(Object.values(STATUS).map((s) => s.shape));
    expect(shapes.size).toBe(4);
    for (const s of ["red", "yellow", "green", "gray"] as const) {
      const { unmount } = render(<StatusBadge status={s} />);
      expect(screen.getByText(STATUS[s].word)).toBeInTheDocument();
      unmount();
    }
  });
  it("severity badge shows the word", () => {
    render(<SeverityBadge severity="emergency" />);
    expect(screen.getByText("Emergency")).toBeInTheDocument();
  });
  it("same color for the same key in every chart", () => {
    expect(colorForKey("type", "glass_break")).toBe(colorForKey("type", "glass_break", 5));
    expect(colorForKey("severity", "emergency")).toBe("var(--red)");
    expect(colorForKey("room", "R-12")).toBe(colorForKey("room", "R-12"));
  });
  it("labels and relative time", () => {
    expect(labelOf("glass_break")).toBe("Glass break");
    expect(timeAgo(new Date(Date.now() - 120_000).toISOString())).toBe("2 min ago");
    expect(timeAgo(null)).toBe("—");
  });
});

describe("HouseSheetPage.validate", () => {
  const ok = { name: "Home", addressLine: "120 S 10th St", city: "San Jose", state: "CA", zip: "95112", timezone: "x", ownerEmail: "",
    residents: [], contacts: [{ name: "Rosa", type: "emergency", phone: "", email: "", priority: 1 }], lat: null, lng: null };
  it("accepts a good form", () => expect(validate(ok, false)).toEqual({}));
  it("checks ZIP, state, e-mail and the emergency contact", () => {
    const e = validate({ ...ok, zip: "951", state: "California", contacts: [{ name: "", type: "family", phone: "", email: "bad", priority: 1 }] }, true);
    expect(Object.keys(e).sort()).toEqual(["contacts", "contacts.0.email", "contacts.0.name", "state", "zip"].sort());
  });
});

describe("HouseStore.applyEvent", () => {
  beforeEach(() => useHouseStore.setState({ houses: {}, devices: {}, events: [], unread: 0 }));
  it("house.status changes only that house", () => {
    useHouseStore.getState().applyEvent({ type: "house.status", data: { houseId: "H-1", old: "green", new: "red" } });
    expect(useHouseStore.getState().houses["H-1"].status).toBe("red");
    expect(useHouseStore.getState().houses["H-2"]).toBeUndefined();
  });
  it("alert.created counts unread and device.state is stored", () => {
    const s = useHouseStore.getState();
    s.applyEvent({ type: "alert.created", data: { houseId: "H-1", alertId: "A-1" } });
    s.applyEvent({ type: "device.state", data: { deviceId: "D-1", state: "offline" } });
    expect(useHouseStore.getState().unread).toBe(1);
    expect(useHouseStore.getState().devices["D-1"].state).toBe("offline");
    useHouseStore.getState().markRead();
    expect(useHouseStore.getState().unread).toBe(0);
  });
});

describe("ApiClient", () => {
  beforeEach(() => useAuthStore.getState().setTokens("old", "rt_1", { id: "U-1", name: "M", role: "owner", houseIds: [] }));
  it("on 401 refreshes the token once and repeats the call", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      calls.push(`${init.method} ${url} ${(init.headers as Record<string, string>)?.authorization ?? ""}`);
      if (url.endsWith("/auth/refresh")) return new Response(JSON.stringify({ accessToken: "new", refreshToken: "rt_2", user: { id: "U-1", name: "M", role: "owner", houseIds: [] } }), { status: 200 });
      if ((init.headers as Record<string, string>).authorization === "Bearer old") return new Response("{}", { status: 401 });
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    }));
    expect(await ApiClient.get("/auth/me")).toEqual({ ok: true });
    expect(calls).toHaveLength(3);
    expect(calls[2]).toContain("Bearer new");
    expect(useAuthStore.getState().refreshToken).toBe("rt_2");
  });
  it("reads the error body of Table 14", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: { code: "BAD_REQUEST", message: "A field is wrong.", requestId: "r", details: [{ field: "zip", message: "5 digits" }] } }), { status: 400 })));
    const err = (await ApiClient.post("/houses", {}).catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(400);
    expect(err.fields).toEqual({ zip: "5 digits" });
  });
});

describe("AlertList (Decision Table 3 buttons)", () => {
  const base: Alert = { alertId: "A-1", houseId: "H-1042", roomId: "R-1", room: "Kitchen", type: "glass_break", severity: "emergency", status: "notified", time: new Date().toISOString() };
  it("shows only the allowed actions and calls the API", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ...base, status: "acknowledged" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    wrap(<AlertList loading={false} items={[{ ...base, allowed: { acknowledge: true, resolve: false, false_alarm: false, hide: false } }]} />);
    expect(screen.getByText("Glass break")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Resolve/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Acknowledge/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/alerts/A-1");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({ action: "acknowledge" });
  });
  it("empty list says what to do next", () => {
    wrap(<AlertList loading={false} items={[]} />);
    expect(screen.getByText("No alerts here")).toBeInTheDocument();
  });
});

describe("DistributionPie legend", () => {
  const data: AlertStats = { period: "week", groupBy: "severity", total: 10, buckets: [],
    distribution: [{ key: "info", count: 7, share: 0.7 }, { key: "emergency", count: 3, share: 0.3 }] };
  it("clicking a legend entry filters the list", () => {
    const onSelect = vi.fn();
    render(<DistributionPie data={data} groupBy="severity" roomNames={{}} selected={null} onSelect={onSelect} />);
    fireEvent.click(screen.getByRole("button", { name: /Emergency/ }));
    expect(onSelect).toHaveBeenCalledWith("emergency");
    expect(screen.getByText("70%")).toBeInTheDocument();
  });
});
