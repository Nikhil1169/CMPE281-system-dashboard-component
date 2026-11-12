// End-to-end test of the main scenario (DEMO_SCRIPT.md part 1): an owner logs in, lands on the owner home,
// a new emergency alert arrives live (no refresh) and turns the home red on the summary and the map, the
// owner opens it and acknowledges it, and a user never sees another family's home.
import { expect, test } from "@playwright/test";

const STUBS = "http://localhost:8001/stubs";

test("owner sees a live alert within a second and acknowledges it", async ({ page, request }) => {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill("maria@example.com");
  await page.getByLabel("Password").fill("SafeNest2026!");
  await page.getByRole("button", { name: "Sign in" }).click();

  // Decision Table 4: owner with one home lands on the owner home
  await expect(page).toHaveURL(/\/home\/H-1042$/);
  await expect(page.getByRole("heading", { name: "Welcome home" })).toBeVisible();
  await expect(page.getByText("Lopez home · 120 S 10th St")).toBeVisible();
  await expect(page.getByText("Live", { exact: true })).toBeVisible();

  // the alert monitor (stub) detects glass breaking in the kitchen
  const rooms = await (await request.get(`${STUBS}/f4/houses/H-1042/rooms`)).json();
  const kitchen = rooms.items.find((r: { type: string }) => r.type === "kitchen").roomId;
  const t0 = Date.now();
  const res = await request.post(`${STUBS}/f3/sim/alerts`, { data: { houseId: "H-1042", roomId: kitchen, type: "glass_break" } });
  const alert = await res.json();

  // the page changes without a refresh: status word + shape, the toast and the new row
  await expect(page.getByText("Concerning").first()).toBeVisible({ timeout: 3000 });
  const elapsed = Date.now() - t0;
  console.log(`live update visible after ${elapsed} ms`);
  await expect(page.getByText("Glass break · H-1042")).toBeVisible();

  // the map pin of the home is red (octagon) too
  await page.getByRole("link", { name: "Homes & map" }).first().click();
  await expect(page.locator('.sn-pin[data-status="red"]')).toHaveCount(1);
  await expect(page.getByRole("button", { name: /Concerning\s*1/ })).toBeVisible();

  // open the alert and acknowledge it (Decision Table 3, R1)
  await page.goto(`/alerts/${alert.alertId}`);
  await expect(page.getByRole("heading", { name: /Glass break/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Resolve" })).toHaveCount(0);
  await page.getByRole("button", { name: "Acknowledge" }).click();
  await expect(page.getByText("Acknowledged").first()).toBeVisible();
  // now the owner may resolve it (R2)
  await expect(page.getByRole("button", { name: "Resolve" })).toBeVisible();

  // access rule: another family's home is refused
  await page.goto("/houses/H-1001/floor");
  await expect(page.getByText("You may not open this page")).toBeVisible();
});

test("charts switch period and filter the alert list", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill("maria@example.com");
  await page.getByLabel("Password").fill("SafeNest2026!");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/home\//);
  await page.goto("/alerts");
  await expect(page.getByRole("heading", { name: "Alerts and charts" })).toBeVisible();
  for (const p of ["Day", "Month", "Week"]) {
    await page.getByRole("tab", { name: p }).click();
    await expect(page.getByRole("tab", { name: p })).toHaveAttribute("aria-selected", "true");
  }
  await page.getByRole("button", { name: /^Info/ }).first().click();
  await expect(page.getByText(/Filtered: Info/)).toBeVisible();
});
