# Provenance-First Formula Knowledge Graph, Strict Subgraph Isolation, Creative Wiki Dossier & Folder Scoping Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Transform `/graph` (`Knowledge Graph` and `Wiki Graph`) into a provenance-first academic research engine featuring first-class `Formula`/`Concept` derivation chains, strict disconnected-node-free subgraph filtering with synthesized induced bridges, a creative 3-part `Paper Knowledge Lineage Dossier` in Wiki, and strict leak-free `/library` folder scoping.

**Architecture:** Backend PostgreSQL models extend `graph_nodes` (`Formula`, `Concept`), `graph_edges` (`REQUIRES`, `DERIVES_FROM`, `SOLVES_BOTTLENECK`, `DEFINED_IN`), and `wiki_pages` (`paper`, `formula`) idempotently in `init_db.py` while keeping `Paper`, `Method`, `Dataset`, and `MetricResult` intact for backward-compatible seeder/RAG tests and drawer benchmark tables. Graph and Wiki APIs resolve recursive subfolder descendants when `folder_id` is passed and eliminate orphan hub/UUID title leaks. Frontend `KnowledgeGraphCanvas` runs `d3-force` strictly on the active filtered node set plus client-synthesized dashed bridge edges (`subgraphBuilder.ts`), while `WikiGraphWorkspaceView` adds a top-left URL-synced Folder Scope Pill and renders `PaperLineageDossier` (Evolution Ribbon, KaTeX Formula Stepper, Benchmarks, and collapsible 1-Hop `MiniEgoGraph`).

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (PostgreSQL + pgvector + SQLite tests), `core/services/graph_extractor.py`, React 19, TypeScript, D3-force HTML5 Canvas, KaTeX (`MathRenderer`), TanStack Query v5, Zustand, Vitest.

**Spec:** [`docs/superpowers/specs/2026-11-08-omnichannel-sessions-and-provenance-graph-design.md`](../specs/2026-11-08-omnichannel-sessions-and-provenance-graph-design.md)

## Global Constraints

- Follow ONLY the approved Provenance-First Ontology & Strict Subgraph design in the spec; do NOT introduce separate parallel graph endpoints.
- Maintain 100% SQLite compatibility for pytest runs alongside PostgreSQL `init_db.py` `DO $$` idempotent DDL migrations.
- Preserve compatibility for existing `test_graph_4_entity_seeder.py`, `test_graph_rag_query.py`, and `test_wiki_endpoints.py`; extend tests rather than deleting existing behaviors blindly.
- Never synthesize or persist fallback `"Paper <uuid>"` titles in `wiki_pages` — resolve human-readable titles from `DocumentModel.title`, cleaned `filename`, or extracted PDF heading.
- Verification Gates after final task: `uv run ruff check apps/api packages/core`, `uv run pytest`, `npm --prefix apps/web run test -- --run`, and `npm --prefix apps/web run build`.

## Review Focus

- **Silent failure mode 1 (CheckConstraint drift):** Extending ORM `CheckConstraint` strings in `graph.py`/`wiki.py` breaks existing `test_graph_models.py`/`test_wiki_models.py` assertions AND fails in live PostgreSQL unless `init_db.py` drops and recreates `ck_graph_nodes_type`, `ck_graph_edges_type`, and `ck_wiki_pages_page_type` idempotently. Pinned verification: `apps/api/tests/test_graph_models.py` + `apps/api/tests/test_wiki_models.py`.
- **Silent failure mode 2 (Folder leak regressions):** Returning the whole library graph when a folder is empty (`if folder_id is not None and doc_ids:`), or leaking global `document_id IS NULL` hubs from unrelated folders, or reseeding global landmark papers when compiling Wiki inside a custom folder. Pinned verification: `apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py`.
- **Silent failure mode 3 (Isolated islands on strict filtering):** Filtering to `Paper` or `Formula` removes connecting `Method` nodes; without synthesized induced bridge edges (`shared Formula/Method`), papers detach into uninformative floating islands. Pinned verification: `apps/web/src/features/library/__tests__/subgraphBuilder.test.ts` + `KnowledgeGraphStrictFilter.test.tsx`.
- **Silent failure mode 4 (Wiki missing folder refetch):** Switching folder on `/graph` fails to refetch Wiki pages or Research Gaps if React Query keys omit `[selectedFolderId, includeSubfolders]`. Pinned verification: `apps/web/src/features/wiki/__tests__/FolderScopedGraphAndWiki.test.tsx`.

---

## File Map Overview

- **Backend DB & Seeding / Extraction:**
  - Modify: `apps/api/src/api/db/models/graph.py`, `apps/api/src/api/db/models/wiki.py`, `apps/api/src/api/db/init_db.py`
  - Modify: `packages/core/src/core/services/graph_extractor.py`, `apps/api/src/api/services/graph_extraction_service.py`, `apps/api/src/api/services/landmark_papers_seeder.py`, `apps/api/src/api/services/landmark_wiki_data.py`
