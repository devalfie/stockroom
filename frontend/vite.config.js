import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

export default defineConfig({
  base: "./",
  plugins: [react()],
  resolve: {
    alias: {
      "@testing-library/react": fileURLToPath(
        new URL("./node_modules/@testing-library/react/dist/index.js", import.meta.url),
      ),
      "axe-core": fileURLToPath(new URL("./node_modules/axe-core/axe.js", import.meta.url)),
      vitest: fileURLToPath(new URL("./node_modules/vitest/dist/index.js", import.meta.url)),
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    fs: { allow: [".."] },
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    environmentOptions: { jsdom: { url: "http://localhost" } },
    setupFiles: "./src/testSetup.js",
    include: ["../tests/frontend/**/*.{test,spec}.{js,jsx}"],
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("@zxing")) return "scanner";
          if (id.includes("recharts") || id.includes("/d3-")) return "charts";
          if (id.includes("node_modules")) return "vendor";
        },
      },
    },
  },
});
