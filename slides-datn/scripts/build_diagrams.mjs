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
  { stem: "02-rag-architecture", type: "architecture" },
  { stem: "04-overall-ai-architecture", type: "architecture" },
  { stem: "05-chunking-indexing-pipeline", type: "dataflow" },
  { stem: "06-hybrid-retrieval-rrf", type: "dataflow" },
  { stem: "07-agentic-rag-react-branches", type: "workflow" },
  { stem: "08-self-reflection-grounding", type: "workflow" },
  { stem: "10-rag-vs-graphrag", type: "architecture" },
  { stem: "11-tech-stack-hexagonal", type: "architecture" },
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

const svg01 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 560" width="1560" height="560">
  ${COMMON_DEFS}
  <rect width="1560" height="560" rx="16" fill="#FFFFFF"/>

  <!-- Top Stage Header -->
  <text x="40" y="42" class="t-tag" fill="#B91C1C" font-size="22">4 ĐIỂM NGHẼN THỰC TẾ TRONG QUY TRÌNH NGHIÊN CỨU KHOA HỌC HIỆN NAY</text>

  <!-- Card 1: Discovery & Triage -->
  <g filter="url(#card-shadow)">
    <rect x="34" y="64" width="354" height="330" rx="14" fill="#FFF7ED" stroke="#FDBA74" stroke-width="2.6"/>
    <rect x="34" y="64" width="354" height="54" rx="14" fill="#EA580C"/>
    <rect x="34" y="102" width="354" height="16" fill="#EA580C"/>
    <text data-node-label="" x="211" y="99" text-anchor="middle" class="t-h" font-size="22" fill="#FFFFFF">1. Tìm &amp; Sàng lọc bài báo</text>
  </g>
  <text x="58" y="156" class="t-h" font-size="21" fill="#9A3412">• Lệch thuật ngữ tìm kiếm</text>
  <text x="72" y="186" class="t-s" font-size="18.5" fill="#475569">Mô tả ý định nhưng không biết</text>
  <text x="72" y="212" class="t-s" font-size="18.5" fill="#475569">đúng từ khóa chuyên ngành.</text>
  <text x="58" y="256" class="t-h" font-size="21" fill="#9A3412">• Lẫn bản nháp &amp; tốn giờ đọc</text>
  <text x="72" y="286" class="t-s" font-size="18.5" fill="#475569">Khó phân biệt arXiv v1/v2 với</text>
  <text x="72" y="312" class="t-s" font-size="18.5" fill="#475569">bản bình duyệt; dễ đọc nhầm</text>
  <text x="72" y="338" class="t-s" font-size="18.5" fill="#475569">bài vượt quá tài nguyên GPU.</text>

  <!-- Card 2: Deep Reading & Hallucination -->
  <g filter="url(#card-shadow)">
    <rect x="414" y="64" width="354" height="330" rx="14" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="2.6"/>
    <rect x="414" y="64" width="354" height="54" rx="14" fill="#DC2626"/>
    <rect x="414" y="102" width="354" height="16" fill="#DC2626"/>
    <text data-node-label="" x="591" y="99" text-anchor="middle" class="t-h" font-size="22" fill="#FFFFFF">2. Đọc sâu PDF &amp; Ảo giác AI</text>
  </g>
  <text x="438" y="156" class="t-h" font-size="21" fill="#991B1B">• Đứt gãy công thức &amp; ký hiệu</text>
  <text x="452" y="186" class="t-s" font-size="18.5" fill="#475569">Ký hiệu định nghĩa rải rác xuyên</text>
  <text x="452" y="212" class="t-s" font-size="18.5" fill="#475569">trang; ChatPDF làm vỡ 2 cột.</text>
  <text x="438" y="256" class="t-h" font-size="21" fill="#991B1B">• Hallucination &amp; thiếu nguồn</text>
  <text x="452" y="286" class="t-s" font-size="18.5" fill="#475569">LLM thuần dễ sai số liệu, bịa</text>
  <text x="452" y="312" class="t-s" font-size="18.5" fill="#475569">trích dẫn và không có tọa độ</text>
  <text x="452" y="338" class="t-s" font-size="18.5" fill="#475569">đối soát trực tiếp trên PDF gốc.</text>

  <!-- Card 3: Multi-Paper Overload -->
  <g filter="url(#card-shadow)">
    <rect x="794" y="64" width="354" height="330" rx="14" fill="#FEFCE8" stroke="#FCD34D" stroke-width="2.6"/>
    <rect x="794" y="64" width="354" height="54" rx="14" fill="#D97706"/>
    <rect x="794" y="102" width="354" height="16" fill="#D97706"/>
    <text data-node-label="" x="971" y="99" text-anchor="middle" class="t-h" font-size="22" fill="#FFFFFF">3. Phân mảnh Liên bài báo</text>
  </g>
  <text x="818" y="156" class="t-h" font-size="21" fill="#92400E">• Quá tải "Tab Graveyard"</text>
  <text x="832" y="186" class="t-s" font-size="18.5" fill="#475569">Mở hàng chục file PDF rời rạc,</text>
  <text x="832" y="212" class="t-s" font-size="18.5" fill="#475569">đọc xong nhanh quên ngữ cảnh.</text>
  <text x="818" y="256" class="t-h" font-size="21" fill="#92400E">• Khó đối chiếu &amp; chọn hướng</text>
  <text x="832" y="286" class="t-s" font-size="18.5" fill="#475569">Không thấy rõ mạch tiến hóa</text>
  <text x="832" y="312" class="t-s" font-size="18.5" fill="#475569">phương pháp, xung đột kết quả</text>
  <text x="832" y="338" class="t-s" font-size="18.5" fill="#475569">và khoảng trống nghiên cứu.</text>

  <!-- Card 4: LaTeX Writing & Compilation -->
  <g filter="url(#card-shadow)">
    <rect x="1174" y="64" width="354" height="330" rx="14" fill="#F5F3FF" stroke="#C4B5FD" stroke-width="2.6"/>
    <rect x="1174" y="64" width="354" height="54" rx="14" fill="#6D28D9"/>
    <rect x="1174" y="102" width="354" height="16" fill="#6D28D9"/>
    <text data-node-label="" x="1351" y="99" text-anchor="middle" class="t-h" font-size="22" fill="#FFFFFF">4. Soạn thảo &amp; Lỗi LaTeX</text>
  </g>
  <text x="1198" y="156" class="t-h" font-size="21" fill="#5B21B6">• Gỡ lỗi biên dịch thủ công</text>
  <text x="1212" y="186" class="t-s" font-size="18.5" fill="#475569">Tốn nhiều giờ tìm lỗi cú pháp,</text>
  <text x="1212" y="212" class="t-s" font-size="18.5" fill="#475569">tràn lề bảng biểu và lỗi font.</text>
  <text x="1198" y="256" class="t-h" font-size="21" fill="#5B21B6">• Trích dẫn &amp; nhất quán chéo</text>
  <text x="1212" y="286" class="t-s" font-size="18.5" fill="#475569">BibTeX trùng lặp, sai chuẩn;</text>
  <text x="1212" y="312" class="t-s" font-size="18.5" fill="#475569">sửa bảng số liệu dễ lệch với</text>
  <text x="1212" y="338" class="t-s" font-size="18.5" fill="#475569">Abstract và phần Kết luận.</text>

  <!-- Converging arrows down to VeriScholar motivation bar -->
  <line x1="211" y1="398" x2="211" y2="444" stroke="#475569" stroke-width="3.2" marker-end="url(#arr-dark)"/>
  <line x1="591" y1="398" x2="591" y2="444" stroke="#475569" stroke-width="3.2" marker-end="url(#arr-dark)"/>
  <line x1="971" y1="398" x2="971" y2="444" stroke="#475569" stroke-width="3.2" marker-end="url(#arr-dark)"/>
  <line x1="1351" y1="398" x2="1351" y2="444" stroke="#475569" stroke-width="3.2" marker-end="url(#arr-dark)"/>

  <!-- Bottom Convergence Bar -->
  <g filter="url(#card-shadow)">
    <rect x="34" y="454" width="1494" height="84" rx="14" fill="#0F294A" stroke="#1E3A8A" stroke-width="2.6"/>
    <text data-node-label="" x="781" y="492" text-anchor="middle" class="t-h" font-size="24" fill="#FFFFFF">Động lực ra đời VeriScholar: Nền tảng AI nghiên cứu toàn trình có kiểm chứng</text>
    <text x="781" y="524" text-anchor="middle" class="t-s" font-size="19.5" fill="#BAE6FD">Kết nối liền mạch từ Tìm kiếm · Đọc sâu đối soát tọa độ · Đồ thị tri thức liên bài → Soạn thảo LaTeX tự sửa lỗi</text>
  </g>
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

