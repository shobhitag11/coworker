import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// During local development the API runs on :8000; Vite proxies /api to it.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:8000" } },
});
