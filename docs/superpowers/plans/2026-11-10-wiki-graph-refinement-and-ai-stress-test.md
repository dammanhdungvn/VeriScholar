# Wiki Graph Polish, Metadata Decluttering & AI Stress Test Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clean up the Wiki Graph (`/graph`) interface to eliminate visual clutter (hide internal slugs `[[slug]]`, strip raw YAML frontmatter, replace horizontal category pills with a clean dropdown), localize 100% to English, and rigorously stress-test the Socratic AI Graph Assistant against the 102 library papers.

**Architecture:** 
1. UI decluttering: Update `WikiGraphWorkspaceView.tsx`, `PaperLineageDossier.tsx`, `FormulaDerivationView.tsx`, `PaperComparisonModal.tsx`, and `GraphAssistantPane.tsx` to streamline the category dropdown, clean up sidebar list items (remove raw slug noise, add clean badges), strip YAML frontmatter leaks, and translate all remaining Vietnamese strings to academic English.
2. AI Verification: Write automated backend and integration tests verifying Socratic Graph Assistant queries on the 102-paper corpus (lineage trace, gap discovery, and arXiv expansion) with canonical models (`gpt-6-luna`).
3. Deploy verified build to live VPS (`https://verischolar.duckdns.org`).

**Tech Stack:** React 19, TypeScript, Tailwind CSS, Lucide icons, Vitest, FastAPI, Pytest, Docker/Bash deploy.

**Spec:** User feedback from recent sessions:
- Category selection should be a clean dropdown.
- Wiki Graph sidebar should be clean, not cluttered with internal slugs `[[...]]`.
- Markdown preview must not leak raw YAML frontmatter (`title: ... slug: ...`).
- All remaining Vietnamese labels in `/graph` modals and views must be 100% English.
- AI Graph Assistant verified working smoothly with the 102-paper library.

## Global Constraints
- Only 4 canonical models: `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Default: `gpt-6-luna`.
- Zero Vietnamese on frontend UI (100% English).
- Single-line headers matching `/search` (`h-14`).
- All 4 Verification Gates must pass before any deployment or task signoff.

## Review Focus
1. Wiki sidebar item layout: Displays clean title and badge; internal `[[slug]]` is hidden or only shown on hover tooltip.
2. Frontmatter sanitization: `AcademicMarkdownRenderer` or `sanitizeFrontmatter` reliably strips leading YAML `---...---` or raw metadata block before rendering markdown.
3. Category dropdown: Switching between `All Pages`, `Papers`, `Formulas & Concepts`, and `Research Gaps` accurately filters list and preserves selection.
4. Comparison modal and formula view: 100% academic English ("Core Formulation", "Computational Complexity", "Breakthroughs", "Limitations", "Benchmarks").
5. Graph Assistant stability: AI queries on 102-paper graph return structured citations without throwing or dropping context.

---

### Task 1: Wiki Sidebar & Category Dropdown Decluttering
**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Test: `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`

**Interfaces:**
- Consumes: `WikiSubTab = "all" | "paper" | "formula" | "gaps"`, `WikiPageItem`
- Produces: Clean category dropdown, decluttered wiki page list items (hiding `[[slug]]`, presenting clean title + type badge).

- [ ] **Step 1: Write failing frontend test in `WikiGraphWorkspaceView.test.tsx`**
  Verify category dropdown options, verify wiki list items display page title and type badge without raw `[[slug]]` noise in default view.
- [ ] **Step 2: Run test to verify it fails**
  `npm --prefix apps/web run test src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`
- [ ] **Step 3: Update `WikiGraphWorkspaceView.tsx`**
  - Refine category dropdown with styling matching design tokens.
  - In sidebar list item rendering, remove `<span className="text-[10px] text-muted font-mono truncate">[[{page.slug}]]</span>` from default display, keeping it clean with `page.title` and `page.page_type`.
  - Filter out empty/invalid pages if any.
- [ ] **Step 4: Run test to verify it passes**
  `npm --prefix apps/web run test src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`
- [ ] **Step 5: Commit changes**
  `git commit -m "feat(wiki): polish category dropdown and declutter wiki page list items"`

---

### Task 2: Frontmatter Sanitization & Academic Markdown Cleanup
**Files:**
- Modify: `apps/web/src/components/shared/AcademicMarkdownRenderer.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Test: `apps/web/src/components/shared/__tests__/AcademicMarkdownRenderer.test.tsx`

