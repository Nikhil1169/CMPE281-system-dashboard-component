// Full UI audit of the SafeNest platform through http://localhost:8080 (real F1 + F3 + F4).
// For every role, page and width: console errors, failed API calls (5xx, unexpected 4xx), horizontal overflow,
// visible error states, and the content each page must show. Then every scenario end to end.
import { createRequire } from "node:module";
import fs from "node:fs";
// Playwright comes from the frontend's node_modules. Run with: make audit (stack up and seeded; it reseeds afterwards).
const require = createRequire(new URL("../../safenest-f1/frontend/package.json", import.meta.url));
const { chromium } = require("@playwright/test");

const WEB = process.env.WEB ?? "http://localhost:8080";
const OUT = new URL("../../test-results/audit/", import.meta.url).pathname;
fs.mkdirSync(OUT, { recursive: true });
const PW = "SafeNest2026!";
const results = [];
const fail = (area, msg) => { results.push({ ok: false, area, msg }); console.log("FAIL", area, "-", msg); };
const pass = (area, msg) => { results.push({ ok: true, area, msg }); console.log("ok  ", area, "-", msg); };
const check = (cond, area, msg) => (cond ? pass(area, msg) : fail(area, msg));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await chromium.launch();

async function session(email, { width = 1440, height = 900, dark = false } = {}) {
  const ctx = await browser.newContext({ viewport: { width, height }, colorScheme: dark ? "dark" : "light" });
  const page = await ctx.newPage();
  const log = { console: [], bad: [] };
  page.on("console", (m) => { if (m.type() === "error") log.console.push(m.text()); });
  page.on("pageerror", (e) => log.console.push("PAGEERROR " + e.message));
  page.on("response", (r) => {
    const u = r.url();
    if (u.includes("/api/") && r.status() >= 400) log.bad.push(`${r.status()} ${r.request().method()} ${u.replace(WEB, "")}`);
  });
  if (email) {
    await page.goto(`${WEB}/login`);
    await page.getByRole("textbox", { name: "E-mail" }).fill(email);
    await page.getByRole("textbox", { name: "Password" }).fill(PW);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 10000 });
    await sleep(1500);
  }
  return { ctx, page, log };
}

/** Visit a page and audit it. expect: strings that must be visible. allow: API statuses that are expected here. */
async function audit(s, path, name, { expect = [], allow = [], width } = {}) {
  s.log.console.length = 0; s.log.bad.length = 0;
  await s.page.goto(WEB + path);
  await sleep(2600);
  const area = `${name} @${width ?? s.page.viewportSize().width}`;
  const info = await s.page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    text: document.body.innerText,
    notFound: !!document.body.innerText.match(/This page does not exist/),
    errorNotice: [...document.querySelectorAll('[role=status]')].map((n) => n.innerText).filter((t) => /not reachable|could not|error|failed/i.test(t)),
    skeletons: document.querySelectorAll('.animate-pulse').length,
  }));
  const badApi = s.log.bad.filter((b) => !allow.some((a) => b.startsWith(a)));
  const cons = s.log.console.filter((c) => !(allow.length && /status of 40[34]/.test(c)));
  check(!info.notFound, area, "page exists");
  check(info.overflow <= 1, area, `no horizontal scroll (${info.overflow}px)`);
  check(badApi.length === 0, area, `API calls ok ${badApi.join("; ")}`);
  check(cons.length === 0, area, `no console errors ${cons.slice(0, 3).join(" | ")}`);
  check(info.errorNotice.length === 0, area, `no error notice ${info.errorNotice.join(" | ")}`);
  check(info.skeletons === 0, area, `finished loading (${info.skeletons} skeletons)`);
  for (const t of expect) check(info.text.includes(t), area, `shows "${t}"`);
  const file = `${name.replace(/[^\w]+/g, "_")}_${s.page.viewportSize().width}${s.dark ? "_dark" : ""}.png`;
  await s.page.screenshot({ path: OUT + file, fullPage: true });
  return info;
}