- **Backend Scoping, Sync & Endpoints:**
  - Modify: `apps/api/src/api/v1/endpoints/library.py`, `apps/api/src/api/v1/endpoints/wiki.py`, `apps/api/src/api/v1/endpoints/documents.py`, `apps/api/src/api/services/wiki_service.py`, `apps/api/src/api/services/folder_service.py`, `apps/api/src/api/services/graph_rag_service.py`
- **Frontend Subgraph Filtering & Drawer:**
  - Create: `apps/web/src/features/library/utils/subgraphBuilder.ts`
  - Modify: `apps/web/src/features/library/types/index.ts`, `apps/web/src/features/library/api/libraryApi.ts`, `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`, `apps/web/src/features/library/components/PaperInspectionDrawer.tsx`, `apps/web/src/features/library/components/FolderCard.tsx`, `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`
- **Frontend Wiki Lineage Dossier & Folder Scope UI:**
  - Create: `apps/web/src/features/wiki/components/MiniEgoGraph.tsx`, `apps/web/src/features/wiki/components/PaperComparisonModal.tsx`, `apps/web/src/features/wiki/components/PaperLineageDossier.tsx`, `apps/web/src/features/wiki/components/FormulaDerivationView.tsx`
  - Modify: `apps/web/src/features/wiki/stores/useWikiGraphStore.ts`, `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`

---

### Task 1: Extend Graph & Wiki Check Constraints + PostgreSQL Idempotent DDL

**Files:**
- Modify: `apps/api/src/api/db/models/graph.py`
- Modify: `apps/api/src/api/db/models/wiki.py`
- Modify: `apps/api/src/api/db/init_db.py`
- Modify: `apps/api/tests/test_graph_models.py`
- Modify: `apps/api/tests/test_wiki_models.py`

**Interfaces:**
- Consumes: `GraphNodeModel`, `GraphEdgeModel`, `WikiPageModel`, `ensure_database_schema`.
- Produces: Extended allowed sets:
  - `node_type`: `('Paper', 'Method', 'Concept', 'Formula', 'Dataset', 'MetricResult')`
  - `edge_type`: `('PROPOSES', 'EVALUATED_ON', 'ACHIEVES', 'CITES', 'REQUIRES', 'DERIVES_FROM', 'SOLVES_BOTTLENECK', 'DEFINED_IN')`
  - `page_type`: `('paper', 'formula', 'method', 'dataset', 'topic', 'research_gap', 'comparison')`

- [ ] **Step 1: Update & add failing model constraint tests (`test_graph_models.py`, `test_wiki_models.py`)**
  Update the constraint string assertions to require `'Formula'`, `'Concept'`, `'REQUIRES'`, `'DERIVES_FROM'`, `'SOLVES_BOTTLENECK'`, `'DEFINED_IN'` on graph constraints and `'paper'`, `'formula'` on `ck_wiki_pages_page_type`, plus add unit tests constructing `Formula` nodes with `latex`/`variables` metadata and `DERIVES_FROM` edges.

