# Purge Graph Wiki, Cluster Synthesis, and Bibliometrics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permanently delete and purge Graph Wiki, Cluster Synthesis, and "View Bibliometrics" across both frontend and backend, leaving a focused, fast, and clutter-free Knowledge Graph workspace, clean Library, and passing all 4 verification gates.

**Architecture:** Purge all dead features cleanly without breaking remaining core capabilities (Reading/Socratic Assistant, Pure Knowledge Graph Canvas + PaperDeltaDrawer + GraphAssistantPane, Writing Sandbox, and Library). Update routes, stores, endpoints, and schemas while pruning legacy tests and obsolete API routes.

**Tech Stack:** React 19, Vite, Tailwind CSS, Lucide icons, FastAPI, SQLAlchemy 2.0 Async, Pydantic v2, Pytest, Vitest.

**Spec:** User directive: "xóa bỏ graph wiki và cluster synthesis, sau quá nhiều lần chỉnh sửa thì tôi nhận ra rằng nó hoàn toàn vô ích. Hãy xóa bỏ toàn bộ đoạn code về graph wiki và open cluster syntheis. Xong sau đó xóa luôn toàn bộ code về 'View Bibliometrics' logic. Phần này cũng không sử dụng và cũng không quan trọng."

## Global Constraints
- Pass all 4 Verification Gates with 100% exit code 0:
  1. `uv run ruff check . && uv run ruff format --check .`
  2. `uv run pytest`
  3. `npm --prefix apps/web run test`
  4. `npm --prefix apps/web run build`
- Retain Pure Knowledge Graph at `/graph` (canvas, node inspector drawer, AI assistant, search, filters) with standard English button controls.
- Absolute markdown links forbidden in documentation (use relative markdown links only).
- No regression to `/reading`, `/writing`, `/library`, or `/search`.

## Review Focus
1. Library drill-down: verify removing "View Bibliometrics" doesn't crash folder details view or leave broken layout/queries in `LibraryWorkspaceView.tsx`.
2. Knowledge Graph canvas: verify removing "Open Cluster Synthesis ↗" and "Cluster Dossier ↗" leaves clean, functional controls and doesn't break PaperDeltaDrawer or Canvas navigation.
3. Graph workspace view: verify removing "Wiki Graph" mode switch and wiki sidebar leaves pure Knowledge Graph rendering smoothly without null-dereferences.
4. Route transitions: verify `/graph/clusters/:clusterId`, `/wiki`, `/wiki/:slug` route cleanup doesn't break react-router or leave broken imports in `routes.tsx`.
5. Backend API endpoints: verify removing `GET /folders/{id}/bibliometrics`, `/library/wiki`, and `/library/clusters/{id}/synthesis` doesn't break FastAPI router registration or remaining endpoints.

---

### Task 1: Purge "View Bibliometrics" Logic (Frontend & Backend)

