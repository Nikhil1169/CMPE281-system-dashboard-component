import { defineConfig } from "vitest/config";
import path from "node:path";

export default defineConfig({
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"], css: false,
    coverage: { provider: "v8", reporter: ["text-summary", "text", "html"], include: ["src/**/*.{ts,tsx}"], exclude: ["src/test/**", "src/main.tsx", "src/**/*.test.*"] },
  },
});
