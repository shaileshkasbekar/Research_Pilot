import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In development, requests to /api are proxied to the FastAPI backend,
// so the browser sees a single origin and no CORS issues arise.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      // VITE_PROXY_TARGET lets the browser tests point the app at their own test API.
      "/api": process.env.VITE_PROXY_TARGET || "http://localhost:8000",
    },
  },
  // Unit tests (Vitest + Testing Library). Browser tests live in e2e/ and run with Playwright.
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.js"],
    include: ["src/**/*.test.{js,jsx}"],
    css: false,
  },
});
