/**
 * Single-file offline build of the Advisor: `npm run build:offline` writes
 * dist-offline/suryavolt-advisor.html with script, styles, fonts and data inlined.
 */
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { viteSingleFile } from "vite-plugin-singlefile";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  base: "./",
  mode: "offline",
  publicDir: false,
  plugins: [react(), tailwindcss(), viteSingleFile({ removeViteModuleLoader: true })],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    outDir: "dist-offline",
    emptyOutDir: true,
    sourcemap: false,
    chunkSizeWarningLimit: 4000,
    rollupOptions: { input: fileURLToPath(new URL("./suryavolt-advisor.html", import.meta.url)) },
  },
});