- [ ] **Step 2: Run model tests to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_graph_models.py apps/api/tests/test_wiki_models.py -v`
  Expected: FAIL (`AssertionError` on `'Formula'`, `'DERIVES_FROM'`, `'paper'`, `'formula'` missing in check constraints).

- [ ] **Step 3: Update ORM models and `init_db.py` PG DDL**
  1. Update `ck_graph_nodes_type` and `ck_graph_edges_type` in `apps/api/src/api/db/models/graph.py`.
  2. Update `ck_wiki_pages_page_type` in `apps/api/src/api/db/models/wiki.py`.
  3. In `apps/api/src/api/db/init_db.py` (`dialect_name == "postgresql"` `DO $$` block): add idempotent `ALTER TABLE graph_nodes DROP CONSTRAINT IF EXISTS ck_graph_nodes_type; ALTER TABLE graph_nodes ADD CONSTRAINT ...`, plus identical drops+adds for `graph_edges.ck_graph_edges_type` and `wiki_pages.ck_wiki_pages_page_type`.

- [ ] **Step 4: Run tests to verify pass**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_graph_models.py apps/api/tests/test_wiki_models.py -v`
  Expected: PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/api/db/models/graph.py apps/api/src/api/db/models/wiki.py apps/api/src/api/db/init_db.py apps/api/tests/test_graph_models.py apps/api/tests/test_wiki_models.py
  git commit -m "feat(db): extend graph and wiki ontologies with Formula, Concept, Paper pages, and DAG provenance edges"
  ```

---

### Task 2: Provenance Formula & Concept Extraction + Landmark Formula DAG Seeding

**Files:**
- Modify: `packages/core/src/core/services/graph_extractor.py`
- Modify: `apps/api/src/api/services/graph_extraction_service.py`
- Modify: `apps/api/src/api/services/landmark_papers_seeder.py`
- Modify: `apps/api/src/api/services/landmark_wiki_data.py`
- Create: `apps/api/tests/test_provenance_formula_dag_seeder.py`

**Interfaces:**
- Consumes: `GraphNodeModel`, `GraphEdgeModel`, `WikiPageModel`.
- Produces: Formula extraction pipeline (`formulas`, `prerequisites`, `latex`, `variables`, `bottleneck_solved`) and seeded `Formula` nodes + `DERIVES_FROM` / `REQUIRES` / `SOLVES_BOTTLENECK` / `DEFINED_IN` chains + `paper`/`formula` Wiki pages.

- [ ] **Step 1: Write failing Formula DAG extraction & seeding test (`apps/api/tests/test_provenance_formula_dag_seeder.py`)**
  Assert:
  1. Running `seed_landmark_papers_for_user` creates `"Formula"` nodes (e.g. `"Scaled Dot-Product Attention Formula"`, `"Bahdanau Additive Attention Formula"`, `"LoRA Low-Rank Adaptation Formula"`, `"DPO Implicit Reward Loss"`) containing `metadata_json["latex"]` and `metadata_json["variables"]`, AND creates `"Paper"`, `"Method"`, `"Dataset"`, `"MetricResult"` (preserving 4-entity test compatibility).
  2. Creates provenance edges `"DERIVES_FROM"`, `"REQUIRES"`, `"DEFINED_IN"`, `"SOLVES_BOTTLENECK"` linking `LoRA`/`DPO`/`Transformer` formulas to their prerequisites.
  3. Seeds structured `paper`-type and `formula`-type Wiki pages in `wiki_pages` with `prerequisite_slugs`, `derivative_slugs`, `formulas`, and `benchmarks` inside `yaml_metadata`.
  4. `core.services.graph_extractor` fallback / structured parser handles both math formula blocks and non-math Systems/Architecture `Concept` entries gracefully without failing when zero equations exist.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_provenance_formula_dag_seeder.py apps/api/tests/test_graph_4_entity_seeder.py -v`
  Expected: `test_provenance_formula_dag_seeder.py` FAILS on missing `Formula` nodes, `DERIVES_FROM`/`REQUIRES` edges, and `paper`/`formula` wiki pages.

- [ ] **Step 3: Implement Formula/Concept extractor extensions and seeder DAG enrichment**
  1. In `packages/core/src/core/services/graph_extractor.py`: extend extracted payload dataclass/dict with `formulas: list[dict]` (`name, latex, variables, bottleneck_solved, prerequisite_names`), `concepts: list[dict]`, and typed provenance relations (`REQUIRES`, `DERIVES_FROM`, `SOLVES_BOTTLENECK`, `DEFINED_IN`), supporting architectural Systems/Distributed papers with `Concept` nodes when equations are absent.
  2. In `apps/api/src/api/services/graph_extraction_service.py`: upsert `Formula` and `Concept` hubs cleanly via `(user_id, node_type, canonical_name)`, insert provenance edges, and summarize `benchmarks` + `formulas` into the Paper node's `metadata_json` so drawers display structured tables directly.
  3. In `apps/api/src/api/services/landmark_papers_seeder.py` and `landmark_wiki_data.py`:
     - Add landmark `Formula` definitions & directed derivation DAG (`Bahdanau Attention` <- `REQUIRES` - `Scaled Dot-Product` <- `DERIVES_FROM` - `Multi-Head` / `FlashAttention`; `Transformer` <- `LoRA W = W0 + BA`; `Dense Passage Retrieval Cosine` <- `RAG Marginalized Loss`; `RLHF PPO Objective` <- `DPO Bradley-Terry Loss`).
     - Ensure every Paper node's `metadata_json` carries structured `benchmarks` (`[{dataset, metric, value, unit}]`) and `formulas` summaries.
     - Add rich `'paper'` and `'formula'` entries in `LANDMARK_WIKI_PAGES` linking `prerequisite_slugs`, `derivative_slugs`, `formulas`, and `benchmarks`.
     - Ensure idempotent re-seeding updates existing landmark `wiki_pages` metadata safely without violating unique constraints!

- [ ] **Step 4: Run extractor and seeder tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_provenance_formula_dag_seeder.py apps/api/tests/test_graph_4_entity_seeder.py apps/api/tests/test_graph_extraction_service.py -v`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add packages/core/src/core/services/graph_extractor.py apps/api/src/api/services/graph_extraction_service.py apps/api/src/api/services/landmark_papers_seeder.py apps/api/src/api/services/landmark_wiki_data.py apps/api/tests/test_provenance_formula_dag_seeder.py
  git commit -m "feat(graph): add Formula DAG provenance extraction and landmark lineage seeding"
  ```

---

### Task 3: Fix Folder Scoping Leaks, Recursive Subfolders, UUID Title Leak & Folder Sync

