import { defineConfig, devices } from "@playwright/test";

// The e2e test starts its own backend (port 8001, fresh SQLite, in-memory Redis) and frontend (port 5174).
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 8_000 },
  reporter: [["list"]],
  use: { baseURL: "http://localhost:5174", trace: "retain-on-failure", viewport: { width: 1440, height: 900 } },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    {
      command: "rm -f data/e2e.db && DATABASE_URL=sqlite:///./data/e2e.db STORAGE_DIR=./data/e2e-files uv run uvicorn app.main:app --port 8001",
      cwd: "../backend", url: "http://localhost:8001/api/v1/health", timeout: 60_000, reuseExistingServer: false,
    },
    { command: "API_TARGET=http://localhost:8001 pnpm exec vite --port 5174 --strictPort", url: "http://localhost:5174", timeout: 60_000, reuseExistingServer: false },
  ],
});
