import { defineConfig, devices } from "@playwright/test";

// Needs a migrated database with demo data (`uv run python -m app.demo.seed`).
// Servers that are already running are reused outside CI. Set E2E_RUNNING=1 to test a
// stack that is already up (such as Docker, which does not publish the API port).
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 60_000,
  reporter: [["list"]],
  use: { baseURL: "http://localhost:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: process.env.E2E_RUNNING ? undefined : [
    {
      command: "uv run --directory ../backend uvicorn app.main:app --port 8000",
      url: "http://localhost:8000/api/v1/health/ready",
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "npm run dev",
      url: "http://localhost:3000",
      reuseExistingServer: !process.env.CI,
    },
  ],
});
