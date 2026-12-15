#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

function parseArgs(argv) {
  let htmlPath = path.resolve("slides-datn/index.html");
  let jsonOut = false;
  for (let i = 2; i < argv.length; i += 1) {
    if (argv[i] === "--html" && argv[i + 1]) {
      htmlPath = path.resolve(argv[i + 1]);
      i += 1;
    } else if (argv[i] === "--json") {
      jsonOut = true;
    }
  }
  return { htmlPath, jsonOut };
}

const { htmlPath, jsonOut } = parseArgs(process.argv);
const errors = [];

if (!fs.existsSync(htmlPath)) {
  const missing = {
    passed: false,
    errors: [`HTML file not found: ${htmlPath}`],
    slideCount: 0,
    contentSlideCount: 0,
  };
  console.log(jsonOut ? JSON.stringify(missing) : missing.errors.join("\n"));
  process.exit(1);
}

const htmlDir = path.dirname(htmlPath);
const rawHtml = fs.readFileSync(htmlPath, "utf8");

if (/<\s*script[^>]*type\s*=\s*["']module["']/i.test(rawHtml)) {
  errors.push("ES module <script type=\"module\"> is forbidden under offline file:// protocol");
}

let allCssText = rawHtml;
for (const match of rawHtml.matchAll(/<link[^>]+rel=["']stylesheet["'][^>]+href=["']([^"']+)["']/gi)) {
  const cssPath = path.resolve(htmlDir, match[1]);
  if (!fs.existsSync(cssPath)) {
    errors.push(`Missing stylesheet: ${match[1]}`);
  } else {
    allCssText += "\n" + fs.readFileSync(cssPath, "utf8");
  }
}
if (!/@media\s+print/i.test(allCssText)) {
  errors.push("Missing @media print rule for 16:9 PDF export");
}

const forbiddenRegexes = [
  /\bgpt-4o(?:-mini)?\b/i,
  /\bclaude\b/i,
  /liêm\s+chính/iu,
];
const strippedHtml = rawHtml
  .replace(/<style[\s\S]*?<\/style>/gi, " ")
  .replace(/<script[\s\S]*?<\/script>/gi, " ");
for (const rx of forbiddenRegexes) {
  const m = strippedHtml.match(rx);
  if (m) {
    errors.push(`Forbidden model or excluded infra term found in HTML: "${m[0]}"`);
  }
}

for (const match of rawHtml.matchAll(/<img[^>]+src=["']([^"']+)["']/gi)) {
  const src = match[1];
  if (!src.startsWith("data:")) {
    const resolved = path.resolve(htmlDir, src);
    if (!fs.existsSync(resolved)) {
      errors.push(`Missing image asset on disk: ${src}`);
    }
  }
}

for (const match of rawHtml.matchAll(/<iframe[^>]+src=["']([^"']+)["']/gi)) {
  const rawSrc = match[1].split("?")[0];
  if (/^(https?:|file:|\/)/i.test(rawSrc)) {
    errors.push(`Embedded Archify iframe src must be relative, got: ${rawSrc}`);
  } else if (!fs.existsSync(path.resolve(htmlDir, rawSrc))) {
    errors.push(`Missing embedded Archify iframe target: ${rawSrc}`);
  }
}

for (const match of rawHtml.matchAll(/<a[^>]+class=["'][^"']*trace-btn[^"']*["'][^>]+href=["']([^"']+)["']/gi)) {
  const href = match[1];
  if (/^(https?:|file:|\/)/i.test(href)) {
    errors.push(`Interactive Trace link must be relative, got: ${href}`);
  } else if (!fs.existsSync(path.resolve(htmlDir, href))) {
    errors.push(`Missing Interactive Trace HTML target: ${href}`);
  }
}

const probeScript = `
<script>
(function () {
  window.addEventListener("load", function () {
    const stage = document.querySelector(".deck-stage");
    if (stage) {
      stage.style.transform = "none";
      stage.style.width = "1920px";
      stage.style.height = "1080px";
    }
    const slides = Array.from(document.querySelectorAll(".slide"));
    const domErrors = [];
    let contentCount = 0;
    let coverCount = 0;
    let thankYouCount = 0;
    const seenSections = [];

    slides.forEach((slide, idx) => {
      const label = "Slide #" + (idx + 1);
      const prevStyle = slide.getAttribute("style") || "";
      slide.style.opacity = "1";
      slide.style.visibility = "visible";
      slide.style.display = "flex";
      slide.style.position = "relative";
      slide.style.width = "1920px";
      slide.style.height = "1080px";

      const kind = slide.getAttribute("data-kind") || "content";
      if (kind === "cover") coverCount += 1;
      else if (kind === "thankyou") thankYouCount += 1;
      else contentCount += 1;

      const sec = slide.getAttribute("data-section");
      if (sec) seenSections.push(sec);

      if (slide.scrollHeight > slide.clientHeight + 3 || slide.scrollWidth > slide.clientWidth + 3) {
        domErrors.push(label + " overflows 1920x1080 frame (" + slide.scrollWidth + "x" + slide.scrollHeight + ")");
      }

      if (kind === "content") {
        const titleEl = slide.querySelector(".slide-title");
        if (!titleEl) {
          domErrors.push(label + " missing .slide-title");
        } else {
          const titlePx = parseFloat(getComputedStyle(titleEl).fontSize);
          if (titlePx < 52.5) {
            domErrors.push(label + " font-size on .slide-title too small: " + titlePx + "px (< 53px)");
          }
        }

        slide.querySelectorAll(".level-1").forEach((el) => {
          const px = parseFloat(getComputedStyle(el).fontSize);
          if (px < 37.0) {
            domErrors.push(label + " font-size on .level-1 too small: " + px + "px (< 28pt / 37.3px)");
          }
        });

        slide.querySelectorAll(".level-2, .fig-caption").forEach((el) => {
          const px = parseFloat(getComputedStyle(el).fontSize);
          if (px < 31.5) {
            domErrors.push(label + " font-size on .level-2/.fig-caption too small: " + px + "px (< 24pt / 32px)");
          }
        });

        let totalVisualLines = 0;
        slide.querySelectorAll(".content-line, .card-heading").forEach((el) => {
          const cs = getComputedStyle(el);
          const fsPx = parseFloat(cs.fontSize) || 32;
          const lhPx = parseFloat(cs.lineHeight) || fsPx * 1.35;
          const h = el.getBoundingClientRect().height;
          if (h > 0) {
            totalVisualLines += Math.max(1, Math.round(h / lhPx));
          }
        });
        if (totalVisualLines > 9) {
          domErrors.push(label + " exceeds max 9 content lines: rendered " + totalVisualLines + " visual lines");
        }

        slide.querySelectorAll(".figure-box, .table-box, .archify-stage-box").forEach((box) => {
          const cap = box.querySelector(".fig-caption");
          if (!cap || !/^(Hình\\s+[1-9]\\d*|Bảng\\s+[1-9]\\d*):/.test(cap.textContent.trim())) {
            domErrors.push(label + " figure/table box missing valid Hình/Bảng caption");
          }
        });
      }

      slide.querySelectorAll("img").forEach((img) => {
        if (!img.complete || img.naturalWidth === 0) {
          domErrors.push(label + " broken image failed to render: " + (img.getAttribute("src") || ""));
        }
      });

      const numPill = slide.querySelector(".slide-num-pill");
      const expectedNum = (idx + 1) + " / " + slides.length;
      if (!numPill || numPill.textContent.trim() !== expectedNum) {
        domErrors.push(label + " missing or mismatched slide number pill: expected " + expectedNum);
      }

      slide.setAttribute("style", prevStyle);
    });

    if (slides.length > 17 || slides.length < 10) {
      domErrors.push("Expected 10-17 total slides (<= 15 content slides), got " + slides.length);
    }
    if (coverCount !== 1 || thankYouCount !== 1 || contentCount > 15) {
      domErrors.push("Invalid slide breakdown: cover=" + coverCount + ", content=" + contentCount + ", thankyou=" + thankYouCount);
    }
    for (const reqSec of ["1", "2", "3", "4", "5"]) {
      if (!seenSections.includes(reqSec)) {
        domErrors.push("Missing mandatory Khoa CNTT section data-section=" + reqSec);
      }
    }

    const out = document.createElement("script");
    out.id = "__verify_report__";
    out.type = "application/json";
    out.textContent = JSON.stringify({
      slideCount: slides.length,
      contentSlideCount: contentCount,
      domErrors,
    });
    document.body.appendChild(out);
  });
})();
</script>
`;

const probeFile = path.join(htmlDir, `.verify-probe-${process.pid}.html`);
const injectedHtml = rawHtml.includes("</body>")
  ? rawHtml.replace("</body>", `${probeScript}</body>`)
  : `${rawHtml}${probeScript}`;

let slideCount = 0;
let contentSlideCount = 0;

try {
  fs.writeFileSync(probeFile, injectedHtml, "utf8");
  const dumpedDom = execFileSync(
    "/usr/bin/google-chrome",
    [
      "--headless=new",
      "--no-sandbox",
      "--disable-gpu",
      "--window-size=1920,1080",
      "--virtual-time-budget=2000",
      "--dump-dom",
      pathToFileURL(probeFile).href,
    ],
    { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 }
  );
  const reportMatch = dumpedDom.match(/<script id="__verify_report__" type="application\/json">([\s\S]*?)<\/script>/);
  if (!reportMatch) {
    errors.push("Headless Chrome failed to emit __verify_report__ payload");
  } else {
    const parsed = JSON.parse(reportMatch[1]);
    slideCount = parsed.slideCount;
    contentSlideCount = parsed.contentSlideCount;
    errors.push(...parsed.domErrors);
  }
} finally {
  if (fs.existsSync(probeFile)) {
    fs.unlinkSync(probeFile);
  }
}

const result = {
  passed: errors.length === 0,
  errors,
  slideCount,
  contentSlideCount,
};

if (jsonOut) {
  console.log(JSON.stringify(result));
} else if (result.passed) {
  console.log(`PASS: ${slideCount} slides (${contentSlideCount} content slides) verified cleanly.`);
} else {
  console.error("FAIL:\n" + errors.map((e) => `  - ${e}`).join("\n"));
}

process.exit(result.passed ? 0 : 1);
