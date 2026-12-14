import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const API = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env.ASSESS_API_URL ?? "http://localhost:8000";

// Exam client: no service worker. Lab machines run it inside the Safe Exam Browser; answers are kept in
// memory and sessionStorage and autosaved to the server, never in a shared cache.
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
  server: { port: 5182, strictPort: true, proxy: { "/api": { target: API, changeOrigin: true } } },
  preview: { port: 5182, proxy: { "/api": { target: API, changeOrigin: true } } },
  build: { target: "es2022", sourcemap: true },
});
