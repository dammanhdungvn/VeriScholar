# Large-Scale Library Seeding, Folder Pagination, Graph Verification & AI Co-Author Writing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Seed 100 academic papers categorized across 5 research folders into account `dungdam.gg15@gmail.com`, implement server-backed folder pagination in `/library`, verify Knowledge Graph & `GraphAgent` synthesis on the 100-paper corpus, and execute an automated AI writing verification generating ~10 paper drafts exclusively via `LatexCoauthorAgent`.

**Architecture:** Backend `DocumentService.list_documents` receives optional `folder_id` filtering for strict server-side pagination. A dedicated academic seeder populates 100 papers and knowledge graph entities for `dungdam.gg15@gmail.com`. Frontend `LibraryWorkspaceView` displays enhanced pagination controls (page size selector, jump-to-page). `/graph` and `GraphAgent` are verified for latency and response quality. A test harness drives `LatexCoauthorAgent` through 10 distinct paper drafting tasks, verifying autonomous LaTeX authoring and compilation.

**Tech Stack:** FastAPI, SQLAlchemy (PostgreSQL + pgvector), React 19, TypeScript, Tailwind CSS, TanStack Query, Pytest, Vitest.

**Spec:** [docs/PRODUCT_NORTH_STAR.md](../../PRODUCT_NORTH_STAR.md) (P2.1 - P2.4, P3.1 - P3.4) and [.agents/AGENTS.md](../../../.agents/AGENTS.md).

## Global Constraints

- Target User: `dungdam.gg15@gmail.com` (UUID `86e50ea5-fb9b-4aff-a1ae-319857e6c8a4`), password `Dung1235@`.
- AI Authoring Rule: Writing test must NOT write code manually; drafts must be generated exclusively by invoking `LatexCoauthorAgent` (`stream_chat_assist`).
- 4 Official Models Only: `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`.
- Server-Side Pagination: Document pagination must execute at SQL level with `LIMIT` and `OFFSET`, never in-memory slicing after fetching all rows.
- 4 Verification Gates must pass with 100% exit code 0 on completion.

## Review Focus

1. Folder-Specific Pagination: Changing folders in `/library` must reset current page to 1 and query the database with the active `folder_id` so total pages and items match the selected folder exactly.
2. Large Graph Performance: Ensure `/api/v1/library/graph` handles 100+ documents and several hundred citation/concept edges without timing out or crashing WebGL canvas.
3. AI Co-Author Reliability: The automated 10-paper drafting loop must handle streaming SSE events gracefully, verify that each draft's LaTeX content is updated and compiles without fatal LaTeX syntax errors.
4. Concurrency & Versioning: Multi-draft creation must respect draft versioning (`version: int`) and optimistic concurrency controls.
5. Zero DB Junk / Clean Rollout: Seeded papers must possess valid metadata (title, authors, year, abstract, DOI) and proper `is_persistent = True` flags so they appear in library listings.

---

### Task 1: Server-Side Folder-Aware Pagination in `/library`

**Files:**
- Modify: `apps/api/src/api/services/document_service.py`
- Modify: `apps/api/src/api/v1/endpoints/documents.py`
- Modify: `apps/api/tests/test_library_endpoints.py`
- Modify: `apps/web/src/features/documents/hooks/useDocumentQueries.ts`
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`
- Modify: `apps/web/src/features/library/__tests__/LibraryWorkspaceView.test.tsx`

**Interfaces:**
- Consumes: `list_documents(user_id, db, page, per_page, status_filter, search, star, folder_id: UUID | None)`.
- Produces: Server-paginated documents list supporting `folder_id`, page size options (12, 24, 48), and page navigation.

- [ ] **Step 1: Write failing tests for server-side folder pagination in backend**

In `apps/api/tests/test_library_endpoints.py`:
```python
@pytest.mark.asyncio
async def test_list_documents_with_folder_id_filters_correctly(client: AsyncClient, test_user_token: str, db: AsyncSession):
    # Create folder and documents
    # Query /api/v1/documents?folder_id={folder_id}&page=1&per_page=10
    # Verify only documents belonging to folder are returned and meta.total matches folder doc count
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/test_library_endpoints.py -k "test_list_documents_with_folder_id_filters_correctly" -v`
Expected: FAIL

- [ ] **Step 3: Implement `folder_id` query support in backend and frontend**

1. In `apps/api/src/api/services/document_service.py`:
   - Add `folder_id: UUID | None = None` to `list_documents`.
   - Add `if folder_id is not None: where_clauses.append(DocumentModel.folder_id == folder_id)` to SQL query.
2. In `apps/api/src/api/v1/endpoints/documents.py`:
   - Add `folder_id: UUID | None = Query(None, description="Optional folder UUID filter")` to `list_documents`.
   - Pass `folder_id=folder_id` to `service.list_documents`.
3. In `apps/web/src/features/documents/hooks/useDocumentQueries.ts`:
   - Add `folder_id?: string | null` to `DocumentsListParams`.
   - Pass `folder_id` in query params and query key.
4. In `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`:
   - Pass `folder_id: activeTab === "folders" ? selectedFolderId : undefined` to `useDocumentsList`.
   - Add page size selector (`12`, `24`, `48` per page) and improved pagination bar with page numbers.
   - Reset `currentPage` to 1 whenever `activeTab` or `selectedFolderId` changes.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest apps/api/tests/test_library_endpoints.py -k "folder" -v`