// 04: TrueFoundry-style 2-Phase RAG Architecture with shared 3D Cylinder & Closed User Loop
const svg04 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 580" width="1560" height="580">
  ${COMMON_DEFS}
  <rect width="1560" height="580" rx="14" fill="#FFFFFF"/>

  <!-- Subtle Horizontal Divider between Indexing & Retrieval/Generation -->
  <line x1="28" y1="268" x2="1150" y2="268" stroke="#E2E8F0" stroke-width="2.5"/>
  <text x="48" y="252" font-family="Inter, sans-serif" font-weight="800" font-size="25" fill="#DC2626">Indexing</text>
  <text x="48" y="554" font-family="Inter, sans-serif" font-weight="800" font-size="25" fill="#5B21B6">Retrieval and Generation</text>

  <!-- TOP ROW: PDF Icon -> Loader & Splitter -> 4 Text Chunks -> Embedding + BM25 -> Shared Cylinder -->
  <!-- PDF Document Icon -->
  <g transform="translate(52, 76)">
    <path d="M 10 0 L 66 0 L 92 26 L 92 108 L 10 108 Z" fill="#F1F5F9" stroke="#64748B" stroke-width="2.2"/>
    <path d="M 66 0 L 66 26 L 92 26 Z" fill="#CBD5E1" stroke="#64748B" stroke-width="2"/>
    <rect x="0" y="42" width="82" height="34" rx="5" fill="#DC2626"/>
    <text x="41" y="66" text-anchor="middle" font-family="Inter, sans-serif" font-weight="800" font-size="20" fill="#FFFFFF">PDF</text>
  </g>
  <line x1="150" y1="130" x2="218" y2="130" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Document Loader and Text Splitter -->
  <rect x="230" y="76" width="234" height="108" rx="6" fill="#FFFFFF" stroke="#1E293B" stroke-width="2.2"/>
  <text data-node-label="" x="347" y="114" text-anchor="middle" class="t-b" font-size="21">Document Loader</text>
  <text x="347" y="142" text-anchor="middle" class="t-b" font-size="21">&amp; Text Splitter</text>
  <text x="347" y="168" text-anchor="middle" class="t-s" font-size="16">(Chunking + Overlap)</text>

  <!-- Fan-out arrows to 4 stacked Text Chunks -->
  <line x1="464" y1="130" x2="538" y2="48" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="464" y1="130" x2="538" y2="102" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="464" y1="130" x2="538" y2="156" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="464" y1="130" x2="538" y2="210" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="548" y="24" width="184" height="44" rx="4" fill="#FFFFFF" stroke="#1E293B" stroke-width="2"/>
  <text x="640" y="53" text-anchor="middle" class="t-b" font-size="20">Text Chunk</text>
  <rect x="548" y="78" width="184" height="44" rx="4" fill="#FFFFFF" stroke="#1E293B" stroke-width="2"/>
  <text x="640" y="107" text-anchor="middle" class="t-b" font-size="20">Text Chunk</text>
  <rect x="548" y="132" width="184" height="44" rx="4" fill="#FFFFFF" stroke="#1E293B" stroke-width="2"/>
  <text x="640" y="161" text-anchor="middle" class="t-b" font-size="20">Text Chunk</text>
  <rect x="548" y="186" width="184" height="44" rx="4" fill="#FFFFFF" stroke="#1E293B" stroke-width="2"/>
  <text x="640" y="215" text-anchor="middle" class="t-b" font-size="20">Text Chunk</text>

  <line x1="732" y1="46" x2="796" y2="46" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="732" y1="100" x2="796" y2="100" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="732" y1="154" x2="796" y2="154" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="732" y1="208" x2="796" y2="208" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Tall Embedding + BM25 Encoder Box -->
  <rect x="806" y="24" width="214" height="206" rx="6" fill="#FFFFFF" stroke="#1E293B" stroke-width="2.2"/>
  <text data-node-label="" x="913" y="106" text-anchor="middle" class="t-b" font-size="22">Embedding</text>
  <text x="913" y="136" text-anchor="middle" class="t-b" font-size="22">&amp; BM25</text>
  <text x="913" y="166" text-anchor="middle" class="t-s" font-size="18">Dual Encoder</text>

  <!-- Arrow into Shared Cylinder -->
  <line x1="1020" y1="130" x2="1174" y2="130" class="line-solid" marker-end="url(#arr-dark)"/>
  <text x="1096" y="114" text-anchor="middle" class="t-b" font-size="19">Embeddings</text>
  <text x="1096" y="154" text-anchor="middle" class="t-s" font-size="17">+ BM25 Index</text>

  <!-- SHARED 3D CYLINDER (Vector + Keyword Store spanning Top & Bottom) -->
  <path d="M 1188 94 L 1188 476 A 164 34 0 0 0 1516 476 L 1516 94 Z" fill="#F8FAFC" stroke="#1E293B" stroke-width="2.4"/>
  <ellipse cx="1352" cy="94" rx="164" ry="34" fill="#EFF6FF" stroke="#1E293B" stroke-width="2.4"/>
  <text data-node-label="" x="1352" y="282" text-anchor="middle" class="t-h" font-size="25">Hybrid Knowledge</text>
  <text x="1352" y="316" text-anchor="middle" class="t-h" font-size="25">Store</text>
  <text x="1352" y="352" text-anchor="middle" class="t-s" font-size="19">(Vector + BM25)</text>

  <!-- BOTTOM ROW: User -> Oval Query -> Encoder -> Query Embedding -> Hybrid Search -> Top-k -> LLM -> Answer -> User -->
  <!-- User Avatar Icon -->
  <g transform="translate(64, 326)">
    <circle cx="48" cy="48" r="46" fill="#FFFFFF" stroke="#1E293B" stroke-width="3"/>
    <circle cx="48" cy="34" r="15" fill="none" stroke="#1E293B" stroke-width="3"/>
    <path d="M 22 76 C 24 58, 72 58, 74 76" fill="none" stroke="#1E293B" stroke-width="3"/>
    <text x="48" y="122" text-anchor="middle" class="t-b" font-size="21">User</text>
  </g>

  <!-- User -> Query -->
  <path d="M 164 364 L 222 364 L 246 346 L 348 346" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Oval Query -->
  <ellipse cx="426" cy="346" rx="70" ry="38" fill="#EAF2FF" stroke="#2563EB" stroke-width="2.2"/>
  <text data-node-label="" x="426" y="354" text-anchor="middle" class="t-h" font-size="23">Query</text>

  <line x1="496" y1="346" x2="554" y2="346" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Query Encoder -->
  <rect x="566" y="304" width="196" height="84" rx="6" fill="#FFFFFF" stroke="#1E293B" stroke-width="2.2"/>
  <text data-node-label="" x="664" y="340" text-anchor="middle" class="t-b" font-size="20">Query Encoder</text>
  <text x="664" y="368" text-anchor="middle" class="t-s" font-size="17">Vector + Tokens</text>

  <line x1="762" y1="346" x2="814" y2="346" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Query Embedding -->
  <rect x="826" y="310" width="174" height="72" rx="6" fill="#FFFFFF" stroke="#1E293B" stroke-width="2.2"/>
  <text data-node-label="" x="913" y="344" text-anchor="middle" class="t-b" font-size="20">Query</text>
  <text x="913" y="370" text-anchor="middle" class="t-b" font-size="20">Embedding</text>

  <!-- Hybrid Search into Cylinder -->
  <line x1="1000" y1="346" x2="1174" y2="346" class="line-blue" marker-end="url(#arr-blue)"/>
  <text x="1088" y="316" text-anchor="middle" class="t-b" font-size="19" fill="#1D4ED8">Hybrid Search</text>
  <text x="1088" y="338" text-anchor="middle" class="t-s" font-size="17">(RRF + Rerank)</text>

  <!-- Top-k matches returning left into LLM -->
  <line x1="1188" y1="472" x2="538" y2="472" class="line-teal" marker-end="url(#arr-teal)"/>
  <text x="860" y="458" text-anchor="middle" class="t-b" font-size="20" fill="#0F766E">Top-k Verified Matches</text>

  <!-- Query down to LLM -->
  <line x1="426" y1="384" x2="426" y2="432" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- LLM Box -->
  <rect x="376" y="440" width="150" height="64" rx="6" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
  <text data-node-label="" x="451" y="481" text-anchor="middle" class="t-h" font-size="24" fill="#1E3A8A">LLM</text>

  <!-- LLM -> Answer -> User -->
  <line x1="376" y1="472" x2="320" y2="472" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="190" y="440" width="122" height="64" rx="6" fill="#ECFDF5" stroke="#059669" stroke-width="2.4"/>
  <text data-node-label="" x="251" y="481" text-anchor="middle" class="t-h" font-size="22" fill="#065F46">Answer</text>

  <path d="M 190 472 L 174 472 L 174 388 L 166 388" class="line-solid" marker-end="url(#arr-dark)"/>
