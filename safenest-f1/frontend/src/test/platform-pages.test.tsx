// Page tests for the platform screens owned by the dashboard: Backups (data service F4, paper F4.6 / P18) and the
// phone bottom bar's "More" menu (paper 5.1: below 768 px the left menu becomes a bottom bar).
import { describe, expect, it, vi, beforeEach } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { toast } from "sonner";
import BackupsPage from "@/pages/Backups";
import { AppShell } from "@/components/layout/AppShell";
import { fail, mockApi, renderPage, signIn } from "./pageHarness";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));
beforeEach(() => vi.clearAllMocks());

const JOBS = [
  { jobId: "BK-3", status: "running", target: "postgres", startedAt: "2026-12-02T10:00:00" },
  { jobId: "BK-2", status: "failed", target: "mongo", startedAt: "2026-12-02T09:00:00", error: "mongodump exited 1" },
  { jobId: "BK-1", status: "done", target: "postgres", startedAt: "2026-12-01T02:00:00", finishedAt: "2026-12-01T02:00:04", size: "2500000" },
  { jobId: "RS-1", status: "simulated", target: "mongo", pointInTime: "latest" },
];

describe("Backups (F4 backup and restore jobs)", () => {
  beforeEach(() => signIn("staff"));

  it("lists jobs with a word for every state, sizes and the restore point", async () => {
    mockApi({ "GET /db/backups": { items: JOBS } });
    renderPage(<BackupsPage />);
    const table = await screen.findByRole("table");
    const row = (id: string) => within(table).getByRole("rowheader", { name: id }).closest("tr")!;
    expect(within(row("BK-3")).getByText("Running…")).toBeInTheDocument();
    expect(within(row("BK-2")).getByText("Failed")).toBeInTheDocument();
    expect(within(row("BK-2")).getByText("mongodump exited 1")).toBeInTheDocument();
    expect(within(row("BK-1")).getByText("Done")).toBeInTheDocument();
    expect(within(row("BK-1")).getByText("2.5 MB")).toBeInTheDocument();
    expect(within(row("RS-1")).getByText("Recorded")).toBeInTheDocument();
    expect(within(row("RS-1")).getByText("to latest")).toBeInTheDocument();
    expect(within(row("RS-1")).getByText("MongoDB")).toBeInTheDocument();
  });

  it("says what to do when there are no jobs", async () => {
    mockApi({ "GET /db/backups": { items: [] } });
    renderPage(<BackupsPage />);
    expect(await screen.findByText("No backups yet. Start one above.")).toBeInTheDocument();
  });

  it("starts a MongoDB backup and refreshes the list", async () => {
    const api = mockApi({ "GET /db/backups": { items: [] }, "POST /db/backups": { jobId: "BK-9", status: "queued", target: "mongo" } });
    renderPage(<BackupsPage />);
    await screen.findByText("No backups yet. Start one above.");
    await userEvent.click(screen.getByRole("button", { name: "Back up MongoDB" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Backup BK-9 started"));
    expect(api.sent("POST", "/db/backups").map((c) => c.body)).toEqual([{ target: "mongo" }]);
    await waitFor(() => expect(api.sent("GET", "/db/backups").length).toBeGreaterThan(1));
  });

  it("shows the data service's refusal when a backup cannot start", async () => {
    mockApi({ "GET /db/backups": { items: [] }, "POST /db/backups": fail(409, "A backup of postgres is already running.") });
    renderPage(<BackupsPage />);
    await screen.findByText("No backups yet. Start one above.");
    await userEvent.click(screen.getByRole("button", { name: "Back up PostgreSQL" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("A backup of postgres is already running."));
  });

  it("restore is guarded: only the exact word RESTORE enables it", async () => {
    const api = mockApi({ "GET /db/backups": { items: [] }, "POST /db/restore": { jobId: "RS-2", status: "simulated", target: "mongo" } });
    renderPage(<BackupsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Request a restore…" }));
    const dialog = await screen.findByRole("dialog", { name: "Request a restore" });
    const restore = within(dialog).getByRole("button", { name: "Restore" });
    expect(restore).toBeDisabled();
    await userEvent.selectOptions(within(dialog).getByLabelText("Database"), "mongo");
    const word = within(dialog).getByLabelText("Type RESTORE");
    await userEvent.type(word, "restore");
    expect(restore).toBeDisabled();
    await userEvent.keyboard("{Enter}");
    expect(api.sent("POST", "/db/restore")).toHaveLength(0);
    await userEvent.clear(word);
    await userEvent.type(word, "RESTORE");
    expect(restore).toBeEnabled();
    await userEvent.click(restore);
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Restore request RS-2 recorded"));
    // empty point in time = latest backup, so it is not sent
    expect(api.sent("POST", "/db/restore").map((c) => c.body)).toEqual([{ target: "mongo" }]);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("a refused role sees the reason and the page does not keep asking", async () => {
    signIn("owner", ["H-1042"]);
    const api = mockApi({ "GET /db/backups": fail(403, "Only service staff can see backups.", "FORBIDDEN") });
    renderPage(<BackupsPage />);
    expect(await screen.findByText("Only service staff can see backups.")).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 300));
    expect(api.sent("GET", "/db/backups")).toHaveLength(1);
  });
});

// /auth/me answers with the role's menu exactly as the dashboard's menu_for() builds it (landing_rule.py).
const LABELS: Record<string, [string, string]> = {
  home: ["Overview", "/home"], ops: ["Operations", "/ops"], map: ["Homes & map", "/map"], floor: ["Floor maps", "/floor"],
  devices: ["Devices", "/devices"], alerts: ["Alerts", "/alerts"], reports: ["Reports", "/reports"], settings: ["Settings", "/settings"],
  health: ["System health", "/health"], routine: ["Daily routine", "/routine"], ai: ["AI models", "/ai"],
  simulator: ["Simulator", "/simulator"], backups: ["Backups", "/backups"],
};
const MENUS = {
  owner: ["home", "map", "alerts", "routine", "reports", "settings"],
  device_team: ["map", "floor", "devices", "alerts"],
  staff: ["ops", "map", "alerts", "routine", "devices", "reports", "ai", "simulator", "backups", "settings", "health"],
};

function shell(role: keyof typeof MENUS, url: string, houseIds: string[] = []) {
  signIn(role, houseIds);
  mockApi({
    "GET /auth/me": { id: "U-1", name: "Test User", role, houseIds, menu: MENUS[role].map((k) => ({ key: k, label: LABELS[k][0], path: LABELS[k][1] })) },
    "GET /dashboard/admin/stats": { houses: { byStatus: {} }, devices: { online: 0 }, ai: {} },
  });
  renderPage(<Routes><Route element={<AppShell />}><Route path="*" element={<p>page</p>} /></Route></Routes>, url);
}
/** The second "Main" navigation is the phone bottom bar (the first is the left menu). */
const bottomBar = async () => (await screen.findAllByRole("navigation", { name: "Main" }))[1];

describe("phone bottom bar and its More menu", () => {
  it("staff: four pages in the bar, the other seven under More, in menu order", async () => {
    shell("staff", "/ops");
    const bar = await bottomBar();
    await waitFor(() => expect(within(bar).getAllByRole("link")).toHaveLength(4));
    expect(within(bar).getAllByRole("link").map((a) => a.textContent)).toEqual(["Operations", "Homes", "Alerts", "Daily"]);
    await userEvent.click(within(bar).getByRole("button", { name: "More pages" }));
    const menu = await screen.findByRole("menu");
    expect(within(menu).getAllByRole("menuitem").map((i) => i.textContent))
      .toEqual(["Devices", "Reports", "AI models", "Simulator", "Backups", "Settings", "System health"]);
  });

  it("choosing an entry opens that page and closes the menu", async () => {
    shell("staff", "/ops");
    const bar = await bottomBar();
    await userEvent.click(await within(bar).findByRole("button", { name: "More pages" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Backups" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/backups");
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
  });

  it("Escape closes the menu and gives focus back to More", async () => {
    shell("staff", "/ops");
    const bar = await bottomBar();
    const more = await within(bar).findByRole("button", { name: "More pages" });
    await userEvent.click(more);
    await screen.findByRole("menu");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
    expect(more).toHaveFocus();
    expect(screen.getByTestId("location")).toHaveTextContent("/ops");
  });

  it("More is marked current when the open page is one of its entries", async () => {
    shell("staff", "/simulator");
    const more = await within(await bottomBar()).findByRole("button", { name: "More pages" });
    expect(more).toHaveClass("text-accent");
  });

  it("owner: Overview goes to their home; Reports and Settings sit under More", async () => {
    shell("owner", "/home/H-1042", ["H-1042"]);
    const bar = await bottomBar();
    await waitFor(() => expect(within(bar).getAllByRole("link")).toHaveLength(4));
    expect(within(bar).getByRole("link", { name: "Overview" })).toHaveAttribute("href", "/home/H-1042");
    await userEvent.click(within(bar).getByRole("button", { name: "More pages" }));
    expect(within(await screen.findByRole("menu")).getAllByRole("menuitem").map((i) => i.textContent)).toEqual(["Reports", "Settings"]);
  });

  it("device team: four pages fit, so there is no More", async () => {
    shell("device_team", "/map");
    const bar = await bottomBar();
    await waitFor(() => expect(within(bar).getAllByRole("link")).toHaveLength(4));
    expect(within(bar).queryByRole("button", { name: "More pages" })).toBeNull();
  });
});
