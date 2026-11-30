import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const repoRoot = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@contrat": fileURLToPath(new URL("../contrat", import.meta.url)),
    },
  },
  server: {
    port: 5171,
    strictPort: true,
    fs: {
      allow: [repoRoot],
    },
  },
});