</svg>`;

// 05: Chunking & Dual Indexing (Clean TrueFoundry + LeewayHertz publication style)
const svg05 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 540" width="1560" height="540">
  ${COMMON_DEFS}
  <rect width="1560" height="540" rx="14" fill="#FFFFFF"/>

  <!-- PDF Icon -->
  <g transform="translate(46, 206)">
    <path d="M 10 0 L 70 0 L 98 28 L 98 116 L 10 116 Z" fill="#F1F5F9" stroke="#64748B" stroke-width="2.2"/>
    <path d="M 70 0 L 70 28 L 98 28 Z" fill="#CBD5E1" stroke="#64748B" stroke-width="2"/>
    <rect x="0" y="46" width="88" height="36" rx="5" fill="#DC2626"/>
    <text x="44" y="72" text-anchor="middle" font-family="Inter, sans-serif" font-weight="800" font-size="21" fill="#FFFFFF">PDF</text>
    <text x="54" y="146" text-anchor="middle" class="t-b" font-size="20">Papers</text>
  </g>
  <line x1="152" y1="264" x2="216" y2="264" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Loader & Splitter -->
  <rect x="228" y="198" width="236" height="132" rx="10" fill="#F8FAFC" stroke="#1E293B" stroke-width="2.2"/>
  <text data-node-label="" x="346" y="246" text-anchor="middle" class="t-h" font-size="23">Text Splitter</text>
  <text x="346" y="278" text-anchor="middle" class="t-s" font-size="19">Sliding Window</text>
  <text x="346" y="306" text-anchor="middle" class="t-b" font-size="18" fill="#0D9488">512 tok + 64 overlap</text>

  <!-- Fan-out to 3 Overlapping Chunk Cards -->
  <path d="M 464 264 L 508 264 L 508 134 L 548 134" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="464" y1="264" x2="548" y2="264" class="line-solid" marker-end="url(#arr-dark)"/>
  <path d="M 464 264 L 508 264 L 508 394 L 548 394" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="558" y="92" width="234" height="84" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.2"/>
  <text data-node-label="" x="675" y="128" text-anchor="middle" class="t-h" font-size="21">Text Chunk #1</text>
  <text x="675" y="158" text-anchor="middle" class="t-s" font-size="17">Intro · tokens 1–512</text>

  <rect x="558" y="222" width="234" height="84" rx="8" fill="#FEF3C7" stroke="#D97706" stroke-width="2.2"/>
  <text data-node-label="" x="675" y="258" text-anchor="middle" class="t-h" font-size="21">Text Chunk #2</text>
  <text x="675" y="288" text-anchor="middle" class="t-s" font-size="17">Overlap 448–960</text>

  <rect x="558" y="352" width="234" height="84" rx="8" fill="#F0FDFA" stroke="#0D9488" stroke-width="2.2"/>
  <text data-node-label="" x="675" y="388" text-anchor="middle" class="t-h" font-size="21">Text Chunk #3</text>
  <text x="675" y="418" text-anchor="middle" class="t-s" font-size="17">Results · 896–1408</text>

  <!-- Merge into Dual Encoders -->
  <path d="M 792 134 L 848 134 L 848 164 L 892 164" class="line-blue" marker-end="url(#arr-blue)"/>
  <path d="M 792 264 L 848 264 L 848 164 L 892 164" class="line-blue"/>
  <path d="M 792 264 L 848 264 L 848 374 L 892 374" class="line-teal" marker-end="url(#arr-teal)"/>
  <path d="M 792 394 L 848 394 L 848 374 L 892 374" class="line-teal"/>

  <!-- Upper: Embedding Model -> 3D Vector Store Cylinder -->
  <rect x="904" y="102" width="250" height="124" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="2.4"/>
  <text data-node-label="" x="1029" y="150" text-anchor="middle" class="t-h" font-size="23" fill="#1E3A8A">Embedding Model</text>
  <text x="1029" y="182" text-anchor="middle" class="t-code" font-size="16">[0.14, -0.82, 0.49...]</text>
  <text x="1029" y="210" text-anchor="middle" class="t-s" font-size="17">Semantic representation</text>

  <line x1="1154" y1="164" x2="1238" y2="164" class="line-blue" marker-end="url(#arr-blue)"/>

  <path d="M 1252 104 L 1252 224 A 132 24 0 0 0 1516 224 L 1516 104 Z" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
  <ellipse cx="1384" cy="104" rx="132" ry="24" fill="#DBEAFE" stroke="#2563EB" stroke-width="2.4"/>
  <text data-node-label="" x="1384" y="168" text-anchor="middle" class="t-h" font-size="23" fill="#1E3A8A">Vector Store</text>
  <text x="1384" y="200" text-anchor="middle" class="t-s" font-size="18" fill="#1E40AF">Cosine Similarity</text>

  <!-- Lower: BM25 Tokenizer -> 3D Keyword Index Cylinder -->
  <rect x="904" y="312" width="250" height="124" rx="10" fill="#FFFFFF" stroke="#0D9488" stroke-width="2.4"/>
  <text data-node-label="" x="1029" y="360" text-anchor="middle" class="t-h" font-size="23" fill="#115E59">BM25 Tokenizer</text>
  <text x="1029" y="392" text-anchor="middle" class="t-code" font-size="16">{"RRF":2.4, "k=60":3.1}</text>
  <text x="1029" y="420" text-anchor="middle" class="t-s" font-size="17">Exact lexical terms</text>

  <line x1="1154" y1="374" x2="1238" y2="374" class="line-teal" marker-end="url(#arr-teal)"/>

  <path d="M 1252 314 L 1252 434 A 132 24 0 0 0 1516 434 L 1516 314 Z" fill="#F0FDFA" stroke="#0D9488" stroke-width="2.4"/>
  <ellipse cx="1384" cy="314" rx="132" ry="24" fill="#CCFBF1" stroke="#0D9488" stroke-width="2.4"/>
  <text data-node-label="" x="1384" y="378" text-anchor="middle" class="t-h" font-size="23" fill="#115E59">Keyword Index</text>
  <text x="1384" y="410" text-anchor="middle" class="t-s" font-size="18" fill="#134E4A">Inverted BM25</text>
</svg>`;

