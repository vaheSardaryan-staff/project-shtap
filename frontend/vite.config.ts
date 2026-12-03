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
  // manualChunks: libraries go into their own long-cached chunks, so no chunk exceeds Vite's 500 kB warning size.
  // The chunks must not import each other in a cycle: "react" holds React and the router (including
  // @remix-run/router) and imports nothing else; "ui" and "icons" import only "react".
  build: {
    outDir: "dist",
    sourcemap: true,
    assetsInlineLimit: 0,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (/node_modules\/(react|react-dom|react-router|react-router-dom|scheduler|@remix-run\/router)\//.test(id)) {
            return "react";
          }
          if (id.includes("@tabler")) return "icons";
          return "ui"; // Base UI, Material Plus and their helpers (floating-ui, lucide, use-sync-external-store)
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["src/test/setup.ts"],
    css: false,
  },
});