**Files:**
- Remove: `apps/web/src/features/library/components/BibliometricsPriorWorksCard.tsx`
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`
- Modify: `apps/web/src/features/library/api/libraryApi.ts`
- Modify: `apps/web/src/features/library/types/index.ts`
- Modify: `apps/web/src/features/library/index.ts`
- Modify: `apps/web/src/features/library/__tests__/LibraryAndGraphRAG.test.tsx`
- Modify: `apps/api/src/api/v1/endpoints/folders.py`
- Modify: `apps/api/src/api/schemas/folder.py`
- Modify: `apps/api/src/api/services/graph_rag_router.py`
- Modify: `apps/api/src/api/services/graph_rag_service.py`
- Remove: `apps/api/tests/test_graph_bibliometrics.py`

**Interfaces:**
- Consumes: Cleaned `folderApi` and `libraryApi` without bibliometrics endpoints.
- Produces: `LibraryWorkspaceView` rendering folders and document lists without bibliometrics cards or buttons.

- [ ] **Step 1: Write/Update the failing test**

In `apps/web/src/features/library/__tests__/LibraryAndGraphRAG.test.tsx`, remove `BibliometricsPriorWorksCard` import and tests. Ensure `LibraryWorkspaceView` tests verify library loads cleanly without bibliometrics button.

- [ ] **Step 2: Run test to verify it fails or exposes bibliometrics usage**

Run: `npm --prefix apps/web run test -- apps/web/src/features/library/__tests__/LibraryAndGraphRAG.test.tsx`

- [ ] **Step 3: Remove Bibliometrics from Frontend**

1. Delete `apps/web/src/features/library/components/BibliometricsPriorWorksCard.tsx`.
2. In `apps/web/src/features/library/index.ts`, remove export of `BibliometricsPriorWorksCard`.
3. In `apps/web/src/features/library/api/libraryApi.ts`, remove `getFolderBibliometrics`.
4. In `apps/web/src/features/library/types/index.ts`, remove `BibliometricsResponseData`.
5. In `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`, remove state `folderBibliometrics`, `isLoadingBibliometrics`, `showBibliometrics`, the `View Bibliometrics` button, and the `<BibliometricsPriorWorksCard />` render block.

- [ ] **Step 4: Remove Bibliometrics from Backend**

1. In `apps/api/src/api/v1/endpoints/folders.py`, remove endpoint `GET /{id}/bibliometrics` and imports of `BibliometricsEnvelope`, `BibliometricsResponseData`.
2. In `apps/api/src/api/schemas/folder.py`, remove `BibliometricsResponseData` and `BibliometricsEnvelope`.
3. In `apps/api/src/api/services/graph_rag_router.py` and `apps/api/src/api/services/graph_rag_service.py`, remove bibliometrics mode handling or route it to standard graph queries without error.
4. Delete `apps/api/tests/test_graph_bibliometrics.py`.

- [ ] **Step 5: Run tests and verify they pass**

Run:
`uv run pytest apps/api/tests/test_folders.py -v`
`npm --prefix apps/web run test -- apps/web/src/features/library/`

- [ ] **Step 6: Commit**

```bash
git add apps/web/src/features/library/ apps/api/src/api/ apps/api/tests/
git commit -m "feat(library): purge view bibliometrics logic across web and api"
```

---

### Task 2: Purge Cluster Synthesis Logic (Frontend & Backend)

**Files:**
- Remove: `apps/web/src/features/library/components/ClusterSynthesisWorkspacePage.tsx`
- Remove: `apps/web/src/features/library/components/SynthesisDossierPane.tsx`
- Remove: `apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx`
- Remove: `apps/web/src/features/library/__tests__/SynthesisDossierPane.test.tsx`
- Modify: `apps/web/src/features/library/__tests__/KnowledgeGraphClusterNavigation.test.tsx`
- Modify: `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- Modify: `apps/web/src/features/library/components/PaperDeltaDrawer.tsx`
- Modify: `apps/web/src/features/library/api/libraryApi.ts`
- Modify: `apps/web/src/features/library/types/index.ts`
- Modify: `apps/web/src/app/routes.tsx`
- Modify: `apps/api/src/api/v1/endpoints/wiki.py` (remove cluster synthesis endpoints)
- Remove: `apps/api/tests/test_living_synthesis_explainer.py`
- Remove/Modify: `apps/api/src/api/services/living_synthesis_service.py`

**Interfaces:**
- Consumes: Cleaned `routes.tsx` without `/graph/clusters/:clusterId`.
- Produces: `KnowledgeGraphCanvas` and `PaperDeltaDrawer` without cluster synthesis buttons.

- [ ] **Step 1: Write/Update the failing test**

In `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx` and `PaperDeltaDrawer.test.tsx`, assert that neither "Open Cluster Synthesis ↗" nor "Synthesize Cluster Dossier ➔" are rendered, while remaining paper inspection tools (Open in Reader, Open Studio, Compare Paper) remain active.

- [ ] **Step 2: Run test to verify failure**

Run: `npm --prefix apps/web run test -- apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`

- [ ] **Step 3: Remove Cluster Synthesis from Frontend**

1. Delete `apps/web/src/features/library/components/ClusterSynthesisWorkspacePage.tsx` and `SynthesisDossierPane.tsx`.
2. Delete `apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx` and `SynthesisDossierPane.test.tsx`.
3. In `apps/web/src/app/routes.tsx`, remove import of `ClusterSynthesisWorkspacePage` and the route `/graph/clusters/:clusterId`.
4. In `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`, remove `Open Cluster Synthesis ↗` button and any `Cluster Dossier ↗` buttons or navigation.
5. In `apps/web/src/features/library/components/PaperDeltaDrawer.tsx`, remove `Synthesize Cluster Dossier ➔` button and `onOpenClusterSynthesis` prop.
6. In `apps/web/src/features/library/api/libraryApi.ts`, remove `getClusterSynthesis`.
7. In `apps/web/src/features/library/types/index.ts`, remove `ClusterSynthesisResponse`, `ClusterSynthesisRequest`.
8. Update `KnowledgeGraphClusterNavigation.test.tsx` and `KnowledgeGraphCanvas.test.tsx` to reflect the removed buttons.