**Files:**
- Modify: `apps/api/src/api/v1/endpoints/library.py`
- Modify: `apps/api/src/api/v1/endpoints/wiki.py`
- Modify: `apps/api/src/api/v1/endpoints/documents.py`
- Modify: `apps/api/src/api/services/wiki_service.py`
- Modify: `apps/api/src/api/services/folder_service.py`
- Modify: `apps/api/src/api/services/graph_rag_service.py`
- Create: `apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py`

**Interfaces:**
- Consumes: `FolderModel`, `DocumentModel`, `GraphNodeModel`, `GraphEdgeModel`, `WikiPageModel`.
- Produces:
  - `GET /api/v1/library/graph?folder_id=&include_subfolders=true&include_benchmarks=false`
  - `GET /api/v1/library/wiki?folder_id=&include_subfolders=true`
  - `POST /api/v1/library/wiki:compile` with optional `{"folder_id": UUID | null, "include_subfolders": true}`
  - Automatic `wiki_pages.folder_id` propagation in `FolderService` and clean non-UUID paper title fallback helper.

- [ ] **Step 1: Write failing folder-isolation & UUID hygiene tests (`apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py`)**
  Assert:
  1. Empty folder `GET /api/v1/library/graph?folder_id={empty_id}` returns `nodes: []`, `edges: []`, `total_nodes: 0` (even when user has seeded papers in other folders!).
  2. Folder A (`AI`) papers + hubs vs Folder B (`Architecture`) papers + hubs: requesting `folder_id=A` never returns Paper or orphan `Method`/`Formula`/`Dataset` hubs belonging exclusively to Folder B.
  3. Parent folder `Systems` containing child folder `Architecture` with `doc_arch`: `GET /api/v1/library/graph?folder_id={systems_id}&include_subfolders=true` includes `doc_arch`, while `include_subfolders=false` excludes it.
  4. Default `include_benchmarks=false` excludes `Dataset` & `MetricResult` canvas nodes while keeping `benchmarks` inside `Paper.metadata`, and `include_benchmarks=true` includes raw `Dataset` & `MetricResult` nodes.
  5. Moving `doc_1` into Folder B via `FolderService.assign_documents` updates primary `WikiPageModel.folder_id` for `doc_1` to Folder B; deleting Folder B resets `wiki_pages.folder_id` to `None`.
  6. Auto-compiling a document whose `doc.title` is `None` and `filename` is `"Attention_Mechanism.pdf"` produces title `"Attention Mechanism"` (never `"Paper <uuid>"`).
  7. `POST /api/v1/library/wiki:compile` with `{"folder_id": folder_id}` compiles ONLY documents in that folder subtree instead of injecting global landmarks.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py -v`
  Expected: FAIL on empty-folder leak, cross-folder hub leak, `Paper <uuid>` title, and missing `folder_id` sync.

- [ ] **Step 3: Implement strict subfolder scoping, UUID-safe titles, and folder lifecycle sync**
  1. Add helper `get_descendant_folder_ids(db, user_id, folder_id, include_subfolders=True) -> set[UUID]` using breadth-first query on user's `FolderModel` rows (100% SQLite & PostgreSQL compatible, loop-guarded against cycles).
  2. Fix `get_library_graph` in `apps/api/src/api/v1/endpoints/library.py`:
     - When `folder_id` is supplied: resolve `doc_ids` across `scoped_folder_ids`. If `not doc_ids`: return empty `LibraryGraphResponseData(nodes=[], edges=[], communities=[], total_nodes=0, total_edges=0)` immediately!
     - Query edges scoped strictly to `document_id.in_(doc_ids)` OR both endpoints inside scoped `Paper` nodes.
     - Collect shared hub IDs (`Method`, `Concept`, `Formula`, `Dataset`, `MetricResult`) ONLY from those scoped edges + scoped Paper nodes (never bare `document_id IS NULL` scan!).
     - Attach per-paper `benchmarks` and `formulas` metadata from incident edges/nodes BEFORE filtering out `Dataset`/`MetricResult` when `include_benchmarks=False`.
     - Recompute `communities` strictly on the returned node set.
  3. Create `resolve_clean_paper_title(title: str | None, filename: str | None, first_chunk_text: str | None = None) -> str` in `apps/api/src/api/services/wiki_service.py`:
     - Prefer non-empty `title` (unless matching `"Paper <uuid>"`).
     - Next strip `.pdf`, replace `_`/`-` with spaces, strip leading UUID hashes from `filename`.
     - Next inspect first non-empty heading line from `first_chunk_text`.
     - Replace `f"Paper {document_id}"` in `documents.py` line 594 and `wiki_service.py` with `resolve_clean_paper_title(...)`.
  4. Update `apps/api/src/api/v1/endpoints/wiki.py`:
     - `GET /library/wiki` supports `include_subfolders: bool = Query(default=True)`.
     - `POST /library/wiki:compile` accepts optional `CompileWikiRequest` (`folder_id`, `include_subfolders`). When `folder_id` is provided, compile exclusively documents in that folder subtree; only call global `seed_landmark_papers_for_user` when `folder_id is None` AND user has zero documents anywhere.
  5. Update `FolderService.assign_documents`, `remove_documents`, `delete_folder` in `apps/api/src/api/services/folder_service.py` to synchronize `WikiPageModel.folder_id` via document ID match in `yaml_metadata` / tracked `source_document_id`. (Store `source_document_id` cleanly in `yaml_metadata` when compiling paper/method wiki pages, matching both `yaml_metadata["source_document_id"]` or matching document ID safely in Python/ORM for SQLite+PG parity).
  6. Update `GraphRAGService.query_graph` in `graph_rag_service.py` to include descendant subfolder doc IDs when `folder_id` is passed.

- [ ] **Step 4: Run folder scoping & graph/wiki regression tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py apps/api/tests/test_graph_rag_query.py apps/api/tests/test_wiki_endpoints.py apps/api/tests/test_wiki_service.py -v`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/api/v1/endpoints/library.py apps/api/src/api/v1/endpoints/wiki.py apps/api/src/api/v1/endpoints/documents.py apps/api/src/api/services/wiki_service.py apps/api/src/api/services/folder_service.py apps/api/src/api/services/graph_rag_service.py apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py
  git commit -m "fix(graph): enforce leak-free folder scoping, subfolder inclusion, and UUID-free wiki titles"
  ```

---

### Task 4: Induced Bridge Edge Synthesizer & Provenance Graph Filter Utility (`subgraphBuilder.ts`)

**Files:**
- Modify: `apps/web/src/features/library/types/index.ts`
- Modify: `apps/web/src/features/library/api/libraryApi.ts`
- Create: `apps/web/src/features/library/utils/subgraphBuilder.ts`
- Create: `apps/web/src/features/library/__tests__/subgraphBuilder.test.ts`

**Interfaces:**
- Consumes: `LibraryGraphNode[]`, `LibraryGraphEdge[]`.
- Produces: `buildFilteredSubgraph(rawNodes, rawEdges, { entityType, showBenchmarks, searchQuery }) -> { nodes, edges, counts }` with strict type removal and synthesized `BRIDGE` edges carrying `bridgeReason` and `bridgeCount`.

- [ ] **Step 1: Write failing unit tests (`apps/web/src/features/library/__tests__/subgraphBuilder.test.ts`)**
  Assert:
  1. When `entityType === "all"` and `showBenchmarks === false`, `Dataset` and `MetricResult` nodes are excluded from `nodes` while `Paper`, `Method`, `Concept`, `Formula` are kept; when `showBenchmarks === true`, `Dataset` & `MetricResult` appear.
  2. When `entityType === "Paper"`, `nodes` contains ONLY `Paper` nodes (0 `Method`, 0 `Formula`, 0 `Dataset`).
  3. Given Paper A & Paper B both connected via hidden `Formula` `"Scaled Dot-Product"` (without direct `CITES` edge), filtering to `entityType === "Paper"` synthesizes 1 induced `BRIDGE` edge `{ source: A, target: B, relation: "BRIDGE", isBridge: true, bridgeReason: "Chung công thức/khái niệm: Scaled Dot-Product" }`.
  4. Filtering to `entityType === "Formula"` keeps ONLY `Formula` nodes, preserves direct `DERIVES_FROM`/`REQUIRES` edges between them, and synthesizes 2-hop bridges when two formulas share an intermediate Concept or bottleneck.
  5. Search filtering narrows strictly without leaving dangling self-loops.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/library/__tests__/subgraphBuilder.test.ts --run`
  Expected: FAIL (`Cannot find module '../utils/subgraphBuilder'`).

