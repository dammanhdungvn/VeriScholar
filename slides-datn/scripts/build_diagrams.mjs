#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const REPO_ROOT = path.resolve(import.meta.dirname, "../..");
const SLIDES_DIR = path.join(REPO_ROOT, "slides-datn");
const INTERACTIVE_DIR = path.join(SLIDES_DIR, "archify-interactive");
const SVG_DIR = path.join(SLIDES_DIR, "assets/svg");
const ARCHIFY_VENDOR = path.join(REPO_ROOT, ".archify/vendor");
const ARCHIFY_BIN = path.join(ARCHIFY_VENDOR, "archify/bin/archify.mjs");
const WORK_DIR = path.join(REPO_ROOT, ".archify/work");

fs.mkdirSync(INTERACTIVE_DIR, { recursive: true });
fs.mkdirSync(SVG_DIR, { recursive: true });
fs.mkdirSync(WORK_DIR, { recursive: true });

const SKIP_ARCHIFY = process.argv.includes("--svg-only");

const ARCHIFY_SPECS = [
  { stem: "04-overall-ai-architecture", type: "architecture" },
  { stem: "05-chunking-indexing-pipeline", type: "dataflow" },
  { stem: "06-hybrid-retrieval-rrf", type: "dataflow" },
  { stem: "07-agentic-rag-react-branches", type: "workflow" },
  { stem: "08-self-reflection-grounding", type: "workflow" },
];

if (!SKIP_ARCHIFY) {
  if (!fs.existsSync(ARCHIFY_BIN)) {
    console.log("Cloning tt-a1i/archify into .archify/vendor...");
    fs.mkdirSync(path.dirname(ARCHIFY_VENDOR), { recursive: true });
    execFileSync("git", ["clone", "--depth", "1", "https://github.com/tt-a1i/archify.git", ARCHIFY_VENDOR], {
      cwd: REPO_ROOT,
      stdio: "inherit",
    });
  }

  for (const { stem, type } of ARCHIFY_SPECS) {
    const irRel = `slides-datn/archify-ir/${stem}.json`;
    const htmlRel = `slides-datn/archify-interactive/${stem}.html`;
    const htmlAbs = path.join(REPO_ROOT, htmlRel);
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

    console.log(`[Archify] Finalizing interactive trace ${stem} (${type})...`);
    execFileSync(
      "node",
      [ARCHIFY_BIN, "finalize", type, irRel, htmlRel, "--quality", "showcase", "--out-dir", reviewDir, "--json"],
      { cwd: REPO_ROOT, stdio: "pipe", encoding: "utf8", env: { ...process.env, ARCHIFY_CHROME: "/usr/bin/google-chrome" } }
    );

    for (const entry of fs.readdirSync(INTERACTIVE_DIR)) {
      if (entry.endsWith(".json")) {
        fs.renameSync(path.join(INTERACTIVE_DIR, entry), path.join(reviewDir, entry));
      }
    }
  }
}

// Unified minimalist textbook-grade SVG style (inspired by Lilian Weng, 2023):
// crisp rectangular boxes, high-contrast orthogonal arrows, huge projector-ready typography.
const COMMON_DEFS = `
  <defs>
    <style>
      .t-h { font-family: 'Inter', system-ui, -apple-system, sans-serif; font-weight: 700; fill: #0F172A; }
      .t-b { font-family: 'Inter', system-ui, -apple-system, sans-serif; font-weight: 600; fill: #1E293B; }
      .t-s { font-family: 'Inter', system-ui, -apple-system, sans-serif; font-weight: 500; fill: #475569; }
      .t-code { font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace; font-weight: 700; fill: #0F172A; }
      .t-tag { font-family: 'Inter', system-ui, -apple-system, sans-serif; font-weight: 700; font-size: 19px; letter-spacing: 0.04em; }
      .box { fill: #F1F5F9; stroke: #475569; stroke-width: 2.6; rx: 6; }
      .box-core { fill: #F9D6D5; stroke: #475569; stroke-width: 3; rx: 6; }
      .box-blue { fill: #EFF6FF; stroke: #2563EB; stroke-width: 2.6; rx: 6; }
      .box-teal { fill: #F0FDFA; stroke: #0D9488; stroke-width: 2.6; rx: 6; }
      .box-amber { fill: #FFFBEB; stroke: #D97706; stroke-width: 2.6; rx: 6; }
      .box-green { fill: #ECFDF5; stroke: #059669; stroke-width: 2.8; rx: 6; }
      .line-solid { stroke: #475569; stroke-width: 3.2; fill: none; }
      .line-dash { stroke: #94A3B8; stroke-width: 2.8; stroke-dasharray: 9 7; fill: none; }
      .line-blue { stroke: #2563EB; stroke-width: 3.4; fill: none; }
      .line-teal { stroke: #0D9488; stroke-width: 3.4; fill: none; }
      .line-amber { stroke: #D97706; stroke-width: 3.4; fill: none; }
    </style>
    <filter id="card-shadow" x="-4%" y="-6%" width="108%" height="116%">
      <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0F172A" flood-opacity="0.08"/>
    </filter>
    <marker id="arr-dark" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1.2 L 10 5 L 0 8.8 z" fill="#475569"/>
    </marker>
    <marker id="arr-muted" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1.2 L 10 5 L 0 8.8 z" fill="#94A3B8"/>
    </marker>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1.2 L 10 5 L 0 8.8 z" fill="#2563EB"/>
    </marker>
    <marker id="arr-red" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1.2 L 10 5 L 0 8.8 z" fill="#DC2626"/>
    </marker>
    <marker id="arr-teal" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1.2 L 10 5 L 0 8.8 z" fill="#0D9488"/>
    </marker>
    <marker id="arr-amber" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 1.2 L 10 5 L 0 8.8 z" fill="#D97706"/>
    </marker>
  </defs>
`;