- [ ] **Step 4: Remove Cluster Synthesis from Backend**

1. In `apps/api/src/api/v1/endpoints/wiki.py`, remove `/library/clusters/{cluster_id}/synthesis` and related synthesis endpoints.
2. Delete `apps/api/src/api/services/living_synthesis_service.py` (or simplify if only cluster dossier).
3. Delete `apps/api/tests/test_living_synthesis_explainer.py`.
4. In `apps/api/src/api/deps.py`, remove `get_living_synthesis_service`.

- [ ] **Step 5: Run tests and verify they pass**

Run:
`uv run pytest apps/api/tests/ -k "not test_wiki" -v`
`npm --prefix apps/web run test -- apps/web/src/features/library/`

- [ ] **Step 6: Commit**

```bash
git add apps/web/ apps/api/
git commit -m "feat(graph): purge cluster synthesis workspace and dossier logic"
```

---

### Task 3: Purge Graph Wiki & Streamline to Pure Knowledge Graph (Frontend)

**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Remove: `apps/web/src/features/wiki/components/WikiKnowledgeBasePage.tsx`
- Remove: `apps/web/src/features/wiki/components/WikiWikilinkPopover.tsx`
- Remove: `apps/web/src/features/wiki/components/WikiConnectedEntitiesGrid.tsx`
- Remove: `apps/web/src/features/wiki/components/FormulaDerivationView.tsx`
- Remove: `apps/web/src/features/wiki/components/MiniEgoGraph.tsx`
- Remove: `apps/web/src/features/wiki/components/PaperLineageDossier.tsx`
- Modify: `apps/web/src/features/wiki/stores/useWikiGraphStore.ts`
- Modify: `apps/web/src/app/routes.tsx`
- Remove/Update tests:
  - Remove `apps/web/src/features/wiki/__tests__/WikiKnowledgeBasePage.test.tsx`
  - Remove `apps/web/src/features/wiki/__tests__/FormulaDerivationView.test.tsx`
  - Remove `apps/web/src/features/wiki/__tests__/WikiConnectedEntities.test.tsx`
  - Remove `apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx`
  - Update `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`
  - Update `apps/web/src/features/wiki/__tests__/FolderScopedGraphAndWiki.test.tsx`

**Interfaces:**
- Consumes: Cleaned store and routes.
- Produces: Streamlined `WikiGraphWorkspaceView` containing only the Knowledge Graph canvas, PaperDeltaDrawer / PaperInspectionDrawer, and GraphAssistantPane.

- [ ] **Step 1: Write/Update the failing test**

In `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`, remove all assertions looking for "Wiki Graph", "Compile Wiki from Library", "Category: Papers", and wiki articles. Assert that `/graph` renders the Knowledge Graph canvas directly without a mode switcher tab bar.

- [ ] **Step 2: Run test to verify failure**

Run: `npm --prefix apps/web run test -- apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`

- [ ] **Step 3: Refactor `WikiGraphWorkspaceView.tsx` to Pure Knowledge Graph**

1. Remove `mode === "wiki"` rendering block, category dropdown, wiki search input, wiki pages list sidebar, wiki markdown content pane, research gaps tab, and `Compile Wiki from Library` button.
2. Remove the top mode switcher tab buttons (`Knowledge Graph` vs `Wiki Graph`).
3. Keep the header clean: Workspace Scope Pill (folder selector), Reset View / Center Graph button, AI Graph Assistant toggle button.
4. Keep the main area: Full-screen `KnowledgeGraphCanvas` with zoom/pan controls, `PaperDeltaDrawer` on node selection, and draggable `GraphAssistantPane` on the right rail.
5. In `useWikiGraphStore.ts`, remove `activeWikiSlug`, `setActiveWikiSlug`.
6. Delete dead wiki components: `WikiKnowledgeBasePage.tsx`, `WikiWikilinkPopover.tsx`, `WikiConnectedEntitiesGrid.tsx`, `FormulaDerivationView.tsx`, `MiniEgoGraph.tsx`, `PaperLineageDossier.tsx`.
7. In `apps/web/src/app/routes.tsx`, remove routes `/wiki` and `/wiki/:slug`. Remove imports of `WikiKnowledgeBasePage`.
8. Delete obsolete wiki tests and update `FolderScopedGraphAndWiki.test.tsx` to test folder-scoped graph only.

- [ ] **Step 4: Run tests and verify they pass**

Run: `npm --prefix apps/web run test -- apps/web/src/features/wiki/`

