#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const REPO_ROOT = path.resolve(import.meta.dirname, "../..");
const SLIDES_DIR = path.join(REPO_ROOT, "slides-datn");
const IR_DIR = path.join(SLIDES_DIR, "archify-ir");
const INTERACTIVE_DIR = path.join(SLIDES_DIR, "archify-interactive");
const SVG_DIR = path.join(SLIDES_DIR, "assets/svg");
const ARCHIFY_VENDOR = path.join(REPO_ROOT, ".archify/vendor");
const ARCHIFY_BIN = path.join(ARCHIFY_VENDOR, "archify/bin/archify.mjs");
const EXPORT_SVG_BIN = path.join(ARCHIFY_VENDOR, "archify/bin/export-svg.mjs");
const WORK_DIR = path.join(REPO_ROOT, ".archify/work");

fs.mkdirSync(INTERACTIVE_DIR, { recursive: true });
fs.mkdirSync(SVG_DIR, { recursive: true });
fs.mkdirSync(WORK_DIR, { recursive: true });

if (!fs.existsSync(ARCHIFY_BIN)) {
  console.log("Cloning tt-a1i/archify into .archify/vendor...");
  fs.mkdirSync(path.dirname(ARCHIFY_VENDOR), { recursive: true });
  execFileSync("git", ["clone", "--depth", "1", "https://github.com/tt-a1i/archify.git", ARCHIFY_VENDOR], {
    cwd: REPO_ROOT,
    stdio: "inherit",
  });
}

const ARCHIFY_SPECS = [
  { stem: "04-overall-ai-architecture", type: "architecture" },
  { stem: "05-chunking-indexing-pipeline", type: "dataflow" },
  { stem: "06-hybrid-retrieval-rrf", type: "dataflow" },
  { stem: "07-agentic-rag-react-branches", type: "workflow" },
  { stem: "08-self-reflection-grounding", type: "workflow" },
];

for (const { stem, type } of ARCHIFY_SPECS) {
  const irRel = `slides-datn/archify-ir/${stem}.json`;
  const htmlRel = `slides-datn/archify-interactive/${stem}.html`;
  const htmlAbs = path.join(REPO_ROOT, htmlRel);
  const svgAbs = path.join(SVG_DIR, `${stem}.svg`);
  const reviewDir = path.join(WORK_DIR, stem, `run-${Date.now()}`);
  fs.mkdirSync(reviewDir, { recursive: true });

  for (const existing of fs.readdirSync(INTERACTIVE_DIR)) {
    if (existing.startsWith(stem) && existing.endsWith(".json")) {
      fs.unlinkSync(path.join(INTERACTIVE_DIR, existing));
    }
  }
  if (fs.existsSync(htmlAbs)) {
    fs.unlinkSync(htmlAbs);
  }
  if (fs.existsSync(svgAbs)) {
    fs.unlinkSync(svgAbs);
  }

  console.log(`[Archify] Finalizing ${stem} (${type})...`);
  execFileSync(
    "node",
    [ARCHIFY_BIN, "finalize", type, irRel, htmlRel, "--quality", "showcase", "--out-dir", reviewDir, "--json"],
    { cwd: REPO_ROOT, stdio: "pipe", encoding: "utf8", env: { ...process.env, ARCHIFY_CHROME: "/usr/bin/google-chrome" } }
  );

  console.log(`[Archify] Exporting light SVG for ${stem}...`);
  execFileSync(
    "node",
    [EXPORT_SVG_BIN, htmlAbs, svgAbs, "light"],
    { cwd: REPO_ROOT, stdio: "pipe", encoding: "utf8", env: { ...process.env, ARCHIFY_CHROME: "/usr/bin/google-chrome" } }
  );

  // Move any delivery sidecar .json files out of slides-datn/archify-interactive/ into gitignored .archify/work/
  for (const entry of fs.readdirSync(INTERACTIVE_DIR)) {
    if (entry.endsWith(".json")) {
      fs.renameSync(path.join(INTERACTIVE_DIR, entry), path.join(reviewDir, entry));
    }
  }
}

// Normalize SVG viewBox if height makes aspect ratio outside [1.3, 3.4]
function ensureReadableAspectRatio(svgPath) {
  let content = fs.readFileSync(svgPath, "utf8");
  const match = content.match(/viewBox="([^"]+)"/);
  if (!match) return;
  const [x, y, w, h] = match[1].trim().split(/[\s,]+/).map(Number);
  if (w / h > 3.5) {
    const targetH = Math.round(w / 3.0);
    const padY = Math.round((targetH - h) / 2);
    content = content.replace(match[0], `viewBox="${x} ${y - padY} ${w} ${targetH}"`);
    fs.writeFileSync(svgPath, content, "utf8");
  } else if (w / h < 1.25) {
    const targetW = Math.round(h * 1.45);
    const padX = Math.round((targetW - w) / 2);
    content = content.replace(match[0], `viewBox="${x - padX} ${y} ${targetW} ${h}"`);
    fs.writeFileSync(svgPath, content, "utf8");
  }
}

