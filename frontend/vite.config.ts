/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, Vite serves the React app on :5173 and forwards API calls to Flask on :5000,
// so the browser sees one origin and the Flask session cookie just works.
// In production, Flask serves the built files from frontend/dist.
// API_TARGET is set by docker-compose so the proxy reaches the backend container.
declare const process: { env: Record<string, string | undefined> };
const apiTarget = process.env.API_TARGET ?? "http://127.0.0.1:5000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": apiTarget,
      "/healthz": apiTarget,
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    restoreMocks: true,
    reporters: ["verbose"], // list every test case by name
    coverage: {
      provider: "v8",
      reporter: ["text", "html"], // table in the terminal, full report in coverage/index.html
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/**/*.test.{ts,tsx}", "src/test/**", "src/main.tsx", "src/vite-env.d.ts"],
      thresholds: { lines: 80, statements: 80, functions: 80, branches: 80 }, // npm test fails below 80%
    },
  },
});
