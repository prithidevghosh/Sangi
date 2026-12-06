import { defineConfig } from "vite";
export default defineConfig({
  server: {
    proxy: {
      "/v1/family": {
        target: process.env.SANGI_FAMILY_API || "http://127.0.0.1:18792",
      },
    },
  },
});
