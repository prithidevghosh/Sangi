import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  timeout: 90000,
  outputDir: "./test-results",
  workers: 1,
  use: { actionTimeout: 10000 },
});