for (const { stem } of ARCHIFY_SPECS) {
  ensureReadableAspectRatio(path.join(SVG_DIR, `${stem}.svg`));
}

// Generate the 4 cohesive pedagogical comparison & live-demo SVG diagrams (01, 02, 03, 09)
const COMMON_DEFS = `
  <defs>
    <style>
      .t-h { font-family: 'Inter', system-ui, sans-serif; font-weight: 700; fill: #0F294A; }
      .t-b { font-family: 'Inter', system-ui, sans-serif; font-weight: 600; fill: #1E293B; }
      .t-s { font-family: 'Inter', system-ui, sans-serif; font-weight: 500; fill: #475569; }
      .t-tag { font-family: 'Inter', system-ui, sans-serif; font-weight: 700; font-size: 18px; letter-spacing: 0.04em; }
    </style>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#1D4ED8"/>
    </marker>
    <marker id="arr-red" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#DC2626"/>
    </marker>
    <marker id="arr-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0D9488"/>
    </marker>
    <marker id="arr-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#D97706"/>
    </marker>
  </defs>
`;

const svg01 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 620" width="1500" height="620">
  ${COMMON_DEFS}
  <rect width="1500" height="620" rx="20" fill="#F8FAFC"/>
  <rect x="36" y="36" width="1428" height="248" rx="18" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="2.5"/>
  <text x="68" y="84" class="t-tag" fill="#DC2626">VANILLA LLM (NO RETRIEVAL GROUNDING)</text>
  <rect x="68" y="114" width="320" height="130" rx="14" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2"/>
  <text x="228" y="168" text-anchor="middle" class="t-h" font-size="26">Academic Query</text>
  <text x="228" y="206" text-anchor="middle" class="t-s" font-size="21">Specific paper metric?</text>
  <line x1="392" y1="179" x2="540" y2="179" stroke="#DC2626" stroke-width="4" marker-end="url(#arr-red)"/>
  <rect x="552" y="114" width="360" height="130" rx="14" fill="#FFFFFF" stroke="#F87171" stroke-width="2.5"/>
  <text x="732" y="168" text-anchor="middle" class="t-h" font-size="26">Parametric Memory</text>
  <text x="732" y="206" text-anchor="middle" class="t-s" font-size="21">Frozen weights · Cutoff</text>
  <line x1="916" y1="179" x2="1064" y2="179" stroke="#DC2626" stroke-width="4" marker-end="url(#arr-red)"/>
  <rect x="1076" y="114" width="356" height="130" rx="14" fill="#FEE2E2" stroke="#DC2626" stroke-width="2.5"/>
  <text x="1254" y="166" text-anchor="middle" class="t-h" font-size="26" fill="#991B1B">Hallucination Risk</text>
  <text x="1254" y="206" text-anchor="middle" class="t-s" font-size="21" fill="#7F1D1D">Fake citations · Wrong numbers</text>

  <rect x="36" y="328" width="1428" height="256" rx="18" fill="#ECFDF5" stroke="#6EE7B7" stroke-width="2.5"/>
  <text x="68" y="376" class="t-tag" fill="#047857">AGENTIC RAG WITH CITATION GROUNDING</text>
  <rect x="68" y="408" width="280" height="134" rx="14" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2"/>
  <text x="208" y="464" text-anchor="middle" class="t-h" font-size="25">Academic Query</text>
  <text x="208" y="502" text-anchor="middle" class="t-s" font-size="20">Intent + Keywords</text>
  <line x1="352" y1="475" x2="462" y2="475" stroke="#0D9488" stroke-width="4" marker-end="url(#arr-teal)"/>
  <rect x="474" y="408" width="430" height="134" rx="14" fill="#FFFFFF" stroke="#0D9488" stroke-width="2.5"/>
  <text x="689" y="464" text-anchor="middle" class="t-h" font-size="25">Hybrid Retrieval + Agent</text>
  <text x="689" y="502" text-anchor="middle" class="t-s" font-size="20">Chunking · Dense + BM25 · Tools</text>
  <line x1="908" y1="475" x2="1024" y2="475" stroke="#0D9488" stroke-width="4" marker-end="url(#arr-teal)"/>
  <rect x="1036" y="408" width="396" height="134" rx="14" fill="#D1FAE5" stroke="#059669" stroke-width="2.5"/>
  <text x="1234" y="464" text-anchor="middle" class="t-h" font-size="25" fill="#065F46">Verified Response</text>
  <text x="1234" y="502" text-anchor="middle" class="t-s" font-size="20" fill="#064E3B">Evidence-locked + [Cite:N]</text>
