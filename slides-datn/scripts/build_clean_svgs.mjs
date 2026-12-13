#!/usr/bin/env node
/**
 * Generates 5 pure, standard-theory Google/OpenAI-docs-style SVG diagrams:
 *   1. 02-naive-rag.svg         (Naive RAG Architecture)
 *   2. 03-advanced-rag.svg      (Advanced RAG Architecture)
 *   3. 04-graph-rag.svg         (GraphRAG Architecture)
 *   4. 05-agentic-rag.svg       (Agentic RAG Architecture)
 *   5. 06-react-pattern.svg     (ReAct Pattern: Thought -> Action -> Observation)
 *
 * Visual invariants:
 *   - Pure standard theory (NO project-specific LaTeX / PostgreSQL / 100-PDF leakage)
 *   - Edge-only CSS stroke-dashoffset flow overlays (NEVER crosses any box or text!)
 *   - Exact-fit inline edge label pills (no wide gaps)
 *   - Pure white canvas, soft pastel group zones, crisp 24x24 icons, rounded shadow cards
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SVG_DIR = path.resolve(__dirname, "../assets/svg");
fs.mkdirSync(SVG_DIR, { recursive: true });

const DEFS = `
  <defs>
    <style>
      .f-zone { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 600; fill: #1E293B; }
      .f-node { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 600; fill: #0F172A; }
      .f-sub  { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 500; fill: #64748B; }
      .f-edge { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-weight: 600; fill: #334155; }
      .conn      { stroke: #94A3B8; stroke-width: 2.2; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-blue { stroke: #93C5FD; stroke-width: 2.4; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-purp { stroke: #C4B5FD; stroke-width: 2.4; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-teal { stroke: #5EEAD4; stroke-width: 2.4; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .conn-amb  { stroke: #FCD34D; stroke-width: 2.4; fill: none; stroke-linecap: round; stroke-linejoin: round; }
      .flow-blue { stroke: #2563EB; stroke-width: 2.6; stroke-dasharray: 9 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.35s linear infinite; }
      .flow-purp { stroke: #7C3AED; stroke-width: 2.6; stroke-dasharray: 9 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.35s linear infinite; }
      .flow-teal { stroke: #0D9488; stroke-width: 2.6; stroke-dasharray: 9 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.35s linear infinite; }
      .flow-amb  { stroke: #D97706; stroke-width: 2.6; stroke-dasharray: 9 14; fill: none; stroke-linecap: round; stroke-linejoin: round; animation: edgeFlow 1.45s linear infinite; }
      @keyframes edgeFlow { from { stroke-dashoffset: 23; } to { stroke-dashoffset: 0; } }
      .ic { stroke: #0F172A; stroke-width: 2; fill: none; stroke-linecap: round; stroke-linejoin: round; }
    </style>
    <filter id="cardShadow" x="-8%" y="-10%" width="116%" height="128%">
      <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0F172A" flood-opacity="0.07"/>
    </filter>
    <marker id="arr-b" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#2563EB"/></marker>
    <marker id="arr-p" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#7C3AED"/></marker>
    <marker id="arr-t" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#0D9488"/></marker>
    <marker id="arr-a" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#D97706"/></marker>
  </defs>`;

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
  globe: `<circle cx="12" cy="12" r="9" class="ic"/><ellipse cx="12" cy="12" rx="4" ry="9" class="ic"/><line x1="3" y1="12" x2="21" y2="12" class="ic"/>`,
  layers: `<polygon points="12,3 21,8 12,13 3,8" class="ic"/><path d="M 3 13 L 12 18 L 21 13" class="ic"/>`,
  brain: `<path d="M 9.5 4 A 3.5 3.5 0 0 0 6 7.5 A 3 3 0 0 0 4.5 13 A 3.5 3.5 0 0 0 8 19 H 11 V 4 Z" class="ic"/><path d="M 14.5 4 A 3.5 3.5 0 0 1 18 7.5 A 3 3 0 0 1 19.5 13 A 3.5 3.5 0 0 1 16 19 H 13 V 4 Z" class="ic"/>`,
  check: `<circle cx="12" cy="12" r="9" class="ic"/><polyline points="8,12.5 11,15.5 16.5,9.5" class="ic"/>`,
};

function zone(x, y, w, h, fill, stroke, iconKey, label) {
  return `
  <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
  <g transform="translate(${x + 18}, ${y + 15}) scale(0.95)">${ICONS[iconKey]}</g>
  <text x="${x + 50}" y="${y + 33}" class="f-zone" font-size="20">${label}</text>`;
}

function node(x, y, w, h, stroke, iconKey, line1, line2 = "", badge = "") {
  const cy = y + h / 2;
  const iconX = x + 15;
  const iconY = cy - 12;
  const textX = x + 46 + (w - 56) / 2;
  const f1 = w < 205 ? 17.5 : 18.5;
  const f2 = w < 205 ? 14.5 : 15.5;
  const badgeSvg = badge
    ? `<rect x="${x + w - badge.length * 8.2 - 22}" y="${y - 12}" width="${badge.length * 8.2 + 16}" height="22" rx="11" fill="#0F172A"/>
       <text x="${x + w - (badge.length * 8.2 + 16) / 2 - 6}" y="${y + 3}" text-anchor="middle" font-family="Inter, sans-serif" font-weight="700" font-size="11.5" fill="#FFFFFF">${badge}</text>`
    : "";
  const textSvg = line2
    ? `<text x="${textX}" y="${cy - 5}" text-anchor="middle" class="f-node" font-size="${f1}">${line1}</text>
       <text x="${textX}" y="${cy + 18}" text-anchor="middle" class="f-sub" font-size="${f2}">${line2}</text>`
    : `<text x="${textX}" y="${cy + 6}" text-anchor="middle" class="f-node" font-size="${f1}">${line1}</text>`;
  return `
  <g filter="url(#cardShadow)">
    <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="#FFFFFF" stroke="${stroke}" stroke-width="2"/>
  </g>
  <g transform="translate(${iconX}, ${iconY})">${ICONS[iconKey]}</g>
  ${textSvg}
  ${badgeSvg}`;
}

/** Draw an edge with BOTH a soft solid base line AND a crisp animated flow overlay ONLY on this exact connector segment! */
function flowEdge(d, colorKey = "blue", bothEnds = false) {
  const baseCls = { blue: "conn-blue", purp: "conn-purp", teal: "conn-teal", amb: "conn-amb" }[colorKey];
  const flowCls = { blue: "flow-blue", purp: "flow-purp", teal: "flow-teal", amb: "flow-amb" }[colorKey];
  const arrId = { blue: "arr-b", purp: "arr-p", teal: "arr-t", amb: "arr-a" }[colorKey];
  const startAttr = bothEnds ? ` marker-start="url(#${arrId})"` : "";
  return `
  <path d="${d}" class="${baseCls}"/>
  <path d="${d}" class="${flowCls}"${startAttr} marker-end="url(#${arrId})"/>`;
}

