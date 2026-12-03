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

// 04: Overall 2-Phase AI Architecture (Minimalist Lilian-Weng orthogonal style)
const svg04 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 540" width="1500" height="540">
  ${COMMON_DEFS}
  <rect width="1500" height="540" rx="16" fill="#FFFFFF"/>

  <!-- Phase 1 Band -->
  <rect x="30" y="24" width="1440" height="176" rx="12" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="2.4" stroke-dasharray="10 6"/>
  <text x="58" y="62" class="t-tag" fill="#0D9488">PHASE 1 · OFFLINE INDEXING PIPELINE</text>

  <rect x="64" y="84" width="246" height="90" class="box"/>
  <text data-node-label="" x="187" y="128" text-anchor="middle" class="t-h" font-size="25">Documents</text>
  <text x="187" y="158" text-anchor="middle" class="t-s" font-size="19">Academic papers</text>

  <line x1="310" y1="129" x2="394" y2="129" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="406" y="84" width="270" height="90" class="box-teal"/>
  <text data-node-label="" x="541" y="128" text-anchor="middle" class="t-h" font-size="25">Chunking</text>
  <text x="541" y="158" text-anchor="middle" class="t-s" font-size="19">Window + Overlap</text>

  <line x1="676" y1="129" x2="760" y2="129" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="772" y="84" width="286" height="90" class="box-blue"/>
  <text data-node-label="" x="915" y="128" text-anchor="middle" class="t-h" font-size="25">Dual Encoding</text>
  <text x="915" y="158" text-anchor="middle" class="t-s" font-size="19">Embedding + BM25</text>

  <line x1="1058" y1="129" x2="1142" y2="129" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="1154" y="84" width="282" height="90" class="box-green"/>
  <text data-node-label="" x="1295" y="128" text-anchor="middle" class="t-h" font-size="25" fill="#065F46">Knowledge Store</text>
  <text x="1295" y="158" text-anchor="middle" class="t-s" font-size="19" fill="#064E3B">Vector + Lexical Index</text>

  <!-- Phase 2 Band -->
  <rect x="30" y="232" width="1440" height="284" rx="12" fill="#F8FAFC" stroke="#94A3B8" stroke-width="2.6"/>
  <text x="58" y="272" class="t-tag" fill="#1D4ED8">PHASE 2 · ONLINE AGENTIC RAG PIPELINE</text>

  <rect x="64" y="324" width="218" height="92" class="box"/>
  <text data-node-label="" x="173" y="368" text-anchor="middle" class="t-h" font-size="25">User Query</text>
  <text x="173" y="398" text-anchor="middle" class="t-s" font-size="19">Research ask</text>

  <line x1="282" y1="370" x2="352" y2="370" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="364" y="320" width="236" height="100" class="box-core"/>
  <text data-node-label="" x="482" y="368" text-anchor="middle" class="t-h" font-size="27">Agent</text>
  <text x="482" y="400" text-anchor="middle" class="t-s" font-size="19">ReAct Planner</text>

  <!-- Orthogonal tool fan-out -->
  <path d="M 600 370 L 642 370 L 642 324 L 682 324" class="line-teal" marker-end="url(#arr-teal)"/>
  <path d="M 600 370 L 642 370 L 642 444 L 682 444" class="line-dash" marker-end="url(#arr-muted)"/>

  <rect x="694" y="282" width="266" height="84" class="box-teal"/>
  <text data-node-label="" x="827" y="322" text-anchor="middle" class="t-code" font-size="22">HybridSearch()</text>
  <text x="827" y="350" text-anchor="middle" class="t-s" font-size="18">Dense + BM25 + RRF</text>

  <!-- Connection up to Knowledge Store -->
  <path d="M 827 282 L 827 216 L 1295 216 L 1295 180" class="line-dash" marker-end="url(#arr-muted)"/>

  <rect x="694" y="402" width="266" height="84" class="box-blue"/>
  <text data-node-label="" x="827" y="442" text-anchor="middle" class="t-code" font-size="22">ArXivSearch()</text>
  <text x="827" y="470" text-anchor="middle" class="t-s" font-size="18">External fallback</text>

  <path d="M 960 324 L 1002 324 L 1002 370 L 1036 370" class="line-teal" marker-end="url(#arr-teal)"/>
  <path d="M 960 444 L 1002 444 L 1002 370 L 1036 370" class="line-dash" marker-end="url(#arr-muted)"/>

  <rect x="1048" y="324" width="194" height="92" class="box-amber"/>
  <text data-node-label="" x="1145" y="366" text-anchor="middle" class="t-h" font-size="23">Reflection</text>
  <text x="1145" y="396" text-anchor="middle" class="t-s" font-size="18">Context check</text>

  <line x1="1242" y1="370" x2="1282" y2="370" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="1294" y="324" width="152" height="92" class="box-green"/>
  <text data-node-label="" x="1370" y="366" text-anchor="middle" class="t-h" font-size="23" fill="#065F46">Answer</text>
  <text x="1370" y="396" text-anchor="middle" class="t-s" font-size="18" fill="#064E3B">+ [Cite:N]</text>