</svg>`;

const svg02 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 640" width="1500" height="640">
  ${COMMON_DEFS}
  <rect width="1500" height="640" rx="20" fill="#F8FAFC"/>
  <rect x="36" y="34" width="690" height="572" rx="18" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2.5"/>
  <text x="72" y="86" class="t-tag" fill="#64748B">NAIVE RAG (VECTOR-ONLY)</text>
  <rect x="190" y="126" width="380" height="92" rx="12" fill="#F1F5F9" stroke="#94A3B8" stroke-width="2"/>
  <text x="380" y="168" text-anchor="middle" class="t-h" font-size="24">User Query</text>
  <text x="380" y="198" text-anchor="middle" class="t-s" font-size="19">"Recall@5 with RRF k=60?"</text>
  <line x1="380" y1="222" x2="380" y2="278" stroke="#1D4ED8" stroke-width="3.5" marker-end="url(#arr-blue)"/>
  <rect x="160" y="290" width="440" height="106" rx="12" fill="#EFF6FF" stroke="#60A5FA" stroke-width="2"/>
  <text x="380" y="336" text-anchor="middle" class="t-h" font-size="24">Dense Vector Search Only</text>
  <text x="380" y="372" text-anchor="middle" class="t-s" font-size="19">Good semantics · Misses exact symbols</text>
  <line x1="380" y1="400" x2="380" y2="456" stroke="#DC2626" stroke-width="3.5" marker-end="url(#arr-red)"/>
  <rect x="140" y="468" width="480" height="102" rx="12" fill="#FEF2F2" stroke="#F87171" stroke-width="2"/>
  <text x="380" y="512" text-anchor="middle" class="t-h" font-size="23" fill="#991B1B">Lexical Blind Spot</text>
  <text x="380" y="548" text-anchor="middle" class="t-s" font-size="19" fill="#7F1D1D">Drops rare acronyms, IDs &amp; exact terms</text>

  <rect x="774" y="34" width="690" height="572" rx="18" fill="#FFFFFF" stroke="#0D9488" stroke-width="3"/>
  <text x="810" y="86" class="t-tag" fill="#0D9488">HYBRID SEARCH (DENSE + BM25 + RRF)</text>
  <rect x="930" y="116" width="380" height="84" rx="12" fill="#EFF6FF" stroke="#3B82F6" stroke-width="2"/>
  <text x="1120" y="166" text-anchor="middle" class="t-h" font-size="24">User Query</text>
  <line x1="1030" y1="204" x2="945" y2="258" stroke="#1D4ED8" stroke-width="3.5" marker-end="url(#arr-blue)"/>
  <line x1="1210" y1="204" x2="1295" y2="258" stroke="#0D9488" stroke-width="3.5" marker-end="url(#arr-teal)"/>
  <rect x="810" y="268" width="290" height="104" rx="12" fill="#EFF6FF" stroke="#3B82F6" stroke-width="2"/>
  <text x="955" y="314" text-anchor="middle" class="t-h" font-size="23">Dense Embedding</text>
  <text x="955" y="348" text-anchor="middle" class="t-s" font-size="19">Semantic meaning</text>
  <rect x="1140" y="268" width="290" height="104" rx="12" fill="#F0FDFA" stroke="#14B8A6" stroke-width="2"/>
  <text x="1285" y="314" text-anchor="middle" class="t-h" font-size="23">Sparse BM25</text>
  <text x="1285" y="348" text-anchor="middle" class="t-s" font-size="19">Exact terms &amp; symbols</text>
  <line x1="955" y1="376" x2="1055" y2="438" stroke="#1D4ED8" stroke-width="3.5" marker-end="url(#arr-blue)"/>
  <line x1="1285" y1="376" x2="1185" y2="438" stroke="#0D9488" stroke-width="3.5" marker-end="url(#arr-teal)"/>
  <rect x="860" y="450" width="520" height="120" rx="14" fill="#ECFDF5" stroke="#059669" stroke-width="2.5"/>
  <text x="1120" y="498" text-anchor="middle" class="t-h" font-size="24" fill="#065F46">Reciprocal Rank Fusion (RRF) + Rerank</text>
  <text x="1120" y="538" text-anchor="middle" class="t-s" font-size="20" fill="#064E3B">High Recall on both concepts &amp; exact jargon</text>
</svg>`;