function edgeLabel(x, y, text, bg = "#FFFFFF") {
  const w = Math.max(46, text.length * 8.6 + 16);
  return `
  <rect x="${x - w / 2}" y="${y - 12}" width="${w}" height="24" rx="6" fill="${bg}"/>
  <text x="${x}" y="${y + 5}" text-anchor="middle" class="f-edge" font-size="15">${text}</text>`;
}

// ============================================================================
// 1. NAIVE RAG ARCHITECTURE (Pure standard theory — matches reference image!)
// ============================================================================
const svgNaive = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 650" width="1320" height="650">
  ${DEFS}
  <rect width="1320" height="650" rx="16" fill="#FFFFFF"/>

  ${zone(26, 20, 946, 210, "#EBF5FF", "#60A5FA", "refresh", "Ingestion Pipeline (Offline Indexing)")}
  ${node(50, 92, 224, 96, "#60A5FA", "doc", "Documents", "Raw PDF / Text")}
  ${node(354, 92, 232, 96, "#60A5FA", "scissors", "Chunking", "Text Chunks")}
  ${node(672, 92, 276, 96, "#60A5FA", "binary", "Embedding Model", "Text → Numeric Vector")}

  ${flowEdge("M 274 140 H 350", "blue")}
  ${edgeLabel(312, 118, "Text", "#EBF5FF")}
  ${flowEdge("M 586 140 H 668", "blue")}
  ${edgeLabel(627, 118, "Chunks", "#EBF5FF")}

  <!-- Vector Store on right -->
  ${node(1046, 216, 248, 110, "#34D399", "db", "Vector Database", "Similarity Index")}

  ${flowEdge("M 948 140 H 1004 Q 1014 140 1014 150 V 248 Q 1014 258 1024 258 H 1042", "teal")}
  ${edgeLabel(1014, 196, "Vectors", "#FFFFFF")}

  <!-- Query Path -->
  ${zone(26, 276, 946, 350, "#F3EEFF", "#A78BFA", "chat", "Query Path (Retrieval &amp; Generation)")}
  ${node(54, 348, 184, 96, "#A78BFA", "user", "User", "Question")}
  ${node(330, 348, 240, 96, "#A78BFA", "binary", "Embed Question", "Query Vector")}
  ${node(668, 348, 278, 96, "#A78BFA", "search", "Retrieve Top-K", "Similarity Search")}

  ${flowEdge("M 238 396 H 326", "purp")}
  ${edgeLabel(282, 374, "Query", "#F3EEFF")}
  ${flowEdge("M 570 396 H 664", "purp")}
  ${edgeLabel(617, 374, "Vector", "#F3EEFF")}

  <!-- Bidirectional Retrieve <-> Vector Store (cleanly in white corridor y=254) -->
  ${flowEdge("M 807 344 V 264 Q 807 254 817 254 H 992 Q 1002 254 1002 264 V 286 Q 1002 296 1012 296 H 1042", "teal", true)}
  ${edgeLabel(902, 254, "Nearest neighbors", "#FFFFFF")}

  <!-- Subtle Query bypass to Prompt + Context (shows Query + Top-K Chunks faithfully!) -->
  <path d="M 282 396 V 468 H 362 V 612 H 807 V 598" class="conn-purp" stroke-dasharray="5 5" marker-end="url(#arr-p)"/>

  <!-- Bottom Generation Row -->
  ${node(668, 498, 278, 96, "#A78BFA", "doc", "Prompt + Context", "Query + Top-K Chunks")}
  ${node(392, 498, 214, 96, "#A78BFA", "brain", "LLM", "Synthesize Answer")}
  ${node(144, 498, 188, 96, "#34D399", "quotes", "Answer", "Grounded Reply")}

  ${flowEdge("M 807 444 V 494", "purp")}
  ${edgeLabel(882, 470, "Top-K matches", "#F3EEFF")}
  ${flowEdge("M 668 546 H 610", "purp")}
  ${flowEdge("M 392 546 H 336", "teal")}
  ${flowEdge("M 144 546 H 102 Q 92 546 92 536 V 448", "teal")}