const OWNER_PAGES = [
  ["/home/H-1042", "owner home", ["Welcome home", "House status"]],
  ["/map", "owner map", ["Homes"]],
  ["/houses/H-1042/floor", "floor map", ["Kitchen", "Bathroom"]],
  ["/alerts", "alerts", ["Alerts"]],
  ["/routine", "daily routine", ["Daily routine", "Usual pattern from"]],
  ["/reports", "reports", ["Reports"]],
  ["/settings", "settings", ["Settings"]],
  ["/settings?tab=rules", "settings rules", ["Alert rules", "Quiet hours", "Glass break"]],
];
const STAFF_PAGES = [
  ["/ops", "staff ops", ["Operations"]],
  ["/map", "staff map", ["Homes in San Jose"]],
  ["/alerts", "staff alerts", ["Alerts"]],
  ["/routine?house=H-1042", "staff routine", ["Daily routine"]],
  ["/devices", "devices", ["Devices"]],
  ["/reports", "staff reports", ["Reports"]],
  ["/ai", "ai models", ["AI models", "Serving live alerts", "Versions"]],
  ["/simulator", "simulator", ["Simulator", "Scenarios", "AI service", "Alert monitor log"]],
  ["/backups", "backups", ["Backups", "Back up now", "Jobs"]],
  ["/settings", "staff settings", ["Settings"]],
  ["/health", "system health", ["System health", "Databases", "Audit log"]],
];

// ---------- 1. every page, every role, three widths, dark mode for the new pages ----------
for (const width of [1440, 1280, 390]) {
  const o = await session("maria@example.com", { width, height: width === 390 ? 844 : 900 });
  check(o.page.url().endsWith("/home/H-1042"), `maria login @${width}`, "lands on her home (Decision Table 4)");
  for (const [p, n, e] of OWNER_PAGES) await audit(o, p, n, { expect: width === 390 ? e.slice(0, 1) : e });
  await o.ctx.close();
  const st = await session("staff@safenest.io", { width, height: width === 390 ? 844 : 900 });
  check(st.page.url().endsWith("/ops"), `staff login @${width}`, "lands on Operations");
  for (const [p, n, e] of STAFF_PAGES) await audit(st, p, n, { expect: width === 390 ? e.slice(0, 1) : e });
  await st.ctx.close();
}
{
  const d = await session("staff@safenest.io", { dark: true }); d.dark = true;
  for (const [p, n, e] of STAFF_PAGES.filter(([p]) => ["/ai", "/simulator", "/backups", "/health", "/routine?house=H-1042"].includes(p))) await audit(d, p, n + " dark", { expect: e });
  await d.ctx.close();
}

// ---------- 2. role menus and refusals ----------
const menuOf = async (s) => s.page.evaluate(() => [...document.querySelectorAll("aside nav a, nav a")].map((a) => a.textContent.trim()).filter(Boolean));
{
  const o = await session("maria@example.com");
  const m = await menuOf(o);
  check(m.includes("Daily routine") && !m.includes("AI models") && !m.includes("Simulator") && !m.includes("Backups"), "owner menu", m.slice(0, 7).join(", "));
  for (const p of ["/ai", "/simulator", "/backups"]) {
    const i = await audit(o, p, `owner refused ${p}`, { allow: ["403"] });
    check(/may not use this page/i.test(i.text), `owner refused ${p}`, "explains the refusal");
  }
  await o.ctx.close();
  const dv = await session("dev@safenest.io");
  const dm = await menuOf(dv);
  check(dv.page.url().endsWith("/map") && !dm.includes("Daily routine") && !dm.includes("AI models"), "device team menu", dm.slice(0, 5).join(", "));
  await audit(dv, "/map", "device team map", { expect: ["Homes"] });
  await audit(dv, "/houses/H-1042/floor", "device team floor", { expect: ["Kitchen"] });
  const r = await audit(dv, "/routine?house=H-1042", "device team routine refused", { allow: ["403"] });
  check(/may not/i.test(r.text), "device team routine refused", "explains the refusal");
  await dv.ctx.close();
  const j = await session("james@example.com");
  check(j.page.url().endsWith("/map"), "james login", "two homes -> own map");
  const jr = await audit(j, "/routine", "james routine (house picker)", { expect: ["Daily routine"] });
  check(/H-1043|Hughes/.test(jr.text), "james routine", "house picker offers his homes");
  await j.ctx.close();
}

