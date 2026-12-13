import { fileURLToPath } from "node:url";

import { defineConfig } from "@playwright/test";

const port = "5178";
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "./src/features/bootstrap",
  testMatch: "Bootstrap.e2e.ts",
  use: {
    baseURL,
    viewport: { width: 1280, height: 720 },
    video: "on",
    trace: "retain-on-failure",
  },
  webServer: {
    command: "uv run --locked knowdom frontend",
    cwd: fileURLToPath(new URL("..", import.meta.url)),
    env: { KNOWDOM_FRONTEND_HOST: "127.0.0.1", KNOWDOM_FRONTEND_PORT: port },
    url: baseURL,
    reuseExistingServer: false,
  },
});