</svg>`;

// ============================================================================
// 2. ADVANCED RAG ARCHITECTURE (Highlights exact additions over Naive RAG!)
// ============================================================================
const svgAdvanced = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 650" width="1320" height="650">
  ${DEFS}
  <rect width="1320" height="650" rx="16" fill="#FFFFFF"/>

  ${zone(26, 20, 946, 210, "#EBF5FF", "#60A5FA", "refresh", "Enhanced Ingestion (Dual Indexing)")}
  ${node(50, 92, 210, 96, "#60A5FA", "doc", "Documents", "Academic Text")}
  ${node(328, 92, 248, 96, "#2563EB", "scissors", "Chunking Overlap", "Preserve Context", "+ ADDED")}
  ${node(650, 92, 298, 96, "#2563EB", "binary", "Dual Encoder", "Dense Vector + BM25", "+ ADDED")}

  ${flowEdge("M 260 140 H 324", "blue")}
  ${flowEdge("M 576 140 H 646", "blue")}

  <!-- Hybrid Store on right -->
  ${node(1046, 216, 248, 110, "#34D399", "db", "Hybrid Store", "Vector + BM25 Index")}
  ${flowEdge("M 948 140 H 1006 Q 1016 140 1016 150 V 248 Q 1016 258 1026 258 H 1042", "teal")}
  ${edgeLabel(1018, 196, "Dual Index", "#FFFFFF")}

  <!-- Advanced Query Path (short header so arrow at x=365 drops into 100% open space!) -->
  ${zone(26, 276, 946, 350, "#F3EEFF", "#A78BFA", "chat", "Advanced Query Path")}
  ${node(50, 348, 150, 96, "#A78BFA", "user", "User", "Query")}
  ${node(252, 348, 216, 96, "#7C3AED", "search", "Hybrid Search", "Embed + Dense + BM25", "+ ADDED")}
  ${node(524, 348, 190, 96, "#7C3AED", "layers", "RRF Fusion", "Merge Ranks", "+ ADDED")}
  ${node(768, 348, 184, 96, "#7C3AED", "rank", "Reranker", "Cross-Encoder", "+ ADDED")}

  ${flowEdge("M 200 396 H 248", "purp")}
  ${flowEdge("M 468 396 H 520", "purp")}
  ${flowEdge("M 714 396 H 764", "purp")}

  <!-- Hybrid Search <-> Hybrid Store (cleanly in white corridor y=253!) -->
  ${flowEdge("M 360 344 V 263 Q 360 253 370 253 H 994 Q 1004 253 1004 263 V 286 Q 1004 296 1014 296 H 1042", "teal", true)}
  ${edgeLabel(682, 253, "Dense Semantic + Exact Keyword (BM25)", "#FFFFFF")}

  <!-- Bottom Generation Row -->
  ${node(726, 498, 226, 96, "#A78BFA", "doc", "Prompt + Context", "High-Precision Top-K")}
  ${node(460, 498, 204, 96, "#A78BFA", "brain", "LLM", "Generate Answer")}
  ${node(172, 498, 224, 96, "#34D399", "quotes", "Cited Answer", "Accurate &amp; Verified")}

  ${flowEdge("M 860 444 V 494", "purp")}
  ${edgeLabel(788, 470, "Top passages", "#F3EEFF")}
  ${flowEdge("M 726 546 H 668", "purp")}
  ${flowEdge("M 460 546 H 400", "teal")}
  ${flowEdge("M 172 546 H 130 Q 120 546 120 536 V 448", "teal")}
</svg>`;