</svg>`;

// 05: Chunking & Dual Indexing (Minimalist orthogonal style)
const svg05 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 500" width="1500" height="500">
  ${COMMON_DEFS}
  <rect width="1500" height="500" rx="16" fill="#FFFFFF"/>

  <rect x="44" y="196" width="220" height="108" class="box"/>
  <text data-node-label="" x="154" y="246" text-anchor="middle" class="t-h" font-size="26">Documents</text>
  <text x="154" y="280" text-anchor="middle" class="t-s" font-size="20">Research corpus</text>

  <line x1="264" y1="250" x2="328" y2="250" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="340" y="196" width="234" height="108" class="box"/>
  <text data-node-label="" x="457" y="246" text-anchor="middle" class="t-h" font-size="26">Text Cleaning</text>
  <text x="457" y="280" text-anchor="middle" class="t-s" font-size="20">Sections &amp; meta</text>

  <line x1="574" y1="250" x2="638" y2="250" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="650" y="186" width="252" height="128" class="box-core"/>
  <text data-node-label="" x="776" y="242" text-anchor="middle" class="t-h" font-size="28">Chunking</text>
  <text x="776" y="280" text-anchor="middle" class="t-s" font-size="20">Window + Overlap</text>

  <!-- Orthogonal branch to Dual Encoders -->
  <path d="M 902 250 L 952 250 L 952 132 L 994 132" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 902 250 L 952 250 L 952 368 L 994 368" class="line-teal" marker-end="url(#arr-teal)"/>

  <rect x="1006" y="78" width="224" height="108" class="box-blue"/>
  <text data-node-label="" x="1118" y="128" text-anchor="middle" class="t-h" font-size="24">Embedding</text>
  <text x="1118" y="162" text-anchor="middle" class="t-s" font-size="19">Dense vectors</text>

  <line x1="1230" y1="132" x2="1272" y2="132" class="line-blue" marker-end="url(#arr-blue)"/>

  <rect x="1284" y="78" width="182" height="108" class="box-green"/>
  <text data-node-label="" x="1375" y="128" text-anchor="middle" class="t-h" font-size="23" fill="#065F46">Vector Index</text>
  <text x="1375" y="162" text-anchor="middle" class="t-s" font-size="18" fill="#064E3B">Semantic ANN</text>

  <rect x="1006" y="314" width="224" height="108" class="box-teal"/>
  <text data-node-label="" x="1118" y="364" text-anchor="middle" class="t-h" font-size="24">BM25 Indexer</text>
  <text x="1118" y="398" text-anchor="middle" class="t-s" font-size="19">Sparse tokens</text>

  <line x1="1230" y1="368" x2="1272" y2="368" class="line-teal" marker-end="url(#arr-teal)"/>

  <rect x="1284" y="314" width="182" height="108" class="box-green"/>
  <text data-node-label="" x="1375" y="364" text-anchor="middle" class="t-h" font-size="23" fill="#065F46">Keyword Index</text>
  <text x="1375" y="398" text-anchor="middle" class="t-s" font-size="18" fill="#064E3B">Inverted BM25</text>
</svg>`;

