import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

const API = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env.ASSESS_API_URL ?? "http://localhost:8000";

// Student app: installable PWA for phones; GET /me/* responses are cached network-first for low bandwidth.
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "prompt",
      includeAssets: ["icon.svg"],
      manifest: {
        name: "AssessPro for students",
        short_name: "My exams",
        description: "Exams, results, appeals and support",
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
        // Results and the timetable stay readable on a flaky phone connection; writes always go to the network.
        runtimeCaching: [{
          urlPattern: ({ url, request }) => url.pathname.startsWith("/api/v1/assess/me") && request.method === "GET",
          handler: "NetworkFirst",
          options: { cacheName: "assess-api", networkTimeoutSeconds: 6, expiration: { maxEntries: 100, maxAgeSeconds: 7 * 86400 } },
        }],
      },
    }),
  ],
  server: { port: 5183, strictPort: true, proxy: { "/api": { target: API, changeOrigin: true } } },
  preview: { port: 5183, proxy: { "/api": { target: API, changeOrigin: true } } },
  build: { target: "es2022", sourcemap: true },
});