const svg01 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 580" width="1500" height="580">
  ${COMMON_DEFS}
  <rect width="1500" height="580" rx="16" fill="#FFFFFF"/>
  <rect x="30" y="28" width="1440" height="240" rx="14" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="2.5"/>
  <text x="62" y="74" class="t-tag" fill="#DC2626">VANILLA LLM (NO RETRIEVAL GROUNDING)</text>
  <rect x="62" y="102" width="320" height="130" rx="8" fill="#FFFFFF" stroke="#64748B" stroke-width="2.4"/>
  <text data-node-label="" x="222" y="158" text-anchor="middle" class="t-h" font-size="27">Academic Query</text>
  <text x="222" y="196" text-anchor="middle" class="t-s" font-size="21">Specific paper metric?</text>
  <line x1="386" y1="167" x2="536" y2="167" stroke="#DC2626" stroke-width="4" marker-end="url(#arr-red)"/>
  <rect x="548" y="102" width="364" height="130" rx="8" fill="#FFFFFF" stroke="#EF4444" stroke-width="2.6"/>
  <text data-node-label="" x="730" y="158" text-anchor="middle" class="t-h" font-size="27">Parametric Memory</text>
  <text x="730" y="196" text-anchor="middle" class="t-s" font-size="21">Frozen weights · Cutoff</text>
  <line x1="916" y1="167" x2="1066" y2="167" stroke="#DC2626" stroke-width="4" marker-end="url(#arr-red)"/>
  <rect x="1078" y="102" width="360" height="130" rx="8" fill="#FEE2E2" stroke="#DC2626" stroke-width="2.8"/>
  <text data-node-label="" x="1258" y="158" text-anchor="middle" class="t-h" font-size="27" fill="#991B1B">Hallucination Risk</text>
  <text x="1258" y="196" text-anchor="middle" class="t-s" font-size="21" fill="#7F1D1D">Fake citations · Wrong numbers</text>

  <rect x="30" y="308" width="1440" height="244" rx="14" fill="#ECFDF5" stroke="#6EE7B7" stroke-width="2.5"/>
  <text x="62" y="354" class="t-tag" fill="#047857">AGENTIC RAG WITH VERIFIED CONTEXT</text>
  <rect x="62" y="384" width="290" height="132" rx="8" fill="#FFFFFF" stroke="#64748B" stroke-width="2.4"/>
  <text data-node-label="" x="207" y="440" text-anchor="middle" class="t-h" font-size="26">Academic Query</text>
  <text x="207" y="478" text-anchor="middle" class="t-s" font-size="21">Intent + Keywords</text>
  <line x1="356" y1="450" x2="466" y2="450" stroke="#0D9488" stroke-width="4" marker-end="url(#arr-teal)"/>
  <rect x="478" y="384" width="440" height="132" rx="8" fill="#FFFFFF" stroke="#0D9488" stroke-width="2.8"/>
  <text data-node-label="" x="698" y="440" text-anchor="middle" class="t-h" font-size="26">Hybrid Retrieval + Agent</text>
  <text x="698" y="478" text-anchor="middle" class="t-s" font-size="21">Chunking · Dense + BM25 · Tools</text>
  <line x1="922" y1="450" x2="1032" y2="450" stroke="#0D9488" stroke-width="4" marker-end="url(#arr-teal)"/>
  <rect x="1044" y="384" width="394" height="132" rx="8" fill="#D1FAE5" stroke="#059669" stroke-width="2.8"/>
  <text data-node-label="" x="1241" y="440" text-anchor="middle" class="t-h" font-size="26" fill="#065F46">Verified Response</text>
  <text x="1241" y="478" text-anchor="middle" class="t-s" font-size="21" fill="#064E3B">Evidence-locked + [Cite:N]</text>
</svg>`;

const svg02 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 600" width="1500" height="600">
  ${COMMON_DEFS}
  <rect width="1500" height="600" rx="16" fill="#FFFFFF"/>
  <rect x="30" y="26" width="696" height="548" rx="14" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="2.5"/>
  <text x="66" y="76" class="t-tag" fill="#64748B">NAIVE RAG (VECTOR-ONLY)</text>
  <rect x="188" y="114" width="380" height="90" class="box"/>
  <text data-node-label="" x="378" y="156" text-anchor="middle" class="t-h" font-size="25">User Query</text>
  <text x="378" y="186" text-anchor="middle" class="t-s" font-size="20">"Recall@5 with RRF k=60?"</text>
  <line x1="378" y1="208" x2="378" y2="262" class="line-blue" marker-end="url(#arr-blue)"/>
  <rect x="158" y="274" width="440" height="104" class="box-blue"/>
  <text data-node-label="" x="378" y="320" text-anchor="middle" class="t-h" font-size="25">Dense Vector Search Only</text>
  <text x="378" y="356" text-anchor="middle" class="t-s" font-size="20">Good semantics · Misses exact symbols</text>
  <line x1="378" y1="382" x2="378" y2="436" stroke="#DC2626" stroke-width="3.4" marker-end="url(#arr-red)"/>
  <rect x="138" y="448" width="480" height="100" rx="8" fill="#FEF2F2" stroke="#EF4444" stroke-width="2.4"/>
  <text data-node-label="" x="378" y="492" text-anchor="middle" class="t-h" font-size="24" fill="#991B1B">Lexical Blind Spot</text>
  <text x="378" y="528" text-anchor="middle" class="t-s" font-size="20" fill="#7F1D1D">Drops rare acronyms, IDs &amp; exact terms</text>

  <rect x="774" y="26" width="696" height="548" rx="14" fill="#F8FAFC" stroke="#0D9488" stroke-width="3"/>
  <text x="810" y="76" class="t-tag" fill="#0D9488">HYBRID SEARCH (DENSE + BM25 + RRF)</text>
  <rect x="932" y="106" width="380" height="82" class="box-blue"/>
  <text data-node-label="" x="1122" y="156" text-anchor="middle" class="t-h" font-size="25">User Query</text>
  <path d="M 1122 188 L 1122 222 L 952 222 L 952 252" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 1122 188 L 1122 222 L 1292 222 L 1292 252" class="line-teal" marker-end="url(#arr-teal)"/>
  <rect x="808" y="264" width="288" height="102" class="box-blue"/>
  <text data-node-label="" x="952" y="310" text-anchor="middle" class="t-h" font-size="24">Dense Embedding</text>
  <text x="952" y="344" text-anchor="middle" class="t-s" font-size="20">Semantic meaning</text>
  <rect x="1148" y="264" width="288" height="102" class="box-teal"/>
  <text data-node-label="" x="1292" y="310" text-anchor="middle" class="t-h" font-size="24">Sparse BM25</text>
  <text x="1292" y="344" text-anchor="middle" class="t-s" font-size="20">Exact terms &amp; symbols</text>
  <path d="M 952 366 L 952 402 L 1122 402 L 1122 434" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 1292 366 L 1292 402 L 1122 402 L 1122 434" class="line-teal" marker-end="url(#arr-teal)"/>
  <rect x="846" y="446" width="552" height="104" class="box-green"/>
  <text data-node-label="" x="1122" y="492" text-anchor="middle" class="t-h" font-size="25" fill="#065F46">Reciprocal Rank Fusion (RRF) + Rerank</text>
  <text x="1122" y="528" text-anchor="middle" class="t-s" font-size="20" fill="#064E3B">High Recall on both concepts &amp; exact jargon</text>
</svg>`;