// ---------- 3. scenarios ----------
// 3a. simulator scenarios, each must give a sensible outcome, while Maria watches live
const maria = await session("maria@example.com");
await maria.page.goto(`${WEB}/home/H-1042`); await sleep(1500);
const staff = await session("staff@safenest.io");
await staff.page.goto(`${WEB}/simulator`); await sleep(2500);
const outcome = async () => (await staff.page.locator("[aria-live=polite]").last().innerText()).replace(/\s+/g, " ");
const expectOutcome = {
  glass: /Glass break.*Alert A-/, fall: /Fall.*Alert A-/, duplicate: /twice.*repeat \(true\)/, coughs: /one alert that counts/,
  cough_night: /Cough/, ambiguous: /Normal|No alert/, fail_loud: /nothing it could classify|Alert A-/,
};
const titles = { glass: "Glass breaks", fall: "A fall", duplicate: "Same event twice", coughs: "Ten coughs", cough_night: "Cough at 2 AM", ambiguous: "Furniture and laughing", fail_loud: "Loud bang, AI down" };
for (const [id, t] of Object.entries(titles)) {
  staff.log.bad.length = 0;
  await staff.page.getByRole("button", { name: new RegExp("^" + t) }).click();
  await staff.page.waitForFunction(() => !document.body.innerText.includes("Sending…"), null, { timeout: 15000 }).catch(() => {});
  await sleep(700);
  const o = await outcome();
  check(expectOutcome[id].test(o) && !staff.log.bad.length, `scenario ${id}`, o.slice(0, 140));
}
await sleep(1500);
const toasts = await maria.page.evaluate(() => [...document.querySelectorAll("[data-sonner-toast]")].map((t) => t.innerText.replace(/\n/g, " ")));
const bell = await maria.page.getByRole("button", { name: /^Alerts, \d+ new/ }).getAttribute("aria-label");
check(toasts.length > 0 && Number(bell.match(/\d+/)[0]) >= 3, "live: Maria sees new alerts", `${bell}; toasts: ${toasts.slice(0, 2).join(" | ")}`);
const status = await maria.page.evaluate(() => document.body.innerText.match(/Concerning|Warning|Good/)?.[0]);
check(status === "Concerning", "live: Maria's home turns Concerning", String(status));
// custom sound + device missed + outage
await staff.page.getByLabel("What the microphone heard").fill("A loud scream from the kitchen");
await staff.page.getByRole("button", { name: "Send" }).click(); await sleep(2500);
check(/Scream.*Alert A-/.test(await outcome()), "custom sound", (await outcome()).slice(0, 120));
await staff.page.getByRole("button", { name: "Report missed" }).click(); await sleep(2500);
check(/Device warning|not yet over|missed|device/i.test(await outcome()), "device missed", (await outcome()).slice(0, 120));
await staff.page.getByRole("switch", { name: "Simulate an AI outage" }).click(); await sleep(1500);
check(await staff.page.getByText("Not classifying").isVisible(), "outage on", "AI service shows Not classifying");
await staff.page.getByRole("switch", { name: "Simulate an AI outage" }).click(); await sleep(1500);
check(await staff.page.getByText("Classifying", { exact: true }).isVisible(), "outage off", "AI service back to Classifying");