// ============================================================================
// 3. GRAPHRAG ARCHITECTURE (Pure standard theory — Library-scale synthesis!)
// ============================================================================
const svgGraph = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 650" width="1320" height="650">
  ${DEFS}
  <rect width="1320" height="650" rx="16" fill="#FFFFFF"/>

  ${zone(26, 20, 1268, 246, "#EBF5FF", "#60A5FA", "layers", "Indexing Phase — Knowledge Graph Construction (Library Scale)")}
  ${node(46, 108, 228, 94, "#60A5FA", "doc", "Document Corpus", "Large Library")}
  ${node(314, 108, 232, 94, "#60A5FA", "spark", "Entity &amp; Relation", "Extraction")}

  <!-- Knowledge Graph Box (generous width for crisp icon-to-text spacing!) -->
  <rect x="584" y="74" width="690" height="166" rx="14" fill="#ECFDF5" stroke="#34D399" stroke-width="1.8"/>
  <text x="606" y="104" class="f-zone" font-size="18" fill="#065F46">Knowledge Graph (Entities &amp; Semantic Relations)</text>
  ${node(604, 124, 194, 92, "#34D399", "graph", "Entity Nodes", "Concepts")}
  ${node(832, 124, 204, 92, "#34D399", "layers", "Communities", "Louvain Clusters")}
  ${node(1070, 124, 186, 92, "#34D399", "doc", "Summaries", "Community Reports")}

  ${flowEdge("M 274 155 H 310", "blue")}
  ${flowEdge("M 546 155 H 600", "teal")}
  ${flowEdge("M 798 170 H 828", "teal")}
  ${flowEdge("M 1036 170 H 1066", "teal")}

  <!-- Global Query Phase (short header so arrow at x=470 drops into 100% open space!) -->
  ${zone(26, 306, 1268, 320, "#F3EEFF", "#A78BFA", "chat", "Query Phase — Global Reasoning")}
  ${node(54, 394, 212, 96, "#A78BFA", "user", "User", "Global Query")}
  ${node(344, 394, 252, 96, "#7C3AED", "search", "Graph Retrieval", "Subgraph + Summaries")}
  ${node(684, 394, 244, 96, "#A78BFA", "brain", "LLM Synthesis", "Map-Reduce Context")}
  ${node(1018, 394, 244, 96, "#34D399", "quotes", "Global Answer", "Holistic Synthesis")}

  ${flowEdge("M 266 442 H 340", "purp")}
  ${flowEdge("M 596 442 H 680", "purp")}
  ${flowEdge("M 928 442 H 1014", "teal")}

  <!-- Summaries feed Graph Retrieval (drops at x=470 well right of zone title!) -->
  ${flowEdge("M 1163 240 V 286 H 470 V 390", "teal")}
  ${edgeLabel(820, 286, "Community Summaries &amp; Subgraphs", "#FFFFFF")}

  <!-- Return synthesized answer cleanly back to User -->
  ${flowEdge("M 1140 490 V 574 Q 1140 584 1130 584 H 170 Q 160 584 160 574 V 494", "teal")}
  ${edgeLabel(650, 584, "Return Holistic Answer to User", "#F3EEFF")}