- [ ] **Step 3: Implement `subgraphBuilder.ts` & frontend types**
  1. Update `apps/web/src/features/library/types/index.ts`: extend `GraphNodeType` & `GraphEdgeType` with `"Concept" | "Formula"` and `"REQUIRES" | "DERIVES_FROM" | "SOLVES_BOTTLENECK" | "DEFINED_IN"`, and extend `LibraryGraphEdge` / `LibraryGraphNode` with optional `isBridge?: boolean`, `bridgeReason?: string`, `bridgeCount?: number`, `benchmarks?: Array<{ dataset: string; metric: string; value: number | string; unit?: string }>`, and `formulas?: Array<{ name: string; latex?: string; prerequisites?: string[]; bottleneck_solved?: string }>`.
  2. Create `apps/web/src/features/library/utils/subgraphBuilder.ts`: implement deterministic O(V + E) adjacency scanner synthesizing deduplicated undirected/directed `BRIDGE` edges (aggregating multiple shared concepts/formulas into concise `bridgeReason` label + `bridgeCount` weight) when `entityType` excludes intermediate hubs (`"Paper"`, `"Formula"`, `"Method"`).
  3. Compute accurate `counts` (`all`, `Paper`, `Method` = Method+Concept, `Formula`, `Benchmark` = Dataset+MetricResult).

