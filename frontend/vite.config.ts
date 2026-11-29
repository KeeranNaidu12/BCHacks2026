import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, Vite serves the React app on :5173 and forwards API calls to Flask on :5000,
// so the browser sees one origin and the Flask session cookie just works.
// In production, Flask serves the built files from frontend/dist.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:5000",
      "/healthz": "http://127.0.0.1:5000",
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
