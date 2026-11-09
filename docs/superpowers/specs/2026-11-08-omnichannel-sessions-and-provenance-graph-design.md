# Omnichannel Assistant UX, Multi-Workspace Session Lifecycle, and Provenance-First Formula Knowledge Graph & Folder Wiki

- **Date:** 2026-11-08
- **Status:** Design Approved -> Planning Complete
- **Scope:** Requirements #1–#9 across `/writing`, `/graph`, `/library`, `/sessions`, and shared Dashboard Taskbar / Assistant UX

---

## 1. Executive Summary & Architectural Goals

This specification unifies two coupled pillars of VeriScholar's workspace experience:

1. **Pillar A — Omnichannel Assistant Parity, Multi-Thread Workspace Sessions & Taskbar/Session Manager (#1–#5):**
   - Bring `/writing` and `/graph` AI assistant panes to the visual, typographic, and ergonomic standard of `/reading` (`SocraticAssistant`).
   - Replace ephemeral single-thread `localStorage` chat state in `/writing` and `/graph` with PostgreSQL-persisted multi-thread sessions (`1 Draft ↔ N Chat Threads`, `1 Graph Scope ↔ N Chat Threads`) unified under `research_sessions`.
   - Fix sidebar `DashboardTaskbar` flex clipping so the bottom Profile/Avatar bar never clips out of viewport, add a Perplexity-style `Recents` workspace filter (`All`, `Reading`, `Writing`, `Graph`, `Archived`), and add a Claude-style `/sessions` `"View all"` management page with batch selection & bulk delete/archive.

2. **Pillar B — Provenance-First Ontology, Strict Subgraph Isolation, Creative Wiki Paper Dossier & Folder Scoping (#6–#9):**
   - Evolve Knowledge Graph defaults from noisy `Dataset` + `MetricResult` leaf hubs to a **Provenance-First Ontology**: `Paper`, `Method / Concept`, and first-class `Formula / Derivation` nodes with directed provenance edges (`REQUIRES`, `DERIVES_FROM`, `SOLVES_BOTTLENECK`, `DEFINED_IN`, `PROPOSES`, `CITES`), while moving raw benchmark metrics into structured tables inside `PaperInspectionDrawer` and Wiki Comparison Matrices (plus an opt-in canvas toggle).
   - Replace `alpha = 0.08` ghost dimming on entity-type filters with **strict subgraph isolation** (`Bài báo`, `Phương pháp & Khái niệm`, `Công thức`) enhanced by **synthesized induced bridge edges** (`shared Formula/Concept` / `Bibliographic Coupling`) so isolated subgraphs remain connected and scannable.
   - Reimagine `Wiki Graph` with split modes (`Tất cả | Papers | Công thức & Khái niệm | Khoảng trống NC`), a creative **Paper Knowledge Lineage Dossier** (Evolution Ribbon + Interactive Formula Provenance Stepper + Benchmark Table + Collapsible 1-Hop Mini Ego-Graph + Side-by-Side Comparison Diff), and fix the `"Paper <uuid>"` fallback leak.
   - Enforce strict, leak-free `/library` **Folder Scoping** across `Knowledge Graph`, `Wiki Graph`, `Research Gaps`, and `GraphAgent` chat, surfaced via a prominent top-left Workspace Scope Pill synced with `/graph?folder=<id>`, recursive subfolder inclusion, and direct folder-to-graph navigation from `/library`.

---

## 2. Pillar A Architecture: Omnichannel Sessions & Unified Chatbot UI

### 2.1 Database Schema Extensions (`research_sessions`, `draft_messages`, `graph_messages`)

Instead of duplicating session metadata tables across modules, `ResearchSessionModel` (`research_sessions`) becomes the canonical omnichannel session index across all 3 workspaces:

1. **`research_sessions` (extended columns):**
   - `workspace_type VARCHAR(20) NOT NULL DEFAULT 'reading'` with `CheckConstraint("workspace_type IN ('reading', 'writing', 'graph')", name="ck_research_sessions_workspace_type")`.
   - `draft_id UUID NULL REFERENCES drafts(id) ON DELETE CASCADE` (set when `workspace_type = 'writing'`; nullable otherwise).
   - `folder_id UUID NULL REFERENCES folders(id) ON DELETE SET NULL` (optional scope when `workspace_type = 'graph'`).
   - Index: `idx_sessions_user_workspace_archived (user_id, workspace_type, is_archived, updated_at)`.

2. **`draft_messages` (extended column):**
   - `thread_id UUID NULL REFERENCES research_sessions(id) ON DELETE CASCADE` + index `idx_draft_messages_thread_time (thread_id, created_at)`.
   - Existing rows with `thread_id IS NULL` remain readable when querying a draft's legacy history or are lazily bound to the draft's primary Writing thread.

3. **`graph_messages` (new table, [`GraphMessageModel`](../../../apps/api/src/api/db/models/graph_message.py)):**
   - `id UUID PK`, `user_id UUID FK users(id) CASCADE`, `thread_id UUID FK research_sessions(id) CASCADE`, `folder_id UUID NULL FK folders(id) SET NULL`, `role VARCHAR(20) CHECK IN ('user', 'assistant', 'tool')`, `content TEXT`, `reasoning_trace TEXT NULL`, `tool_calls JSONB NULL`, `spotlight_data JSONB NULL`, `arxiv_candidates JSONB NULL`, `created_at TIMESTAMPTZ`.
   - Index: `idx_graph_messages_thread_time (thread_id, created_at)`.

4. **PostgreSQL & SQLite Parity:**
   - `apps/api/src/api/db/init_db.py` executes idempotent `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` and `DO $$` `CheckConstraint` updates for live PostgreSQL databases, while `Base.metadata.create_all` provisions identical tables in SQLite unit/integration tests.

### 2.2 API Contracts

1. **Unified Session CRUD & Batch Operations (`/api/v1/sessions`):**
   - `GET /api/v1/sessions` accepts `workspace_type: Literal["all", "reading", "writing", "graph"] = "all"`, `draft_id: UUID | None = None`, `folder_id: UUID | None = None`, `include_archived: bool = False`, `q: str | None = None`.
   - `POST /api/v1/sessions` accepts optional `workspace_type = "reading"`, `draft_id`, `folder_id`, returning `SessionHistoryItem` / `SessionResponseData` enriched with:
     - `workspace_type`, `draft_id`, `folder_id`, `target_route`:
       - `reading` -> `/reading/{id}`
       - `writing` -> `/writing/{draft_id}?thread={id}`
       - `graph` -> `/graph?folder={folder_id or 'all'}&thread={id}`
   - `POST /api/v1/sessions:batch-delete` (`{"ids": list[UUID]}`) -> verifies ownership per user, cascades deletion cleanly across Reading/Writing/Graph sessions without deleting underlying PDFs or Draft files.
   - `POST /api/v1/sessions:batch-archive` (`{"ids": list[UUID], "is_archived": bool}`) -> batch archive/unarchive.

2. **Writing Thread Endpoints (`/api/v1/drafts/{id}/threads`):**
   - `GET /api/v1/drafts/{id}/threads` -> list Writing sessions bound to `draft_id`.
   - `POST /api/v1/drafts/{id}/threads` -> create explicit new chat thread for a draft (`workspace_type="writing"`, `draft_id=id`).
   - `GET /api/v1/drafts/{id}/threads/{thread_id}/messages` -> chronological `DraftMessageModel` turns for that thread.
   - `POST /api/v1/drafts/{id}/chat:stream` accepts optional `thread_id: UUID | None`:
     - If `thread_id` is omitted, auto-creates (or reuses empty/initial) a `writing` thread in `research_sessions` titled from the draft title or first 6 words of prompt, emits `event: thread` (`{"thread_id": ..., "title": ...}`) early in SSE, saves user/assistant turns with `thread_id`, and bumps `research_sessions.updated_at`.

3. **Graph Thread Endpoints (`/api/v1/library/graph/threads`):**
   - `GET /api/v1/library/graph/threads` (`?folder_id=`) -> list Graph chat threads.
   - `POST /api/v1/library/graph/threads` (`{"folder_id": UUID | None, "title": str | None}`) -> create new Graph chat thread (`workspace_type="graph"`).
   - `GET /api/v1/library/graph/threads/{thread_id}/messages` -> chronological `GraphMessageModel` turns (including stored `spotlight_data`, `tool_calls`, `arxiv_candidates`).
   - `POST /api/v1/library/graph/chat:stream` accepts optional `thread_id: UUID | None`:
     - Auto-creates/updates `graph` thread in `research_sessions`, emits `event: thread`, and persists user & assistant messages + structured spotlight/arxiv metadata in `graph_messages`.

### 2.3 Frontend Unified Assistant UI & Navigation Layout

1. **Shared Chat UI Primitives (`apps/web/src/components/shared/chat/`):**
   - `UnifiedAssistantEmptyState.tsx`: Sparkle emblem, concise heading, 2x2 prompt cards (`empty-hint-chip-*`).
   - `UnifiedAssistantMessageList.tsx`: Matches `/reading` (`DashboardChatStreamView`) typography and calmness:
     - Right-aligned clean bordered white/charcoal user bubbles (`bg-white dark:bg-[#252320] border-[#e8e4dc] dark:border-[#38342c]`).
     - Left-aligned assistant layout with sparkle emblem, collapsible `Suy luận` reasoning `<details>`, subtle ReAct tool pill bar, `<AcademicMarkdownRenderer />` ALWAYS enabled (supporting `$...$` math, LaTeX/code copy, and `[[wikilink]]` handlers), optional action attachments slot, and Copy footer.
   - `UnifiedAssistantComposer.tsx`: Rounded-3xl floating pill (`max-h-[220px]` auto-resize textarea), bottom-left contextual action chips/attachment slot, bottom-right `[ModelSelectorPopover (align="right")]` + `[ReasoningPopover (align="right")]` + Send/Stop circular button. Guarantees popovers align cleanly inside right-hand split panes without clipping left-adjacent PDF or Graph views.
   - `WorkspaceThreadSwitcher.tsx`: Compact thread selector dropdown + `"+ Cuộc hội thoại mới"` trigger inside `/writing` and `/graph` assistant headers.

2. **Sidebar 3-Zone Cabinet Fix & Perplexity Filter (`DashboardTaskbar.tsx`):**
   - Convert top container to `flex-1 min-h-0 flex flex-col w-full overflow-hidden`, keep Header + Primary Nav `shrink-0`, replace rigid `max-h-[calc(100vh-340px)]` with `flex-1 min-h-0 flex flex-col`, make session scroll list `flex-1 min-h-0 overflow-y-auto`, pin footer `"View all →"` link (`shrink-0`), and keep Avatar Profile bar (`shrink-0`) guaranteed visible at all viewport heights.
   - Add Perplexity-style `Recents` header filter menu (`All`, `Reading`, `Writing`, `Graph`, `Archived`), workspace icon badges per row, and workspace-aware routing (`reading` / `writing` / `graph`).

3. **Claude-Style Session Manager (`apps/web/src/features/sessions/components/SessionsManagerPage.tsx`, route `/sessions`):**
   - Clean editorial full-page index with Search box, Workspace filter tabs (`Tất cả`, `Reading`, `Writing`, `Graph`, `Đã lưu trữ`), `[Select]` mode toggle, and `[+ Phiên mới]`.
   - When `Select` mode is active: top bar switches to `"N đã chọn"`, `[Select all]` / `[Deselect all]`, bulk `[Lưu trữ]`, bulk `[Xóa]`, and `[✕]`; each row displays a checkbox.

---

## 3. Pillar B Architecture: Provenance-First Formula Graph, Strict Subgraph Filtering & Folder Wiki

### 3.1 Extended Graph & Wiki Ontology

1. **Graph Node Types (`ck_graph_nodes_type`):**
   `('Paper', 'Method', 'Concept', 'Formula', 'Dataset', 'MetricResult')`
   - `Formula` nodes store in `metadata_json`:
     - `latex`: display/inline LaTeX equation string (e.g. `\\text{Attention}(Q,K,V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V`)
     - `variables`: `list[{"symbol": str, "meaning": str}]`
     - `bottleneck_solved`: short description of prerequisite limitation resolved
     - `paper_slug`: primary defining paper slug

2. **Graph Edge Types (`ck_graph_edges_type`):**
   `('PROPOSES', 'EVALUATED_ON', 'ACHIEVES', 'CITES', 'REQUIRES', 'DERIVES_FROM', 'SOLVES_BOTTLENECK', 'DEFINED_IN')`
   - Directed provenance chain examples:
     - `Scaled Dot-Product Attention` `--REQUIRES-->` `Bahdanau Additive Attention`
     - `Multi-Head Attention` `--DERIVES_FROM-->` `Scaled Dot-Product Attention`
     - `FlashAttention` `--SOLVES_BOTTLENECK-->` `Quadratic O(N^2) Self-Attention Memory`
     - `Formula` `--DEFINED_IN-->` `Paper` (or `Paper --PROPOSES--> Formula`)

3. **Wiki Page Types (`ck_wiki_pages_page_type`):**
   `('paper', 'formula', 'method', 'dataset', 'topic', 'research_gap', 'comparison')`
   - Structured fields in `yaml_metadata`:
     - For `paper`: `authors`, `year`, `doi`, `venue`, `prerequisite_slugs`, `derivative_slugs`, `formulas` (`[{name, latex, variables, prerequisites, solved_bottleneck}]`), `benchmarks` (`[{dataset, metric, value, unit}]`), `comparison_summary` (`{architecture, core_equation, complexity, limitation}`).
     - For `formula`: `latex`, `variables`, `prerequisite_formulas`, `derived_formulas`, `defined_in_paper_slug`.

### 3.2 Strict Folder Scoping, Subfolder Hierarchy & Metadata Hygiene

1. **Graph Endpoint (`GET /api/v1/library/graph`):**
   - Parameters: `folder_id: UUID | None = None`, `include_subfolders: bool = True`, `include_benchmarks: bool = False`.
   - **Zero-leak semantics:**
     - Resolve `scoped_folder_ids`: if `folder_id` provided, recursively traverse `FolderModel` descendants for that user when `include_subfolders=True`.
     - Fetch `scoped_doc_ids`: `DocumentModel.id` where `user_id == current_user.id` and `folder_id IN scoped_folder_ids`.
     - If `folder_id is not None` and `len(scoped_doc_ids) == 0`: **immediately return empty `LibraryGraphResponseData`** (`nodes: [], edges: [], communities: [], total_nodes: 0, total_edges: 0`).
     - Collect incident edges where `document_id IN scoped_doc_ids` OR `(source_paper_doc_id IN scoped_doc_ids AND target_paper_doc_id IN scoped_doc_ids)`.
     - Include shared `Method`/`Concept`/`Formula`/`Dataset`/`MetricResult` hub nodes **ONLY if** they are directly connected to a scoped edge or scoped Paper node (never leak unrelated hubs where `document_id IS NULL`).
   - Attach per-paper `benchmarks` and `formulas` summaries onto each `Paper` node's `metadata` so `PaperInspectionDrawer` always shows benchmarks even when `include_benchmarks=false` hides raw `Dataset`/`MetricResult` canvas nodes.

2. **Wiki Endpoints & Folder Sync:**
   - `POST /api/v1/library/wiki:compile` accepts optional `folder_id: UUID | None = None`, `include_subfolders: bool = True`. When `folder_id` is supplied, compiles pages strictly from documents in that folder subtree (never seeding global landmark papers into unrelated user folders).
   - `documents.py` & `wiki_service.py` fallback title chain: `doc.title -> cleaned filename (without extension & UUID prefix) -> extracted PDF first heading`, eliminating `"Paper <uuid>"` slug/title leaks.
   - `FolderService.assign_documents`, `remove_documents`, and `delete_folder` update `wiki_pages.folder_id` for primary pages associated with those `document_id`s.

### 3.3 Knowledge Graph Canvas Strict Subgraph Isolation & Induced Bridges

1. **Default Provenance Tabs:**
   - Primary pills: `Tất cả`, `Bài báo`, `Phương pháp & Khái niệm`, `Công thức`, plus right-side compact toggle `"Hiện Benchmark"` (`showBenchmarks`, default `false`).
   - Selecting any entity tab filters `activeNodes` strictly down to matching node types before feeding `d3-force` simulation, hit-testing (`findNodeAtPos`), and canvas draw calls — eliminating blurred `alpha = 0.08` black nodes.
2. **Induced Bridge Edge Synthesis (`apps/web/src/features/library/utils/subgraphBuilder.ts`):**
   - When filtering to `Bài báo` (`Paper` only): keep all direct `CITES` edges between visible papers, AND synthesize dashed induced `BRIDGE` edges between pairs of visible papers that share at least one hidden `Method`, `Concept`, or `Formula`, carrying human-readable `bridgeReason` tooltip (e.g., `"Chung khái niệm: Scaled Dot-Product Attention"`).
   - When filtering to `Công thức` (`Formula` only): keep `REQUIRES` / `DERIVES_FROM` edges directly connecting visible formulas AND synthesize 2-hop dashed bridges across intermediate Concepts or shared `SOLVES_BOTTLENECK` targets.
3. **`PaperInspectionDrawer.tsx` Upgrade:**
   - Renders `Công thức cốt lõi` (KaTeX), `Phả hệ & Tiền đề` (Prerequisite / Derivative links), `Bảng thực nghiệm (Benchmarks)` table, and `Mở Hồ sơ Wiki ↗`.

### 3.4 Creative `Wiki Graph` Paper Dossier & Bidirectional Canvas Sync

1. **Wiki Sub-navigation Modes:**
   - `Tất cả` | `Papers` | `Công thức & Khái niệm` | `Khoảng trống nghiên cứu` (`Khoảng trống NC`), respecting top-left `selectedFolderId`.
2. **`PaperLineageDossier.tsx` (Rendered for `page_type === "paper"`):**
   - **Evolution Ribbon:** Horizontal strip `Tiền đề (Prerequisite)` ➔ `[Current Paper]` ➔ `Kế thừa (Derivative)` with click-to-open and `"So sánh trực tiếp"` button triggering `PaperComparisonModal.tsx` (side-by-side table of Core Equation, Complexity, Key Innovation, Limitations, Benchmarks).
   - **Interactive Formula Provenance Stepper:** Step-by-step display formulas (`MathRenderer`), variable legend badges, prerequisite derivation chain, and `"Hỏi AI giải thích bước tiền đề"` CTA that opens/sends contextual prompt into `GraphAssistantPane`.
   - **Benchmark Matrix Table:** Scannable Dataset × Metric × Result table.
   - **Collapsible 1-Hop Mini Ego-Graph (`MiniEgoGraph.tsx`):** Expandable SVG graph showing strictly 1-hop ancestors, descendants, and core formulas around the active paper (click any neighbor node to navigate).
3. **`FormulaDerivationView.tsx` (Rendered for `page_type === "formula"` / `"method"`):**
   - KaTeX hero formula box + variable glossary + upstream prerequisites + downstream adaptations + defining papers + `<AcademicMarkdownRenderer />`.
4. **First-Class Folder Scope Pill & `/library` Bridge:**
   - Prominent top-left Folder Scope Pill in `WikiGraphWorkspaceView` header showing active folder (color dot + name + doc count badge) with hierarchical indented tree dropdown and URL sync (`/graph?folder=<id>`).
   - `FolderCard` and selected-folder header in `/library` add `"Xem Graph ↗"` (`navigate("/graph?folder=" + folder.id)`).

---

## 4. Verification & Compatibility Strategy

- **SQLite Test Parity:** Avoid Postgres-only SQL syntax inside shared ORM services (`GraphRAGService`, `SessionService`, `library.py`); isolate PG `ALTER TABLE` / `HNSW` / `CheckConstraint` DDL upgrades cleanly inside `dialect_name == "postgresql"` in `init_db.py`.
- **Global Verification Gates:** Every implementation phase verifies:
  1. `uv run ruff check apps/api packages/core`
  2. `uv run pytest`
  3. `npm --prefix apps/web run test -- --run`
  4. `npm --prefix apps/web run build`
