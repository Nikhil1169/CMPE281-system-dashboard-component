// Page tests for the alert monitor (F3) screens in the dashboard: the alert evidence and response panels (L2, L4, L9),
// AI models (L10, L11), daily routine (L8, Table 46) and the simulator (the home gateway of H-1042).
import { describe, expect, it, vi, beforeEach } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { AlertEvidence, AlertResponse } from "@/pages/f3/AlertInsights";
import ModelsPage from "@/pages/f3/Models";
import RoutinePage from "@/pages/f3/Routine";
import SimulatorPage from "@/pages/f3/Simulator";
import type { AiModel, MonitorStatus, Patterns } from "@/api/f3";
import { fail, mockApi, renderPage, signIn } from "./pageHarness";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));
beforeEach(() => vi.clearAllMocks());

// ---------- alert detail: what was heard, and the response ----------

const EVENT = { eventId: "E-7", deviceId: "MIC-1", description: "glass shattering in the kitchen", levelDb: 92, durationSec: 1.4,
  ts: "2026-12-02T10:00:00Z", label: "glass_break", confidence: 0.87, status: "classified" as const };

describe("AlertEvidence (L2: why the AI decided)", () => {
  it("shows the sound, the merge count, the confidence and the model", () => {
    renderPage(<AlertEvidence a={{ status: "new", confidence: 0.87, count: 3, reason: "Sharp breaking sound", modelVersion: "llama3.2:3b",
      promptVersion: "v3", latencyMs: 412, event: EVENT }} />);
    expect(screen.getByText("Sound event E-7 from device MIC-1")).toBeInTheDocument();
    expect(screen.getByText(/glass shattering in the kitchen/)).toBeInTheDocument();
    expect(screen.getByText(/Merged/)).toHaveTextContent("Merged 3 events of the same kind within 10 minutes");
    expect(screen.getByRole("meter", { name: "Confidence" })).toHaveAttribute("aria-valuenow", "87");
    expect(screen.getByText("87%")).toBeInTheDocument();
    expect(screen.getByText("Sharp breaking sound")).toBeInTheDocument();
    expect(screen.getByText(/prompt v3 · 412 ms/)).toBeInTheDocument();
  });

  it("an alert without a sound event says so, and an unclassified sound is explained", () => {
    const { unmount } = renderPage(<AlertEvidence a={{ status: "new" }} />);
    expect(screen.getByText("Raised by the alert monitor itself (no sound event)")).toBeInTheDocument();
    expect(screen.getByText("No explanation was recorded.")).toBeInTheDocument();
    expect(screen.queryByText(/Merged/)).toBeNull();
    unmount();
    renderPage(<AlertEvidence a={{ status: "new", event: { ...EVENT, status: "unclassified", label: null, confidence: null } }} />);
    expect(screen.getByText(/could not classify this sound/)).toBeInTheDocument();
  });
});