// 3b. alert detail as owner and staff, actions, escalation, care link
const fallId = (await staff.page.evaluate(async () => {
  const r = await fetch("/api/v1/alerts?houseId=H-1042&status=new,notified,escalated&size=20", { headers: { authorization: "Bearer " + JSON.parse(localStorage.getItem("safenest.auth") || "{}")?.accessToken } });
  return r.ok ? (await r.json()).items.find((a) => a.type === "fall")?.alertId : null;
})) ?? null;
// a fresh emergency (an escalated one may not be escalated by hand, Table 45). Emergency, because only SMS and e-mail
// to the care center carry its link, and a safety alert goes by push alone in the daytime (Table 44). From the last
// microphone, so it is not merged with the scream above (same room and type within 10 minutes).
const mics = await staff.page.locator("#sim-dev option").evaluateAll((os) => os.map((o) => o.value));
await staff.page.selectOption("#sim-dev", mics[mics.length - 1]);
await staff.page.getByLabel("What the microphone heard").fill("A loud scream, someone is hurt");
await staff.page.getByRole("button", { name: "Send" }).click(); await sleep(2000);
const freshId = (await outcome()).match(/Alert (A-[0-9a-f]+)/)?.[1];
check(!!freshId, "fresh alert for escalation", String(freshId));
await staff.page.goto(`${WEB}/alerts/${freshId}`); await sleep(2500);
const staffDetail = await staff.page.evaluate(() => document.body.innerText);
for (const t of ["What the alert monitor heard", "Why the AI decided this", "Response", "Notifications", "Timeline", "Escalate to"])
  check(staffDetail.includes(t), "staff alert detail", `shows "${t}"`);
const alertUrl = staff.page.url();
await staff.page.selectOption("#esc-target", "careCenter");
await staff.page.getByRole("button", { name: "Escalate now" }).click(); await sleep(3500);
const careLink = await staff.page.evaluate(() => [...document.querySelectorAll("a")].map((a) => a.href).find((h) => h.includes("/a/f3:")));
check(!!careLink, "escalate to care center", careLink ? "care-center link listed" : "no care link");
await maria.page.goto(alertUrl); await sleep(2500);
const ownerDetail = await maria.page.evaluate(() => document.body.innerText);
check(ownerDetail.includes("What the alert monitor heard") && !ownerDetail.includes("Escalate to") && !ownerDetail.includes("Notifications"), "owner alert detail", "evidence yes; escalate and notification log hidden (staff only)");
await audit(maria, new URL(alertUrl).pathname, "owner alert detail", {});
if (careLink) {
  const care = await session(null, { width: 390, height: 844 });
  await care.page.goto(careLink); await sleep(2500);
  const ack = care.page.getByRole("button", { name: "Acknowledge" });
  check(await ack.isVisible(), "care link", "Acknowledge offered");
  await ack.click(); await sleep(2000);
  const t = await care.page.evaluate(() => document.body.innerText);
  check(/Acknowledged/.test(t) && !(await ack.isVisible().catch(() => false)), "care link acknowledge", "status Acknowledged, button gone");
  await care.page.screenshot({ path: OUT + "care_link_390.png", fullPage: true });
  await care.ctx.close();
}
// owner resolves it (Table 23 R2 after the care center acknowledged)
await maria.page.goto(alertUrl); await sleep(2000);
const resolveBtn = maria.page.getByRole("button", { name: "Resolve" });
if (await resolveBtn.isVisible()) { await resolveBtn.click(); await sleep(2000); }
check(/Resolved/.test(await maria.page.evaluate(() => document.body.innerText)), "owner resolves", "status Resolved");
// family read-only link
const shareBtn = maria.page.getByRole("button", { name: /Share read-only link/ });
if (await shareBtn.isVisible()) {
  const linkUrl = await maria.page.evaluate(async (path) => {
    const tok = JSON.parse(localStorage.getItem("safenest.auth") || "{}")?.accessToken;
    const r = await fetch(`/api/v1/alerts/${path.split("/").pop()}/link`, { method: "POST", headers: { authorization: "Bearer " + tok } });
    return r.ok ? (await r.json()).url : null;
  }, new URL(alertUrl).pathname);
  if (linkUrl) {
    const fam = await session(null, { width: 390, height: 844 });
    await fam.page.goto(WEB + linkUrl); await sleep(2500);
    const ft = await fam.page.evaluate(() => document.body.innerText);
    const clipOk = await fam.page.evaluate(async () => { const a = document.querySelector("audio"); return a ? (await fetch(a.src)).status : "no audio"; });
    check(!/Acknowledge/.test(ft) && /only see this one alert/.test(ft), "family link", "read-only, one alert");
    check(clipOk === 200, "family link clip", `clip ${clipOk}`);
    await fam.ctx.close();
  } else fail("family link", "could not create a link (token key?)");
}

