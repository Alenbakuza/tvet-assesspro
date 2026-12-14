import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

const API = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env.ASSESS_API_URL ?? "http://localhost:8000";

// Staff console: installable, app shell precached. API responses are never cached (shared staff machines).
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "prompt",
      includeAssets: ["icon.svg"],
      manifest: {
        name: "AssessPro staff console",
        short_name: "AssessPro",
        description: "Item bank, papers, sessions, invigilation, marking and results",
        lang: "en-ZA",
        start_url: "/",
        display: "standalone",
        background_color: "#f8fafc",
        theme_color: "#0f766e",
        icons: [{ src: "icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any maskable" }],
      },
      workbox: {
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api\//],
      },
    }),
  ],
  server: { port: 5181, strictPort: true, proxy: { "/api": { target: API, changeOrigin: true } } },
  preview: { port: 5181, proxy: { "/api": { target: API, changeOrigin: true } } },
  build: { target: "es2022", sourcemap: true },
});