- [ ] **Step 4: Run tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/library/__tests__/subgraphBuilder.test.ts --run`
  Expected: PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/features/library/types/index.ts apps/web/src/features/library/utils/subgraphBuilder.ts apps/web/src/features/library/__tests__/subgraphBuilder.test.ts
  git commit -m "feat(graph): implement strict subgraph isolation and induced bridge edge synthesis"
  ```

---

### Task 5: `KnowledgeGraphCanvas` Strict Subgraph Filtering & `PaperInspectionDrawer` Provenance Upgrade

**Files:**
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- Modify: `apps/web/src/features/library/components/PaperInspectionDrawer.tsx`
- Modify: `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`
- Create: `apps/web/src/features/library/__tests__/KnowledgeGraphStrictFilter.test.tsx`

**Interfaces:**
- Consumes: `buildFilteredSubgraph`, `MathRenderer`, `LibraryGraphNode`, `LibraryGraphEdge`.
- Produces: Provenance-First `KnowledgeGraphCanvas` (tabs: `Tất cả`, `Bài báo`, `Phương pháp & Khái niệm`, `Công thức` + opt-in `"Hiện Benchmark"` toggle) running `d3-force` strictly on active nodes + dashed bridge rendering, and upgraded `PaperInspectionDrawer` showing Formula KaTeX cards, Provenance links, and Benchmark Table.

- [ ] **Step 1: Write/update failing canvas & drawer tests**
  1. In `apps/web/src/features/library/__tests__/KnowledgeGraphStrictFilter.test.tsx`:
     - Verify clicking `Bài báo` removes `Method` & `Formula` nodes completely from active canvas state (`data-visible-node-types="Paper"`, node counter badge updates cleanly to `N đỉnh` matching ONLY `Paper` count, NOT `59 đỉnh` blurred ghost nodes!).
     - Verify dashed bridge edge counter/label reflects synthesized bridges when two papers share a hidden formula.
     - Verify `Công thức` tab renders Formula count & switches strict view to Formula DAG.
     - Verify `PaperInspectionDrawer` renders KaTeX formula block (`math-renderer` / `.katex`) and Benchmark table (`WMT 2014`, `BLEU`, `28.4`) for selected Paper!
  2. Update `KnowledgeGraphCanvas.test.tsx` lines 151–161 to reflect the new provenance-first filter pills (`Tất cả`, `Bài báo`, `Phương pháp & Khái niệm`, `Công thức` + `"Dataset & Chỉ số"` toggle) while keeping community filter and wheel pan tests intact.

- [ ] **Step 2: Run tests to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/library/__tests__/KnowledgeGraphStrictFilter.test.tsx src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx --run`
  Expected: FAIL.

- [ ] **Step 3: Implement strict `KnowledgeGraphCanvas` & provenance `PaperInspectionDrawer`**
  1. In `KnowledgeGraphCanvas.tsx`:
     - Add `Formula` (`#0891b2` cyan, `∑` / Sigma icon glyph) and `Concept` (`#0d9488` teal) styles to `NODE_TYPE_COLORS`.
     - Replace flat `rawNodes` simulation input with memoized `filteredSubgraph = useMemo(() => buildFilteredSubgraph(...), [rawNodes, rawEdges, selectedEntityType, showBenchmarks, searchQuery])`.
     - Run `d3.forceSimulation` ONLY over `filteredSubgraph.nodes` and `filteredSubgraph.edges` so hidden entities NEVER participate in physics, hit-testing (`findNodeAtPos`), or rendering!
     - Keep `alpha` dimming ONLY for in-mode hover (`activeHoverId`), selected community (`selectedCommunityId`), and AI `spotlightNodeIds`.
     - Render `edge.isBridge` as dashed curved/straight teal lines (`ctx.setLineDash([5, 4])`), and display edge hover tooltip (`bridgeReason` or provenance relation) at cursor when pointer hovers near midpoint of active/bridge edge!
     - Expose `data-visible-node-count`, `data-visible-edge-count`, and active node types on canvas DOM attributes (`data-active-filter`) for deterministic accessibility and tests, and update top-right counter to show `filteredSubgraph.nodes.length` đỉnh • `filteredSubgraph.edges.length` liên kết!
  2. In `PaperInspectionDrawer.tsx`:
     - Render `Công thức cốt lõi` section using `<MathRenderer />` for each formula stored in `node.metadata.formulas` (or adjacent `Formula` nodes passed via props).
     - Render `Phả hệ trích dẫn & Tiến đề` section listing adjacent `REQUIRES`/`CITES` incoming/outgoing links.
     - Render compact responsive `Bảng Kết quả Thực nghiệm` table (`Dataset | Metric | Score`) from `node.metadata.benchmarks` (replacing clutter previously dumped onto graph nodes!).

- [ ] **Step 4: Run canvas & drawer tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/library --run`
  Expected: All Library & Canvas tests PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/features/library
  git commit -m "feat(graph): strict subgraph filtering, Formula DAG visuals, and Benchmark drawer tables"
  ```