// 3c. AI models: evaluate, broken deploy, roll back
await staff.page.goto(`${WEB}/ai`); await sleep(2500);
await staff.page.getByRole("row", { name: /Qwen/ }).getByRole("button", { name: "Evaluate" }).click();
await sleep(1200);
const prog = await staff.page.locator("[aria-label^=Evaluating]").count();
await sleep(6000);
const qwenRow = await staff.page.getByRole("row", { name: /Qwen/ }).innerText();
check(prog > 0 || /%\s*·\s*details/.test(qwenRow), "evaluate", `progress shown=${prog > 0}; row: ${qwenRow.replace(/\s+/g, " ").slice(0, 80)}`);
await staff.page.getByRole("row", { name: /Qwen/ }).getByRole("button", { name: /details/ }).click(); await sleep(800);
const dlg = await staff.page.getByRole("dialog").innerText();
check(/Precision/.test(dlg) && /Confusion table/.test(dlg), "evaluation dialog", "precision/recall and confusion table");
const dlgOverflow = await staff.page.evaluate(() => { const d = document.querySelector("[role=dialog]"); return d.scrollWidth - d.clientWidth; });
check(dlgOverflow <= 1, "evaluation dialog", `no sideways scroll in the dialog (${dlgOverflow}px)`);
await staff.page.keyboard.press("Escape");
const tag = `broken${Date.now() % 10000}:1b`;
await staff.page.getByLabel("Ollama model tag").fill(tag);
await staff.page.getByRole("button", { name: "Register", exact: true }).click(); await sleep(1500);
await staff.page.getByRole("button", { name: "Deploy a version" }).click(); await sleep(600);
const val = await staff.page.evaluate((t) => [...document.querySelectorAll("#dep-model option")].find((o) => o.textContent.includes(t))?.value, tag);
await staff.page.selectOption("#dep-model", val);
await staff.page.getByRole("dialog").getByRole("button", { name: "Deploy" }).click(); await sleep(6000);
const rows = await staff.page.locator("tbody tr").allInnerTexts();
check(rows.some((r) => r.includes(tag) && r.includes("Failed")) && rows.some((r) => /Llama/.test(r) && /Active/.test(r)), "deploy broken tag", "Failed, Llama still Active");
await staff.page.getByRole("button", { name: "Deploy a version" }).click(); await sleep(600);
const qv = await staff.page.evaluate(() => [...document.querySelectorAll("#dep-model option")].find((o) => o.textContent.includes("Qwen"))?.value);
await staff.page.selectOption("#dep-model", qv);
await staff.page.getByRole("dialog").getByRole("button", { name: "Deploy" }).click(); await sleep(6000);
const rows2 = await staff.page.locator("tbody tr").allInnerTexts();
check(rows2.some((r) => /Qwen/.test(r) && /Active/.test(r)), "deploy Qwen", "Qwen Active");
await staff.page.getByRole("button", { name: "Roll back" }).click(); await sleep(4000);
const rows3 = await staff.page.locator("tbody tr").allInnerTexts();
check(rows3.some((r) => /Llama/.test(r) && /Active/.test(r)), "roll back", "Llama Active again");