const svg03 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 580" width="1500" height="580">
  ${COMMON_DEFS}
  <rect width="1500" height="580" rx="16" fill="#FFFFFF"/>
  <rect x="30" y="28" width="1440" height="198" rx="14" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="2.5"/>
  <text x="62" y="72" class="t-tag" fill="#64748B">STATIC RAG (LINEAR ONE-SHOT PIPELINE)</text>
  <rect x="68" y="98" width="270" height="98" class="box"/>
  <text data-node-label="" x="203" y="156" text-anchor="middle" class="t-h" font-size="26">1. Query</text>
  <line x1="342" y1="147" x2="484" y2="147" class="line-blue" marker-end="url(#arr-blue)"/>
  <rect x="496" y="98" width="390" height="98" class="box-blue"/>
  <text data-node-label="" x="691" y="142" text-anchor="middle" class="t-h" font-size="25">2. Single Retrieval</text>
  <text x="691" y="176" text-anchor="middle" class="t-s" font-size="20">No retry if context is weak</text>
  <line x1="890" y1="147" x2="1032" y2="147" class="line-blue" marker-end="url(#arr-blue)"/>
  <rect x="1044" y="98" width="388" height="98" class="box"/>
  <text data-node-label="" x="1238" y="142" text-anchor="middle" class="t-h" font-size="25">3. Generate Answer</text>
  <text x="1238" y="176" text-anchor="middle" class="t-s" font-size="20">Propagates retrieval misses</text>

  <rect x="30" y="256" width="1440" height="296" rx="14" fill="#FFFBEB" stroke="#F59E0B" stroke-width="2.8"/>
  <text x="62" y="302" class="t-tag" fill="#B45309">AGENTIC RAG (REACT REASONING + MULTI-TOOL LOOP)</text>
  <rect x="62" y="352" width="228" height="114" class="box"/>
  <text data-node-label="" x="176" y="404" text-anchor="middle" class="t-h" font-size="25">User Query</text>
  <text x="176" y="438" text-anchor="middle" class="t-s" font-size="20">Multi-facet ask</text>
  <line x1="294" y1="409" x2="386" y2="409" class="line-amber" marker-end="url(#arr-amber)"/>
  <rect x="398" y="336" width="296" height="146" class="box-core"/>
  <text data-node-label="" x="546" y="392" text-anchor="middle" class="t-h" font-size="27">ReAct Agent</text>
  <text x="546" y="430" text-anchor="middle" class="t-s" font-size="21">Thought → Action</text>
  <text x="546" y="460" text-anchor="middle" class="t-s" font-size="20">→ Observation Loop</text>
  <path d="M 694 385 L 754 385 L 754 354 L 806 354" class="line-teal" marker-end="url(#arr-teal)"/>
  <path d="M 694 434 L 754 434 L 754 474 L 806 474" class="line-blue" marker-end="url(#arr-blue)"/>
  <rect x="818" y="308" width="298" height="92" class="box-teal"/>
  <text data-node-label="" x="967" y="348" text-anchor="middle" class="t-code" font-size="23">HybridSearch()</text>
  <text x="967" y="380" text-anchor="middle" class="t-s" font-size="19">Internal Knowledge</text>
  <rect x="818" y="428" width="298" height="92" class="box-blue"/>
  <text data-node-label="" x="967" y="468" text-anchor="middle" class="t-code" font-size="23">ArXivSearch()</text>
  <text x="967" y="500" text-anchor="middle" class="t-s" font-size="19">External + Rewrite</text>
  <path d="M 1116 354 L 1164 354 L 1164 409 L 1204 409" class="line-teal" marker-end="url(#arr-teal)"/>
  <path d="M 1116 474 L 1164 474 L 1164 409 L 1204 409" class="line-blue" marker-end="url(#arr-blue)"/>
  <rect x="1216" y="344" width="224" height="130" class="box-green"/>
  <text data-node-label="" x="1328" y="402" text-anchor="middle" class="t-h" font-size="25" fill="#065F46">Self-Checked</text>
  <text x="1328" y="440" text-anchor="middle" class="t-s" font-size="21" fill="#064E3B">Cited Answer</text>
