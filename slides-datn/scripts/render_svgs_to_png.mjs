import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, "..");
const svgDir = path.join(root, "assets", "svg");
const pngDir = path.join(root, "assets", "png");

fs.mkdirSync(pngDir, { recursive: true });

const svgs = [
  { file: "03-advanced-rag.svg", w: 1320, h: 620 },
  { file: "05-graph-rag.svg", w: 1410, h: 620 },
  { file: "08-verischolar-architecture.svg", w: 1700, h: 620 },
];

for (const { file, w, h } of svgs) {
  const src = path.join(svgDir, file);
  const out = path.join(pngDir, file.replace(/\.svg$/, ".png"));
  const htmlPath = path.join(pngDir, `_tmp_${file}.html`);
  const svgContent = fs.readFileSync(src, "utf8");
  const html = `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html, body { width: ${w}px; height: ${h}px; overflow: hidden; background: #FFFFFF; }
  svg { display: block; width: ${w}px; height: ${h}px; }
</style>
</head>
<body>${svgContent}</body>
</html>`;
  fs.writeFileSync(htmlPath, html, "utf8");
  execFileSync(
    "google-chrome",
    [
      "--headless=new",
      "--disable-gpu",
      "--no-sandbox",
      "--hide-scrollbars",
      "--force-device-scale-factor=2",
      `--window-size=${w},${h}`,
      `--screenshot=${out}`,
      `file://${htmlPath}`,
    ],
    { stdio: "pipe" }
  );
  fs.unlinkSync(htmlPath);
  const sizeKb = Math.round(fs.statSync(out).size / 1024);
  console.log(`Rendered ${path.basename(out)} (${w * 2}x${h * 2}px, ${sizeKb} KB)`);
}
