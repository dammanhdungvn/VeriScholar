#!/usr/bin/env node
/**
 * Bundles `slides-datn/index.html` + CSS + JS + inline SVGs + all PNG/JPG assets
 * into a single 100% self-contained offline file: `slides-datn/slide-datn.html`.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SLIDES_DIR = path.resolve(__dirname, "..");
const SRC_HTML = path.join(SLIDES_DIR, "index.html");
const OUT_HTML = path.join(SLIDES_DIR, "slide-datn.html");

const MIME_BY_EXT = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
  ".gif": "image/gif",
};

function toDataUri(relPath) {
  const absPath = path.resolve(SLIDES_DIR, relPath);
  if (!fs.existsSync(absPath)) {
    throw new Error(`Missing asset referenced by index.html: ${relPath}`);
  }
  const ext = path.extname(absPath).toLowerCase();
  const mime = MIME_BY_EXT[ext] || "application/octet-stream";
  const b64 = fs.readFileSync(absPath).toString("base64");
  return `data:${mime};base64,${b64}`;
}

let html = fs.readFileSync(SRC_HTML, "utf8");

// 1. Inline all local stylesheets
html = html.replace(
  /<link\s+rel=["']stylesheet["']\s+href=["']([^"']+)["']\s*\/?>/gi,
  (_m, href) => {
    const cssPath = path.resolve(SLIDES_DIR, href);
    const css = fs.readFileSync(cssPath, "utf8");
    return `<style>\n${css}\n  </style>`;
  }
);

// 2. Inline all local <img src="assets/..."> as base64 data URIs
let inlinedImgCount = 0;
html = html.replace(/(<img\b[^>]*\bsrc=["'])([^"']+)(["'])/gi, (full, pre, src, post) => {
  if (/^(data:|https?:)/i.test(src)) return full;
  inlinedImgCount += 1;
  return `${pre}${toDataUri(src)}${post}`;
});

// 3. Inline all local <script defer src="scripts/..."> safely
let inlinedScriptCount = 0;
html = html.replace(
  /<script\s+(?:defer\s+)?src=["']([^"']+)["']\s*><\/script>/gi,
  (_m, src) => {
    const jsPath = path.resolve(SLIDES_DIR, src);
    const js = fs.readFileSync(jsPath, "utf8").replace(/<\/script>/gi, "<\\/script>");
    inlinedScriptCount += 1;
    return `<script>\n${js}\n  </script>`;
  }
);

// 4. Remove external relative Archify links inside Q&A Backup panel so standalone file has zero broken links
html = html.replace(
  /<div class="qa-panel">\s*<h3>Sơ đồ Archify Tương tác[\s\S]*?<\/div>\s*<\/div>/i,
  ""
);

fs.writeFileSync(OUT_HTML, html, "utf8");
const sizeMb = (fs.statSync(OUT_HTML).size / (1024 * 1024)).toFixed(2);
console.log(
  `Built standalone single-file presentation: ${OUT_HTML} (${sizeMb} MB, ${inlinedImgCount} images, ${inlinedScriptCount} scripts inlined)`
);
