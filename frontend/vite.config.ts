import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/",
  build: { outDir: "dist", assetsDir: "assets", emptyOutDir: true },
  // "/api/lab" must come before "/api": the first matching prefix wins.
  server: { proxy: { "/api/lab": "http://127.0.0.1:5100", "/api": "http://127.0.0.1:5000" } },
});
