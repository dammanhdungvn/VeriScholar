/// <reference types="vitest/config" />
import path from "node:path";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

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
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: "vite-preload",
              test: /vite\/(preload-helper|modulepreload-polyfill)/,
              priority: 100,
              minSize: 0,
            },
            {
              name: "pdf-vendor",
              test: /node_modules.*\/pdfjs-dist\//,
              priority: 10,
            },
            {
              name: "katex-vendor",
              test: /node_modules.*\/katex\//,
              priority: 10,
            },
            {
              name: "graph-vendor",
              test: /node_modules.*\/d3-/,
              priority: 10,
            },
            {
              name: "markdown-vendor",
              test: /node_modules.*\/(react-markdown|remark-gfm|unified|micromark|mdast-util)/,
              priority: 10,
            },
            {
              name: "react-vendor",
              test: /node_modules.*\/(react|react-dom|react-router|react-router-dom)\//,
              priority: 10,
            },
          ],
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
        target: process.env.VITE_API_PROXY_TARGET || "http://localhost:8000",
        changeOrigin: true,
      },
      "/health": {
        target: process.env.VITE_API_PROXY_TARGET || "http://localhost:8000",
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
    maxWorkers: Number(process.env.VITEST_MAX_WORKERS) || 2,
    hookTimeout: 30000,
    testTimeout: 30000,
  },
});