// 06: LeewayHertz-style Advanced RAG (Agents Container, Diamond Query Routing, Fusion Retrieval, 3D Cylinder, Reranking -> LLM -> Answer)
const svg06 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 580" width="1560" height="580">
  ${COMMON_DEFS}
  <rect width="1560" height="580" rx="14" fill="#FFFFFF"/>

  <!-- Query Circle -->
  <circle cx="96" cy="256" r="66" fill="#EAF2FF" stroke="#BFDBFE" stroke-width="2"/>
  <text data-node-label="" x="96" y="264" text-anchor="middle" class="t-h" font-size="25">Query</text>
  <line x1="162" y1="256" x2="226" y2="256" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Translucent Blue Agents Container -->
  <rect x="218" y="138" width="514" height="224" rx="14" fill="#EAF2FF"/>
  <text x="475" y="176" text-anchor="middle" class="t-h" font-size="24" fill="#0F172A">Agents</text>

  <!-- Query Transformation Box -->
  <rect x="238" y="210" width="228" height="92" rx="10" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
  <text data-node-label="" x="352" y="250" text-anchor="middle" class="t-b" font-size="21">Query</text>
  <text x="352" y="278" text-anchor="middle" class="t-b" font-size="21">Transformation</text>

  <line x1="466" y1="256" x2="522" y2="256" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Diamond Query Routing -->
  <polygon points="622,184 714,256 622,328 530,256" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
  <text data-node-label="" x="622" y="250" text-anchor="middle" class="t-b" font-size="20">Query</text>
  <text x="622" y="276" text-anchor="middle" class="t-b" font-size="20">Routing</text>

  <!-- Top: Fusion Retrieval (RRF) -->
  <line x1="352" y1="210" x2="352" y2="114" class="line-solid" marker-end="url(#arr-dark)"/>
  <rect x="238" y="28" width="228" height="78" rx="10" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
  <text data-node-label="" x="352" y="64" text-anchor="middle" class="t-h" font-size="21">Fusion Retrieval</text>
  <text x="352" y="90" text-anchor="middle" class="t-s" font-size="17">Hybrid RRF (k=60)</text>

  <line x1="466" y1="67" x2="826" y2="67" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- 3D Hybrid Index Cylinder at Top Center-Right -->
  <path d="M 840 42 L 840 120 A 92 18 0 0 0 1024 120 L 1024 42 Z" fill="#FFFFFF" stroke="#2563EB" stroke-width="2.4"/>
  <ellipse cx="932" cy="42" rx="92" ry="18" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
  <text data-node-label="" x="932" y="96" text-anchor="middle" class="t-h" font-size="21">Hybrid Index</text>

  <!-- Routing -> Cylinder (top route) -->
  <path d="M 622 184 L 622 92 L 826 92" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Vector Store Index Card (with visual document bars like LeewayHertz) -->
  <line x1="714" y1="256" x2="812" y2="256" class="line-solid" marker-end="url(#arr-dark)"/>
  <rect x="824" y="186" width="216" height="132" rx="12" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
  <text data-node-label="" x="932" y="220" text-anchor="middle" class="t-h" font-size="21">Vector Store</text>
  <rect x="862" y="236" width="140" height="14" rx="3" fill="#DBEAFE"/>
  <rect x="862" y="258" width="140" height="14" rx="3" fill="#DBEAFE"/>
  <rect x="862" y="280" width="140" height="14" rx="3" fill="#DBEAFE"/>
  <line x1="932" y1="186" x2="932" y2="144" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- BM25 / Summary Index Card (with visual bars) -->
  <path d="M 622 328 L 622 406 L 812 406" class="line-solid" marker-end="url(#arr-dark)"/>
  <rect x="824" y="340" width="216" height="132" rx="12" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
  <text data-node-label="" x="932" y="374" text-anchor="middle" class="t-h" font-size="21">BM25 / Summary</text>
  <rect x="862" y="390" width="140" height="14" rx="3" fill="#CCFBF1"/>
  <rect x="862" y="412" width="140" height="14" rx="3" fill="#CCFBF1"/>
  <rect x="862" y="434" width="140" height="14" rx="3" fill="#CCFBF1"/>
  <path d="M 1040 406 L 1080 406 L 1080 98 L 1034 98" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Cylinder -> Reranking Postprocessing -> Retrieval Context Circle -> LLM -> Answer Circle -->
  <line x1="1024" y1="74" x2="1102" y2="74" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="1114" y="32" width="236" height="84" rx="10" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
  <text data-node-label="" x="1232" y="68" text-anchor="middle" class="t-h" font-size="21">Reranking</text>
  <text x="1232" y="96" text-anchor="middle" class="t-s" font-size="18">Cross-Encoder</text>

  <line x1="1232" y1="116" x2="1232" y2="180" class="line-solid" marker-end="url(#arr-dark)"/>

  <circle cx="1232" cy="256" r="68" fill="#EAF2FF" stroke="#BFDBFE" stroke-width="2"/>
  <text data-node-label="" x="1232" y="250" text-anchor="middle" class="t-h" font-size="21">Retrieval</text>
  <text x="1232" y="276" text-anchor="middle" class="t-h" font-size="21">Context</text>

  <line x1="1232" y1="324" x2="1232" y2="466" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Blue feedback / prompt lines from Query, Query Transformation, Query Routing into LLM -->
  <path d="M 96 322 L 96 544 L 1138 544" class="line-solid" marker-end="url(#arr-dark)"/>
  <path d="M 352 302 L 352 522 L 1138 522" class="line-blue" marker-end="url(#arr-blue)"/>
  <text x="236" y="422" text-anchor="middle" class="t-b" font-size="18" fill="#1E293B">Transformed queries</text>

  <path d="M 594 316 L 594 500 L 1138 500" class="line-blue" marker-end="url(#arr-blue)"/>
  <text x="518" y="422" text-anchor="middle" class="t-b" font-size="18" fill="#1D4ED8">Tool Choice</text>

  <!-- LLM Box -->
  <rect x="1148" y="476" width="168" height="80" rx="10" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
  <text data-node-label="" x="1232" y="524" text-anchor="middle" class="t-h" font-size="25">LLM</text>

  <line x1="1316" y1="516" x2="1376" y2="516" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Answer Circle -->
  <circle cx="1454" cy="516" r="64" fill="#EAF2FF" stroke="#BFDBFE" stroke-width="2"/>
  <text data-node-label="" x="1454" y="524" text-anchor="middle" class="t-h" font-size="24">Answer</text>
