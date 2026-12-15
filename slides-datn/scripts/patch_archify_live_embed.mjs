#!/usr/bin/env node
/**
 * Injects clean `?slide=1` live signal-flow embed mode into compiled Archify HTML files.
 * - Hides toolbar, header, cards, nav, overview-map (pure diagram only)
 * - Preserves Archify's authentic `signal-flow` gradient backdrop, glows, comets & ripples
 * - Calls `window.Archify.motionGovernor.resume()` after load so live comet/ripple relay
 *   animation ALWAYS runs at 60fps even under `file://` where iframe localStorage is blocked!
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const INTERACTIVE_DIR = path.resolve(__dirname, "../archify-interactive");

const START_MARKER = "<!-- ARCHIFY_SLIDE_LIVE_START -->";
const END_MARKER = "<!-- ARCHIFY_SLIDE_LIVE_END -->";

const INJECT_BLOCK = `${START_MARKER}
<script>
(function () {
  try {
    var qs = new URLSearchParams(window.location.search);
    if (qs.get('slide') !== '1') return;
    var theme = qs.get('theme') === 'light' ? 'light' : 'dark';
    var preset = qs.get('preset') || 'signal-flow';
    document.documentElement.setAttribute('data-slide-live', 'true');
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.setAttribute('data-preset', preset);

    function activateLiveSignalFlow() {
      document.documentElement.setAttribute('data-theme', theme);
      document.documentElement.setAttribute('data-preset', preset);
      var svg = document.querySelector('.diagram-container svg');
      if (svg) svg.setAttribute('data-preset', preset);
      if (window.Archify) {
        if (window.Archify.preset && typeof window.Archify.preset.apply === 'function') {
          try { window.Archify.preset.apply(preset); } catch (_) {}
        }
        if (window.Archify.motionGovernor && typeof window.Archify.motionGovernor.resume === 'function') {
          try { window.Archify.motionGovernor.resume(); } catch (_) {}
        }
      }
    }

    window.addEventListener('DOMContentLoaded', activateLiveSignalFlow);
    window.addEventListener('load', function () {
      activateLiveSignalFlow();
      setTimeout(activateLiveSignalFlow, 120);
    });
  } catch (_) {}
})();
</script>
<style>
/* ARCHIFY_SLIDE_LIVE_MODE */
html[data-slide-live="true"],
html[data-slide-live="true"] body {
  margin: 0 !important;
  padding: 0 !important;
  width: 100% !important;
  height: 100% !important;
  overflow: hidden !important;
}
html[data-slide-live="true"] .toolbar,
html[data-slide-live="true"] .header,
html[data-slide-live="true"] .cards,
html[data-slide-live="true"] .diagram-nav,
html[data-slide-live="true"] .overview-map,
html[data-slide-live="true"] .focus-chip,
html[data-slide-live="true"] .route-probe,
html[data-slide-live="true"] .semantic-lens,
html[data-slide-live="true"] .diagram-guide,
html[data-slide-live="true"] .node-finder,
html[data-slide-live="true"] .node-outline {
  display: none !important;
}
html[data-slide-live="true"] .container {
  max-width: none !important;
  width: 100% !important;
  height: 100% !important;
  padding: 0 !important;
  margin: 0 !important;
}
html[data-slide-live="true"] .diagram-container {
  --archify-nav-reserve: 0px !important;
  width: 100% !important;
  height: 100% !important;
  margin: 0 !important;
  padding: 12px 18px !important;
  border: none !important;
  border-radius: 0 !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
}
html[data-slide-live="true"] .diagram-container > svg {
  width: 100% !important;
  height: 100% !important;
  max-width: 100% !important;
  max-height: 100% !important;
  min-width: 0 !important;
  object-fit: contain !important;
}
</style>
${END_MARKER}`;

const files = fs.readdirSync(INTERACTIVE_DIR).filter((f) => f.endsWith(".html"));
for (const file of files) {
  const full = path.join(INTERACTIVE_DIR, file);
  let html = fs.readFileSync(full, "utf8");
  // Strip any previous injection (either new markers or legacy un-marked injection)
  html = html.replace(
    new RegExp(`${START_MARKER}[\\s\\S]*?${END_MARKER}\\n?`, "g"),
    ""
  );
  html = html.replace(
    /\n?<script>\n\(function \(\) \{\n  try \{\n    var qs = new URLSearchParams[\s\S]*?\/\* ARCHIFY_SLIDE_LIVE_MODE \*\/[\s\S]*?<\/style>\n?/g,
    "\n"
  );
  html = html.replace("</head>", `${INJECT_BLOCK}\n</head>`);
  fs.writeFileSync(full, html, "utf8");
  console.log(`[patched] ${file} (authentic signal-flow + motionGovernor.resume)`);
}
