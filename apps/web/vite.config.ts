/// <reference types="vitest/config" />
import path from "node:path";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function getNodeModulePackageName(id: string): string | null {
  const normalized = id.replace(/\\/g, "/");
  const idx = normalized.lastIndexOf("/node_modules/");
  if (idx === -1) return null;
  const rest = normalized.slice(idx + "/node_modules/".length);
  if (rest.startsWith("@")) {
    const parts = rest.split("/");
    return parts.length >= 2 ? `${parts[0]}/${parts[1]}` : null;
  }
  const slash = rest.indexOf("/");
  return slash === -1 ? rest : rest.slice(0, slash);
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  build: {
    chunkSizeWarningLimit: 650,
    rollupOptions: {
      output: {
        manualChunks(id: string) {
          const pkg = getNodeModulePackageName(id);
          if (!pkg) return undefined;

          if (pkg === "pdfjs-dist") {
            return "pdf-vendor";
          }
          if (pkg === "katex") {
            return "katex-vendor";
          }
          if (pkg === "d3-force" || pkg.startsWith("d3-")) {
            return "graph-vendor";
          }
          if (
            pkg === "react-markdown" ||
            pkg === "remark-gfm" ||
            pkg === "unified" ||
            pkg.startsWith("micromark") ||
            pkg.startsWith("mdast-util")
          ) {
            return "markdown-vendor";
          }
          if (
            pkg === "react" ||
            pkg === "react-dom" ||
            pkg === "react-router-dom"
          ) {
            return "react-vendor";
          }

          return undefined;
        },
      },
    },
  },
  server: {
    port: 5173,
    fs: {
      strict: false,
    },
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    reporters: ["default"],
    passWithNoTests: true,
    hookTimeout: 30000,
    testTimeout: 30000,
  },
});
