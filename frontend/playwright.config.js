import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, devices } from "@playwright/test";

/**
 * Browser tests. Playwright starts two servers itself:
 * - the API on port 8001 with offline fakes (backend/tests/e2e_server.py): no API keys, no internet;
 * - the Vite dev server on port 5174, proxying /api to that API.
 * Your normal servers on 8000 / 5173 are not touched.
 *
 * First time: npx playwright install chromium   (or set PW_CHANNEL=chrome to use installed Chrome)
 */
const API_PORT = 8001;
const WEB_PORT = 5174;
// The backend's virtual environment if there is one (Windows or macOS/Linux), else "python" on PATH (CI).
const venvPython = ["../backend/.venv/Scripts/python.exe", "../backend/.venv/bin/python"].map((p) => resolve(p)).find(existsSync);
const python = process.env.E2E_PYTHON || (venvPython ? `"${venvPython}"` : "python");

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  // On GitHub, "github" turns failures into annotations shown on the run page.
  reporter: process.env.CI ? [["github"], ["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL || undefined } }],
  webServer: [
    {
      command: `${python} -m tests.e2e_server`,
      cwd: "../backend",
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      env: { E2E_API_PORT: String(API_PORT) },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      env: { VITE_PROXY_TARGET: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
