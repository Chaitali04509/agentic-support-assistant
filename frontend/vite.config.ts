import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // In dev, proxy API calls to the FastAPI backend.
    proxy: { "/api": "http://localhost:8000", "/health": "http://localhost:8000" },
  },
});