</svg>`;

// 07: Lilian Weng 4-Pillar Agentic Core (Pure White Publication Style mapped to VeriScholar)
const svg07 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 560" width="1560" height="560">
  ${COMMON_DEFS}
  <rect width="1560" height="560" rx="14" fill="#FFFFFF"/>

  <!-- TOP: Memory + Short-term / Long-term -->
  <rect x="470" y="24" width="286" height="66" class="box"/>
  <text data-node-label="" x="613" y="66" text-anchor="middle" class="t-b" font-size="24">Short-term (Session)</text>

  <rect x="782" y="24" width="302" height="66" class="box"/>
  <text data-node-label="" x="933" y="66" text-anchor="middle" class="t-b" font-size="24">Long-term (Summary)</text>

  <path d="M 770 144 L 770 116 L 613 116 L 613 96" class="line-solid" marker-end="url(#arr-dark)"/>
  <path d="M 770 144 L 770 116 L 933 116 L 933 96" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="678" y="144" width="184" height="74" class="box"/>
  <text data-node-label="" x="770" y="190" text-anchor="middle" class="t-h" font-size="27">Memory</text>

  <!-- Dashed lines from Memory to Planning & Reflection -->
  <path d="M 862 181 L 1018 181 L 1018 282" class="line-dash" marker-end="url(#arr-muted)"/>
  <path d="M 1018 181 L 1356 181 L 1356 214" class="line-dash" marker-end="url(#arr-muted)"/>

  <!-- CENTER: Agent (Rose Core) -->
  <rect x="678" y="292" width="184" height="84" class="box-core"/>
  <text data-node-label="" x="770" y="345" text-anchor="middle" class="t-h" font-size="31">Agent</text>

  <!-- Agent -> Memory, Tools, Planning, Action -->
  <line x1="770" y1="292" x2="770" y2="226" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="678" y1="334" x2="606" y2="334" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="862" y1="334" x2="914" y2="334" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="770" y1="376" x2="770" y2="446" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- BOTTOM: Action -->
  <rect x="678" y="456" width="184" height="76" class="box"/>
  <text data-node-label="" x="770" y="504" text-anchor="middle" class="t-h" font-size="27">Action</text>

  <!-- LEFT: Tools + VeriScholar Concrete Tool Branches -->
  <rect x="434" y="292" width="162" height="84" class="box"/>
  <text data-node-label="" x="515" y="344" text-anchor="middle" class="t-h" font-size="27">Tools</text>

  <!-- Dashed line from Tools to Action -->
  <path d="M 515 376 L 515 494 L 668 494" class="line-dash" marker-end="url(#arr-muted)"/>

  <!-- Orthogonal Spine for Tools -->
  <line x1="434" y1="334" x2="366" y2="334" class="line-solid"/>
  <line x1="366" y1="158" x2="366" y2="494" class="line-solid"/>
  <line x1="366" y1="158" x2="314" y2="158" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="366" y1="242" x2="314" y2="242" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="366" y1="334" x2="314" y2="334" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="366" y1="414" x2="314" y2="414" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="366" y1="494" x2="314" y2="494" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="42" y="126" width="262" height="64" class="box"/>
  <text data-node-label="" x="173" y="167" text-anchor="middle" class="t-code" font-size="22">HybridSearch()</text>

  <rect x="42" y="210" width="262" height="64" class="box"/>
  <text data-node-label="" x="173" y="251" text-anchor="middle" class="t-code" font-size="22">GraphSearch()</text>

  <rect x="42" y="302" width="262" height="64" class="box"/>
  <text data-node-label="" x="173" y="343" text-anchor="middle" class="t-code" font-size="22">ArXivSearch()</text>

  <rect x="42" y="382" width="262" height="64" class="box"/>
  <text data-node-label="" x="173" y="423" text-anchor="middle" class="t-code" font-size="22">LatexCompiler()</text>

  <rect x="98" y="462" width="206" height="64" class="box"/>
  <text data-node-label="" x="201" y="503" text-anchor="middle" class="t-b" font-size="24">...more</text>

  <!-- RIGHT: Planning + 4 Reasoning Capabilities -->
  <rect x="926" y="292" width="184" height="84" class="box"/>
  <text data-node-label="" x="1018" y="344" text-anchor="middle" class="t-h" font-size="27">Planning</text>

  <!-- Orthogonal Spine for Planning -->
  <line x1="1110" y1="334" x2="1162" y2="334" class="line-solid"/>
  <line x1="1162" y1="254" x2="1162" y2="494" class="line-solid"/>
  <line x1="1162" y1="254" x2="1210" y2="254" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1162" y1="334" x2="1210" y2="334" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1162" y1="414" x2="1210" y2="414" class="line-solid" marker-end="url(#arr-dark)"/>
  <line x1="1162" y1="494" x2="1210" y2="494" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="1220" y="222" width="298" height="64" class="box"/>
  <text data-node-label="" x="1369" y="263" text-anchor="middle" class="t-b" font-size="24">Reflection</text>

  <rect x="1220" y="302" width="298" height="64" class="box"/>
  <text data-node-label="" x="1369" y="343" text-anchor="middle" class="t-b" font-size="24">Self-critics</text>

  <rect x="1220" y="382" width="298" height="64" class="box"/>
  <text data-node-label="" x="1369" y="423" text-anchor="middle" class="t-b" font-size="24">Chain of thoughts</text>

  <rect x="1220" y="462" width="298" height="64" class="box"/>
  <text data-node-label="" x="1369" y="503" text-anchor="middle" class="t-b" font-size="24">Query Rewrite</text>
</svg>`;