---

### Task 6: Top-Left Folder Scope Pill, Hierarchical Folder Tree, URL Sync & `/library` Bridge

**Files:**
- Modify: `apps/web/src/features/library/api/libraryApi.ts`
- Modify: `apps/web/src/features/wiki/stores/useWikiGraphStore.ts`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/library/components/FolderCard.tsx`
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`
- Create: `apps/web/src/features/wiki/__tests__/FolderScopedGraphAndWiki.test.tsx`

**Interfaces:**
- Consumes: `useFoldersListQuery`, `libraryApi`, `useSearchParams`, `useWikiGraphStore`.
- Produces: URL-synced `/graph?folder=<id>` top-left Workspace Scope Pill (showing indented folder hierarchy + `includeSubfolders` toggle), React Query keys scoped to `[folderId, includeSubfolders]`, and `"Xem Graph ↗"` triggers on `/library` folders.

- [ ] **Step 1: Write failing folder-scoping & URL sync tests (`apps/web/src/features/wiki/__tests__/FolderScopedGraphAndWiki.test.tsx`)**
  Assert:
  1. Mounting `<WikiGraphWorkspaceView />` inside `<MemoryRouter initialEntries={["/graph?folder=folder-arch"]}>` initializes `selectedFolderId === "folder-arch"` and calls BOTH `libraryApi.getLibraryGraph("folder-arch", true, ...)` AND `libraryApi.listWikiPages("folder-arch", true)` AND `libraryApi.getResearchGaps("folder-arch")`.
  2. Clicking top-left `folder-scope-pill` dropdown and picking another folder (`folder-ai`) updates `?folder=folder-ai`, resets `activeWikiSlug`, and refetches graph + wiki + gaps strictly for `folder-ai`.
  3. Clicking `"Xem Graph ↗"` on `FolderCard` in `/library` stops propagation (doesn't merely open folder list) and navigates to `/graph?folder={folder.id}`.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/wiki/__tests__/FolderScopedGraphAndWiki.test.tsx --run`
  Expected: FAIL (`listWikiPages` called with 0 args, `folder-scope-pill` not found).

- [ ] **Step 3: Implement folder scoping across API client, Store, `/graph` header, and `/library` cards**
  1. In `apps/web/src/features/library/api/libraryApi.ts`:
     - Update `getLibraryGraph(folderId?: string | null, includeSubfolders = true, includeBenchmarks = false)`.
     - Update `listWikiPages(folderId?: string | null, includeSubfolders = true)` appending `?folder_id=...&include_subfolders=...`.
     - Update `compileWikiPages(folderId?: string | null, includeSubfolders = true)` sending JSON body `{ folder_id: folderId ?? null, include_subfolders: includeSubfolders }` when scoped.
     - Keep `getResearchGaps(folderId?: string | null)` forwarding `folder_id`.
  2. In `apps/web/src/features/wiki/stores/useWikiGraphStore.ts`: hold `selectedFolderId`, `includeSubfolders` (default `true`), resetting active node/wiki selection cleanly on folder switch.
  3. In `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`:
     - Replace buried right `<select>` with a sleek **Top-Left Workspace Scope Pill** (`data-testid="folder-scope-pill"`) right beside the `Knowledge Graph | Wiki Graph` segmented tabs! Shows colored folder dot + folder name (`"Toàn bộ thư viện"` vs selected folder name) + dropdown displaying indented parent->child hierarchy (`parent_id` tree) + checkbox `"Bao gồm thư mục con"`.
     - Read/write URL param `?folder=` via `useSearchParams()`.
     - Update React Query keys to include `[selectedFolderId, includeSubfolders]` across `getLibraryGraph`, `listWikiPages`, and `getResearchGaps`, and pass `selectedFolderId` to `compileWikiPages` + `GraphAssistantPane`.
  4. In `FolderCard.tsx` and `LibraryWorkspaceView.tsx`: add compact icon+label button `"Xem Graph ↗"` (`data-testid="folder-open-graph-${folder.id}"`, `onClick={(e) => { e.stopPropagation(); navigate(\`/graph?folder=${folder.id}\`); }}`) plus header button inside expanded folder view!

- [ ] **Step 4: Run folder sync tests + existing Library folder tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/wiki/__tests__/FolderScopedGraphAndWiki.test.tsx src/features/library/__tests__/FolderCardsAndCrud.test.tsx --run`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/features/library/api/libraryApi.ts apps/web/src/features/library/components/FolderCard.tsx apps/web/src/features/library/components/LibraryWorkspaceView.tsx apps/web/src/features/wiki/stores/useWikiGraphStore.ts apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/wiki/__tests__/FolderScopedGraphAndWiki.test.tsx
  git commit -m "feat(graph): add URL-synced Workspace Folder Scope Pill and /library direct Graph launch"
  ```

---

### Task 7: Creative `Wiki Graph` Split Modes, `PaperLineageDossier`, `FormulaDerivationView`, `MiniEgoGraph` & `PaperComparisonModal`

**Files:**
- Create: `apps/web/src/features/wiki/components/MiniEgoGraph.tsx`
- Create: `apps/web/src/features/wiki/components/PaperComparisonModal.tsx`
- Create: `apps/web/src/features/wiki/components/PaperLineageDossier.tsx`
- Create: `apps/web/src/features/wiki/components/FormulaDerivationView.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`
- Create: `apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx`

**Interfaces:**
- Consumes: `WikiPageItem`, `MathRenderer`, `AcademicMarkdownRenderer`, `useWikiGraphStore.setPendingAssistantPrompt`.
- Produces: Split Wiki sub-navigation (`Tất cả`, `Papers`, `Công thức & Khái niệm`, `Khoảng trống nghiên cứu`), `PaperLineageDossier` (Evolution Ribbon + Interactive Formula Stepper + Benchmarks + Collapsible 1-Hop `MiniEgoGraph` + `PaperComparisonModal`), and `FormulaDerivationView`.

- [ ] **Step 1: Write failing tests (`apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx` and update `WikiGraphWorkspaceView.test.tsx`)**
  1. In `PaperLineageDossier.test.tsx`:
     - Assert Evolution Ribbon renders `Tiền đề (Bahdanau Attention)` -> `Current Paper (Attention Is All You Need)` -> `Kế thừa (BERT, GPT-3)` and clicking a link invokes `onSelectSlug`.
     - Assert Interactive Formula Stepper renders KaTeX formula card, variable legend items (`Q`, `K`, `V`, `d_k`), prerequisite link, and clicking `"Hỏi AI giải thích bước tiền đề"` dispatches structured prompt to `GraphAssistantPane` (`setPendingAssistantPrompt`).
     - Assert `MiniEgoGraph` starts collapsed or toggleable via `"Mở rộng sơ đồ 1-hop"` button, and toggling renders 1-hop SVG nodes & edges cleanly.
     - Assert clicking `"So sánh trực tiếp"` opens `PaperComparisonModal` rendering comparison columns side by side.
     - Assert `FormulaDerivationView` renders KaTeX equation hero + upstream prerequisite chain + downstream adaptations for `page_type === "formula"`.
  2. Update `WikiGraphWorkspaceView.test.tsx` lines 106–116 to verify the new split tabs (`Tất cả`, `Papers`, `Công thức & Khái niệm`, `Khoảng trống nghiên cứu`) and verify filtering between `Papers` and `Công thức & Khái niệm`.

- [ ] **Step 2: Run tests to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/wiki/__tests__/PaperLineageDossier.test.tsx src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx --run`
  Expected: FAIL.

- [ ] **Step 3: Build creative Wiki components & wire `WikiGraphWorkspaceView`**
  1. Build `MiniEgoGraph.tsx`: clean collapsible accordion card (`defaultOpen = false`) rendering a compact SVG 3-column or radial 1-hop graph (`Prerequisites` -> `Center Active Paper` -> `Derivatives` + connected `Formulas/Methods` below), clickable nodes navigating `onSelectSlug` or opening on Knowledge Graph.
  2. Build `PaperComparisonModal.tsx`: accessible comparison dialog allowing Scholar to pick another paper from the scoped Wiki/Library and compare `Core Formula`, `Computational Complexity`, `Breakthrough`, `Limitation`, and `Benchmarks` side by side.
  3. Build `PaperLineageDossier.tsx`: composes Header Metadata + Quick CTAs (`Mở trên Graph`, `So sánh trực tiếp`), Evolution Ribbon (`Tiền đề -> Hiện tại -> Kế thừa`), Interactive Formula Provenance Stepper (`MathRenderer` + variable glossary + `"Hỏi AI giải thích bước tiền đề"`), Benchmark Table, collapsible `MiniEgoGraph`, and `<AcademicMarkdownRenderer />` extended notes.
  4. Build `FormulaDerivationView.tsx`: Hero KaTeX formula box + Variables table + Prerequisite Chain (`Phải hiểu trước`) + Downstream Derivatives + Defining Papers + `<AcademicMarkdownRenderer />`.
  5. Wire into `WikiGraphWorkspaceView.tsx` + connect `GraphAssistantPane.tsx` to watch `pendingAssistantPrompt` in `useWikiGraphStore` and auto-submit (opening pane if collapsed!).

- [ ] **Step 4: Run ALL Wiki tests + Full Monorepo Verification Gates**
  Run:
  ```bash
  cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar
  uv run ruff check apps/api packages/core
  uv run pytest
  npm --prefix apps/web run test -- --run
  npm --prefix apps/web run build
  ```
  Expected: Ruff 0 errors, all Pytest suites PASS, all Vitest suites PASS, Vite build PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/features/wiki
  git commit -m "feat(wiki): add split Paper/Formula modes, Knowledge Lineage Dossier, and Mini Ego-Graph"
  ```