const svg03 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 620" width="1500" height="620">
  ${COMMON_DEFS}
  <rect width="1500" height="620" rx="20" fill="#F8FAFC"/>
  <rect x="36" y="36" width="1428" height="206" rx="18" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2.5"/>
  <text x="68" y="82" class="t-tag" fill="#64748B">STATIC RAG (LINEAR ONE-SHOT PIPELINE)</text>
  <rect x="74" y="108" width="270" height="102" rx="12" fill="#F1F5F9" stroke="#94A3B8" stroke-width="2"/>
  <text x="209" y="166" text-anchor="middle" class="t-h" font-size="25">1. Query</text>
  <line x1="348" y1="159" x2="486" y2="159" stroke="#1D4ED8" stroke-width="4" marker-end="url(#arr-blue)"/>
  <rect x="498" y="108" width="380" height="102" rx="12" fill="#EFF6FF" stroke="#60A5FA" stroke-width="2"/>
  <text x="688" y="154" text-anchor="middle" class="t-h" font-size="25">2. Single Retrieval</text>
  <text x="688" y="188" text-anchor="middle" class="t-s" font-size="19">No retry if context is weak</text>
  <line x1="882" y1="159" x2="1020" y2="159" stroke="#1D4ED8" stroke-width="4" marker-end="url(#arr-blue)"/>
  <rect x="1032" y="108" width="390" height="102" rx="12" fill="#F1F5F9" stroke="#94A3B8" stroke-width="2"/>
  <text x="1227" y="154" text-anchor="middle" class="t-h" font-size="25">3. Generate Answer</text>
  <text x="1227" y="188" text-anchor="middle" class="t-s" font-size="19">Propagates retrieval misses</text>

  <rect x="36" y="274" width="1428" height="310" rx="18" fill="#FFFBEB" stroke="#F59E0B" stroke-width="3"/>
  <text x="68" y="320" class="t-tag" fill="#B45309">AGENTIC RAG (REACT REASONING + MULTI-TOOL LOOP)</text>
  <rect x="68" y="362" width="230" height="114" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2"/>
  <text x="183" y="414" text-anchor="middle" class="t-h" font-size="24">User Query</text>
  <text x="183" y="448" text-anchor="middle" class="t-s" font-size="19">Multi-facet ask</text>
  <line x1="302" y1="419" x2="394" y2="419" stroke="#D97706" stroke-width="4" marker-end="url(#arr-amber)"/>
  <rect x="406" y="346" width="300" height="146" rx="14" fill="#FEF3C7" stroke="#D97706" stroke-width="2.5"/>
  <text x="556" y="400" text-anchor="middle" class="t-h" font-size="25" fill="#92400E">ReAct Agent</text>
  <text x="556" y="436" text-anchor="middle" class="t-s" font-size="20" fill="#78350F">Thought → Action</text>
  <text x="556" y="468" text-anchor="middle" class="t-s" font-size="19" fill="#78350F">→ Observation Loop</text>
  <line x1="710" y1="385" x2="812" y2="365" stroke="#0D9488" stroke-width="3.5" marker-end="url(#arr-teal)"/>
  <line x1="710" y1="450" x2="812" y2="478" stroke="#1D4ED8" stroke-width="3.5" marker-end="url(#arr-blue)"/>
  <rect x="824" y="322" width="290" height="94" rx="12" fill="#ECFDF5" stroke="#10B981" stroke-width="2"/>
  <text x="969" y="364" text-anchor="middle" class="t-h" font-size="22">Hybrid Search</text>
  <text x="969" y="396" text-anchor="middle" class="t-s" font-size="18">Internal Knowledge</text>
  <rect x="824" y="438" width="290" height="94" rx="12" fill="#EFF6FF" stroke="#3B82F6" stroke-width="2"/>
  <text x="969" y="480" text-anchor="middle" class="t-h" font-size="22">Web / Paper Search</text>
  <text x="969" y="512" text-anchor="middle" class="t-s" font-size="18">External + Rewrite</text>
  <line x1="1118" y1="419" x2="1198" y2="419" stroke="#0D9488" stroke-width="4" marker-end="url(#arr-teal)"/>
  <rect x="1210" y="352" width="222" height="134" rx="14" fill="#D1FAE5" stroke="#059669" stroke-width="2.5"/>
  <text x="1321" y="410" text-anchor="middle" class="t-h" font-size="24" fill="#065F46">Self-Checked</text>
  <text x="1321" y="448" text-anchor="middle" class="t-s" font-size="20" fill="#064E3B">Cited Answer</text>
