import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
  envDir: process.env.KNOWDOM_E2E_FLOW || mode.startsWith("home-trial-") ? false : undefined,
  cacheDir: process.env.KNOWDOM_E2E_FLOW ? process.env.KNOWDOM_E2E_CACHE ?? ".vite/e2e" : undefined,
  server: process.env.VITE_KNOWDOM_SYNTHETIC_ONBOARDING === "1" ? {
    host: "127.0.0.1",
    proxy: {
      "/api/v1": `http://127.0.0.1:${process.env.KNOWDOM_API_PORT ?? "8000"}`,
    },
  } : undefined,
}));
