import { defineConfig, devices } from "@playwright/test";

// Starts nothing by itself: give it a running site (BASE_URL) so the same tests check local, CI and production.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  retries: 0,
  workers: 2,
  reporter: "list",
  use: { locale: "es-MX", baseURL: process.env.BASE_URL ?? "http://localhost:3000", channel: process.env.PW_CHANNEL, screenshot: "only-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL } },
    { name: "phone", use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL, viewport: { width: 360, height: 740 }, hasTouch: true } },
  ],
});