</svg>`;

const svg09 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 580" width="1500" height="580">
  ${COMMON_DEFS}
  <rect width="1500" height="580" rx="20" fill="#F8FAFC"/>
  <rect x="40" y="54" width="430" height="472" rx="20" fill="#FFFFFF" stroke="#1D4ED8" stroke-width="3"/>
  <rect x="40" y="54" width="430" height="76" rx="20" fill="#1D4ED8"/>
  <text x="255" y="102" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="26" fill="#FFFFFF">DEMO STEP 1 · /reading</text>
  <text x="255" y="196" text-anchor="middle" class="t-h" font-size="28">Hybrid Retrieval</text>
  <text x="255" y="252" text-anchor="middle" class="t-s" font-size="22">Ask specific metric/method</text>
  <text x="255" y="292" text-anchor="middle" class="t-s" font-size="22">on uploaded research paper</text>
  <rect x="84" y="346" width="342" height="132" rx="14" fill="#EFF6FF" stroke="#93C5FD" stroke-width="2"/>
  <text x="255" y="396" text-anchor="middle" class="t-b" font-size="22" fill="#1E40AF">Chunking + Dense + BM25</text>
  <text x="255" y="438" text-anchor="middle" class="t-s" font-size="20" fill="#1E3A8A">→ RRF + Grounded [Cite:N]</text>

  <line x1="476" y1="290" x2="524" y2="290" stroke="#0D9488" stroke-width="5" marker-end="url(#arr-teal)"/>

  <rect x="535" y="54" width="430" height="472" rx="20" fill="#FFFFFF" stroke="#0D9488" stroke-width="3"/>
  <rect x="535" y="54" width="430" height="76" rx="20" fill="#0D9488"/>
  <text x="750" y="102" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="26" fill="#FFFFFF">DEMO STEP 2 · /reading</text>
  <text x="750" y="196" text-anchor="middle" class="t-h" font-size="28">Multi-Step ReAct</text>
  <text x="750" y="252" text-anchor="middle" class="t-s" font-size="22">Ask cross-section synthesis</text>
  <text x="750" y="292" text-anchor="middle" class="t-s" font-size="22">with reasoning trace</text>
  <rect x="579" y="346" width="342" height="132" rx="14" fill="#F0FDFA" stroke="#5EEAD4" stroke-width="2"/>
  <text x="750" y="396" text-anchor="middle" class="t-b" font-size="22" fill="#115E59">Thought → Tool Selection</text>
  <text x="750" y="438" text-anchor="middle" class="t-s" font-size="20" fill="#134E4A">→ Self-Reflection Check</text>

  <line x1="971" y1="290" x2="1019" y2="290" stroke="#D97706" stroke-width="5" marker-end="url(#arr-amber)"/>

  <rect x="1030" y="54" width="430" height="472" rx="20" fill="#FFFFFF" stroke="#D97706" stroke-width="3"/>
  <rect x="1030" y="54" width="430" height="76" rx="20" fill="#D97706"/>
  <text x="1245" y="102" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="26" fill="#FFFFFF">DEMO STEP 3 · /graph</text>
  <text x="1245" y="196" text-anchor="middle" class="t-h" font-size="28">External Search Branch</text>
  <text x="1245" y="252" text-anchor="middle" class="t-s" font-size="22">Ask out-of-library topic</text>
  <text x="1245" y="292" text-anchor="middle" class="t-s" font-size="22">triggering fallback search</text>
  <rect x="1074" y="346" width="342" height="132" rx="14" fill="#FFFBEB" stroke="#FCD34D" stroke-width="2"/>
  <text x="1245" y="396" text-anchor="middle" class="t-b" font-size="22" fill="#92400E">0 Local Hits Detected</text>
  <text x="1245" y="438" text-anchor="middle" class="t-s" font-size="20" fill="#78350F">→ Live arXiv Search Tool</text>
</svg>`;

fs.writeFileSync(path.join(SVG_DIR, "01-llm-hallucination-problem.svg"), svg01, "utf8");
fs.writeFileSync(path.join(SVG_DIR, "02-naive-rag-vs-hybrid-search.svg"), svg02, "utf8");
fs.writeFileSync(path.join(SVG_DIR, "03-static-vs-agentic-rag.svg"), svg03, "utf8");
fs.writeFileSync(path.join(SVG_DIR, "09-live-demo-walkthrough.svg"), svg09, "utf8");

console.log("All 9 SVG diagrams and 5 Archify interactive HTML traces built successfully.");