describe("AlertResponse (L4 escalation, L9 notifications)", () => {
  beforeEach(() => signIn("staff"));

  it("an owner sees nothing once the alert is acknowledged", () => {
    renderPage(<AlertResponse a={{ alertId: "A-1", status: "acknowledged", escalateRemainingSec: 30 }} staff={false} />);
    expect(screen.queryByText("Response")).toBeNull();
  });

  it("an owner sees who is told next, and when, while nobody has acknowledged", () => {
    renderPage(<AlertResponse a={{ alertId: "A-1", status: "notified", escalateRemainingSec: 30, nextContact: "Carlos" }} staff={false} />);
    expect(screen.getByRole("timer")).toHaveTextContent("Carlos is told in 30 s");
    expect(screen.queryByRole("button", { name: /Escalate now/ })).toBeNull();
  });

  it("staff escalate to the care center with a note and see the notification log", async () => {
    const api = mockApi({
      "POST /alerts/A-1/escalate": { ok: true },
      "GET /alerts/A-1/notifications": { items: [
        { id: 1, channel: "sms", status: "sent", sentAt: "2026-12-02T10:00:05Z", contact: "Rosa", priority: 1, detail: "", link: null },
        { id: 2, channel: "email", status: "failed", sentAt: "2026-12-02T10:01:05Z", contact: "Care center", priority: null, detail: "bounced", link: "/a/f3:A-1:tok" },
      ] },
    });
    renderPage(<AlertResponse a={{ alertId: "A-1", status: "notified" }} staff />);
    expect((await screen.findByText("SMS")).closest("p")).toHaveTextContent("SMS to Rosa · contact 1");
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Care-center link/ })).toHaveAttribute("href", "/a/f3:A-1:tok");
    await userEvent.selectOptions(screen.getByLabelText("Escalate to"), "careCenter");
    await userEvent.type(screen.getByLabelText("Note (optional)"), "no answer from Maria");
    await userEvent.click(screen.getByRole("button", { name: /Escalate now/ }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Escalated to care center"));
    expect(api.sent("POST", "/alerts/A-1/escalate").map((c) => c.body)).toEqual([{ target: "careCenter", note: "no answer from Maria" }]);
    expect(screen.getByLabelText("Note (optional)")).toHaveValue("");
  });

  it("staff cannot escalate a closed alert, and a refusal is shown without the service prefix", async () => {
    mockApi({ "GET /alerts/A-2/notifications": { items: [] } });
    const { unmount } = renderPage(<AlertResponse a={{ alertId: "A-2", status: "resolved" }} staff />);
    expect(await screen.findByText("No one has been notified yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Escalate now/ })).toBeNull();
    unmount();
    mockApi({ "GET /alerts/A-3/notifications": { items: [] }, "POST /alerts/A-3/escalate": fail(409, "F3 alert monitor: already escalated") });
    renderPage(<AlertResponse a={{ alertId: "A-3", status: "acknowledged" }} staff />);
    await userEvent.click(screen.getByRole("button", { name: /Escalate now/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("already escalated"));
  });
});

// ---------- AI models ----------

const model = (o: Partial<AiModel>): AiModel => ({ id: "M-1", name: "Llama 3.2", ollamaTag: "llama3.2:3b", promptVersion: "v3", version: "1",
  task: "sound labels", status: "Registered", avgLatencyMs: 0, p95LatencyMs: 0, errorRate: 0, accuracy: null, evalProgress: 0,
  isActive: false, eval: null, ...o });
const ACTIVE = model({ id: "M-1", status: "Active", isActive: true, avgLatencyMs: 410, p95LatencyMs: 800, errorRate: 0.02, accuracy: 0.91,
  eval: { items: 40, avgLatencyMs: 400, errorRate: 0, labels: ["glass_break", "cough"], columns: ["glass_break", "cough"],
    confusion: { glass_break: { glass_break: 9, cough: 1 }, cough: { cough: 10 } },
    perLabel: { glass_break: { precision: 1, recall: 0.9 }, cough: { precision: 0.91, recall: 1 } },
    mistakes: [{ description: "a plate drops", expected: "glass_break", got: "cough" }] } });
const SPARE = model({ id: "M-2", name: "Qwen 2.5", ollamaTag: "qwen2.5:3b", status: "Registered" });
const BROKEN = model({ id: "M-3", name: "Llama 9", ollamaTag: "llama9:70b", status: "Failed" });

describe("AI models (L10 evaluate, L11 deploy and roll back)", () => {
  beforeEach(() => signIn("staff"));

  it("shows the serving model's live numbers and each version's state as a word", async () => {
    mockApi({ "GET /ai/models": { items: [ACTIVE, SPARE, BROKEN] } });
    renderPage(<ModelsPage />);
    const serving = (await screen.findByText("Serving live alerts")).parentElement!;
    const figure = (term: string) => within(serving).getByText(term).nextElementSibling;
    expect(figure("Average")).toHaveTextContent("410 ms");
    expect(figure("95th percentile")).toHaveTextContent("800 ms");
    expect(figure("Errors")).toHaveTextContent("2%");
    expect(figure("Accuracy")).toHaveTextContent("91%");
    const row = (name: string) => screen.getByRole("rowheader", { name }).closest("tr")!;
    expect(within(row("Llama 3.2")).getByText("Active")).toBeInTheDocument();
    expect(within(row("Qwen 2.5")).getByText("Not evaluated")).toBeInTheDocument();
    expect(within(row("Llama 9")).getByText("Failed")).toBeInTheDocument();
    // nothing retired yet, so there is nothing to roll back to
    expect(screen.getByRole("button", { name: "Roll back" })).toBeDisabled();
  });

  it("evaluation details show precision, recall, the confusion table and mistakes", async () => {
    mockApi({ "GET /ai/models": { items: [ACTIVE] } });
    renderPage(<ModelsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "91% · details" }));
    const dialog = await screen.findByRole("dialog", { name: "Evaluation of Llama 3.2" });
    const perLabel = within(dialog).getByRole("table", { name: "Precision and recall for each sound" });
    expect(within(within(perLabel).getByRole("rowheader", { name: "Glass break" }).closest("tr")!).getByText("90%")).toBeInTheDocument();
    const confusion = within(dialog).getByRole("table", { name: /Expected label/ });
    expect(within(within(confusion).getByRole("rowheader", { name: "Glass break" }).closest("tr")!).getAllByRole("cell").map((c) => c.textContent)).toEqual(["9", "1"]);
    expect(within(dialog).getByText(/a plate drops/)).toHaveTextContent("expected Glass break, got Cough");
  });

  it("Evaluate starts a run on that version", async () => {
    const api = mockApi({ "GET /ai/models": { items: [ACTIVE, SPARE] }, "POST /ai/models/M-2/evaluate": { ok: true } });
    renderPage(<ModelsPage />);
    const row = (await screen.findByRole("rowheader", { name: "Qwen 2.5" })).closest("tr")!;
    await userEvent.click(within(row).getByRole("button", { name: "Evaluate" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Evaluating Qwen 2.5"));
    expect(api.sent("POST", "/ai/models/M-2/evaluate")).toHaveLength(1);
  });

  it("a version mid-evaluation shows its progress and cannot be evaluated twice", async () => {
    mockApi({ "GET /ai/models": { items: [ACTIVE, { ...SPARE, evalProgress: 40 }] } });
    renderPage(<ModelsPage />);
    const row = (await screen.findByRole("rowheader", { name: "Qwen 2.5" })).closest("tr")!;
    expect(within(row).getByLabelText("Evaluating, 40%")).toBeInTheDocument();
    expect(within(row).getByRole("button", { name: "Evaluate" })).toBeDisabled();
  });

  it("a deploy that fails its health check says the current model keeps serving", async () => {
    const api = mockApi({ "GET /ai/models": { items: [ACTIVE, SPARE, BROKEN] }, "POST /ai/models/M-3/deploy": { ...BROKEN, status: "Failed" } });
    renderPage(<ModelsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Deploy a version" }));
    const dialog = await screen.findByRole("dialog", { name: "Deploy a model version" });
    const choice = within(dialog).getByLabelText("Version");
    // the active model is not offered
    expect(within(choice).getAllByRole("option").map((o) => (o as HTMLOptionElement).value)).toEqual(["M-2", "M-3"]);
    await userEvent.selectOptions(choice, "M-3");
    await userEvent.click(within(dialog).getByRole("button", { name: "Deploy" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Llama 9 failed its health check. Llama 3.2 is still serving."));
    expect(api.sent("POST", "/ai/models/M-3/deploy").map((c) => c.body)).toEqual([{ action: "deploy" }]);
  });

  it("a healthy deploy switches traffic, and roll back restores the retired version", async () => {
    const api = mockApi({
      "GET /ai/models": { items: [ACTIVE, SPARE, model({ id: "M-0", name: "Llama 3.1", status: "Retired" })] },
      "POST /ai/models/M-2/deploy": { ...SPARE, status: "Active" },
      "POST /ai/models/current/deploy": { ...ACTIVE },
    });
    renderPage(<ModelsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Deploy a version" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Deploy" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Qwen 2.5 is now serving alerts"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await userEvent.click(screen.getByRole("button", { name: "Roll back" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Rolled back to the previous version"));
    expect(api.sent("POST", "/ai/models/current/deploy").map((c) => c.body)).toEqual([{ action: "rollback" }]);
  });

  it("a refused role sees the reason and the page stops asking", async () => {
    signIn("owner", ["H-1042"]);
    const api = mockApi({ "GET /ai/models": fail(403, "Only service staff can manage AI models.", "FORBIDDEN") });
    renderPage(<ModelsPage />);
    expect(await screen.findByText("Only service staff can manage AI models.")).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 300));
    expect(api.sent("GET", "/ai/models")).toHaveLength(1);
  });
});

// ---------- daily routine ----------

const PATTERNS: Patterns = { houseId: "H-1042", day: "2026-12-02", localHour: 9, baselineDays: 14,
  baseline: Array.from({ length: 24 }, (_, h) => (h >= 7 && h <= 22 ? 3.25 : 0)), today: Array.from({ length: 24 }, (_, h) => (h === 8 ? 5 : 0)),
  deviationScore: 0.92, recentScores: [{ day: "2026-12-01", score: 0.31 }, { day: "2026-11-30", score: 0.8 }] };

function routine(patterns: Patterns, extra: Record<string, unknown> = {}) {
  return mockApi({
    "GET /auth/me": { id: "U-1", name: "Test User", role: "staff", houseIds: [], menu: [] },
    "GET /map/houses": { items: [{ houseId: "H-1042", name: "Lopez home" }, { houseId: "H-2001", name: "Chen home" }] },
    "GET /houses/H-1042/patterns": patterns,
    ...extra,
  });
}

describe("Daily routine (L8, Table 46: above 0.8 counts as changed)", () => {
  beforeEach(() => signIn("staff"));

  it("staff start on the Lopez home; each day's score has a word, not only a colour", async () => {
    routine(PATTERNS);
    renderPage(<RoutinePage />, "/routine");
    expect(await screen.findByText("0.92")).toBeInTheDocument();
    expect(screen.getByText("Different from usual")).toBeInTheDocument();
    // 0.31 and exactly 0.80 are both a usual day (the limit is "above 0.8")
    expect(screen.getAllByText("Like a usual day")).toHaveLength(2);
    expect(screen.getByText("Enough to compare")).toBeInTheDocument();
  });

  it("warns that a home with fewer than 7 days of history does not alert yet", async () => {
    routine({ ...PATTERNS, baselineDays: 5 });
    renderPage(<RoutinePage />, "/routine");
    expect(await screen.findByText("Needs 7 days before it alerts")).toBeInTheDocument();
  });

  it("the chart can be read as a table; hours after now are blank", async () => {
    routine(PATTERNS);
    renderPage(<RoutinePage />, "/routine");
    await userEvent.click(await screen.findByRole("button", { name: "Show as table" }));
    const hour = (h: string) => screen.getByRole("rowheader", { name: h }).closest("tr")!;
    expect(within(hour("8 AM")).getAllByRole("cell").map((c) => c.textContent)).toEqual(["3.3", "5"]);
    expect(within(hour("3 PM")).getAllByRole("cell").map((c) => c.textContent)).toEqual(["3.3", "—"]);
    expect(screen.getByRole("button", { name: "Show chart" })).toHaveAttribute("aria-pressed", "true");
  });

  it("choosing another home loads that home's routine", async () => {
    const api = routine(PATTERNS, { "GET /houses/H-2001/patterns": { ...PATTERNS, houseId: "H-2001", deviationScore: 0.1 } });
    renderPage(<RoutinePage />, "/routine");
    await screen.findByText("0.92");
    await userEvent.selectOptions(screen.getByLabelText("Choose a home"), "H-2001");
    expect(await screen.findByText("0.10")).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/routine?house=H-2001");
    expect(api.sent("GET", "/houses/H-2001/patterns")).toHaveLength(1);
  });

  it("a check that raises an alert opens it; a quiet check only says so", async () => {
    let created: { alertId: string; type: string }[] = [];
    const api = routine(PATTERNS, { "POST /houses/H-1042/patterns/run": () => ({ created }) });
    renderPage(<RoutinePage />, "/routine");
    const check = await screen.findByRole("button", { name: /Check the routine now/ });
    await userEvent.click(check);
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Routine check done: nothing unusual"));
    expect(screen.getByTestId("location")).toHaveTextContent("/routine");
    created = [{ alertId: "A-9", type: "routine_deviation" }];
    await userEvent.click(check);
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/alerts/A-9"));
    expect(toast.warning).toHaveBeenCalledWith("The routine check raised an alert");
    expect(api.sent("POST", "/houses/H-1042/patterns/run")).toHaveLength(2);
  });
});

// ---------- simulator ----------

const STATUS = (aiOutage = false): MonitorStatus => ({
  health: { status: "ok", ollama: true, adapter: "mock", activeModel: "llama3.2:3b", aiOutage, queueDepth: 0 },
  features: { MODEL_ADAPTER: "mock", aiOutage, ENABLE_CLOUD_DEPLOY: false, NOTIFIER: "log", escalationTimeoutSec: 60, promptVersion: "v3" },
  audit: [{ ts: "2026-12-02T10:00:00Z", actor: "staff@safenest.io", action: "alert_created", entity: "alert", entityId: "A-5", detail: "" }],
});
const DEVICES = { items: [
  { deviceId: "CAM-1", name: "Hall camera", type: "camera" },
  { deviceId: "MIC-1", name: "Kitchen mic", type: "microphone" },
  { deviceId: "MIC-2", name: "Bath mic", type: "microphone" },
] };

function simulator(extra: Record<string, unknown> = {}) {
  return mockApi({ "GET /simulator/status": STATUS(), "GET /houses/H-1042/devices": DEVICES, ...extra });
}

describe("Simulator (home gateway of H-1042)", () => {
  beforeEach(() => signIn("staff"));

  it("offers the seven scenarios and shows the AI service as words", async () => {
    simulator();
    renderPage(<SimulatorPage />, "/simulator");
    expect(await screen.findByText("Classifying")).toBeInTheDocument();
    expect(screen.getByText("Mock (keywords)")).toBeInTheDocument();
    expect(screen.getByText("60 s")).toBeInTheDocument();
    expect(screen.getByText("Built, switched off")).toBeInTheDocument();
    for (const t of ["Glass breaks", "A fall", "Same event twice", "Ten coughs", "Cough at 2 AM", "Furniture and laughing", "Loud bang, AI down"])
      expect(screen.getByRole("button", { name: new RegExp(t) })).toBeInTheDocument();
    expect(screen.getByText("Alert created")).toBeInTheDocument();
  });

  it("a scenario reports what the AI heard and, if asked, opens the alert", async () => {
    const api = simulator({ "POST /simulator/scenarios/glass": { eventId: "E-1", label: "glass_break", confidence: 0.93, latencyMs: 380,
      modelVersion: "llama3.2:3b", reason: "Sharp breaking sound", alertId: "A-5" } });
    renderPage(<SimulatorPage />, "/simulator");
    await userEvent.click(await screen.findByRole("button", { name: /Glass breaks/ }));
    expect(await screen.findByText("What the alert monitor did")).toBeInTheDocument();
    expect(screen.getByText(/The AI heard/)).toHaveTextContent("The AI heard Glass break with 93% confidence in 380 ms (llama3.2:3b).");
    expect(screen.getByText("Alert A-5 raised.")).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/simulator");
    await userEvent.click(screen.getByRole("switch", { name: "Open the alert after sending" }));
    await userEvent.click(screen.getByRole("button", { name: /Glass breaks/ }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/alerts/A-5"));
    expect(api.sent("POST", "/simulator/scenarios/glass")).toHaveLength(2);
  });

  it("the repeat scenario shows that the second copy had no effect", async () => {
    simulator({ "POST /simulator/scenarios/duplicate": { eventId: "E-2", first: { alertId: "A-6" }, second: { duplicate: true }, alertCount: 1 } });
    renderPage(<SimulatorPage />, "/simulator");
    await userEvent.click(await screen.findByRole("button", { name: /Same event twice/ }));
    expect(await screen.findByText(/recognised as a repeat/)).toHaveTextContent("Sent event E-2 twice. The second was recognised as a repeat (true), so there is still one alert, counting 1.");
  });

  it("your own sound goes from the first microphone; too short a text cannot be sent", async () => {
    const api = simulator({ "POST /simulator/custom": { eventId: "E-3", label: null, alertId: null } });
    renderPage(<SimulatorPage />, "/simulator");
    const mic = screen.getByLabelText("Microphone");
    await waitFor(() => expect(mic).toHaveValue("MIC-1"));
    expect(within(mic).getAllByRole("option").map((o) => (o as HTMLOptionElement).value)).toEqual(["MIC-1", "MIC-2"]);
    const text = screen.getByLabelText("What the microphone heard");
    const send = screen.getByRole("button", { name: /^Send$/ });
    await userEvent.clear(text);
    await userEvent.type(text, "  a ");
    expect(send).toBeDisabled();
    await userEvent.type(text, "dog barking  ");
    await userEvent.selectOptions(mic, "MIC-2");
    await userEvent.clear(screen.getByLabelText("Loudness (dB)"));
    await userEvent.type(screen.getByLabelText("Loudness (dB)"), "88");
    await userEvent.click(send);
    expect(await screen.findByText("No alert: ignored or held back by the home's rules.")).toBeInTheDocument();
    expect(screen.getByText(/The AI heard/)).toHaveTextContent("nothing it could classify");
    expect(api.sent("POST", "/simulator/custom").map((c) => c.body)).toEqual([{ description: "a dog barking", deviceId: "MIC-2", levelDb: 88, houseId: "H-1042" }]);
  });

  it("the outage switch turns the AI off and the status follows", async () => {
    let outage = false;
    const api = mockApi({
      "GET /simulator/status": () => STATUS(outage), "GET /houses/H-1042/devices": DEVICES,
      "POST /simulator/outage": (c: { body: { on: boolean } }) => { outage = c.body.on; return { aiOutage: outage }; },
    });
    renderPage(<SimulatorPage />, "/simulator");
    await screen.findByText("Classifying");
    await userEvent.click(screen.getByRole("switch", { name: "Simulate an AI outage" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("AI outage simulated: events come back unclassified"));
    expect(await screen.findByText("Not classifying")).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Simulate an AI outage" })).toBeChecked();
    expect(api.sent("POST", "/simulator/outage").map((c) => c.body)).toEqual([{ on: true }]);
  });

  it("reports a device as missed, and shows a failure without the service prefix", async () => {
    const api = simulator({
      "POST /simulator/devices/CAM-1/missed": { alert: { alertId: "A-7", reason: "Hall camera stopped reporting" } },
      "POST /simulator/scenarios/fall": fail(503, "F3 alert monitor: classifier queue is full"),
    });
    renderPage(<SimulatorPage />, "/simulator");
    const device = screen.getByLabelText("Device");
    await waitFor(() => expect(device).toHaveValue("CAM-1"));
    await userEvent.click(screen.getByRole("button", { name: /Report missed/ }));
    expect(await screen.findByText("Device warning raised: Hall camera stopped reporting")).toBeInTheDocument();
    expect(api.sent("POST", "/simulator/devices/CAM-1/missed")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: /A fall/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("classifier queue is full"));
  });
});