</svg>`;

// ============================================================================
// 4. AGENTIC RAG ARCHITECTURE (Pure standard theory — NO LaTeX leakage!)
// ============================================================================
const svgAgentic = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 650" width="1320" height="650">
  ${DEFS}
  <rect width="1320" height="650" rx="16" fill="#FFFFFF"/>

  ${zone(26, 20, 1268, 606, "#F3EEFF", "#A78BFA", "refresh", "Agentic RAG — Autonomous Reasoning, Tool Use &amp; Self-Correction")}

  <!-- Aligned center-Y = 293 across Task, Agent, Knowledge Graph, Observation! -->
  ${node(52, 243, 184, 100, "#A78BFA", "user", "Complex Task", "Multi-Step Goal")}
  ${node(296, 243, 238, 100, "#7C3AED", "brain", "AI Agent (LLM)", "Planning + Memory")}

  ${flowEdge("M 236 293 H 292", "purp")}

  <!-- Tool Suite Zone (Generic Standard Tools!) -->
  <rect x="602" y="84" width="328" height="392" rx="14" fill="#EBF5FF" stroke="#60A5FA" stroke-width="1.8"/>
  <text x="624" y="114" class="f-zone" font-size="18" fill="#1E3A8A">External &amp; Internal Tools</text>
  ${node(624, 138, 284, 90, "#60A5FA", "search", "Search Tools", "Vector · Keyword · Web")}
  ${node(624, 248, 284, 90, "#34D399", "graph", "Knowledge Graph", "Entity &amp; Global Lookup")}
  ${node(624, 358, 284, 90, "#F59E0B", "wrench", "Execution Tools", "Code / Sandbox / APIs")}

  <!-- Agent -> Tools (middle arrow is laser-straight y=293!) -->
  ${flowEdge("M 534 271 H 568 V 183 H 620", "blue")}
  ${flowEdge("M 534 293 H 620", "teal")}
  ${flowEdge("M 534 315 H 568 V 403 H 620", "amb")}

  <!-- Right: Observation & Output -->
  ${node(998, 243, 260, 100, "#F59E0B", "eye", "Observation", "Evaluate Evidence")}
  ${node(998, 426, 260, 100, "#34D399", "check", "Final Answer", "Verified &amp; Grounded")}

  <!-- Tools -> Observation (middle arrow is laser-straight y=293!) -->
  ${flowEdge("M 908 183 H 954 V 271 H 994", "blue")}
  ${flowEdge("M 908 293 H 994", "teal")}
  ${flowEdge("M 908 403 H 954 V 315 H 994", "amb")}

  <!-- Sufficient -> Final Answer -->
  ${flowEdge("M 1128 343 V 422", "teal")}
  ${edgeLabel(1188, 382, "Sufficient", "#F3EEFF")}

  <!-- Clean Feedback Loop: Insufficient -> Re-plan (strictly outside boxes!) -->
  ${flowEdge("M 1258 293 H 1274 Q 1280 293 1280 301 V 570 Q 1280 578 1270 578 H 425 Q 415 578 415 568 V 347", "amb")}
  ${edgeLabel(780, 578, "Insufficient evidence → Refine plan &amp; iterate", "#FFFBEB")}
</svg>`;