**Interfaces:**
- Consumes: Raw markdown string potentially containing leading YAML block (`---...---` or `title: ... slug: ...`)
- Produces: Clean markdown string with frontmatter stripped.

- [ ] **Step 1: Write failing test in `AcademicMarkdownRenderer.test.tsx`**
  Test that `sanitizeFrontmatter` strips both YAML fenced frontmatter (`--- ... ---`) and unfenced metadata headers (`title: ... slug: ... source_document_id: ...`).
- [ ] **Step 2: Run test to verify it fails**
  `npm --prefix apps/web run test src/components/shared/__tests__/AcademicMarkdownRenderer.test.tsx`
- [ ] **Step 3: Implement enhanced `sanitizeFrontmatter` in `AcademicMarkdownRenderer.tsx`**
  Add regex stripping for leading `title: .* slug: .*` raw dumps.
- [ ] **Step 4: Run test to verify it passes**
  `npm --prefix apps/web run test src/components/shared/__tests__/AcademicMarkdownRenderer.test.tsx`
- [ ] **Step 5: Commit changes**
  `git commit -m "fix(wiki): strip raw YAML frontmatter leaks from markdown preview"`

---

### Task 3: 100% English Localization for Wiki Modals & Views
**Files:**
- Modify: `apps/web/src/features/wiki/components/FormulaDerivationView.tsx`
- Modify: `apps/web/src/features/wiki/components/PaperComparisonModal.tsx`
- Modify: `apps/web/src/features/wiki/components/GraphAssistantPane.tsx`
- Test: `apps/web/src/features/wiki/__tests__/FormulaDerivationView.test.tsx`
- Test: `apps/web/src/features/wiki/__tests__/PaperComparisonModal.test.tsx`

**Interfaces:**
- Consumes: Modal & view props
- Produces: 100% English UI copy ("Theoretical Prerequisites", "Derived Variants", "Core Formulation", "Computational Complexity", "Breakthroughs", "Limitations", "Empirical Benchmarks", "Compare Paper", "Close").

- [ ] **Step 1: Write/update tests asserting English labels**
- [ ] **Step 2: Run tests to verify failures/passes**
- [ ] **Step 3: Replace all Vietnamese strings in `FormulaDerivationView.tsx`, `PaperComparisonModal.tsx`, `GraphAssistantPane.tsx`**
- [ ] **Step 4: Run tests to verify they pass**
  `npm --prefix apps/web run test src/features/wiki`
- [ ] **Step 5: Commit changes**
  `git commit -m "fix(wiki): translate all remaining Vietnamese strings to academic English"`

---

### Task 4: AI Graph Assistant Stress-Test on 102-Paper Corpus
**Files:**
- Modify/Create: `apps/api/tests/test_large_graph_assistant_stress.py`
- Verify: `apps/api/src/api/services/graph_rag_service.py`

**Interfaces:**
- Consumes: User ID `86e50ea5-fb9b-4aff-a1ae-319857e6c8a4`, 102 documents, graph nodes/edges
- Produces: Automated test verifying sub-graph extraction, lineage query, research gap prompt, and arXiv discovery tools.

- [ ] **Step 1: Write stress test verifying AI Graph Assistant with 102 documents**
  Verify query handling for multi-hop lineage, research gap synthesis, and citation anchoring.
- [ ] **Step 2: Run test to verify it executes cleanly**
  `uv run pytest apps/api/tests/test_large_graph_assistant_stress.py -v`
- [ ] **Step 3: Ensure any edge cases or empty metadata fallbacks are handled gracefully**
- [ ] **Step 4: Commit changes**
  `git commit -m "test(graph): add automated stress tests for AI Graph Assistant on large corpus"`

---

### Task 5: 4-Gate Verification, VPS Deployment & Live Sanity Check
- [ ] **Step 1: Run Gate 1 (Ruff)**
  `uv run ruff check . && uv run ruff format --check .`
- [ ] **Step 2: Run Gate 2 (Pytest)**
  `uv run pytest`
- [ ] **Step 3: Run Gate 3 (Vitest)**
  `npm --prefix apps/web run test`
- [ ] **Step 4: Run Gate 4 (Build)**
  `npm --prefix apps/web run build`
- [ ] **Step 5: Deploy to VPS**
  `bash scripts/deploy_to_vps.sh --skip-gate`
- [ ] **Step 6: Verify live health and endpoints on `https://verischolar.duckdns.org`**
- [ ] **Step 7: Update `docs/HANDOFF.md`**