- [ ] **Step 5: Commit**

```bash
git add apps/web/
git commit -m "feat(graph): purge wiki graph UI and streamline to pure knowledge graph"
```

---

### Task 4: Purge Wiki Backend Endpoints, Services, and Models

**Files:**
- Modify: `apps/api/src/api/v1/router.py`
- Remove: `apps/api/src/api/v1/endpoints/wiki.py`
- Remove: `apps/api/src/api/services/wiki_service.py`
- Remove: `apps/api/src/api/schemas/wiki.py`
- Modify: `apps/api/src/api/services/landmark_papers_seeder.py`
- Remove: `apps/api/src/api/services/landmark_wiki_data.py`
- Remove: `apps/api/tests/test_wiki_endpoints.py`
- Remove: `apps/api/tests/test_wiki_explainer_compiler.py`
- Remove: `apps/api/tests/test_wiki_models.py`
- Remove: `apps/api/tests/test_wiki_service.py`
- Modify: `apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py`
- Modify: `tests/test_e2e_production_pipeline.py`

**Interfaces:**
- Consumes: Cleaned `api_v1_router`.
- Produces: Backend with zero wiki endpoints and passing backend tests.

- [ ] **Step 1: Write/Update the failing test**

In `apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py`, remove wiki compilation tests and keep folder-scoped graph queries tests.

- [ ] **Step 2: Run pytest to see wiki test requirements**

Run: `uv run pytest apps/api/tests/test_folder_scoped_graph_and_wiki_sync.py -v`

- [ ] **Step 3: Remove Wiki from Backend**

1. In `apps/api/src/api/v1/router.py`, remove `wiki.router` and `wiki.wiki_router`.
2. Delete `apps/api/src/api/v1/endpoints/wiki.py`.
3. Delete `apps/api/src/api/services/wiki_service.py`.
4. Delete `apps/api/src/api/schemas/wiki.py`.
5. In `apps/api/src/api/deps.py`, remove `get_wiki_service`.
6. In `apps/api/src/api/services/landmark_papers_seeder.py`, remove wiki repair and seeding logic; delete `landmark_wiki_data.py`.
7. Delete obsolete wiki tests: `test_wiki_endpoints.py`, `test_wiki_explainer_compiler.py`, `test_wiki_models.py`, `test_wiki_service.py`.
8. Update `test_e2e_production_pipeline.py` to remove wiki routing mode checks.

- [ ] **Step 4: Run pytest and ruff**

Run:
`uv run ruff check . && uv run ruff format --check .`
`uv run pytest`

- [ ] **Step 5: Commit**

```bash
git add apps/api/ tests/
git commit -m "feat(api): purge wiki router, services, schemas, and tests"
```

---

### Task 5: Document & Architectural Consistency Sync + 4 Verification Gates

**Files:**
- Modify: `docs/PRODUCT_NORTH_STAR.md`
- Modify: `docs/HANDOFF.md`
- Modify: `.agents/AGENTS.md`
- Modify: `.agents/skills/verischolar-backend/SKILL.md`
- Modify: `.agents/skills/verischolar-frontend/SKILL.md`

**Interfaces:**
- Consumes: Cleaned codebase.
- Produces: 100% synchronized documentation, agent rules, and green verification gates.

- [ ] **Step 1: Synchronize Documentation and Agent Rules**

1. Update `PRODUCT_NORTH_STAR.md`: remove references to Graph Wiki, Cluster Synthesis, and Bibliometrics. Specify that `/graph` is the Pure Knowledge Graph workspace.
2. Update `HANDOFF.md`: record the complete removal of Graph Wiki, Cluster Synthesis, and Bibliometrics, and document the new streamlined Knowledge Graph interface.
3. Update `.agents/AGENTS.md`: update North Star summary (`/graph -> GraphAgent (Knowledge Graph Canvas + Spotlight + PaperDeltaDrawer + Socratic Graph Assistant)`). Remove references to `Wiki Graph` and `open cluster synthesis`.
4. Update `.agents/skills/verischolar-backend/SKILL.md` and `.agents/skills/verischolar-frontend/SKILL.md`.

- [ ] **Step 2: Run all 4 Verification Gates**

Run:
```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest
npm --prefix apps/web run test
npm --prefix apps/web run build
```
Verify all 4 gates pass with 100% exit code 0.

- [ ] **Step 3: Commit and Push**

```bash
git add docs/ .agents/
git commit -m "docs: synchronize handoff, north star, and agent rules after wiki and bibliometrics purge"
git push origin main
```
