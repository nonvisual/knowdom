import { defineConfig } from "vite";

export default defineConfig({
  envDir: process.env.KNOWDOM_E2E_FLOW ? false : undefined,
  cacheDir: process.env.KNOWDOM_E2E_FLOW ? process.env.KNOWDOM_E2E_CACHE ?? ".vite/e2e" : undefined,
});
