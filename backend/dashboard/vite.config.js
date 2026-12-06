import { defineConfig } from "vite";
export default defineConfig({
  server: { proxy: { "/v1/family": { target: "http://127.0.0.1:18791" } } },
});
