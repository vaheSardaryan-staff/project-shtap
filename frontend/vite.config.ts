/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev: the Vite server proxies API calls to FastAPI on :8000.
// Prod: `npm run build` writes dist/, which FastAPI serves itself.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/health": "http://127.0.0.1:8000",
    },
  },
  // assetsInlineLimit 0: never turn small files (e.g. tiny font subsets) into data: URIs.
  // The server's Content-Security-Policy only allows fonts from 'self', so an inlined font would be blocked.
  build: { outDir: "dist", sourcemap: true, assetsInlineLimit: 0 },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["src/test/setup.ts"],
    css: false,
  },
});
