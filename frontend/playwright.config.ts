import { fileURLToPath } from "node:url";

import { defineConfig } from "@playwright/test";

const flow = process.env.KNOWDOM_E2E_FLOW ?? "F-029";
if (!/^[\w-]+$/.test(flow)) throw new Error("Invalid browser flow name");
const port = process.env.KNOWDOM_FRONTEND_PORT ?? "5178";
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "./src",
  testMatch: "**/*.e2e.ts",
  grep: new RegExp(`@${flow}$`),
  outputDir: `test-results/${flow}`,
  reporter: [["list"], ["html", { open: "never", outputFolder: `playwright-report/${flow}` }]],
  use: {
    baseURL,
    viewport: { width: 1280, height: 720 },
    video: "on",
    trace: ["F-010", "F-001", "F-001-m1", "F-002", "F-003", "F-012", "F-013", "F-014", "F-027-ollama"].includes(flow)
      ? "off" : "retain-on-failure",
    screenshot: flow === "F-010" ? "off" : "only-on-failure",
  },
  webServer: flow === "F-003-rollback" ? undefined : {
    command: "uv run --locked knowdom frontend",
    cwd: fileURLToPath(new URL("..", import.meta.url)),
    env: {
      KNOWDOM_FRONTEND_HOST: "127.0.0.1",
      KNOWDOM_FRONTEND_PORT: port,
      KNOWDOM_E2E_FLOW: flow,
    },
    url: baseURL,
    reuseExistingServer: false,
    gracefulShutdown: { signal: "SIGINT", timeout: 5000 },
  },
});
