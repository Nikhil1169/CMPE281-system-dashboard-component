// Records the live-alert moment: staff map with the list open, a new emergency on a green home,
// the pin cross-fades to a red octagon and pulses, the list row and the counters update. Run with the stack up.
import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
const WEB = process.env.WEB ?? "http://localhost:5173";
const STUBS = process.env.STUBS_URL ?? "http://localhost:9000";
const HOUSE = process.env.HOUSE ?? "H-1062";
const out = new URL("../../screenshots/video/", import.meta.url).pathname;
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, recordVideo: { dir: out, size: { width: 1440, height: 900 } } });
const page = await ctx.newPage();
await page.goto(`${WEB}/login`);
await page.getByLabel("E-mail").fill("staff@safenest.io");
await page.getByLabel("Password").fill("SafeNest2026!");
await page.getByRole("button", { name: "Sign in" }).click();
await page.waitForURL(/\/ops/);
await page.goto(`${WEB}/map?q=Nguyen`);
await page.getByRole("button", { name: "List view" }).click();
await page.waitForTimeout(2500);
// The simulator raises the alert: a sound event to the real alert monitor when F3_URL is set (Docker), else the stub.
const backend = new URL("../../backend/", import.meta.url).pathname;
const t0 = Date.now();
execFileSync("uv", ["run", "python", "-m", "scripts.simulate", "alert", "--house", HOUSE, "--room", "Kitchen", "--type", "glass_break"],
  { cwd: backend, stdio: "inherit", env: { ...process.env, STUBS_URL: STUBS } });
await page.locator('.sn-pin[data-status="red"]').first().waitFor();
console.log(`pin red after ${Date.now() - t0} ms`);
await page.waitForTimeout(4000);
await page.screenshot({ path: out + "live-alert-after.png" });
const video = page.video();
await ctx.close();
await browser.close();
console.log("video:", await video.path());