// 06: Hybrid Retrieval + RRF + Reranking (Minimalist orthogonal style)
const svg06 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 500" width="1500" height="500">
  ${COMMON_DEFS}
  <rect width="1500" height="500" rx="16" fill="#FFFFFF"/>

  <rect x="38" y="196" width="218" height="108" class="box"/>
  <text data-node-label="" x="147" y="246" text-anchor="middle" class="t-h" font-size="26">User Query</text>
  <text x="147" y="280" text-anchor="middle" class="t-s" font-size="20">Technical ask</text>

  <path d="M 256 250 L 306 250 L 306 132 L 350 132" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 256 250 L 306 250 L 306 368 L 350 368" class="line-teal" marker-end="url(#arr-teal)"/>

  <rect x="362" y="78" width="286" height="108" class="box-blue"/>
  <text data-node-label="" x="505" y="128" text-anchor="middle" class="t-h" font-size="25">Semantic Search</text>
  <text x="505" y="162" text-anchor="middle" class="t-s" font-size="20">Dense Top-K list</text>

  <rect x="362" y="314" width="286" height="108" class="box-teal"/>
  <text data-node-label="" x="505" y="364" text-anchor="middle" class="t-h" font-size="25">BM25 Search</text>
  <text x="505" y="398" text-anchor="middle" class="t-s" font-size="20">Exact term Top-K</text>

  <path d="M 648 132 L 696 132 L 696 250 L 736 250" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 648 368 L 696 368 L 696 250 L 736 250" class="line-teal" marker-end="url(#arr-teal)"/>

  <rect x="748" y="186" width="246" height="128" class="box-core"/>
  <text data-node-label="" x="871" y="242" text-anchor="middle" class="t-h" font-size="27">RRF Fusion</text>
  <text x="871" y="280" text-anchor="middle" class="t-s" font-size="20">1 / (k + rank), k=60</text>

  <line x1="994" y1="250" x2="1044" y2="250" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="1056" y="196" width="204" height="108" class="box-amber"/>
  <text data-node-label="" x="1158" y="246" text-anchor="middle" class="t-h" font-size="25">Reranking</text>
  <text x="1158" y="280" text-anchor="middle" class="t-s" font-size="19">Cross-Encoder</text>

  <line x1="1260" y1="250" x2="1302" y2="250" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="1314" y="196" width="152" height="108" class="box-green"/>
  <text data-node-label="" x="1390" y="246" text-anchor="middle" class="t-h" font-size="24" fill="#065F46">Top-N</text>
  <text x="1390" y="280" text-anchor="middle" class="t-s" font-size="19" fill="#064E3B">Evidence</text>
</svg>`;

// 07: VeriScholar Agentic RAG — Lilian Weng 4-Pillar Anatomy (Memory, Planning, Tools, Action)
const svg07 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 560" width="1500" height="560">
  ${COMMON_DEFS}
  <rect width="1500" height="560" rx="16" fill="#FFFFFF"/>

  <!-- TOP: Memory + Short-term / Long-term -->
  <rect x="444" y="22" width="286" height="66" class="box"/>
  <text data-node-label="" x="587" y="64" text-anchor="middle" class="t-b" font-size="24">Short-term (Session)</text>

  <rect x="756" y="22" width="302" height="66" class="box"/>
  <text data-node-label="" x="907" y="64" text-anchor="middle" class="t-b" font-size="24">Long-term (Summary)</text>

  <path d="M 744 142 L 744 114 L 587 114 L 587 94" class="line-solid" marker-end="url(#arr-dark)"/>
  <path d="M 744 142 L 744 114 L 907 114 L 907 94" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="652" y="142" width="184" height="74" class="box"/>
  <text data-node-label="" x="744" y="188" text-anchor="middle" class="t-h" font-size="27">Memory</text>

  <!-- Dashed lines from Memory to Planning & Reflection -->
  <path d="M 836 179 L 976 179 L 976 280" class="line-dash" marker-end="url(#arr-muted)"/>
  <path d="M 976 179 L 1280 179 L 1280 212" class="line-dash" marker-end="url(#arr-muted)"/>

  <!-- CENTER: Agent (Rose Core) -->
  <rect x="652" y="290" width="184" height="84" class="box-core"/>
  <text data-node-label="" x="744" y="343" text-anchor="middle" class="t-h" font-size="31">Agent</text>

  <!-- Agent -> Memory, Tools, Planning, Action -->
  <line x1="744" y1="290" x2="744" y2="224" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="652" y1="332" x2="584" y2="332" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="836" y1="332" x2="884" y2="332" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="744" y1="374" x2="744" y2="444" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- BOTTOM: Action -->
  <rect x="652" y="454" width="184" height="76" class="box"/>
  <text data-node-label="" x="744" y="502" text-anchor="middle" class="t-h" font-size="27">Action</text>

  <!-- LEFT: Tools + VeriScholar Concrete Tool Branches -->
  <rect x="412" y="290" width="162" height="84" class="box"/>
  <text data-node-label="" x="493" y="342" text-anchor="middle" class="t-h" font-size="27">Tools</text>

  <!-- Dashed line from Tools to Action -->
  <path d="M 493 374 L 493 492 L 642 492" class="line-dash" marker-end="url(#arr-muted)"/>

  <!-- Orthogonal Spine for Tools -->
  <line x1="412" y1="332" x2="346" y2="332" class="line-solid"/>
  <line x1="346" y1="158" x2="346" y2="492" class="line-solid"/>
  <line x1="346" y1="158" x2="294" y2="158" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="346" y1="242" x2="294" y2="242" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="346" y1="332" x2="294" y2="332" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="346" y1="412" x2="294" y2="412" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="346" y1="492" x2="294" y2="492" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="40" y="126" width="244" height="64" class="box-teal"/>
  <text data-node-label="" x="162" y="167" text-anchor="middle" class="t-code" font-size="22">HybridSearch()</text>

  <rect x="40" y="210" width="244" height="64" class="box-blue"/>
  <text data-node-label="" x="162" y="251" text-anchor="middle" class="t-code" font-size="22">GraphSearch()</text>

  <rect x="40" y="300" width="244" height="64" class="box-blue"/>
  <text data-node-label="" x="162" y="341" text-anchor="middle" class="t-code" font-size="22">ArXivSearch()</text>

  <rect x="40" y="380" width="244" height="64" class="box-amber"/>
  <text data-node-label="" x="162" y="421" text-anchor="middle" class="t-code" font-size="22">LatexCompiler()</text>

  <rect x="92" y="460" width="192" height="64" class="box"/>
  <text data-node-label="" x="188" y="501" text-anchor="middle" class="t-b" font-size="24">...more</text>

  <!-- RIGHT: Planning + 4 Reasoning Capabilities -->
  <rect x="894" y="290" width="184" height="84" class="box"/>
  <text data-node-label="" x="986" y="342" text-anchor="middle" class="t-h" font-size="27">Planning</text>

  <!-- Orthogonal Spine for Planning -->
  <line x1="1078" y1="332" x2="1126" y2="332" class="line-solid"/>
  <line x1="1126" y1="252" x2="1126" y2="492" class="line-solid"/>
  <line x1="1126" y1="252" x2="1174" y2="252" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1126" y1="332" x2="1174" y2="332" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1126" y1="412" x2="1174" y2="412" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1126" y1="492" x2="1174" y2="492" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="1184" y="220" width="276" height="64" class="box"/>
  <text data-node-label="" x="1322" y="261" text-anchor="middle" class="t-b" font-size="24">Reflection</text>

  <rect x="1184" y="300" width="276" height="64" class="box"/>
  <text data-node-label="" x="1322" y="341" text-anchor="middle" class="t-b" font-size="24">Self-critics</text>

  <rect x="1184" y="380" width="276" height="64" class="box"/>
  <text data-node-label="" x="1322" y="421" text-anchor="middle" class="t-b" font-size="24">Chain of thoughts</text>

  <rect x="1184" y="460" width="276" height="64" class="box-amber"/>
  <text data-node-label="" x="1322" y="501" text-anchor="middle" class="t-b" font-size="24">Query Rewrite</text>
</svg>`;

// 08: Self-Reflection & Grounded Generation (Minimalist orthogonal style)
const svg08 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 500" width="1500" height="500">
  ${COMMON_DEFS}
  <rect width="1500" height="500" rx="16" fill="#FFFFFF"/>

  <rect x="44" y="114" width="256" height="112" class="box-teal"/>
  <text data-node-label="" x="172" y="166" text-anchor="middle" class="t-h" font-size="25">Retrieved Chunks</text>
  <text x="172" y="200" text-anchor="middle" class="t-s" font-size="20">Top-N evidence</text>

  <line x1="300" y1="170" x2="386" y2="170" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="398" y="106" width="286" height="128" class="box-core"/>
  <text data-node-label="" x="541" y="162" text-anchor="middle" class="t-h" font-size="26">Relevance Grader</text>
  <text x="541" y="200" text-anchor="middle" class="t-s" font-size="20">Self-Reflection Check</text>

  <!-- Relevant path -->
  <line x1="684" y1="170" x2="796" y2="170" class="line-teal" marker-end="url(#arr-teal)"/>
  <text x="740" y="152" text-anchor="middle" class="t-b" font-size="20" fill="#047857">Relevant</text>

  <rect x="808" y="114" width="268" height="112" class="box-blue"/>
  <text data-node-label="" x="942" y="166" text-anchor="middle" class="t-h" font-size="25">LLM Synthesis</text>
  <text x="942" y="200" text-anchor="middle" class="t-s" font-size="20">Context-locked draft</text>

  <line x1="1076" y1="170" x2="1152" y2="170" class="line-teal" marker-end="url(#arr-teal)"/>

  <rect x="1164" y="114" width="292" height="112" class="box-green"/>
  <text data-node-label="" x="1310" y="166" text-anchor="middle" class="t-h" font-size="25" fill="#065F46">Grounded Answer</text>
  <text x="1310" y="200" text-anchor="middle" class="t-s" font-size="20" fill="#064E3B">Bound with [Cite:N]</text>

  <!-- Corrective Retry Loop -->
  <line x1="541" y1="234" x2="541" y2="342" class="line-amber" marker-end="url(#arr-amber)"/>
  <text x="646" y="302" text-anchor="middle" class="t-b" font-size="20" fill="#B45309">Insufficient Context</text>

  <rect x="358" y="354" width="366" height="104" class="box-amber"/>
  <text data-node-label="" x="541" y="402" text-anchor="middle" class="t-code" font-size="22">QueryRewrite() / ArXivSearch()</text>
  <text x="541" y="436" text-anchor="middle" class="t-s" font-size="19">Corrective retrieval fallback</text>

  <path d="M 358 406 L 172 406 L 172 234" class="line-dash" marker-end="url(#arr-muted)"/>
  <text x="262" y="390" text-anchor="middle" class="t-s" font-size="19">Retry with new evidence</text>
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
