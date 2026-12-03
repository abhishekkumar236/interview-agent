import { resolve } from "node:path"

import { defineConfig, devices } from "@playwright/test"

/**
 * End-to-end tests against the real stack. Before `npm run e2e`, start in the repo root:
 *   docker compose up -d --wait
 *   AUTH_RATE_LIMIT_PER_MINUTE=60 uv run uvicorn ai_agent.main:create_app --factory --port 3001
 *   uv run ai-agent-worker
 * (The higher auth limit: every test sign-in comes from one IP, 127.0.0.1.)
 * Playwright builds and starts this app itself, on port 3100.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  workers: 1, // one shared test user and one API: run in order
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://localhost:3100",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /global\.setup\.ts/, teardown: "teardown" },
    { name: "teardown", testMatch: /global\.teardown\.ts/ },
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        storageState: "e2e/.auth/user.json",
        // A fake microphone: allowed without a prompt, and it "hears" this recording
        // (a spoken answer made with the Windows speech engine), played in a loop.
        launchOptions: {
          args: [
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            `--use-file-for-fake-audio-capture=${resolve("e2e/fixtures/spoken-answer.wav")}`,
          ],
        },
      },
      dependencies: ["setup"],
    },
  ],
  webServer: {
    command: "npm run build && npm run start -- -p 3100",
    url: "http://localhost:3100/login",
    reuseExistingServer: true,
    timeout: 240_000,
  },
})