Run: `npm --prefix apps/web run test src/features/library`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/document_service.py apps/api/src/api/v1/endpoints/documents.py apps/api/tests/test_library_endpoints.py apps/web/src/features/documents/hooks/useDocumentQueries.ts apps/web/src/features/library/components/LibraryWorkspaceView.tsx apps/web/src/features/library/__tests__/LibraryWorkspaceView.test.tsx
git commit -m "feat(library): add server-side folder pagination and enhanced page navigation controls"
```

---

### Task 2: Large-Scale Academic Paper Seeder (100 Papers & Multi-Disciplinary Folders)

**Files:**
- Create: `apps/api/src/api/scripts/seed_large_library.py`
- Modify: `apps/api/tests/test_landmark_papers_seeding.py`

**Interfaces:**
- Consumes: `dungdam.gg15@gmail.com` user ID (`86e50ea5-fb9b-4aff-a1ae-319857e6c8a4`).
- Produces: 5 research folders, 100 persistent scholarly documents, chunks, graph nodes, and citation edges in PostgreSQL.

- [ ] **Step 1: Write seeder script with 100 authentic papers across 5 domains**

In `apps/api/src/api/scripts/seed_large_library.py`:
- Domains & Folders:
  1. `Artificial Intelligence & Foundation Models` (20 papers: Transformers, GPT, LLaMA, RLHF, DPO, MoE, Mamba, Diffusion, CLIP, LoRA, etc.)
  2. `Software Engineering & Programming Languages` (20 papers: LLM code generation, automated program repair, type inference, AST embedding, Rust verification, fuzzing, etc.)
  3. `Computer Vision & Multimodal Perception` (20 papers: ResNet, Vision Transformer, SAM, NeRF, Stable Diffusion, YOLOv10, Mask R-CNN, etc.)
  4. `Distributed Systems & Cloud Computing` (20 papers: Raft, Spanner, MapReduce, Borg, Kubernetes scheduling, Ray distributed AI, vLLM PagedAttention, etc.)
  5. `Information Retrieval & Graph Intelligence` (20 papers: Dense Passage Retrieval, ColBERT, Graph Convolutional Networks, Graph Attention Networks, GraphRAG, BM25+Vector Hybrid, etc.)
- For each paper:
  - Generate title, authors list, year, venue, abstract, DOI, content hash, file size, pages metadata.
  - Insert into `documents` table with `is_persistent = True`, `status = 'completed'`, assigned `folder_id`.
  - Insert corresponding graph node in `knowledge_graph_nodes` and citation edges between related papers.
- Provide CLI entrypoint: `uv run python -m api.scripts.seed_large_library`.

- [ ] **Step 2: Run seeder script and verify 100 documents in database**

Run: `uv run python -m api.scripts.seed_large_library`
Expected: Output confirms 5 folders and 100 papers seeded successfully.

- [ ] **Step 3: Write test asserting 100 papers and pagination across folders**

In `apps/api/tests/test_landmark_papers_seeding.py`:
```python
@pytest.mark.asyncio
async def test_large_library_seeding_count_and_folder_distribution(db: AsyncSession):
    # Query database for user dungdam.gg15@gmail.com
    # Verify count >= 100
    # Verify at least 5 folders with >= 15 papers each
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_landmark_papers_seeding.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/scripts/seed_large_library.py apps/api/tests/test_landmark_papers_seeding.py
git commit -m "feat(library): seed 100 multi-disciplinary academic papers across 5 research folders"
```

---

### Task 3: Verify Knowledge Graph & `GraphAgent` on 100-Paper Corpus

**Files:**
- Create: `apps/api/tests/test_large_graph_agent_verification.py`

**Interfaces:**
- Consumes: `/api/v1/library/graph`, `GraphAgent.execute_turn()`, `GraphRagRouter`.
- Produces: Verified graph visualization data payload and accurate multi-hop answers from `GraphAgent`.

- [ ] **Step 1: Write integration tests for `/library/graph` and `GraphAgent`**

In `apps/api/tests/test_large_graph_agent_verification.py`:
- Test 1: Query `/api/v1/library/graph` for user `dungdam.gg15@gmail.com`. Assert response time < 500ms, total nodes >= 100, edges > 100, communities >= 4.
- Test 2: Execute `GraphAgent` query: `"Explain the evolution from Attention to modern Sparse Mixture of Experts across the papers in the library."`
  - Assert agent queries `search_knowledge_graph` or `get_library_graph`.
  - Assert response includes citations (`[Cite:...]` or `[[...]]`) referencing actual papers in the library.
- Test 3: Execute `GraphAgent` research gap synthesis: `"What are the key open bottlenecks in linear attention and KV-cache compression?"`
  - Assert response identifies known quadratic memory bottlenecks.

- [ ] **Step 2: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_large_graph_agent_verification.py -v`
Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add apps/api/tests/test_large_graph_agent_verification.py
git commit -m "test(graph): verify knowledge graph scaling and GraphAgent multi-hop synthesis on 100-paper corpus"
```

---

### Task 4: Autonomous AI `/writing` Automation for ~10 Papers via `LatexCoauthorAgent`

**Files:**
- Create: `apps/api/src/api/scripts/verify_ai_writing_coauthor.py`
- Create: `apps/api/tests/test_ai_writing_coauthor_batch.py`

**Interfaces:**
- Consumes: `DraftService.stream_chat_assist`, `LatexCoauthorAgent`, `CLSILatexCompiler`.
- Produces: 10 distinct research manuscripts in `/writing`, written by AI Co-Author, compiled into PDF without manual code authoring.

- [ ] **Step 1: Implement autonomous AI writing runner script**

In `apps/api/src/api/scripts/verify_ai_writing_coauthor.py`:
- Authenticate / resolve user `dungdam.gg15@gmail.com`.
- Define 10 distinct academic paper prompts:
  1. `Survey on Diffusion Models in Image Generation`
  2. `Comparative Analysis of KV-Cache Compression Techniques`
  3. `Reinforcement Learning from Human Feedback vs Direct Preference Optimization`
  4. `Formal Verification of Smart Contracts using SMT Solvers`
  5. `Retrieval-Augmented Generation: Hallucination Mitigation Architectures`
  6. `State Space Models: Mamba vs Transformer Efficiency`
  7. `Memory-Efficient Training: LoRA and QLoRA Evaluation`
  8. `Graph Neural Networks for Molecule Generation`
  9. `Zero-Knowledge Proofs in Distributed Storage`
  10. `Automated Program Repair with Large Language Models`
- For each paper:
  - Create a new draft via `draft_service.create_draft()`.
  - Send structured instruction prompt to `draft_service.stream_chat_assist()` requesting full manuscript structuring (Title, Abstract, Introduction with citations, Methodology, Equations, Booktabs comparison table).
  - Collect streaming events, extract final LaTeX content, and compile via `CLSILatexCompiler`.
  - Verify compile status (`status == 'success'`, PDF bytes generated, no fatal errors).
- Print execution summary report.

- [ ] **Step 2: Execute script and verify 10 papers generated and compiled**

Run: `uv run python -m api.scripts.verify_ai_writing_coauthor`
Expected: 10/10 papers drafted by AI, applied to draft records, and successfully compiled.

- [ ] **Step 3: Write test asserting the 10 AI-authored drafts in database**

In `apps/api/tests/test_ai_writing_coauthor_batch.py`:
- Assert user `dungdam.gg15@gmail.com` owns >= 10 drafts.
- Assert each draft has `current_content` with length > 500 characters containing LaTeX commands (`\section`, `\begin{abstract}`, `\begin{table}`).
- Assert version > 1.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_ai_writing_coauthor_batch.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/scripts/verify_ai_writing_coauthor.py apps/api/tests/test_ai_writing_coauthor_batch.py
git commit -m "feat(writing): implement autonomous batch writing verification for 10 papers via LatexCoauthorAgent"
```

---

### Task 5: Four Verification Gates, Documentation & Fast VPS Sync

**Files:**
- Modify: `docs/HANDOFF.md`

**Interfaces:**
- Consumes: All updated and newly created codebase files.
- Produces: 100% passing tests across all 4 gates, updated handoff documentation, and live fast VPS synchronization.

- [ ] **Step 1: Run Gate 1 (Ruff Linter & Formatter)**

Run: `uv run ruff check . && uv run ruff format --check .`
Expected: 0 errors, 100% clean.

- [ ] **Step 2: Run Gate 2 (pytest Backend & Boundary Tests)**

Run: `uv run pytest`
Expected: All backend tests pass.

- [ ] **Step 3: Run Gate 3 (Vitest Frontend Tests)**

Run: `npm --prefix apps/web run test`
Expected: All test suites pass.

- [ ] **Step 4: Run Gate 4 (Vite Production Build)**

Run: `npm --prefix apps/web run build`
Expected: Build succeeds with 0 errors.

- [ ] **Step 5: Update `docs/HANDOFF.md` and commit**

```bash
git add docs/HANDOFF.md
git commit -m "docs: record 100-paper library seeding, folder pagination, and 10 ai-authored papers in handoff"
bash scripts/deploy_to_vps.sh --fast
```