// ============================================================================
// 5. REACT PATTERN (Thought -> Action -> Observation Cycle)
// ============================================================================
const svgReact = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 650" width="1320" height="650">
  ${DEFS}
  <rect width="1320" height="650" rx="16" fill="#FFFFFF"/>

  ${zone(26, 20, 1268, 606, "#FFFBEB", "#F59E0B", "refresh", "ReAct Pattern — Synergizing Reasoning and Acting (Yao et al., 2023)")}

  <!-- Input -->
  ${node(56, 250, 196, 104, "#60A5FA", "user", "User Goal", "Initial Prompt")}

  <!-- 3 Core ReAct Steps in Clean Triangle/Cycle -->
  ${node(344, 114, 300, 110, "#7C3AED", "brain", "1. Thought (Reasoning)", "Analyze &amp; Plan Next Step")}
  ${node(760, 114, 300, 110, "#2563EB", "wrench", "2. Action (Tool Call)", "Select &amp; Invoke Tool")}
  ${node(552, 412, 316, 110, "#D97706", "eye", "3. Observation (Feedback)", "Inspect Result &amp; Reflect")}

  <!-- Final Output (crisp checkmark icon!) -->
  ${node(1078, 412, 192, 110, "#34D399", "check", "Final Output", "Stop Condition")}

  <!-- Edges (strictly outside boxes!) -->
  ${flowEdge("M 252 302 H 294 V 169 H 340", "blue")}
  ${flowEdge("M 644 169 H 756", "purp")}
  ${edgeLabel(700, 144, "Decide", "#FFFBEB")}

  ${flowEdge("M 910 224 V 314 H 780 V 408", "blue")}
  ${edgeLabel(910, 314, "Execute", "#FFFBEB")}

  ${flowEdge("M 552 467 H 494 V 228", "amb")}
  ${edgeLabel(494, 344, "Next Iteration", "#FFFBEB")}

  ${flowEdge("M 868 467 H 1074", "teal")}
  ${edgeLabel(971, 444, "Goal Met", "#FFFBEB")}
</svg>`;

const files = [
  ["02-naive-rag.svg", svgNaive],
  ["03-advanced-rag.svg", svgAdvanced],
  ["04-graph-rag.svg", svgGraph],
  ["05-agentic-rag.svg", svgAgentic],
  ["06-react-pattern.svg", svgReact],
];

for (const [name, content] of files) {
  fs.writeFileSync(path.join(SVG_DIR, name), content, "utf8");
  console.log(`Built pure theory SVG: ${name}`);
}
