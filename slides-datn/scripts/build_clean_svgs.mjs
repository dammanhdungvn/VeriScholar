#!/usr/bin/env node
/**
 * Generates 6 pure, scientific, Google/OpenAI-docs-style SVG diagrams
 * with 100% causally exact sequential steps for 60fps Fiber-Optic Comet Animation:
 *   1. 02-naive-rag.svg         (Naive RAG — 2 separate parallel Query/Matches arrows)
 *   2. 03-advanced-rag.svg      (Advanced RAG — 2 parallel Semantic vs BM25 branches -> RRF -> Reranker)
 *   3. 04-corrective-rag.svg    (Corrective RAG / CRAG — 3-way Correct / Ambiguous / Incorrect gate)
 *   4. 05-graph-rag.svg         (GraphRAG — real mini Entity-Relation Graph + Community cluster)
 *   5. 06-agentic-rag.svg       (Agentic RAG — standard Flowchart Decision Diamond YES / NO)
 *   6. 07-react-pattern.svg     (ReAct Pattern — Thought -> Action -> Observation + 1 real retry)
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SVG_DIR = path.resolve(__dirname, "../assets/svg");
const INLINE_JS_PATH = path.resolve(__dirname, "arch_inline_data.js");
fs.mkdirSync(SVG_DIR, { recursive: true });

function makeDefs(p) {
  return `
  <defs>
    <style>
      .f-zone { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 700; fill: #1E293B; }
      .f-node { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 700; fill: #0F172A; }
      .f-sub  { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 600; fill: #475569; }
      .f-edge { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 700; fill: #1E293B; }
      .conn      { stroke: #94A3B8; stroke-width: 2.1; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-blue { stroke: #93C5FD; stroke-width: 2.1; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-purp { stroke: #C4B5FD; stroke-width: 2.1; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-teal { stroke: #5EEAD4; stroke-width: 2.1; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-amb  { stroke: #FCD34D; stroke-width: 2.1; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-red  { stroke: #FCA5A5; stroke-width: 2.1; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .flow-blue { stroke: #2563EB; stroke-width: 2.3; stroke-dasharray: 8 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.4s linear infinite; }
      .flow-purp { stroke: #7C3AED; stroke-width: 2.3; stroke-dasharray: 8 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.4s linear infinite; }
      .flow-teal { stroke: #0D9488; stroke-width: 2.3; stroke-dasharray: 8 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.4s linear infinite; }
      .flow-amb  { stroke: #D97706; stroke-width: 2.3; stroke-dasharray: 8 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.4s linear infinite; }
      .flow-red  { stroke: #DC2626; stroke-width: 2.3; stroke-dasharray: 8 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.4s linear infinite; }
      @keyframes edgeFlow { from { stroke-dashoffset: 22; } to { stroke-dashoffset: 0; } }
      .ic { stroke: #0F172A; stroke-width: 2; fill: none; stroke-linecap: round; stroke-linejoin: round; }
    </style>
    <filter id="cardShadow-${p}" x="-10%" y="-12%" width="120%" height="132%">
      <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0F172A" flood-opacity="0.07"/>
    </filter>
    <marker id="arr-b-${p}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#2563EB"/></marker>
    <marker id="arr-p-${p}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#7C3AED"/></marker>
    <marker id="arr-t-${p}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#0D9488"/></marker>
    <marker id="arr-a-${p}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#D97706"/></marker>
    <marker id="arr-r-${p}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#DC2626"/></marker>
  </defs>`;
}

const ICONS = {
  doc: `<rect x="4" y="2" width="16" height="20" rx="2" class="ic"/><line x1="8" y1="8" x2="16" y2="8" class="ic"/><line x1="8" y1="12" x2="16" y2="12" class="ic"/><line x1="8" y1="16" x2="12" y2="16" class="ic"/>`,
  scissors: `<circle cx="6" cy="6" r="3" class="ic"/><circle cx="6" cy="18" r="3" class="ic"/><line x1="20" y1="4" x2="8.12" y2="15.88" class="ic"/><line x1="14.47" y1="14.48" x2="20" y2="20" class="ic"/><line x1="8.12" y1="8.12" x2="12" y2="12" class="ic"/>`,
  binary: `<text x="12" y="10" text-anchor="middle" font-family="Inter, monospace" font-weight="800" font-size="10.5" fill="#0F172A">01</text><text x="12" y="20" text-anchor="middle" font-family="Inter, monospace" font-weight="800" font-size="10.5" fill="#0F172A">10</text>`,
  db: `<ellipse cx="12" cy="5" rx="8" ry="3" class="ic"/><path d="M 4 5 V 19 C 4 20.66 7.58 22 12 22 C 16.42 22 20 20.66 20 19 V 5" class="ic"/><path d="M 4 12 C 4 13.66 7.58 15 12 15 C 16.42 15 20 13.66 20 12" class="ic"/>`,
  user: `<circle cx="12" cy="8" r="4" class="ic"/><path d="M 4 20 C 4 16.2 7.6 14 12 14 C 16.4 14 20 16.2 20 20" class="ic"/>`,
  search: `<circle cx="10.5" cy="10.5" r="6.5" class="ic"/><line x1="15.5" y1="15.5" x2="21" y2="21" class="ic"/>`,
  rank: `<line x1="10" y1="6" x2="20" y2="6" class="ic"/><line x1="10" y1="12" x2="20" y2="12" class="ic"/><line x1="10" y1="18" x2="20" y2="18" class="ic"/><text x="5" y="9" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="9" fill="#0F172A">1</text><text x="5" y="15" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="9" fill="#0F172A">2</text><text x="5" y="21" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="9" fill="#0F172A">3</text>`,
  spark: `<path d="M 12 2 L 14.5 9.5 L 22 12 L 14.5 14.5 L 12 22 L 9.5 14.5 L 2 12 L 9.5 9.5 Z" class="ic"/>`,
  quotes: `<path d="M 4 11 H 9 V 17 H 4 Z M 9 11 C 9 7 6.5 5 4 5" class="ic"/><path d="M 14 11 H 19 V 17 H 14 Z M 19 11 C 19 7 16.5 5 14 5" class="ic"/>`,
  graph: `<circle cx="6" cy="12" r="2.8" class="ic"/><circle cx="18" cy="6" r="2.8" class="ic"/><circle cx="18" cy="18" r="2.8" class="ic"/><line x1="8.6" y1="10.7" x2="15.4" y2="7.3" class="ic"/><line x1="8.6" y1="13.3" x2="15.4" y2="16.7" class="ic"/>`,
  eye: `<path d="M 2 12 C 4.5 7 8 5 12 5 C 16 5 19.5 7 22 12 C 19.5 17 16 19 12 19 C 8 19 4.5 17 2 12 Z" class="ic"/><circle cx="12" cy="12" r="3" class="ic"/>`,
  wrench: `<path d="M 14.7 6.3 A 4.5 4.5 0 0 0 9.6 12.6 L 4 18.2 L 5.8 20 L 11.4 14.4 A 4.5 4.5 0 0 0 17.7 9.3 L 15.2 11.8 L 12.2 8.8 Z" class="ic"/>`,
  refresh: `<path d="M 20 11 A 8 8 0 0 0 6.3 5.3 L 4 8" class="ic"/><path d="M 4 4 V 8 H 8" class="ic"/><path d="M 4 13 A 8 8 0 0 0 17.7 18.7 L 20 16" class="ic"/><path d="M 20 20 V 16 H 16" class="ic"/>`,
  chat: `<path d="M 4 5 H 20 V 16 H 9 L 4 20 Z" class="ic"/>`,
  layers: `<polygon points="12,3 21,8 12,13 3,8" class="ic"/><path d="M 3 13 L 12 18 L 21 13" class="ic"/>`,
  brain: `<path d="M 9.5 4 A 3.5 3.5 0 0 0 6 7.5 A 3 3 0 0 0 4.5 13 A 3.5 3.5 0 0 0 8 19 H 11 V 4 Z" class="ic"/><path d="M 14.5 4 A 3.5 3.5 0 0 1 18 7.5 A 3 3 0 0 1 19.5 13 A 3.5 3.5 0 0 1 16 19 H 13 V 4 Z" class="ic"/>`,
  check: `<circle cx="12" cy="12" r="9" class="ic"/><polyline points="8,12.5 11,15.5 16.5,9.5" class="ic"/>`,
  filter: `<polygon points="3,4 21,4 14,12.5 14,19 10,21 10,12.5" class="ic"/>`,
  globe: `<circle cx="12" cy="12" r="9" class="ic"/><ellipse cx="12" cy="12" rx="4" ry="9" class="ic"/><line x1="3" y1="12" x2="21" y2="12" class="ic"/>`,
  gauge: `<path d="M 4 16 A 8 8 0 1 1 20 16" class="ic"/><line x1="12" y1="16" x2="16.5" y2="10.5" class="ic"/><circle cx="12" cy="16" r="1.5" class="ic"/>`,
};

function zone(x, y, w, h, fill, stroke, iconKey, label, phaseSteps = "", badge = "", badgeBg = "#0F294A") {
  const phaseAttr = phaseSteps ? ` class="arch-zone" data-phase-steps="${phaseSteps}"` : "";
  const bw = badge ? Math.max(82, badge.length * 7.8 + 20) : 0;
  const badgeSvg = badge
    ? `<rect x="${x + w - bw - 16}" y="${y + 13}" width="${bw}" height="24" rx="12" fill="${badgeBg}"/>
       <text x="${x + w - bw / 2 - 16}" y="${y + 29}" text-anchor="middle" font-family="Inter, sans-serif" font-weight="800" font-size="11.2" letter-spacing="0.4" fill="#FFFFFF">${badge}</text>`
    : "";
  return `
  <g${phaseAttr}>
    <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
    <g transform="translate(${x + 18}, ${y + 15}) scale(0.95)">${ICONS[iconKey]}</g>
    <text x="${x + 50}" y="${y + 33}" class="f-zone" font-size="19.5">${label}</text>
    ${badgeSvg}
  </g>`;
}

function makeHelpers(p) {
  function node(x, y, w, h, stroke, iconKey, line1, line2 = "", badge = "", steps = "") {
    const cy = y + h / 2;
    const iconX = x + 14;
    const iconY = cy - 12;
    const textX = x + 44 + (w - 52) / 2;
    const f1 = w < 215 ? 16.8 : 18.2;
    const f2 = w < 215 ? 14.0 : 15.2;
    const badgeSvg = badge
      ? `<rect x="${x + w - badge.length * 8.0 - 20}" y="${y - 11}" width="${badge.length * 8.0 + 14}" height="21" rx="10.5" fill="#0F172A"/>
         <text x="${x + w - (badge.length * 8.0 + 14) / 2 - 6}" y="${y + 3.5}" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="11" fill="#FFFFFF">${badge}</text>`
      : "";
    const textSvg = line2
      ? `<text x="${textX}" y="${cy - 5}" text-anchor="middle" class="f-node" font-size="${f1}">${line1}</text>
         <text x="${textX}" y="${cy + 17}" text-anchor="middle" class="f-sub" font-size="${f2}">${line2}</text>`
      : `<text x="${textX}" y="${cy + 6}" text-anchor="middle" class="f-node" font-size="${f1}">${line1}</text>`;
    return `
  <g class="arch-node" data-steps="${steps}">
    <rect class="node-card" x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="#FFFFFF" stroke="${stroke}" stroke-width="2" filter="url(#cardShadow-${p})"/>
    <g transform="translate(${iconX}, ${iconY})">${ICONS[iconKey]}</g>
    ${textSvg}
    ${badgeSvg}
  </g>`;
  }

  function diamond(cx, cy, rx, ry, stroke, line1, line2 = "", steps = "", badge = "") {
    const pts = `${cx},${cy - ry} ${cx + rx},${cy} ${cx},${cy + ry} ${cx - rx},${cy}`;
    const bw = badge ? badge.length * 8.0 + 14 : 0;
    const badgeSvg = badge
      ? `<rect x="${cx - bw / 2}" y="${cy - ry - 15}" width="${bw}" height="21" rx="10.5" fill="#0F172A"/>
         <text x="${cx}" y="${cy - ry - 0.5}" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="11" fill="#FFFFFF">${badge}</text>`
      : "";
    return `
  <g class="arch-node" data-steps="${steps}">
    <polygon class="node-card" points="${pts}" fill="#FFFFFF" stroke="${stroke}" stroke-width="2.2" stroke-linejoin="round" filter="url(#cardShadow-${p})"/>
    <text x="${cx}" y="${cy - 4}" text-anchor="middle" class="f-node" font-size="17">${line1}</text>
    ${line2 ? `<text x="${cx}" y="${cy + 17}" text-anchor="middle" class="f-sub" font-size="14">${line2}</text>` : ""}
    ${badgeSvg}
  </g>`;
  }

  function flowEdge(d, colorKey = "blue", bothEnds = false, steps = "", reverseSteps = "") {
    const baseCls = { blue: "conn-blue", purp: "conn-purp", teal: "conn-teal", amb: "conn-amb", red: "conn-red" }[colorKey];
    const flowCls = { blue: "flow-blue", purp: "flow-purp", teal: "flow-teal", amb: "flow-amb", red: "flow-red" }[colorKey];
    const arrId = { blue: `arr-b-${p}`, purp: `arr-p-${p}`, teal: `arr-t-${p}`, amb: `arr-a-${p}`, red: `arr-r-${p}` }[colorKey];
    const startAttr = bothEnds ? ` marker-start="url(#${arrId})"` : "";
    const revAttr = reverseSteps ? ` data-reverse-steps="${reverseSteps}"` : "";
    return `
  <g class="arch-edge" data-steps="${steps}"${revAttr}>
    <path d="${d}" class="${baseCls}"/>
    <path d="${d}" class="${flowCls}"${startAttr} marker-end="url(#${arrId})"/>
  </g>`;
  }

  function edgeLabel(x, y, text, bg = "#FFFFFF", color = "#1E293B") {
    const w = Math.max(46, text.length * 8.7 + 16);
    return `
  <rect x="${x - w / 2}" y="${y - 13}" width="${w}" height="25" rx="6" fill="${bg}"/>
  <text x="${x}" y="${y + 5}" text-anchor="middle" class="f-edge" font-size="15" fill="${color}">${text}</text>`;
  }

  return { node, diamond, flowEdge, edgeLabel };
}

// ============================================================================
// 1. NAIVE RAG ARCHITECTURE (13 strict causal steps — 2 SEPARATE parallel Query/Matches arrows!)
// ============================================================================
const nH = makeHelpers("naive");
const svgNaive = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 620" width="1320" height="620" class="arch-svg" data-arch="naive" data-total-steps="13">
  ${makeDefs("naive")}
  <rect width="1320" height="620" rx="16" fill="#FFFFFF"/>

  ${zone(26, 16, 946, 200, "#EBF5FF", "#60A5FA", "refresh", "Indexing Phase — Offline Document Indexing", "1,2,3,4", "BASELINE", "#0F294A")}
  ${nH.node(50, 84, 224, 92, "#60A5FA", "doc", "Source Documents", "Raw PDF Files", "", "1")}
  ${nH.node(354, 84, 232, 92, "#60A5FA", "scissors", "Chunking", "Text Chunks", "", "2")}
  ${nH.node(672, 84, 276, 92, "#60A5FA", "binary", "Embedding Model", "Text → Dense Vector", "", "3")}

  ${nH.flowEdge("M 274 130 H 350", "blue", false, "1")}
  ${nH.edgeLabel(312, 108, "Text", "#EBF5FF")}
  ${nH.flowEdge("M 586 130 H 668", "blue", false, "2")}
  ${nH.edgeLabel(627, 108, "Chunks", "#EBF5FF")}

  ${nH.node(1044, 198, 250, 114, "#34D399", "db", "Vector Store", "Dense Index", "", "4,8")}

  ${nH.flowEdge("M 948 130 H 1004 Q 1014 130 1014 140 V 216 Q 1014 226 1024 226 H 1040", "teal", false, "3")}
  ${nH.edgeLabel(1014, 174, "Vectors", "#FFFFFF")}

  ${zone(26, 266, 946, 336, "#F3EEFF", "#A78BFA", "chat", "Query Phase — Retrieval &amp; Generation", "5,6,7,8,9,10,11,12,13")}
  ${nH.node(54, 334, 184, 92, "#A78BFA", "user", "User Query", "Input Question", "", "5,13")}
  ${nH.node(330, 334, 240, 92, "#A78BFA", "binary", "Query Embedding", "Dense Vector", "", "6")}
  ${nH.node(668, 334, 278, 92, "#A78BFA", "search", "Similarity Search", "Top-K Retrieval", "", "7,9")}

  ${nH.flowEdge("M 238 380 H 326", "purp", false, "5")}
  ${nH.edgeLabel(282, 358, "Query", "#F3EEFF")}
  ${nH.flowEdge("M 570 380 H 664", "purp", false, "6")}
  ${nH.edgeLabel(617, 358, "Vector", "#F3EEFF")}

  <!-- 2 SEPARATE ONE-WAY PARALLEL ARROWS (Inspired by X Card 01!) -->
  <!-- Arrow 1 (Step 7): Query Vector UP & RIGHT into Vector Store -->
  ${nH.flowEdge("M 776 334 V 242 Q 776 232 786 232 H 988 Q 998 232 998 242 V 252 Q 998 262 1008 262 H 1040", "blue", false, "7")}
  ${nH.edgeLabel(888, 232, "query vector", "#FFFFFF")}

  <!-- Arrow 2 (Step 8): Top-K Matches LEFT & DOWN back into Similarity Search -->
  ${nH.flowEdge("M 1044 292 H 848 Q 838 292 838 302 V 330", "teal", false, "8")}
  ${nH.edgeLabel(938, 292, "top-k matches", "#FFFFFF")}

  <!-- Dashed Original Query bypass cleanly into Augmented Prompt -->
  <g class="arch-edge" data-steps="9">
    <path d="M 282 380 V 452 H 362 V 586 H 807 V 572" class="conn-purp" stroke-dasharray="5 5" marker-end="url(#arr-p-naive)"/>
  </g>
  ${nH.edgeLabel(564, 586, "original query", "#F3EEFF")}

  ${nH.node(668, 476, 278, 92, "#A78BFA", "doc", "Augmented Prompt", "Query + Top-K Chunks", "", "10")}
  ${nH.node(392, 476, 214, 92, "#A78BFA", "brain", "LLM", "Answer Generation", "", "11")}
  ${nH.node(144, 476, 188, 92, "#34D399", "quotes", "Final Answer", "Grounded Response", "", "12")}

  ${nH.flowEdge("M 807 426 V 472", "purp", false, "9")}
  ${nH.edgeLabel(882, 450, "Top-K chunks", "#F3EEFF")}
  ${nH.flowEdge("M 668 522 H 610", "purp", false, "10")}
  ${nH.flowEdge("M 392 522 H 336", "teal", false, "11")}
  ${nH.flowEdge("M 144 522 H 102 Q 92 522 92 512 V 430", "teal", false, "12")}
</svg>`;

// ============================================================================
// 2. ADVANCED RAG ARCHITECTURE (9 strict causal steps — 2 PARALLEL BRANCHES: Semantic vs BM25!)
// ============================================================================
const aH = makeHelpers("advanced");
const svgAdvanced = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 620" width="1320" height="620" class="arch-svg" data-arch="advanced" data-total-steps="9">
  ${makeDefs("advanced")}
  <rect width="1320" height="620" rx="16" fill="#FFFFFF"/>

  <!-- Outer clean container -->
  ${zone(26, 16, 1268, 588, "#F8FAFC", "#CBD5E1", "layers", "Advanced RAG — Hybrid Retrieval, Rank Fusion &amp; Reranking", "", "EXTENDS NAIVE RAG", "#1D4ED8")}

  <!-- Left: User Query -->
  ${aH.node(54, 224, 172, 96, "#7C3AED", "user", "User Query", "Input Question", "", "1,9")}

  <!-- TOP PARALLEL BRANCH: SEMANTIC SEARCH (BLUE) -->
  <rect x="278" y="76" width="496" height="174" rx="14" fill="#EBF5FF" stroke="#60A5FA" stroke-width="1.8"/>
  <text x="300" y="106" class="f-zone" font-size="16.5" fill="#1D4ED8">SEMANTIC SEARCH (DENSE)</text>
  ${aH.node(296, 128, 212, 92, "#2563EB", "binary", "Query Embedding", "Dense Vector", "", "2")}
  ${aH.node(550, 128, 204, 92, "#2563EB", "db", "Vector Store", "Dense Index", "", "3")}

  <!-- BOTTOM PARALLEL BRANCH: KEYWORD SEARCH (TEAL) -->
  <rect x="278" y="294" width="496" height="174" rx="14" fill="#ECFDF5" stroke="#34D399" stroke-width="1.8"/>
  <text x="300" y="324" class="f-zone" font-size="16.5" fill="#047857">KEYWORD SEARCH (SPARSE)</text>
  ${aH.node(296, 346, 212, 92, "#0D9488", "search", "BM25 Search", "Lexical Match", "+ ADDED", "2")}
  ${aH.node(550, 346, 204, 92, "#0D9488", "layers", "Inverted Index", "Lexical Index", "+ ADDED", "3")}

  <!-- Split User Query into BOTH parallel branches (Step 1) -->
  ${aH.flowEdge("M 226 256 H 254 V 174 H 292", "blue", false, "1")}
  ${aH.flowEdge("M 226 288 H 254 V 392 H 292", "teal", false, "1")}

  <!-- Inside each branch (Step 2) -->
  ${aH.flowEdge("M 508 174 H 546", "blue", false, "2")}
  ${aH.flowEdge("M 508 392 H 546", "teal", false, "2")}

  <!-- CONVERGENCE: RRF Fusion -> Reranker (Right Column Top/Mid) -->
  ${aH.node(826, 152, 198, 92, "#7C3AED", "layers", "RRF Fusion", "Rank Fusion (k=60)", "+ ADDED", "4")}
  ${aH.node(1048, 152, 232, 92, "#7C3AED", "rank", "Reranker", "Cross-Encoder", "+ ADDED", "5")}

  <!-- Both branches converge into RRF Fusion (Step 3) -->
  ${aH.flowEdge("M 754 174 H 822", "blue", false, "3")}
  ${aH.flowEdge("M 754 392 H 792 V 214 H 822", "teal", false, "3")}
  ${aH.flowEdge("M 1024 198 H 1044", "purp", false, "4")}

  <!-- Bottom Generation Row -->
  ${aH.node(1048, 346, 232, 92, "#A78BFA", "doc", "Augmented Prompt", "Query + Top-K Chunks", "", "6")}
  ${aH.node(826, 346, 198, 92, "#A78BFA", "brain", "LLM", "Answer Generation", "", "7")}
  ${aH.node(826, 480, 224, 82, "#34D399", "quotes", "Final Answer", "Grounded Response", "", "8")}

  <!-- Reranker -> Augmented Prompt -> LLM -> Final Answer -> User Query -->
  ${aH.flowEdge("M 1164 244 V 342", "purp", false, "5")}
  ${aH.edgeLabel(1216, 294, "Top-K", "#F8FAFC")}
  ${aH.flowEdge("M 1048 392 H 1028", "purp", false, "6")}
  ${aH.flowEdge("M 925 438 V 476", "teal", false, "7")}

  <!-- Dashed Original Query bypass cleanly along left/bottom outer corridor -->
  <g class="arch-edge" data-steps="5">
    <path d="M 54 272 H 38 V 586 H 1164 V 442" class="conn-purp" stroke-dasharray="5 5" marker-end="url(#arr-p-advanced)"/>
  </g>
  ${aH.edgeLabel(680, 586, "original query", "#F8FAFC")}

  <!-- Return Final Answer cleanly back to User Query (Step 8) -->
  ${aH.flowEdge("M 826 521 H 150 Q 140 521 140 511 V 324", "teal", false, "8")}
  ${aH.edgeLabel(460, 521, "Return Final Answer", "#F8FAFC")}
</svg>`;

// ============================================================================
// 3. CORRECTIVE RAG (CRAG) ARCHITECTURE (8 strict causal steps)
// ============================================================================
const cH = makeHelpers("crag");
const svgCrag = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 620" width="1320" height="620" class="arch-svg" data-arch="crag" data-total-steps="8">
  ${makeDefs("crag")}
  <rect width="1320" height="620" rx="16" fill="#FFFFFF"/>

  ${zone(26, 16, 1268, 588, "#F8FAFC", "#CBD5E1", "gauge", "Corrective RAG (CRAG) — Relevance Evaluation &amp; Context Correction", "", "EXTENDS RAG PIPELINE", "#1D4ED8")}

  <!-- Left Retrieval Chain -->
  ${cH.node(48, 260, 164, 92, "#7C3AED", "user", "User Query", "Input Question", "", "1")}
  ${cH.node(248, 260, 178, 92, "#60A5FA", "search", "Retriever", "Top-K Chunks", "", "2")}

  <!-- Center-Left Decision Diamond: Retrieval Evaluator -->
  ${cH.diamond(546, 306, 94, 72, "#2563EB", "Retrieval", "Evaluator", "3", "+ ADDED")}

  ${cH.flowEdge("M 212 306 H 244", "purp", false, "1")}
  ${cH.flowEdge("M 426 306 H 448", "blue", false, "2")}

  <!-- 3 COLOR-CODED CORRECTION BRANCHES (Green / Amber / Red) -->
  <rect x="726" y="54" width="212" height="21" rx="10.5" fill="#0F172A"/>
  <text x="832" y="68.5" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="11" fill="#FFFFFF">+ ADDED · 3-WAY CORRECTION</text>
  <!-- Branch 1: CORRECT (Green) -->
  <rect x="698" y="84" width="268" height="128" rx="14" fill="#ECFDF5" stroke="#34D399" stroke-width="1.8"/>
  <rect x="716" y="96" width="110" height="24" rx="12" fill="#10B981"/>
  <text x="771" y="113" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="12.5" fill="#FFFFFF">✓ CORRECT</text>
  ${cH.node(714, 128, 236, 72, "#10B981", "filter", "Refine Context", "Keep Relevant Facts", "", "4")}

  <!-- Branch 2: AMBIGUOUS (Amber) -->
  <rect x="698" y="242" width="268" height="128" rx="14" fill="#FFFBEB" stroke="#F59E0B" stroke-width="1.8"/>
  <rect x="716" y="254" width="126" height="24" rx="12" fill="#D97706"/>
  <text x="779" y="271" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="12.5" fill="#FFFFFF">⚠ AMBIGUOUS</text>
  ${cH.node(714, 286, 236, 72, "#D97706", "search", "Refine + Web Search", "Supplement Context", "", "4")}

  <!-- Branch 3: INCORRECT (Red) -->
  <rect x="698" y="400" width="268" height="128" rx="14" fill="#FEF2F2" stroke="#F87171" stroke-width="1.8"/>
  <rect x="716" y="412" width="122" height="24" rx="12" fill="#DC2626"/>
  <text x="777" y="429" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="12.5" fill="#FFFFFF">✕ INCORRECT</text>
  ${cH.node(714, 444, 236, 72, "#DC2626", "globe", "Discard &amp; Fallback", "External Web Search", "", "4")}

  <!-- Evaluator -> 3 Branches (Step 3) -->
  ${cH.flowEdge("M 640 306 H 668 V 164 H 710", "teal", false, "3")}
  ${cH.flowEdge("M 640 306 H 710", "amb", false, "3")}
  ${cH.flowEdge("M 640 306 H 668 V 480 H 710", "red", false, "3")}

  <!-- Right Column: Converge -> Augmented Prompt -> LLM -> Final Answer -->
  ${cH.node(1038, 128, 230, 88, "#7C3AED", "doc", "Augmented Prompt", "Query + Clean Context", "", "5")}
  ${cH.node(1038, 274, 230, 88, "#7C3AED", "brain", "LLM", "Answer Generation", "", "6")}
  ${cH.node(1038, 424, 230, 88, "#34D399", "check", "Final Answer", "Grounded Response", "", "7,8")}

  <!-- 3 Branches -> Augmented Prompt (Step 4) -->
  ${cH.flowEdge("M 950 164 H 1034", "teal", false, "4")}
  ${cH.flowEdge("M 950 322 H 996 V 172 H 1034", "amb", false, "4")}
  ${cH.flowEdge("M 950 480 H 1008 V 184 H 1034", "red", false, "4")}

  <!-- Augmented Prompt -> LLM -> Final Answer -->
  ${cH.flowEdge("M 1153 216 V 270", "purp", false, "5")}
  ${cH.flowEdge("M 1153 362 V 420", "teal", false, "6")}
</svg>`;

// ============================================================================
// 4. GRAPHRAG ARCHITECTURE (11 strict causal steps — REAL MINI KNOWLEDGE GRAPH VISUAL!)
// ============================================================================
const gH = makeHelpers("graph");
const svgGraph = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 620" width="1320" height="620" class="arch-svg" data-arch="graph" data-total-steps="11">
  ${makeDefs("graph")}
  <rect width="1320" height="620" rx="16" fill="#FFFFFF"/>

  ${zone(26, 16, 1268, 252, "#EBF5FF", "#60A5FA", "layers", "Indexing Phase — Knowledge Graph Construction", "1,2,3,4,5,7", "EXTENDS 2-PHASE RAG", "#047857")}
  ${gH.node(44, 114, 214, 92, "#60A5FA", "doc", "Source Documents", "Raw PDF Files", "", "1")}
  ${gH.node(284, 114, 214, 92, "#60A5FA", "spark", "Entity Extraction", "Entities &amp; Relations", "+ ADDED", "2")}

  <!-- REAL MINI KNOWLEDGE GRAPH BOX (Inspired by X Card 06!) -->
  <rect x="534" y="62" width="460" height="190" rx="14" fill="#ECFDF5" stroke="#34D399" stroke-width="1.8"/>
  <text x="554" y="88" class="f-zone" font-size="16.5" fill="#065F46">Knowledge Graph (Entities, Relations &amp; Clusters)</text>
  <rect x="916" y="51" width="70" height="21" rx="10.5" fill="#0F172A"/>
  <text x="951" y="65.5" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="11" fill="#FFFFFF">+ ADDED</text>

  <!-- Community dashed cluster boundary -->
  <rect x="552" y="98" width="328" height="142" rx="16" fill="#D1FAE5" fill-opacity="0.35" stroke="#10B981" stroke-width="1.5" stroke-dasharray="6 5"/>
  <text x="566" y="230" font-family="Inter, sans-serif" font-weight="700" font-size="12.5" fill="#047857">Community Cluster</text>

  <!-- Dimmed unrelated node for visual contrast -->
  <circle cx="944" cy="134" r="20" fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1.6"/>
  <text x="944" y="138" text-anchor="middle" font-family="Inter, sans-serif" font-weight="600" font-size="11" fill="#94A3B8">Other</text>
  <line x1="846" y1="138" x2="924" y2="135" stroke="#CBD5E1" stroke-width="1.5"/>

  <!-- 3 Highlighted Entity Circles inside Community -->
  <g class="arch-node" data-steps="3">
    <circle class="node-card" cx="614" cy="144" r="34" fill="#FFFFFF" stroke="#10B981" stroke-width="2.2" filter="url(#cardShadow-graph)"/>
    <text x="614" y="141" text-anchor="middle" class="f-node" font-size="12.8">Entity A</text>
    <text x="614" y="156" text-anchor="middle" class="f-sub" font-size="11">Paper</text>
  </g>
  <g class="arch-node" data-steps="3,4">
    <circle class="node-card" cx="748" cy="134" r="34" fill="#FFFFFF" stroke="#10B981" stroke-width="2.2" filter="url(#cardShadow-graph)"/>
    <text x="748" y="131" text-anchor="middle" class="f-node" font-size="12.8">Entity B</text>
    <text x="748" y="146" text-anchor="middle" class="f-sub" font-size="11">Method</text>
  </g>
  <g class="arch-node" data-steps="4">
    <circle class="node-card" cx="818" cy="204" r="32" fill="#FFFFFF" stroke="#10B981" stroke-width="2.2" filter="url(#cardShadow-graph)"/>
    <text x="818" y="201" text-anchor="middle" class="f-node" font-size="12.2">Entity C</text>
    <text x="818" y="215" text-anchor="middle" class="f-sub" font-size="10.8">Metric</text>
  </g>

  <!-- Labeled relation arrows inside mini graph -->
  ${gH.flowEdge("M 648 142 L 712 136", "teal", false, "3")}
  <text x="680" y="127" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="12.2" fill="#065F46">uses</text>
  ${gH.flowEdge("M 773 157 L 795 178", "teal", false, "3")}
  <text x="814" y="160" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="12.2" fill="#065F46">eval_on</text>
  <path d="M 643 164 L 785 201" class="conn-teal" stroke-dasharray="4 4"/>
  <text x="698" y="198" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="11.8" fill="#047857">reports</text>

  <!-- Right of KG: Community Summaries -->
  ${gH.node(1046, 114, 224, 92, "#34D399", "doc", "Summaries", "Community Reports", "+ ADDED", "5,7")}

  ${gH.flowEdge("M 258 160 H 280", "blue", false, "1")}
  ${gH.flowEdge("M 498 160 H 530", "teal", false, "2")}
  ${gH.flowEdge("M 994 160 H 1042", "teal", false, "4")}

  <!-- Global Query Phase -->
  ${zone(26, 306, 1268, 298, "#F3EEFF", "#A78BFA", "chat", "Query Phase — Graph Retrieval &amp; Synthesis", "6,7,8,9,10,11")}
  ${gH.node(54, 384, 212, 92, "#A78BFA", "user", "User Query", "Input Question", "", "6,11")}
  ${gH.node(344, 384, 252, 92, "#7C3AED", "search", "Graph Retrieval", "Subgraph + Summaries", "+ ADDED", "8")}
  ${gH.node(684, 384, 244, 92, "#A78BFA", "brain", "LLM", "Answer Generation", "", "9")}
  ${gH.node(1018, 384, 244, 92, "#34D399", "quotes", "Final Answer", "Grounded Response", "", "10")}

  ${gH.flowEdge("M 266 430 H 340", "purp", false, "6")}
  ${gH.flowEdge("M 596 430 H 680", "purp", false, "8")}
  ${gH.flowEdge("M 928 430 H 1014", "teal", false, "9")}

  <!-- Step 7: Summaries feed Graph Retrieval cleanly -->
  ${gH.flowEdge("M 1158 206 V 286 H 470 V 380", "teal", false, "7")}
  ${gH.edgeLabel(820, 286, "Community Summaries &amp; Subgraphs", "#FFFFFF")}

  <!-- Step 10: Return Final Answer -->
  ${gH.flowEdge("M 1140 476 V 554 Q 1140 564 1130 564 H 170 Q 160 564 160 554 V 480", "teal", false, "10")}
  ${gH.edgeLabel(650, 564, "Return Final Answer", "#F3EEFF")}
</svg>`;

// ============================================================================
// 5. AGENTIC RAG & REACT LOOP ARCHITECTURE (11 strict causal steps — merged parent-child view!)
// ============================================================================
const agH = makeHelpers("agentic");
const svgAgentic = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 620" width="1320" height="620" class="arch-svg" data-arch="agentic" data-total-steps="11">
  ${makeDefs("agentic")}
  <rect width="1320" height="620" rx="16" fill="#FFFFFF"/>

  ${zone(26, 16, 1268, 588, "#F3EEFF", "#A78BFA", "refresh", "Agentic RAG — Autonomous Planning, ReAct Loop &amp; Evidence Verification", "", "ORCHESTRATES RAG TOOLS", "#6D28D9")}

  ${agH.node(44, 232, 170, 96, "#A78BFA", "user", "User Query", "Input Question", "", "1")}

  <!-- NESTED AI AGENT (REACT LOOP: Thought -> Action -> Observation) -->
  <rect x="250" y="76" width="294" height="376" rx="14" fill="#FAF5FF" stroke="#8B5CF6" stroke-width="1.8"/>
  <text x="268" y="106" class="f-zone" font-size="17" fill="#5B21B6">AI Agent (ReAct Loop)</text>
  <rect x="464" y="65" width="70" height="21" rx="10.5" fill="#0F172A"/>
  <text x="499" y="79.5" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="11" fill="#FFFFFF">+ ADDED</text>

  ${agH.node(286, 126, 242, 80, "#7C3AED", "brain", "1. Thought", "Plan &amp; Route Tool", "", "2,7")}
  ${agH.node(286, 238, 242, 80, "#2563EB", "wrench", "2. Action", "Select &amp; Invoke Tool", "", "3,8")}
  ${agH.node(286, 350, 242, 80, "#D97706", "eye", "3. Observation", "Inspect Feedback", "", "6")}

  <!-- User Query -> 1. Thought -->
  ${agH.flowEdge("M 214 280 H 234 V 158 H 282", "purp", false, "1")}
  <!-- 1. Thought -> 2. Action -->
  ${agH.flowEdge("M 407 206 V 234", "purp", false, "2,7")}
  <!-- 3. Observation -> 1. Thought (internal ReAct iteration) -->
  ${agH.flowEdge("M 286 390 H 266 V 182 H 282", "amb", false, "6")}

  <!-- RETRIEVAL & EXECUTION TOOLS -->
  <rect x="584" y="76" width="306" height="376" rx="14" fill="#EBF5FF" stroke="#60A5FA" stroke-width="1.8"/>
  <text x="604" y="106" class="f-zone" font-size="17" fill="#1E3A8A">Retrieval &amp; Execution Tools</text>
  ${agH.node(600, 128, 274, 86, "#60A5FA", "search", "Advanced RAG", "Vector · BM25 · Reranker", "", "4")}
  ${agH.node(600, 236, 274, 86, "#34D399", "graph", "GraphRAG", "Entity &amp; Global Lookup", "", "4")}
  ${agH.node(600, 344, 274, 86, "#F59E0B", "wrench", "Execution Tools", "Web Fallback · Sandbox", "+ ADDED", "9")}

  <!-- 2. Action -> 3 Tools -->
  ${agH.flowEdge("M 528 260 H 562 V 171 H 596", "blue", false, "3")}
  ${agH.flowEdge("M 528 279 H 596", "teal", false, "3")}
  ${agH.flowEdge("M 528 298 H 562 V 387 H 596", "amb", false, "8")}

  <!-- STANDARD FLOWCHART DECISION DIAMOND -->
  ${agH.diamond(1100, 280, 126, 76, "#D97706", "Evidence Evaluator", "Sufficient?", "5,10", "+ ADDED")}

  ${agH.node(980, 434, 240, 92, "#34D399", "check", "Final Answer", "Grounded Response", "", "11")}

  <!-- Tools -> Decision Diamond -->
  ${agH.flowEdge("M 874 171 H 930 V 262 H 970", "blue", false, "4")}
  ${agH.flowEdge("M 874 279 H 970", "teal", false, "4")}
  ${agH.flowEdge("M 874 387 H 930 V 298 H 970", "amb", false, "9")}

  <!-- YES -> Final Answer -->
  ${agH.flowEdge("M 1100 356 V 430", "teal", false, "10")}
  ${agH.edgeLabel(1150, 392, "YES", "#ECFDF5", "#047857")}

  <!-- NO -> Feedback Loop back into 3. Observation -->
  ${agH.flowEdge("M 1226 280 H 1264 Q 1272 280 1272 288 V 554 Q 1272 564 1262 564 H 417 Q 407 564 407 554 V 434", "amb", false, "5")}
  ${agH.edgeLabel(800, 564, "NO · Refine plan &amp; select another tool", "#FFFBEB", "#B45309")}
</svg>`;

// ============================================================================
// 6. REACT PATTERN (8 strict causal steps: 1 real retry loop + Goal Met!)
// ============================================================================
const rH = makeHelpers("react");
const svgReact = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 620" width="1320" height="620" class="arch-svg" data-arch="react" data-total-steps="8">
  ${makeDefs("react")}
  <rect width="1320" height="620" rx="16" fill="#FFFFFF"/>

  ${zone(26, 16, 1268, 588, "#FFFBEB", "#F59E0B", "refresh", "ReAct Pattern — Synergizing Reasoning and Acting", "", "INNER LOOP · AI AGENT", "#B45309")}

  ${rH.node(56, 236, 196, 100, "#60A5FA", "user", "User Query", "Input Question", "", "1")}

  ${rH.node(344, 108, 300, 106, "#7C3AED", "brain", "1. Thought (Reasoning)", "Analyze &amp; Plan Next Step", "", "2,5")}
  ${rH.node(760, 108, 300, 106, "#2563EB", "wrench", "2. Action (Tool Call)", "Select &amp; Invoke Tool", "", "3,6")}
  ${rH.node(552, 398, 316, 106, "#D97706", "eye", "3. Observation (Feedback)", "Inspect Tool Result", "", "4,7")}

  ${rH.node(1078, 398, 192, 106, "#34D399", "check", "Final Answer", "Grounded Response", "", "8")}

  ${rH.flowEdge("M 252 286 H 294 V 161 H 340", "blue", false, "1")}
  ${rH.flowEdge("M 644 161 H 756", "purp", false, "2,5")}
  ${rH.edgeLabel(700, 136, "Decide", "#FFFBEB")}

  ${rH.flowEdge("M 910 214 V 302 H 780 V 394", "blue", false, "3,6")}
  ${rH.edgeLabel(910, 302, "Execute", "#FFFBEB")}

  ${rH.flowEdge("M 552 451 H 494 V 218", "amb", false, "4")}
  ${rH.edgeLabel(494, 332, "Next Iteration", "#FFFBEB")}

  ${rH.flowEdge("M 868 451 H 1074", "teal", false, "7")}
  ${rH.edgeLabel(971, 428, "Goal Met", "#FFFBEB")}
</svg>`;

// ============================================================================
// 7. VERISCHOLAR OVERALL AI ARCHITECTURE (11 strict causal steps, 100% canonical
//    glossary aligned with Slides 5-10 — zero vendor/tech-stack names!)
// ============================================================================
const vH = makeHelpers("verischolar");
const svgVeriScholar = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 620" width="1320" height="620" class="arch-svg" data-arch="verischolar" data-total-steps="12">
  ${makeDefs("verischolar")}
  <rect width="1320" height="620" rx="16" fill="#FFFFFF"/>

  <!-- PHASE 1: INDEXING PHASE -->
  ${zone(26, 12, 1268, 164, "#EBF5FF", "#60A5FA", "refresh", "Indexing Phase — Unified Knowledge Construction", "1,2,3,4,7", "UNIFIED SYNTHESIS", "#0F294A")}
  ${vH.node(44, 70, 236, 88, "#60A5FA", "doc", "Source Documents", "Raw PDF Files", "", "1")}
  ${vH.node(350, 70, 246, 88, "#60A5FA", "scissors", "Parsing &amp; Chunking", "2-Col · 2D Bbox", "+ 2D BBOX", "2")}
  ${vH.node(678, 70, 252, 88, "#2563EB", "layers", "Multi-Index Builder", "Dense · Lexical · Entities", "", "3")}
  ${vH.node(1016, 70, 252, 88, "#10B981", "db", "Knowledge Store", "Vector · BM25 · Graph", "", "4,7")}

  ${vH.flowEdge("M 280 114 H 346", "blue", false, "1")}
  ${vH.edgeLabel(313, 94, "PDF", "#EBF5FF")}
  ${vH.flowEdge("M 596 114 H 674", "blue", false, "2")}
  ${vH.edgeLabel(635, 94, "Chunks", "#EBF5FF")}
  ${vH.flowEdge("M 930 114 H 1012", "teal", false, "3")}
  ${vH.edgeLabel(971, 94, "Index", "#EBF5FF")}

  <!-- PHASE 2: QUERY PHASE -->
  ${zone(26, 222, 1268, 386, "#F3EEFF", "#A78BFA", "brain", "Query Phase — Agentic RAG &amp; ReAct Orchestration", "5,6,7,8,9,10,11,12")}

  ${vH.node(46, 377, 186, 94, "#A78BFA", "user", "User Query", "Input Question", "", "5")}
  ${vH.node(268, 377, 230, 94, "#7C3AED", "brain", "ReAct", "Planner &amp; Tool Router", "", "6,9")}

  ${vH.flowEdge("M 232 424 H 264", "purp", false, "5")}

  <!-- 3 Specialized Retrieval & Execution Tools -->
  <rect x="542" y="272" width="298" height="274" rx="14" fill="#FFFFFF" stroke="#93C5FD" stroke-width="1.8"/>
  <text x="560" y="298" class="f-zone" font-size="15.5" fill="#1D4ED8">Retrieval &amp; Execution Tools</text>

  ${vH.node(558, 310, 266, 68, "#2563EB", "search", "Advanced RAG", "Vector · BM25 · Reranker", "", "7")}
  ${vH.node(558, 390, 266, 68, "#0D9488", "graph", "GraphRAG", "Entity &amp; Global Lookup", "", "7")}
  ${vH.node(558, 470, 266, 68, "#D97706", "wrench", "Execution Tools", "Web Fallback · Sandbox", "", "10")}

  <!-- ReAct -> 3 Tools -->
  ${vH.flowEdge("M 498 401 H 522 V 344 H 554", "blue", false, "6")}
  ${vH.flowEdge("M 498 424 H 554", "teal", false, "6")}
  ${vH.flowEdge("M 498 447 H 522 V 504 H 554", "amb", false, "9")}

  <!-- Store -> Tools Lookup -->
  ${vH.flowEdge("M 1142 158 V 199 H 691 V 268", "teal", false, "7")}
  ${vH.edgeLabel(918, 199, "Vector · BM25 · Knowledge Graph", "#FFFFFF", "#065F46")}

  <!-- CRAG Evaluator Diamond -->
  ${vH.diamond(962, 424, 94, 66, "#D97706", "CRAG Evaluator", "Sufficient?", "8,11")}

  <!-- Tools -> CRAG Diamond -->
  ${vH.flowEdge("M 824 344 H 848 V 407 H 866", "blue", false, "7")}
  ${vH.flowEdge("M 824 424 H 866", "teal", false, "7")}
  ${vH.flowEdge("M 824 504 H 848 V 441 H 866", "amb", false, "10")}

  <!-- YES -> Final Answer -->
  ${vH.node(1084, 371, 198, 106, "#10B981", "check", "Final Answer", "Grounded Response", "", "12")}
  ${vH.flowEdge("M 1056 424 H 1080", "teal", false, "11")}
  ${vH.edgeLabel(1068, 399, "YES", "#ECFDF5", "#047857")}

  <!-- NO -> Retry Loop back to ReAct -->
  ${vH.flowEdge("M 962 490 V 576 Q 962 586 952 586 H 393 Q 383 586 383 576 V 475", "amb", false, "8")}
  ${vH.edgeLabel(673, 586, "NO · Refine plan &amp; select another tool", "#FFFBEB", "#B45309")}
</svg>`;

const files = [
  ["02-naive-rag.svg", svgNaive],
  ["03-advanced-rag.svg", svgAdvanced],
  ["04-corrective-rag.svg", svgCrag],
  ["05-graph-rag.svg", svgGraph],
  ["06-agentic-rag.svg", svgAgentic],
  ["07-react-pattern.svg", svgReact],
  ["08-verischolar-architecture.svg", svgVeriScholar],
];

for (const [name, content] of files) {
  fs.writeFileSync(path.join(SVG_DIR, name), content, "utf8");
  console.log(`Built SVG: ${name}`);
}

const inlinePayload = `/* Auto-generated by slides-datn/scripts/build_clean_svgs.mjs — DO NOT EDIT MANUALLY */
(function () {
  window.ARCH_SVG_DATA = ${JSON.stringify({
    naive: svgNaive,
    advanced: svgAdvanced,
    crag: svgCrag,
    graph: svgGraph,
    agentic: svgAgentic,
    react: svgReact,
    verischolar: svgVeriScholar,
  })};
})();
`;
fs.writeFileSync(INLINE_JS_PATH, inlinePayload, "utf8");
console.log("Built offline inline SVG data: arch_inline_data.js (7 architectures)");