// 08: LeewayHertz GraphRAG + Self-Reflection Closed Clockwise Loop
const svg08 = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 540" width="1560" height="540">
  ${COMMON_DEFS}
  <rect width="1560" height="540" rx="14" fill="#FFFFFF"/>

  <!-- Left: User Icon Box -->
  <g transform="translate(40, 194)">
    <rect x="0" y="0" width="128" height="128" rx="10" fill="#FFFFFF" stroke="#1E293B" stroke-width="2.4"/>
    <circle cx="64" cy="44" r="20" fill="none" stroke="#2563EB" stroke-width="4.5"/>
    <path d="M 28 106 C 30 74, 98 74, 100 106 Z" fill="none" stroke="#2563EB" stroke-width="4.5"/>
    <text x="166" y="72" text-anchor="middle" class="t-h" font-size="24">User</text>
  </g>

  <!-- Top Clockwise Path: User -> Pill Question -> Pill Graph & Query Extraction -> Retrieval Box -->
  <path d="M 104 194 L 104 82 L 228 82" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="240" y="46" width="224" height="72" rx="36" fill="#FFFFFF" stroke="#475569" stroke-width="2.2"/>
  <text data-node-label="" x="352" y="90" text-anchor="middle" class="t-h" font-size="25">Question</text>

  <line x1="464" y1="82" x2="536" y2="82" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="548" y="46" width="320" height="72" rx="36" fill="#FFFFFF" stroke="#475569" stroke-width="2.2"/>
  <text data-node-label="" x="708" y="90" text-anchor="middle" class="t-h" font-size="24">Graph &amp; Entity Extraction</text>

  <line x1="868" y1="82" x2="1174" y2="82" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Right Tall Retrieval Box: Knowledge Graphs + Hybrid Vector Store -->
  <rect x="1186" y="40" width="334" height="364" rx="22" fill="#FFFFFF" stroke="#475569" stroke-width="2.4"/>
  <text data-node-label="" x="1353" y="96" text-anchor="middle" class="t-h" font-size="27">Retrieval</text>

  <rect x="1216" y="138" width="274" height="72" rx="36" fill="#EAF2FF"/>
  <text x="1353" y="182" text-anchor="middle" class="t-b" font-size="23">Knowledge Graphs</text>

  <text x="1353" y="246" text-anchor="middle" class="t-h" font-size="30">+</text>

  <rect x="1216" y="274" width="274" height="72" rx="36" fill="#EAF2FF"/>
  <text x="1353" y="318" text-anchor="middle" class="t-b" font-size="23">Hybrid Vector Store</text>

  <!-- Bottom Return Path: Retrieval -> Diamond Self-Reflection -> Pill Retrieved Context -> Prompt Augmentation -> Pill Answer -> User -->
  <line x1="1186" y1="362" x2="1116" y2="362" class="line-solid" marker-end="url(#arr-dark)"/>

  <!-- Diamond Self-Reflection Gate -->
  <polygon points="1016,294 1106,362 1016,430 926,362" fill="#FFFBEB" stroke="#D97706" stroke-width="2.4"/>
  <text data-node-label="" x="1016" y="356" text-anchor="middle" class="t-b" font-size="20" fill="#92400E">Self-</text>
  <text x="1016" y="382" text-anchor="middle" class="t-b" font-size="20" fill="#92400E">Reflection</text>

  <!-- Fail branch up to Fallback ArXivSearch() -> back to Retrieval -->
  <path d="M 1016 294 L 1016 220 L 1016 220" class="line-amber"/>
  <rect x="886" y="156" width="260" height="62" rx="31" fill="#FEF3C7" stroke="#D97706" stroke-width="2"/>
  <text x="1016" y="195" text-anchor="middle" class="t-code" font-size="19" fill="#92400E">ArXivSearch() Retry</text>
  <path d="M 1146 187 L 1176 187" class="line-amber" marker-end="url(#arr-amber)"/>
  <text x="1076" y="264" text-anchor="middle" class="t-b" font-size="17" fill="#B45309">Fail</text>

  <!-- Pass branch left into Prompt Augmentation -->
  <line x1="926" y1="362" x2="848" y2="362" class="line-teal" marker-end="url(#arr-teal)"/>
  <text x="890" y="346" text-anchor="middle" class="t-b" font-size="17" fill="#047857">Pass</text>

  <!-- Prompt Augmentation Box (Question + Retrieved Context) -->
  <rect x="526" y="228" width="310" height="270" rx="22" fill="#FFFFFF" stroke="#475569" stroke-width="2.4"/>
  <text data-node-label="" x="681" y="276" text-anchor="middle" class="t-h" font-size="25">Prompt</text>
  <text x="681" y="308" text-anchor="middle" class="t-h" font-size="25">Augmentation</text>

  <rect x="562" y="334" width="238" height="60" rx="30" fill="#EAF2FF"/>
  <text x="681" y="372" text-anchor="middle" class="t-b" font-size="22">Question</text>

  <rect x="562" y="410" width="238" height="60" rx="30" fill="#EAF2FF"/>
  <text x="681" y="448" text-anchor="middle" class="t-b" font-size="22">Verified Context</text>

  <!-- Prompt Augmentation -> Answer + [Cite:N] -> User -->
  <line x1="526" y1="398" x2="452" y2="398" class="line-solid" marker-end="url(#arr-dark)"/>

  <rect x="210" y="362" width="232" height="72" rx="36" fill="#ECFDF5" stroke="#059669" stroke-width="2.4"/>
  <text data-node-label="" x="326" y="406" text-anchor="middle" class="t-h" font-size="23" fill="#065F46">Answer + [Cite:N]</text>

  <path d="M 210 398 L 104 398 L 104 332" class="line-solid" marker-end="url(#arr-dark)"/>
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