</svg>`;

// 04: Master End-to-End Architecture — 4 Connected Zones [A] -> [B] <-> [C] -> [D]
const svg04 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 560" width="1560" height="560">
  ${COMMON_DEFS}
  <rect width="1560" height="560" rx="16" fill="#F8FAFC"/>

  <!-- ZONE A: Offline Ingestion & Dual Indexing (Top Strip) -->
  <rect x="24" y="20" width="1512" height="162" rx="14" fill="#F0FDFA" stroke="#0D9488" stroke-width="2.5"/>
  <rect x="40" y="34" width="388" height="32" rx="8" fill="#0D9488"/>
  <text x="234" y="56" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="18" fill="#FFFFFF">ZONE [A] · OFFLINE INDEXING PIPELINE</text>

  <g filter="url(#card-shadow)">
    <rect x="44" y="80" width="236" height="84" rx="10" fill="#FFFFFF" stroke="#0D9488" stroke-width="2"/>
    <text data-node-label="" x="162" y="118" text-anchor="middle" class="t-h" font-size="23">Documents</text>
    <text x="162" y="148" text-anchor="middle" class="t-s" font-size="18">Research papers</text>
  </g>
  <line x1="280" y1="122" x2="352" y2="122" class="line-teal" marker-end="url(#arr-teal)"/>

  <g filter="url(#card-shadow)">
    <rect x="364" y="80" width="290" height="84" rx="10" fill="#FFFFFF" stroke="#0D9488" stroke-width="2"/>
    <text data-node-label="" x="509" y="118" text-anchor="middle" class="t-h" font-size="23">Semantic Chunking</text>
    <text x="509" y="148" text-anchor="middle" class="t-s" font-size="18">Sliding Window + Overlap</text>
  </g>
  <line x1="654" y1="122" x2="726" y2="122" class="line-teal" marker-end="url(#arr-teal)"/>

  <g filter="url(#card-shadow)">
    <rect x="738" y="80" width="308" height="84" rx="10" fill="#FFFFFF" stroke="#0D9488" stroke-width="2"/>
    <text data-node-label="" x="892" y="118" text-anchor="middle" class="t-h" font-size="23">Dual Encoders</text>
    <text x="892" y="148" text-anchor="middle" class="t-s" font-size="18">Dense Vector + Sparse BM25</text>
  </g>
  <line x1="1046" y1="122" x2="1118" y2="122" class="line-teal" marker-end="url(#arr-teal)"/>

  <g filter="url(#card-shadow)">
    <rect x="1130" y="80" width="382" height="84" rx="10" fill="#CCFBF1" stroke="#0F766E" stroke-width="2.5"/>
    <text data-node-label="" x="1321" y="118" text-anchor="middle" class="t-h" font-size="23" fill="#115E59">Dual Knowledge Index</text>
    <text x="1321" y="148" text-anchor="middle" class="t-s" font-size="18" fill="#134E4A">Vector ANN Store + BM25 Index</text>
  </g>

  <!-- ONLINE RUNTIME ROW: Query -> Zone [C] Agentic Core <-> Zone [B] Hybrid Retrieval -> Zone [D] Grounded Output -->
  <!-- User Query Entry -->
  <g filter="url(#card-shadow)">
    <rect x="24" y="314" width="176" height="106" rx="12" fill="#FFFFFF" stroke="#475569" stroke-width="2.6"/>
    <circle cx="112" cy="340" r="14" fill="#1D4ED8"/>
    <text x="112" y="346" text-anchor="middle" font-family="Inter, sans-serif" font-weight="800" font-size="17" fill="#FFFFFF">1</text>
    <text data-node-label="" x="112" y="382" text-anchor="middle" class="t-h" font-size="22">User Query</text>
    <text x="112" y="408" text-anchor="middle" class="t-s" font-size="17">Research ask</text>
  </g>
  <line x1="200" y1="367" x2="242" y2="367" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- ZONE C: Agentic Core (Lilian Weng 4 Pillars embedded in Master) -->
  <rect x="254" y="214" width="448" height="324" rx="14" fill="#FFFBEB" stroke="#D97706" stroke-width="2.6"/>
  <rect x="270" y="228" width="318" height="32" rx="8" fill="#D97706"/>
  <text x="429" y="250" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="18" fill="#FFFFFF">ZONE [C] · AGENTIC CORE (REACT)</text>

  <g filter="url(#card-shadow)">
    <rect x="372" y="276" width="212" height="58" rx="8" fill="#FFFFFF" stroke="#64748B" stroke-width="2"/>
    <text data-node-label="" x="478" y="312" text-anchor="middle" class="t-b" font-size="21">Memory (Short / Long)</text>
  </g>
  <line x1="478" y1="358" x2="478" y2="340" class="line-solid" marker-end="url(#arr-dark)"/>

  <g filter="url(#card-shadow)">
    <rect x="394" y="358" width="168" height="66" rx="10" fill="#F9D6D5" stroke="#B91C1C" stroke-width="2.6"/>
    <text data-node-label="" x="478" y="399" text-anchor="middle" class="t-h" font-size="26" fill="#7F1D1D">Agent</text>
  </g>

  <g filter="url(#card-shadow)">
    <rect x="272" y="452" width="194" height="66" rx="8" fill="#FFFFFF" stroke="#0D9488" stroke-width="2.2"/>
    <text data-node-label="" x="369" y="484" text-anchor="middle" class="t-h" font-size="21">Planning</text>
    <text x="369" y="508" text-anchor="middle" class="t-s" font-size="16">CoT · Rewrite · Reflect</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="490" y="452" width="194" height="66" rx="8" fill="#FFFFFF" stroke="#2563EB" stroke-width="2.2"/>
    <text data-node-label="" x="587" y="484" text-anchor="middle" class="t-h" font-size="21">Tools &amp; Action</text>
    <text x="587" y="508" text-anchor="middle" class="t-s" font-size="16">Hybrid · Graph · ArXiv</text>
  </g>
  <path d="M 442 424 L 442 438 L 369 438 L 369 448" class="line-solid" marker-end="url(#arr-dark)"/>
  <path d="M 514 424 L 514 438 L 587 438 L 587 448" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Connector C -> B -->
  <line x1="702" y1="367" x2="754" y2="367" class="line-blue" marker-end="url(#arr-blue)"/>
  <text x="728" y="352" text-anchor="middle" class="t-b" font-size="17" fill="#1D4ED8">Tool</text>

  <!-- ZONE B: Hybrid Retrieval & External Search -->
  <rect x="766" y="214" width="388" height="324" rx="14" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.6"/>
  <rect x="782" y="228" width="320" height="32" rx="8" fill="#2563EB"/>
  <text x="942" y="250" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="18" fill="#FFFFFF">ZONE [B] · HYBRID RETRIEVAL</text>

  <g filter="url(#card-shadow)">
    <rect x="788" y="276" width="344" height="74" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="2.2"/>
    <text data-node-label="" x="960" y="310" text-anchor="middle" class="t-code" font-size="21">HybridSearch()</text>
    <text x="960" y="338" text-anchor="middle" class="t-s" font-size="17">Dense + BM25 → RRF (k=60)</text>
  </g>
  <!-- Query Dual Knowledge Index upward -->
  <path d="M 960 276 L 960 198 L 1321 198 L 1321 170" class="line-teal" marker-end="url(#arr-teal)"/>

  <g filter="url(#card-shadow)">
    <rect x="788" y="366" width="344" height="68" rx="10" fill="#FFFFFF" stroke="#D97706" stroke-width="2.2"/>
    <text data-node-label="" x="960" y="398" text-anchor="middle" class="t-h" font-size="21">Cross-Encoder Rerank</text>
    <text x="960" y="424" text-anchor="middle" class="t-s" font-size="17">Top-N High-Precision Chunks</text>
  </g>
  <line x1="960" y1="350" x2="960" y2="362" class="line-blue" marker-end="url(#arr-blue)"/>

  <g filter="url(#card-shadow)">
    <rect x="788" y="450" width="344" height="68" rx="10" fill="#FFFFFF" stroke="#64748B" stroke-width="2" stroke-dasharray="7 5"/>
    <text data-node-label="" x="960" y="482" text-anchor="middle" class="t-code" font-size="20">ArXivSearch() / GraphSearch()</text>
    <text x="960" y="508" text-anchor="middle" class="t-s" font-size="17">Fallback when local hits = 0</text>
  </g>

  <!-- Connector B -> D -->
  <line x1="1154" y1="367" x2="1202" y2="367" class="line-teal" marker-end="url(#arr-teal)"/>

  <!-- ZONE D: Self-Reflection & Grounded Generation -->
  <rect x="1214" y="214" width="322" height="324" rx="14" fill="#ECFDF5" stroke="#059669" stroke-width="2.6"/>
  <rect x="1230" y="228" width="290" height="32" rx="8" fill="#059669"/>
  <text x="1375" y="250" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="18" fill="#FFFFFF">ZONE [D] · SELF-REFLECTION</text>

  <g filter="url(#card-shadow)">
    <rect x="1236" y="280" width="278" height="92" rx="10" fill="#FFFFFF" stroke="#059669" stroke-width="2.2"/>
    <text data-node-label="" x="1375" y="320" text-anchor="middle" class="t-h" font-size="22">Relevance Grader</text>
    <text x="1375" y="352" text-anchor="middle" class="t-s" font-size="17">Pass → Synthesize · Fail → Retry</text>
  </g>
  <line x1="1375" y1="372" x2="1375" y2="416" class="line-teal" marker-end="url(#arr-teal)"/>

  <g filter="url(#card-shadow)">
    <rect x="1236" y="426" width="278" height="92" rx="10" fill="#D1FAE5" stroke="#047857" stroke-width="2.6"/>
    <text data-node-label="" x="1375" y="466" text-anchor="middle" class="t-h" font-size="23" fill="#065F46">Grounded Answer</text>
    <text x="1375" y="498" text-anchor="middle" class="t-s" font-size="18" fill="#064E3B">LLM Output + [Cite:1][Cite:2]</text>
  </g>

  <!-- Retry loop arrow D -> C along bottom -->
  <path d="M 1236 326 L 1182 326 L 1182 548 L 478 548 L 478 542" class="line-dash" marker-end="url(#arr-muted)"/>
</svg>`;

