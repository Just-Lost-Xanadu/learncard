import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 65000,
  expect: { timeout: 9000 },
  use: {
    actionTimeout: 8000,
    baseURL: "http://127.0.0.1:4173",
    channel: process.env.BROWSER_CHANNEL || undefined,
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "python tests/serve_ui.py",
    cwd: "../backend",
    url: "http://127.0.0.1:4173/api/health",
    reuseExistingServer: false,
  },
});