// 3d. backups
await staff.page.goto(`${WEB}/backups`); await sleep(2000);
await staff.page.getByRole("button", { name: "Back up PostgreSQL" }).click(); await sleep(5000);
const jobs = await staff.page.locator("tbody tr").allInnerTexts();
check(jobs.some((r) => /PostgreSQL/.test(r) && /Done/.test(r) && /kB|MB/.test(r)), "backup postgres", jobs[0]?.replace(/\s+/g, " "));
await staff.page.getByRole("button", { name: /Request a restore/ }).click(); await sleep(500);
check(await staff.page.getByRole("dialog").getByRole("button", { name: "Restore" }).isDisabled(), "restore guard", "Restore disabled until RESTORE is typed");
await staff.page.getByLabel("Type RESTORE").fill("RESTORE");
await staff.page.getByRole("dialog").getByRole("button", { name: "Restore" }).click(); await sleep(2000);
check((await staff.page.locator("tbody tr").allInnerTexts()).some((r) => /Recorded/.test(r)), "restore", "request recorded");

// 3e. routine check (staff, other house) and settings rules save as owner
await staff.page.goto(`${WEB}/routine?house=H-1050`); await sleep(2500);
check(/Daily routine/.test(await staff.page.evaluate(() => document.body.innerText)), "routine other house", "staff can open any home");
await maria.page.goto(`${WEB}/settings?tab=rules`); await sleep(2500);
const before = await maria.page.getByLabel("Cough: wait before the next contact").inputValue();
await maria.page.selectOption("[aria-label='Cough: wait before the next contact']", before === "300" ? "600" : "300");
await maria.page.getByRole("button", { name: "Save rules" }).click(); await sleep(1500);
check(/Alert rules saved/.test(await maria.page.evaluate(() => document.body.innerText)), "rules save", "saved to F3");
const emergencySwitch = maria.page.getByRole("switch", { name: /Fall: emergency sounds are always on/ });
check(await emergencySwitch.isDisabled(), "rules limit", "emergency rule cannot be switched off");

// 3f. reports: generate and download through the real F4 job
await maria.page.goto(`${WEB}/reports`); await sleep(2000);
const rep = await maria.page.evaluate(async () => {
  const tok = JSON.parse(localStorage.getItem("safenest.auth") || "{}")?.accessToken;
  const h = { authorization: "Bearer " + tok, "content-type": "application/json" };
  const r = await fetch("/api/v1/reports", { method: "POST", headers: h, body: JSON.stringify({ houseId: "H-1042", type: "weekly", format: "csv", from: "2026-11-24", to: "2026-12-01" }) });
  const j = await r.json();
  for (let i = 0; i < 30; i++) {
    const s = await (await fetch(`/api/v1/reports/${j.jobId}`, { headers: h })).json();
    if (s.downloadUrl) { const f = await fetch(s.downloadUrl); return `${f.status} ${(await f.text()).split("\n")[0]}`; }
    await new Promise((x) => setTimeout(x, 500));
  }
  return "not ready";
});
check(/^200 "?time"?,"?houseId/.test(rep), "report CSV via F4 job", rep);

await maria.ctx.close(); await staff.ctx.close();
// 3h. phone bottom bar: More holds the entries that do not fit
for (const [email, want] of [["maria@example.com", "Settings"], ["staff@safenest.io", "Backups"]]) {
  const ph = await session(email, { width: 390, height: 844 });
  const more = ph.page.getByRole("button", { name: "More pages" });
  check(await more.isVisible(), `phone menu ${email}`, "More is shown");
  await more.click(); await sleep(400);
  await ph.page.getByRole("menuitem", { name: want }).click(); await sleep(1500);
  check(ph.page.url().includes(want === "Settings" ? "/settings" : "/backups"), `phone menu ${email}`, `More > ${want} opens it`);
  await ph.page.screenshot({ path: OUT + `phone_more_${want}.png` });
  await ph.ctx.close();
}
// 3g. new owner adds a home (F4 create + rooms)
{
  const n = await session("newowner@example.com");
  check(n.page.url().endsWith("/houses/new"), "newowner login", "lands on Add home");
  await n.ctx.close();
}
await browser.close();
const bad = results.filter((r) => !r.ok);
fs.writeFileSync(OUT + "results.json", JSON.stringify(results, null, 1));
console.log(`\n${results.length - bad.length} passed, ${bad.length} failed`);
for (const b of bad) console.log("  FAIL", b.area, "-", b.msg);
process.exitCode = bad.length ? 1 : 0;