// 05: Zoom [A] — Chunking & Dual Indexing with concrete chunk overlap & vector/BM25 data artifacts
const svg05 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 540" width="1560" height="540">
  ${COMMON_DEFS}
  <rect width="1560" height="540" rx="16" fill="#F8FAFC"/>
  <rect x="24" y="20" width="440" height="38" rx="8" fill="#0D9488"/>
  <text x="244" y="46" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="19" fill="#FFFFFF">ZOOM [A] · CHUNKING &amp; DUAL INDEXING</text>
  <rect x="1226" y="20" width="310" height="38" rx="8" fill="#E2E8F0"/>
  <text x="1381" y="46" text-anchor="middle" class="t-b" font-size="18" fill="#1E293B">Output feeds → Zone [B]</text>

  <!-- Step 1: Source Document -->
  <g filter="url(#card-shadow)">
    <rect x="34" y="130" width="240" height="296" rx="12" fill="#FFFFFF" stroke="#475569" stroke-width="2.4"/>
    <rect x="34" y="130" width="240" height="46" rx="12" fill="#E2E8F0"/>
    <text x="154" y="160" text-anchor="middle" class="t-b" font-size="19">① Input Document</text>
    <text data-node-label="" x="154" y="216" text-anchor="middle" class="t-h" font-size="24">Research Paper</text>
    <rect x="58" y="242" width="192" height="34" rx="6" fill="#F1F5F9" stroke="#CBD5E1"/>
    <text x="154" y="265" text-anchor="middle" class="t-s" font-size="17">Abstract &amp; Intro</text>
    <rect x="58" y="288" width="192" height="34" rx="6" fill="#F1F5F9" stroke="#CBD5E1"/>
    <text x="154" y="311" text-anchor="middle" class="t-s" font-size="17">Methodology</text>
    <rect x="58" y="334" width="192" height="34" rx="6" fill="#F1F5F9" stroke="#CBD5E1"/>
    <text x="154" y="357" text-anchor="middle" class="t-s" font-size="17">Experiments</text>
    <text x="154" y="406" text-anchor="middle" class="t-s" font-size="17">Clean text + metadata</text>
  </g>
  <line x1="274" y1="278" x2="334" y2="278" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Step 2: Sliding-Window Chunking with Overlap Visual -->
  <g filter="url(#card-shadow)">
    <rect x="346" y="106" width="376" height="344" rx="12" fill="#FFFFFF" stroke="#0D9488" stroke-width="2.8"/>
    <rect x="346" y="106" width="376" height="48" rx="12" fill="#0D9488"/>
    <text x="534" y="138" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="20" fill="#FFFFFF">② Sliding-Window Chunking</text>
    <text data-node-label="" x="534" y="190" text-anchor="middle" class="t-h" font-size="23">Chunk Size + Overlap</text>

    <!-- Visual overlapping chunks -->
    <rect x="374" y="212" width="220" height="58" rx="8" fill="#CCFBF1" stroke="#0D9488" stroke-width="2"/>
    <text x="484" y="248" text-anchor="middle" class="t-b" font-size="20">Chunk #1 (512 tok)</text>

    <rect x="530" y="212" width="64" height="122" rx="6" fill="#FEF3C7" fill-opacity="0.85" stroke="#D97706" stroke-width="2" stroke-dasharray="5 3"/>
    <text x="562" y="280" text-anchor="middle" class="t-b" font-size="15" fill="#92400E">Overlap</text>

    <rect x="474" y="282" width="220" height="58" rx="8" fill="#DBEAFE" stroke="#2563EB" stroke-width="2"/>
    <text x="584" y="318" text-anchor="middle" class="t-b" font-size="20">Chunk #2 (512 tok)</text>

    <rect x="374" y="362" width="320" height="62" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.8"/>
    <text x="534" y="390" text-anchor="middle" class="t-s" font-size="18">Preserves cross-sentence context</text>
    <text x="534" y="414" text-anchor="middle" class="t-s" font-size="17">+ attaches doc_id, section, page</text>
  </g>

  <!-- Orthogonal Split into Dual Encoders -->
  <path d="M 722 278 L 774 278 L 774 166 L 818 166" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 722 278 L 774 278 L 774 390 L 818 390" class="line-teal" marker-end="url(#arr-teal)"/>

  <!-- Upper Branch: Dense Embedding -> Vector Index -->
  <g filter="url(#card-shadow)">
    <rect x="830" y="92" width="318" height="148" rx="12" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
    <text x="989" y="126" text-anchor="middle" class="t-b" font-size="18" fill="#1D4ED8">③A · DENSE BRANCH</text>
    <text data-node-label="" x="989" y="164" text-anchor="middle" class="t-h" font-size="24">Embedding Model</text>
    <rect x="854" y="182" width="270" height="40" rx="6" fill="#FFFFFF" stroke="#93C5FD"/>
    <text x="989" y="208" text-anchor="middle" class="t-code" font-size="17">[0.14, -0.82, 0.49, ...]</text>
  </g>
  <line x1="1148" y1="166" x2="1208" y2="166" class="line-blue" marker-end="url(#arr-blue)"/>

  <g filter="url(#card-shadow)">
    <rect x="1220" y="92" width="312" height="148" rx="12" fill="#DBEAFE" stroke="#1D4ED8" stroke-width="2.6"/>
    <text data-node-label="" x="1376" y="150" text-anchor="middle" class="t-h" font-size="25" fill="#1E3A8A">Vector Index</text>
    <text x="1376" y="186" text-anchor="middle" class="t-s" font-size="19" fill="#1E40AF">Cosine / ANN Search</text>
    <text x="1376" y="218" text-anchor="middle" class="t-s" font-size="17" fill="#1E40AF">Captures concepts &amp; synonyms</text>
  </g>

  <!-- Lower Branch: BM25 Tokenizer -> Keyword Index -->
  <g filter="url(#card-shadow)">
    <rect x="830" y="316" width="318" height="148" rx="12" fill="#F0FDFA" stroke="#0D9488" stroke-width="2.4"/>
    <text x="989" y="350" text-anchor="middle" class="t-b" font-size="18" fill="#0F766E">③B · SPARSE BRANCH</text>
    <text data-node-label="" x="989" y="388" text-anchor="middle" class="t-h" font-size="24">BM25 Tokenizer</text>
    <rect x="854" y="406" width="270" height="40" rx="6" fill="#FFFFFF" stroke="#5EEAD4"/>
    <text x="989" y="432" text-anchor="middle" class="t-code" font-size="17">{"RRF": 2.4, "k=60": 3.1}</text>
  </g>
  <line x1="1148" y1="390" x2="1208" y2="390" class="line-teal" marker-end="url(#arr-teal)"/>

  <g filter="url(#card-shadow)">
    <rect x="1220" y="316" width="312" height="148" rx="12" fill="#CCFBF1" stroke="#0F766E" stroke-width="2.6"/>
    <text data-node-label="" x="1376" y="374" text-anchor="middle" class="t-h" font-size="25" fill="#115E59">Keyword Index</text>
    <text x="1376" y="410" text-anchor="middle" class="t-s" font-size="19" fill="#134E4A">Inverted Term Index</text>
    <text x="1376" y="442" text-anchor="middle" class="t-s" font-size="17" fill="#134E4A">Exact acronyms, formulas, IDs</text>
  </g>
</svg>`;

// 06: Zoom [B] — Hybrid Search, RRF Fusion & Cross-Encoder Reranking with concrete ranked lists
const svg06 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 540" width="1560" height="540">
  ${COMMON_DEFS}
  <rect width="1560" height="540" rx="16" fill="#F8FAFC"/>
  <rect x="24" y="20" width="470" height="38" rx="8" fill="#2563EB"/>
  <text x="259" y="46" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="19" fill="#FFFFFF">ZOOM [B] · HYBRID RETRIEVAL &amp; RERANKING</text>
  <rect x="1206" y="20" width="330" height="38" rx="8" fill="#E2E8F0"/>
  <text x="1371" y="46" text-anchor="middle" class="t-b" font-size="18" fill="#1E293B">Evidence feeds → Zone [D]</text>

  <!-- Query Input -->
  <g filter="url(#card-shadow)">
    <rect x="28" y="212" width="218" height="136" rx="12" fill="#FFFFFF" stroke="#475569" stroke-width="2.4"/>
    <text x="137" y="246" text-anchor="middle" class="t-b" font-size="17" fill="#475569">FROM ZONE [C]</text>
    <text data-node-label="" x="137" y="286" text-anchor="middle" class="t-h" font-size="25">User Query</text>
    <text x="137" y="320" text-anchor="middle" class="t-s" font-size="17">"Recall@5 RRF?"</text>
  </g>

  <path d="M 246 280 L 292 280 L 292 166 L 332 166" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 246 280 L 292 280 L 292 396 L 332 396" class="line-teal" marker-end="url(#arr-teal)"/>

  <!-- Parallel Retriever A: Dense Semantic Search -->
  <g filter="url(#card-shadow)">
    <rect x="344" y="88" width="320" height="156" rx="12" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
    <text data-node-label="" x="504" y="128" text-anchor="middle" class="t-h" font-size="23" fill="#1E3A8A">①A Semantic Search</text>
    <rect x="366" y="144" width="276" height="36" rx="6" fill="#FFFFFF" stroke="#93C5FD"/>
    <text x="504" y="168" text-anchor="middle" class="t-s" font-size="17">#1 Chunk C12 (cos 0.91)</text>
    <rect x="366" y="190" width="276" height="36" rx="6" fill="#FFFFFF" stroke="#93C5FD"/>
    <text x="504" y="214" text-anchor="middle" class="t-s" font-size="17">#2 Chunk C04 (cos 0.87)</text>
  </g>

  <!-- Parallel Retriever B: Sparse BM25 -->
  <g filter="url(#card-shadow)">
    <rect x="344" y="318" width="320" height="156" rx="12" fill="#F0FDFA" stroke="#0D9488" stroke-width="2.4"/>
    <text data-node-label="" x="504" y="358" text-anchor="middle" class="t-h" font-size="23" fill="#115E59">①B BM25 Search</text>
    <rect x="366" y="374" width="276" height="36" rx="6" fill="#FFFFFF" stroke="#5EEAD4"/>
    <text x="504" y="398" text-anchor="middle" class="t-s" font-size="17">#1 Chunk C04 (exact RRF)</text>
    <rect x="366" y="420" width="276" height="36" rx="6" fill="#FFFFFF" stroke="#5EEAD4"/>
    <text x="504" y="444" text-anchor="middle" class="t-s" font-size="17">#2 Chunk C19 (k=60)</text>
  </g>

  <path d="M 664 166 L 708 166 L 708 280 L 746 280" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 664 396 L 708 396 L 708 280 L 746 280" class="line-teal" marker-end="url(#arr-teal)"/>

  <!-- Step 2: RRF Fusion -->
  <g filter="url(#card-shadow)">
    <rect x="758" y="182" width="276" height="196" rx="12" fill="#F9D6D5" stroke="#B91C1C" stroke-width="2.6"/>
    <text x="896" y="218" text-anchor="middle" class="t-b" font-size="18" fill="#991B1B">② RANK FUSION</text>
    <text data-node-label="" x="896" y="258" text-anchor="middle" class="t-h" font-size="26" fill="#7F1D1D">RRF (k=60)</text>
    <rect x="780" y="278" width="232" height="42" rx="6" fill="#FFFFFF" stroke="#FCA5A5"/>
    <text x="896" y="305" text-anchor="middle" class="t-code" font-size="17">Score = Σ 1/(60+r)</text>
    <text x="896" y="352" text-anchor="middle" class="t-b" font-size="18" fill="#7F1D1D">Consensus: C04 → #1</text>
  </g>

  <line x1="1034" y1="280" x2="1082" y2="280" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Step 3: Cross-Encoder Rerank -->
  <g filter="url(#card-shadow)">
    <rect x="1094" y="196" width="212" height="168" rx="12" fill="#FFFBEB" stroke="#D97706" stroke-width="2.4"/>
    <text x="1200" y="232" text-anchor="middle" class="t-b" font-size="17" fill="#B45309">③ RERANK</text>
    <text data-node-label="" x="1200" y="272" text-anchor="middle" class="t-h" font-size="23">Cross-Encoder</text>
    <text x="1200" y="308" text-anchor="middle" class="t-s" font-size="17">Deep pair score</text>
    <text x="1200" y="338" text-anchor="middle" class="t-s" font-size="17">(Query, Chunk)</text>
  </g>

  <line x1="1306" y1="280" x2="1348" y2="280" class="line-teal" marker-end="url(#arr-teal)"/>

  <!-- Step 4: Top-N Evidence -->
  <g filter="url(#card-shadow)">
    <rect x="1360" y="196" width="174" height="168" rx="12" fill="#D1FAE5" stroke="#059669" stroke-width="2.6"/>
    <text data-node-label="" x="1447" y="258" text-anchor="middle" class="t-h" font-size="24" fill="#065F46">Top-N</text>
    <text x="1447" y="294" text-anchor="middle" class="t-b" font-size="19" fill="#064E3B">Evidence</text>
    <text x="1447" y="332" text-anchor="middle" class="t-s" font-size="17" fill="#064E3B">94.44% R@5</text>
  </g>
</svg>`;

// 07: Zoom [C] — VeriScholar Agentic Core (Rich Lilian Weng 4-Pillar Anatomy linked to Zones [B] & [D])
const svg07 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 560" width="1560" height="560">
  ${COMMON_DEFS}
  <rect width="1560" height="560" rx="16" fill="#F8FAFC"/>
  <rect x="24" y="18" width="440" height="36" rx="8" fill="#D97706"/>
  <text x="244" y="42" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="18" fill="#FFFFFF">ZOOM [C] · VERISCHOLAR AGENTIC CORE</text>
  <rect x="1180" y="18" width="356" height="36" rx="8" fill="#E2E8F0"/>
  <text x="1358" y="42" text-anchor="middle" class="t-b" font-size="17" fill="#1E293B">Tools → [B] · Reflection → [D]</text>

  <!-- TOP: Memory Pillar -->
  <g filter="url(#card-shadow)">
    <rect x="470" y="66" width="286" height="58" rx="8" fill="#FFFFFF" stroke="#475569" stroke-width="2.2"/>
    <text data-node-label="" x="613" y="103" text-anchor="middle" class="t-b" font-size="22">Short-term (Session)</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="782" y="66" width="302" height="58" rx="8" fill="#FFFFFF" stroke="#475569" stroke-width="2.2"/>
    <text data-node-label="" x="933" y="103" text-anchor="middle" class="t-b" font-size="22">Long-term (Summary)</text>
  </g>
  <path d="M 770 176 L 770 150 L 613 150 L 613 130" class="line-solid" marker-end="url(#arr-dark)"/>
  <path d="M 770 176 L 770 150 L 933 150 L 933 130" class="line-solid" marker-end="url(#arr-dark)"/>

  <g filter="url(#card-shadow)">
    <rect x="676" y="176" width="188" height="68" rx="10" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
    <text data-node-label="" x="770" y="219" text-anchor="middle" class="t-h" font-size="25" fill="#1E3A8A">Memory</text>
  </g>

  <!-- Dashed Memory -> Planning & Reflection -->
  <path d="M 864 210 L 1018 210 L 1018 298" class="line-dash" marker-end="url(#arr-muted)"/>
  <path d="M 1018 210 L 1344 210 L 1344 236" class="line-dash" marker-end="url(#arr-muted)"/>

  <!-- CENTER: Agent Core -->
  <g filter="url(#card-shadow)">
    <rect x="676" y="308" width="188" height="84" rx="12" fill="#F9D6D5" stroke="#B91C1C" stroke-width="3"/>
    <text data-node-label="" x="770" y="352" text-anchor="middle" class="t-h" font-size="29" fill="#7F1D1D">Agent</text>
    <text x="770" y="379" text-anchor="middle" class="t-s" font-size="17" fill="#991B1B">GPT-6 Luna Core</text>
  </g>

  <line x1="770" y1="308" x2="770" y2="252" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="676" y1="350" x2="604" y2="350" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="864" y1="350" x2="914" y2="350" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="770" y1="392" x2="770" y2="454" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- BOTTOM: Action -->
  <g filter="url(#card-shadow)">
    <rect x="652" y="464" width="236" height="72" rx="10" fill="#D1FAE5" stroke="#059669" stroke-width="2.4"/>
    <text data-node-label="" x="770" y="502" text-anchor="middle" class="t-h" font-size="24" fill="#065F46">Action</text>
    <text x="770" y="526" text-anchor="middle" class="t-s" font-size="16" fill="#064E3B">Execute Tool → Observe</text>
  </g>

  <!-- LEFT: Tools Pillar + Concrete VeriScholar Functions -->
  <g filter="url(#card-shadow)">
    <rect x="424" y="308" width="170" height="84" rx="10" fill="#F0FDFA" stroke="#0D9488" stroke-width="2.4"/>
    <text data-node-label="" x="509" y="352" text-anchor="middle" class="t-h" font-size="25" fill="#115E59">Tools</text>
    <text x="509" y="378" text-anchor="middle" class="t-s" font-size="16" fill="#134E4A">Plugs into [B]</text>
  </g>
  <path d="M 509 392 L 509 500 L 642 500" class="line-dash" marker-end="url(#arr-muted)"/>

  <line x1="424" y1="350" x2="362" y2="350" class="line-solid"/>
  <line x1="362" y1="168" x2="362" y2="504" class="line-solid"/>
  <line x1="362" y1="168" x2="310" y2="168" class="line-teal" marker-end="url(#arr-teal)"/>
  <line x1="362" y1="252" x2="310" y2="252" class="line-blue" marker-end="url(#arr-blue)"/>
  <line x1="362" y1="336" x2="310" y2="336" class="line-blue" marker-end="url(#arr-blue)"/>
  <line x1="362" y1="420" x2="310" y2="420" class="line-amber" marker-end="url(#arr-amber)"/>
  <line x1="362" y1="504" x2="310" y2="504" class="line-solid" marker-end="url(#arr-dark)"/>

  <g filter="url(#card-shadow)">
    <rect x="34" y="136" width="266" height="64" rx="8" fill="#CCFBF1" stroke="#0D9488" stroke-width="2.4"/>
    <text data-node-label="" x="167" y="176" text-anchor="middle" class="t-code" font-size="22">HybridSearch()</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="34" y="220" width="266" height="64" rx="8" fill="#DBEAFE" stroke="#2563EB" stroke-width="2.2"/>
    <text data-node-label="" x="167" y="260" text-anchor="middle" class="t-code" font-size="22">GraphSearch()</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="34" y="304" width="266" height="64" rx="8" fill="#DBEAFE" stroke="#2563EB" stroke-width="2.2"/>
    <text data-node-label="" x="167" y="344" text-anchor="middle" class="t-code" font-size="22">ArXivSearch()</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="34" y="388" width="266" height="64" rx="8" fill="#FEF3C7" stroke="#D97706" stroke-width="2.2"/>
    <text data-node-label="" x="167" y="428" text-anchor="middle" class="t-code" font-size="22">LatexCompiler()</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="92" y="472" width="208" height="64" rx="8" fill="#FFFFFF" stroke="#64748B" stroke-width="2"/>
    <text data-node-label="" x="196" y="512" text-anchor="middle" class="t-b" font-size="23">...more</text>
  </g>

  <!-- RIGHT: Planning Pillar + 4 Reasoning Capabilities -->
  <g filter="url(#card-shadow)">
    <rect x="924" y="308" width="188" height="84" rx="10" fill="#FFFBEB" stroke="#D97706" stroke-width="2.4"/>
    <text data-node-label="" x="1018" y="352" text-anchor="middle" class="t-h" font-size="25" fill="#92400E">Planning</text>
    <text x="1018" y="378" text-anchor="middle" class="t-s" font-size="16" fill="#B45309">Feeds Zone [D]</text>
  </g>

  <line x1="1112" y1="350" x2="1162" y2="350" class="line-solid"/>
  <line x1="1162" y1="274" x2="1162" y2="504" class="line-solid"/>
  <line x1="1162" y1="274" x2="1208" y2="274" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1162" y1="350" x2="1208" y2="350" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1162" y1="428" x2="1208" y2="428" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1162" y1="504" x2="1208" y2="504" class="line-amber" marker-end="url(#arr-amber)"/>

  <g filter="url(#card-shadow)">
    <rect x="1218" y="242" width="308" height="64" rx="8" fill="#FFFFFF" stroke="#059669" stroke-width="2.2"/>
    <text data-node-label="" x="1372" y="282" text-anchor="middle" class="t-b" font-size="23">Reflection (→ [D])</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="1218" y="318" width="308" height="64" rx="8" fill="#FFFFFF" stroke="#475569" stroke-width="2.2"/>
    <text data-node-label="" x="1372" y="358" text-anchor="middle" class="t-b" font-size="23">Self-critics</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="1218" y="396" width="308" height="64" rx="8" fill="#FFFFFF" stroke="#475569" stroke-width="2.2"/>
    <text data-node-label="" x="1372" y="436" text-anchor="middle" class="t-b" font-size="23">Chain of thoughts</text>
  </g>
  <g filter="url(#card-shadow)">
    <rect x="1218" y="472" width="308" height="64" rx="8" fill="#FEF3C7" stroke="#D97706" stroke-width="2.2"/>
    <text data-node-label="" x="1372" y="512" text-anchor="middle" class="t-b" font-size="23">Query Rewrite</text>
  </g>
</svg>`;

// 08: Zoom [D] — Self-Reflection & Grounded Output with concrete Pass/Fail loop back to [C]
const svg08 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 540" width="1560" height="540">
  ${COMMON_DEFS}
  <rect width="1560" height="540" rx="16" fill="#F8FAFC"/>
  <rect x="24" y="20" width="486" height="38" rx="8" fill="#059669"/>
  <text x="267" y="46" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="19" fill="#FFFFFF">ZOOM [D] · SELF-REFLECTION &amp; GROUNDING</text>
  <rect x="1220" y="20" width="316" height="38" rx="8" fill="#E2E8F0"/>
  <text x="1378" y="46" text-anchor="middle" class="t-b" font-size="18" fill="#1E293B">Input from → Zone [B]</text>

  <!-- Input Evidence -->
  <g filter="url(#card-shadow)">
    <rect x="36" y="106" width="268" height="148" rx="12" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
    <text x="170" y="140" text-anchor="middle" class="t-b" font-size="17" fill="#1D4ED8">① FROM ZONE [B]</text>
    <text data-node-label="" x="170" y="178" text-anchor="middle" class="t-h" font-size="24">Top-N Chunks</text>
    <rect x="58" y="196" width="224" height="38" rx="6" fill="#FFFFFF" stroke="#93C5FD"/>
    <text x="170" y="222" text-anchor="middle" class="t-s" font-size="17">[C1] [C2] [C3] + meta</text>
  </g>
  <line x1="304" y1="180" x2="386" y2="180" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Relevance & Faithfulness Grader -->
  <g filter="url(#card-shadow)">
    <rect x="398" y="96" width="314" height="168" rx="12" fill="#F9D6D5" stroke="#B91C1C" stroke-width="2.8"/>
    <text x="555" y="132" text-anchor="middle" class="t-b" font-size="18" fill="#991B1B">② SELF-REFLECTION GATE</text>
    <text data-node-label="" x="555" y="174" text-anchor="middle" class="t-h" font-size="25" fill="#7F1D1D">Relevance Grader</text>
    <text x="555" y="210" text-anchor="middle" class="t-s" font-size="18" fill="#7F1D1D">Enough evidence to answer?</text>
    <text x="555" y="240" text-anchor="middle" class="t-b" font-size="17" fill="#991B1B">Checks coverage &amp; conflicts</text>
  </g>

  <!-- PASS path -->
  <line x1="712" y1="180" x2="826" y2="180" class="line-teal" marker-end="url(#arr-teal)"/>
  <rect x="724" y="138" width="90" height="30" rx="6" fill="#D1FAE5" stroke="#059669"/>
  <text x="769" y="159" text-anchor="middle" class="t-b" font-size="17" fill="#065F46">PASS ✓</text>

  <!-- LLM Context-Locked Synthesis -->
  <g filter="url(#card-shadow)">
    <rect x="838" y="106" width="276" height="148" rx="12" fill="#FFFFFF" stroke="#2563EB" stroke-width="2.4"/>
    <text x="976" y="140" text-anchor="middle" class="t-b" font-size="17" fill="#1D4ED8">③ SYNTHESIS</text>
    <text data-node-label="" x="976" y="178" text-anchor="middle" class="t-h" font-size="24">LLM Generation</text>
    <text x="976" y="214" text-anchor="middle" class="t-s" font-size="18">Context-only decoding</text>
    <text x="976" y="240" text-anchor="middle" class="t-s" font-size="17">Zero parametric invention</text>
  </g>
  <line x1="1114" y1="180" x2="1174" y2="180" class="line-teal" marker-end="url(#arr-teal)"/>

  <!-- Grounded Answer Card -->
  <g filter="url(#card-shadow)">
    <rect x="1186" y="96" width="346" height="168" rx="12" fill="#D1FAE5" stroke="#047857" stroke-width="2.8"/>
    <text x="1359" y="132" text-anchor="middle" class="t-b" font-size="18" fill="#065F46">④ VERIFIED OUTPUT</text>
    <text data-node-label="" x="1359" y="174" text-anchor="middle" class="t-h" font-size="25" fill="#065F46">Grounded Answer</text>
    <rect x="1208" y="194" width="302" height="52" rx="8" fill="#FFFFFF" stroke="#34D399"/>
    <text x="1359" y="226" text-anchor="middle" class="t-code" font-size="18" fill="#065F46">Claim + [Cite:1][Cite:2]</text>
  </g>

  <!-- FAIL Corrective Loop back to Zone [C] -->
  <line x1="555" y1="264" x2="555" y2="366" class="line-amber" marker-end="url(#arr-amber)"/>
  <rect x="572" y="294" width="224" height="34" rx="6" fill="#FEF3C7" stroke="#D97706"/>
  <text x="684" y="317" text-anchor="middle" class="t-b" font-size="18" fill="#92400E">FAIL · Low Score / 0 Hits</text>

  <g filter="url(#card-shadow)">
    <rect x="336" y="378" width="438" height="122" rx="12" fill="#FFFBEB" stroke="#D97706" stroke-width="2.6"/>
    <text x="555" y="412" text-anchor="middle" class="t-b" font-size="17" fill="#B45309">CORRECTIVE LOOP → BACK TO ZONE [C]</text>
    <text data-node-label="" x="555" y="450" text-anchor="middle" class="t-code" font-size="22">QueryRewrite() / ArXivSearch()</text>
    <text x="555" y="482" text-anchor="middle" class="t-s" font-size="18">Expand jargon or fetch missing papers live</text>
  </g>

  <path d="M 336 439 L 170 439 L 170 264" class="line-dash" marker-end="url(#arr-muted)"/>
  <text x="252" y="422" text-anchor="middle" class="t-b" font-size="18" fill="#475569">Re-evaluate</text>
</svg>`;

const svg09 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 560" width="1500" height="560">
  ${COMMON_DEFS}
  <rect width="1500" height="560" rx="16" fill="#FFFFFF"/>
  <rect x="40" y="46" width="430" height="468" rx="16" fill="#FFFFFF" stroke="#1D4ED8" stroke-width="3"/>
  <rect x="40" y="46" width="430" height="74" rx="16" fill="#1D4ED8"/>
  <text x="255" y="94" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="25" fill="#FFFFFF">LIVE DEMO 1 · /reading</text>
  <text data-node-label="" x="255" y="186" text-anchor="middle" class="t-h" font-size="28">HybridSearch()</text>
  <text x="255" y="242" text-anchor="middle" class="t-s" font-size="22">Ask specific metric/method</text>
  <text x="255" y="282" text-anchor="middle" class="t-s" font-size="22">on uploaded research paper</text>
  <rect x="84" y="336" width="342" height="132" rx="12" fill="#EFF6FF" stroke="#93C5FD" stroke-width="2"/>
  <text x="255" y="388" text-anchor="middle" class="t-b" font-size="22" fill="#1E40AF">Chunking + Dense + BM25</text>
  <text x="255" y="430" text-anchor="middle" class="t-s" font-size="20" fill="#1E3A8A">→ RRF + Grounded [Cite:N]</text>

  <line x1="476" y1="280" x2="524" y2="280" stroke="#0D9488" stroke-width="5" marker-end="url(#arr-teal)"/>

  <rect x="535" y="46" width="430" height="468" rx="16" fill="#FFFFFF" stroke="#0D9488" stroke-width="3"/>
  <rect x="535" y="46" width="430" height="74" rx="16" fill="#0D9488"/>
  <text x="750" y="94" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="25" fill="#FFFFFF">LIVE DEMO 2 · /reading</text>
  <text data-node-label="" x="750" y="186" text-anchor="middle" class="t-h" font-size="28">Planning &amp; Reflection</text>
  <text x="750" y="242" text-anchor="middle" class="t-s" font-size="22">Ask cross-section synthesis</text>
  <text x="750" y="282" text-anchor="middle" class="t-s" font-size="22">inspecting reasoning steps</text>
  <rect x="579" y="336" width="342" height="132" rx="12" fill="#F0FDFA" stroke="#5EEAD4" stroke-width="2"/>
  <text x="750" y="388" text-anchor="middle" class="t-b" font-size="22" fill="#115E59">Thought → Tool Selection</text>
  <text x="750" y="430" text-anchor="middle" class="t-s" font-size="20" fill="#134E4A">→ Self-Reflection Check</text>

  <line x1="971" y1="280" x2="1019" y2="280" stroke="#D97706" stroke-width="5" marker-end="url(#arr-amber)"/>

  <rect x="1030" y="46" width="430" height="468" rx="16" fill="#FFFFFF" stroke="#D97706" stroke-width="3"/>
  <rect x="1030" y="46" width="430" height="74" rx="16" fill="#D97706"/>
  <text x="1245" y="94" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="25" fill="#FFFFFF">LIVE DEMO 3 · /graph</text>
  <text data-node-label="" x="1245" y="186" text-anchor="middle" class="t-h" font-size="28">ArXivSearch() Branch</text>
  <text x="1245" y="242" text-anchor="middle" class="t-s" font-size="22">Ask out-of-library topic</text>
  <text x="1245" y="282" text-anchor="middle" class="t-s" font-size="22">triggering live fallback</text>
  <rect x="1074" y="336" width="342" height="132" rx="12" fill="#FFFBEB" stroke="#FCD34D" stroke-width="2"/>
  <text x="1245" y="388" text-anchor="middle" class="t-b" font-size="22" fill="#92400E">0 Local Hits Detected</text>
  <text x="1245" y="430" text-anchor="middle" class="t-s" font-size="20" fill="#78350F">→ Live ArXivSearch() Tool</text>
</svg>`;

const ALL_SVGS = {
  "01-llm-hallucination-problem.svg": svg01,
  "02-naive-rag-vs-hybrid-search.svg": svg02,
  "03-static-vs-agentic-rag.svg": svg03,
  "04-overall-ai-architecture.svg": svg04,
  "05-chunking-indexing-pipeline.svg": svg05,
  "06-hybrid-retrieval-rrf.svg": svg06,
  "07-agentic-rag-react-branches.svg": svg07,
  "08-self-reflection-grounding.svg": svg08,
  "09-live-demo-walkthrough.svg": svg09,
};

for (const [filename, content] of Object.entries(ALL_SVGS)) {
  fs.writeFileSync(path.join(SVG_DIR, filename), content, "utf8");
}

console.log("All 9 minimalist high-legibility SVG diagrams built cleanly.");
