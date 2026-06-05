import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: {
      "@driftly/core": fileURLToPath(new URL("packages/core/src/index.ts", import.meta.url)),
      "@driftly/runner-local": fileURLToPath(
        new URL("packages/runner-local/src/index.ts", import.meta.url),
      ),
    },
  },
});
