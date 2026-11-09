# International Academic Studio & Omnichannel Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Overhaul VeriScholar's frontend into an international tier-1 academic research platform: remove nested chatbot thread dropdowns in favor of Taskbar `Recents`, add draggable chatbot resizing and fix FAB collision in `/graph`, redesign `ModelSelectorPopover` to extreme minimalism with checkmarks, convert 100% of the UI to English with professional keywords (purging narrative fluff), fix typography to crisp sans-serif, and implement Overleaf-style Paper Projects Shelf in `/writing` with auto-save and zero template overwriting.

**Architecture:**
1. **Chatbot Standby & Clean Header:** Remove `WorkspaceThreadSwitcher` from `WritingAssistantPane` and `GraphAssistantPane`. Every entry to `/graph` or `/writing` defaults to a fresh Standby Mode; sessions are created only upon sending the first message and are managed centrally from the sidebar Taskbar `Recents`.
2. **Graph Chatbot Ergonomics:** Move floating FAB up to prevent overlap with Canvas zoom/reload dock; add a draggable left-edge resize handle (320px–850px) to `GraphAssistantPane` identical to `/writing`.
3. **Minimalist Model Selector:** Simplify `ModelSelectorPopover` to Model Name + Keyword Tag + Single-line Purpose + `✓` checkmark. Eliminate pricing, context window, cutoff dates, and marketing prose.
4. **100% International Academic English & Anti-Narrative:** Eliminate all Vietnamese UI strings across components ("Papers", "Discovery", "Library", "Sessions", "Research Gaps", etc.) and replace verbose sentences with concise keyword labels.
5. **Modern Sans Typography:** Remove `font-mono` from navigation labels, dropdown headers, and badges (e.g. "Workspace Scope"). Monospace is strictly reserved for LaTeX code, data tables, and KaTeX.
6. **Overleaf-Grade Paper Projects Shelf in `/writing`:**
   - `/writing` (without draftId) renders the Paper Projects Shelf: lists all drafts with title, last edited, word count, actions (Open in Studio, Rename, Duplicate, Export .tex/.pdf/.bib, Delete), and "+ New Paper".
   - `/writing/:draftId` editor never overwrites user content on reload; auto-saves debounced to PostgreSQL with "Saved ✓" indicator; top bar breadcrumb `< Projects / [Title]` enables switching papers.
7. **Workspace Mode Ergonomics:** Flexible layout toggles in `/writing` (Focus Drafting vs Typeset & Preview vs Omni Studio) and `/graph` (Spotlight Canvas vs Split View).

**Tech Stack:** React 19, TypeScript, Tailwind CSS, TanStack Query 5, Zustand, React Router 7, Monaco/LaTeX, Cytoscape/D3.

**Spec:** [docs/PRD/PRODUCT_NORTH_STAR.md](../../docs/PRODUCT_NORTH_STAR.md) & [apps/web/AGENTS.md](../../apps/web/AGENTS.md).

## Global Constraints

- Never create empty DB sessions on entry (BẤT BIẾN 1: Zero DB Junk).
- Only use 4 canonical models: `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`.
- Never overwrite user draft code with default template on page load or refresh.
- 100% English UI copy across all frontend components.
- No `font-mono` on UI controls or navigation labels.
- Maintain relative Markdown links only in docs.
- 100% pass across the 4 Verification Gates (`ruff`, `pytest`, `vitest`, `npm run build`).
- In-Plan VPS Sync Protocol: run `bash scripts/deploy_to_vps.sh --fast` after each commit.

## Review Focus

1. Entering `/writing` or `/graph` starts in a clean Standby chat with no thread dropdown and no pre-created session in PostgreSQL.
2. Clicking an existing session in sidebar Taskbar `Recents` opens the workspace, selects that session, and highlights it in the Taskbar.
3. Chatbot in `/graph` does not overlap the zoom dock (`+ - reload`) and can be resized by dragging its left edge.
4. Model selector popover displays clean English list with active checkmark `✓` and zero verbose clutter.
5. All visible text on navigation, buttons, badges, and headers is in English with crisp sans-serif typography.
6. Refreshing `/writing/:draftId` preserves the user's exact LaTeX content without resetting to template.
7. Visiting `/writing` allows browsing, searching, and creating new papers in the Projects Shelf.

---

### Task 1: Purge Nested Chatbot Thread Dropdowns & Enforce Standby Mode

**Files:**
- Modify: `apps/web/src/features/writing/components/WritingAssistantPane.tsx`
- Modify: `apps/web/src/features/wiki/components/GraphAssistantPane.tsx`
- Test: `apps/web/src/features/writing/__tests__/WritingAssistantPaneMultiThread.test.tsx`
- Test: `apps/web/src/features/wiki/__tests__/GraphAssistantMultiThread.test.tsx`

- [ ] **Step 1: Write/Update unit tests for clean chatbot header without nested thread switcher**
  - Verify that `WritingAssistantPane` and `GraphAssistantPane` do not render `WorkspaceThreadSwitcher` or any "Cuộc hội thoại" dropdown in the header.
  - Verify that when opened without a thread, both panes render Standby Mode with prompt hints and zero initial API calls to create threads.
  - Verify that sending the first message initiates the stream, receives the newly created thread ID, and notifies the parent to update URL and invalidate `["sessions"]`.

- [ ] **Step 2: Run tests to observe failure**
  - Run: `npm --prefix apps/web run test -- src/features/writing/__tests__/WritingAssistantPaneMultiThread.test.tsx src/features/wiki/__tests__/GraphAssistantMultiThread.test.tsx --run`

- [ ] **Step 3: Remove WorkspaceThreadSwitcher and enforce Standby Mode**
  - In `WritingAssistantPane.tsx`:
    - Remove `WorkspaceThreadSwitcher` from imports and JSX header.
    - Remove `localStorage` loading/saving logic.
    - Always initialize in Standby Mode (`messages: []`) when `activeThreadIdState` is falsy.
    - Fetch messages via `draftsApi.listThreadMessages` only when `activeThreadIdState` is truthy.
    - On first message stream (`onThreadCreated`), notify parent `onSelectThread(payload.thread_id)` and invalidate `["sessions"]`, `["dashboard", "sessions"]`.
  - In `GraphAssistantPane.tsx`:
    - Remove `WorkspaceThreadSwitcher` from imports and JSX header.
    - Remove `localStorage` loading/saving logic.
    - Always initialize in Standby Mode (`messages: []`) when `activeThreadIdState` is falsy.
    - Fetch messages via `libraryApi.listGraphThreadMessages` only when `activeThreadIdState` is truthy.
    - On first message stream (`onThreadCreated`), notify parent `onSelectThread(payload.thread_id)` and invalidate `["sessions"]`, `["dashboard", "sessions"]`.

- [ ] **Step 4: Run tests and verify success**
  - Run: `npm --prefix apps/web run test -- src/features/writing/__tests__/WritingAssistantPaneMultiThread.test.tsx src/features/wiki/__tests__/GraphAssistantMultiThread.test.tsx --run`

- [ ] **Step 5: Commit and fast VPS sync**
  - `git add apps/web/src/features/writing/components/WritingAssistantPane.tsx apps/web/src/features/wiki/components/GraphAssistantPane.tsx apps/web/src/features/writing/__tests__/WritingAssistantPaneMultiThread.test.tsx apps/web/src/features/wiki/__tests__/GraphAssistantMultiThread.test.tsx`
  - `git commit -m "feat(chat): remove nested thread dropdowns and enforce standby mode in writing and graph assistants"`
  - `bash scripts/deploy_to_vps.sh --fast`

---

### Task 2: Graph Assistant Layout Redesign (FAB Offset & Resizable Drawer)

**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/wiki/components/GraphAssistantPane.tsx`
- Test: `apps/web/src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx`

- [ ] **Step 1: Write unit tests for FAB position and resizable drawer in WikiGraphWorkspaceView**
  - Test that FAB button has a non-overlapping position (above zoom dock) or clean header toggle.
  - Test that `GraphAssistantPane` can be resized via draggable handle from 320px to 850px.

- [ ] **Step 2: Run tests to observe failure**
  - Run: `npm --prefix apps/web run test -- src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx --run`

- [ ] **Step 3: Implement draggable resize handle and fix FAB overlap**
  - In `WikiGraphWorkspaceView.tsx`:
    - Add `assistantWidth` state (default 380px, bounded between 320px and 850px) with `isDraggingAssistant` pointer listeners.
    - Wrap `GraphAssistantPane` in a resizable drawer with an absolute left border resize handle (`assistant-resize-handle`) identical to `WritingWorkspace`.
    - Adjust floating FAB position to `bottom-16 right-6` (or `bottom-20 right-6`) so it never collides with `KnowledgeGraphCanvas` zoom buttons (`bottom-3 right-3`).

- [ ] **Step 4: Run tests and verify success**
  - Run: `npm --prefix apps/web run test -- src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx --run`

- [ ] **Step 5: Commit and fast VPS sync**
  - `git add apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/wiki/components/GraphAssistantPane.tsx apps/web/src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx`
  - `git commit -m "feat(graph): add draggable resizable drawer and fix FAB collision with canvas zoom controls"`
  - `bash scripts/deploy_to_vps.sh --fast`

---

### Task 3: Minimalist ModelSelectorPopover Redesign

**Files:**
- Modify: `apps/web/src/components/shared/ModelSelectorPopover.tsx`
- Test: `apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx`

- [ ] **Step 1: Update unit tests for minimalist English ModelSelectorPopover**
  - Verify that each model renders: Model Name, Keyword Tag, concise single-sentence English purpose, and a checkmark `✓` if active.
  - Verify that pricing, context window, cutoff date, and wordy marketing blurbs are absent.

- [ ] **Step 2: Run tests to observe failure**
  - Run: `npm --prefix apps/web run test -- src/components/shared/__tests__/ModelSelectorPopover.test.tsx --run`

- [ ] **Step 3: Implement minimalist popover**
  - In `ModelSelectorPopover.tsx`:
    - Update `FLAGSHIP_MODELS`:
      - `gpt-6-luna`: name: "GPT-6 Luna", badge: "Default", description: "Most efficient for general research & synthesis"
      - `gpt-6.1-terra`: name: "GPT-6.1 Terra", badge: "Writing", description: "Fast multimodal & academic drafting"
      - `gpt-6.1-sol`: name: "GPT-6.1 Sol", badge: "Reasoning", description: "Complex proofs, math & causal derivation"
      - `gpt-6-astra`: name: "GPT-6 Astra", badge: "Frontier", description: "Deep exhaustive frontier reasoning"
    - In JSX:
      - Header: "AI Models" (remove "v6 / Flagship" and Vietnamese header).
      - Model row: Clean icon, Name, `✓` checkmark if active, Keyword badge, and short description.
      - Remove pricing, context window, and cutoff lines completely.

- [ ] **Step 4: Run tests and verify success**
  - Run: `npm --prefix apps/web run test -- src/components/shared/__tests__/ModelSelectorPopover.test.tsx --run`

- [ ] **Step 5: Commit and fast VPS sync**
  - `git add apps/web/src/components/shared/ModelSelectorPopover.tsx apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx`
  - `git commit -m "feat(models): redesign model selector popover to radical minimalism with checkmarks"`
  - `bash scripts/deploy_to_vps.sh --fast`

---

### Task 4: 100% International Academic English & Anti-Narrative Copy Purge

**Files:**
- Modify: `apps/web/src/features/dashboard/components/DashboardTaskbar.tsx`
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`
- Modify: `apps/web/src/features/writing/components/WritingHeaderBar.tsx`
- Modify: `apps/web/src/features/writing/components/WritingAssistantPane.tsx`
- Modify: `apps/web/src/features/wiki/components/GraphAssistantPane.tsx`
- Test: `apps/web/src/features/dashboard/__tests__/DashboardTaskbar.test.tsx`
- Test: `apps/web/src/features/library/__tests__/KnowledgeGraphStrictFilter.test.tsx`

- [ ] **Step 1: Write/Update unit tests asserting English copy and keywords**
  - Verify Taskbar navigation labels are "Reading", "Discovery", "Library", "Writing", "Graph".
  - Verify Graph tabs are "All", "Papers", "Methods", "Formulas", "Research Gaps".
  - Verify Legend labels are "Paper", "Method", "Formula", "Metric".
  - Verify prompt chips and tool info are in English.

- [ ] **Step 2: Run tests to observe failure**
  - Run: `npm --prefix apps/web run test -- src/features/dashboard/__tests__/DashboardTaskbar.test.tsx src/features/library/__tests__/KnowledgeGraphStrictFilter.test.tsx --run`

- [ ] **Step 3: Systematic replacement of Vietnamese copy with concise English keywords**
  - Replace "Bài báo" $\rightarrow$ "Papers", "Khám phá" $\rightarrow$ "Discovery", "Thư viện" $\rightarrow$ "Library", "Đồ thị" $\rightarrow$ "Graph", "Bài viết" $\rightarrow$ "Writing Studio".
  - Replace "Tất cả" $\rightarrow$ "All", "Phương pháp" $\rightarrow$ "Methods", "Chỉ số" $\rightarrow$ "Metrics", "Tập dữ liệu" $\rightarrow$ "Datasets", "Khoảng trống NC" $\rightarrow$ "Research Gaps".
  - Replace "Lọc thực thể theo tên..." $\rightarrow$ "Filter nodes by name...", "Tìm kiếm trang wiki..." $\rightarrow$ "Search wiki pages...".
  - Replace narrative marketing phrases with concise keywords ("ArXiv & Semantic Scholar Index", "Cross-Reference DAG").
  - Replace tool display names in `GraphAssistantPane.tsx` with English ("Knowledge Graph Search", "Canvas Spotlight", "Open Wiki Article", "ArXiv Search").

- [ ] **Step 4: Run tests and verify success**
  - Run: `npm --prefix apps/web run test -- src/features/dashboard/__tests__/DashboardTaskbar.test.tsx src/features/library/__tests__/KnowledgeGraphStrictFilter.test.tsx --run`

- [ ] **Step 5: Commit and fast VPS sync**
  - `git add apps/web/src/features/dashboard/components/DashboardTaskbar.tsx apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/library/components/LibraryWorkspaceView.tsx apps/web/src/features/writing/components/WritingHeaderBar.tsx apps/web/src/features/writing/components/WritingAssistantPane.tsx apps/web/src/features/wiki/components/GraphAssistantPane.tsx apps/web/src/features/dashboard/__tests__/DashboardTaskbar.test.tsx apps/web/src/features/library/__tests__/KnowledgeGraphStrictFilter.test.tsx`
  - `git commit -m "feat(i18n): standardize 100% international academic English and purge narrative copy"`
  - `bash scripts/deploy_to_vps.sh --fast`

---

### Task 5: Typography Modernization (Purge Ugly Monospace from UI Labels)

**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/library/components/MoveToFolderModal.tsx`
- Modify: `apps/web/src/features/library/components/BibliometricsPriorWorksCard.tsx`
- Modify: `apps/web/src/components/shared/chat/UnifiedAssistantMessageList.tsx`
- Modify: `apps/web/src/index.css`
- Test: Frontend styling tests

- [ ] **Step 1: Identify all instances of `font-mono` on non-code UI controls**
  - Grep for `font-mono` across labels like "Phạm vi không gian làm việc" / "Workspace Scope", dropdown titles, badges, and metadata headers.

- [ ] **Step 2: Replace with modern crisp sans-serif typography**
  - In `WikiGraphWorkspaceView.tsx`: replace `font-mono` on "Workspace Scope" header with `font-sans text-3xs font-semibold uppercase tracking-wider text-muted`.
  - In `MoveToFolderModal.tsx`, `BibliometricsPriorWorksCard.tsx`: replace `font-mono` on descriptive labels with clean sans-serif typography.
  - Keep `font-mono` exclusively for actual code blocks, LaTeX expressions, and experimental data tables.

- [ ] **Step 3: Run frontend tests and verify clean typography**
  - Run: `npm --prefix apps/web run test -- src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx --run`

- [ ] **Step 4: Commit and fast VPS sync**
  - `git add apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/library/components/MoveToFolderModal.tsx apps/web/src/features/library/components/BibliometricsPriorWorksCard.tsx apps/web/src/components/shared/chat/UnifiedAssistantMessageList.tsx apps/web/src/index.css`
  - `git commit -m "style(typography): replace clunky monospace on UI labels with modern crisp sans-serif"`
  - `bash scripts/deploy_to_vps.sh --fast`

---

### Task 6: Overleaf-Grade Paper Projects Shelf & Zero Template Overwrite

**Files:**
- Create: `apps/web/src/features/writing/components/PaperProjectsShelf.tsx`
- Modify: `apps/web/src/features/writing/components/WritingPage.tsx`
- Modify: `apps/web/src/features/writing/components/WritingHeaderBar.tsx`
- Modify: `apps/web/src/features/writing/components/WritingWorkspace.tsx`
- Test: `apps/web/src/features/writing/__tests__/PaperProjectsShelf.test.tsx`
- Test: `apps/web/src/features/writing/__tests__/WritingWorkspace.test.tsx`

- [ ] **Step 1: Write unit tests for PaperProjectsShelf and safe draft initialization**
  - Test that visiting `/writing` without a `draftId` renders the Paper Projects Shelf with existing papers, word count, last modified, and "+ New Paper" button.
  - Test that clicking "+ New Paper" creates a new draft and navigates to `/writing/:newId`.
  - Test that loading an existing draft with custom or empty content NEVER overwrites it with `STANDARD_ACADEMIC_LATEX_TEMPLATE`.
  - Test that top bar has `< Projects` back link to return to the Shelf.

- [ ] **Step 2: Run tests to observe failure**
  - Run: `npm --prefix apps/web run test -- src/features/writing/__tests__/PaperProjectsShelf.test.tsx --run`

- [ ] **Step 3: Implement PaperProjectsShelf component**
  - Create `PaperProjectsShelf.tsx`:
    - Search bar, grid/list layout, "+ New Paper" button with template options (Two-Column Conference, Single-Column Journal, Blank Paper).
    - Paper cards displaying title, last modified date, word count estimate, and actions (Open in Studio, Rename, Duplicate, Export .tex, Delete).
  - In `WritingPage.tsx`:
    - If `draftId` is omitted, render `<PaperProjectsShelf />` instead of auto-picking the first draft.
    - If `draftId` is provided, fetch `draftsApi.getDraft(draftId)` and set to store. **REMOVE lines that overwrite user content with `STANDARD_ACADEMIC_LATEX_TEMPLATE`!**

- [ ] **Step 4: Update WritingHeaderBar & Auto-Save integration**
  - In `WritingHeaderBar.tsx`:
    - Add `< Projects` breadcrumb button linking back to `/writing`.
    - Display auto-save status: "Saved to cloud ✓" or "Saving...".
    - Export button offering `.tex`, `.pdf`, `.bib` downloads.

- [ ] **Step 5: Run tests and verify success**
  - Run: `npm --prefix apps/web run test -- src/features/writing/__tests__/PaperProjectsShelf.test.tsx src/features/writing/__tests__/WritingWorkspace.test.tsx --run`

- [ ] **Step 6: Commit and fast VPS sync**
  - `git add apps/web/src/features/writing/components/PaperProjectsShelf.tsx apps/web/src/features/writing/components/WritingPage.tsx apps/web/src/features/writing/components/WritingHeaderBar.tsx apps/web/src/features/writing/components/WritingWorkspace.tsx apps/web/src/features/writing/__tests__/PaperProjectsShelf.test.tsx apps/web/src/features/writing/__tests__/WritingWorkspace.test.tsx`
  - `git commit -m "feat(writing): implement overleaf-grade paper projects shelf and safe draft persistence"`
  - `bash scripts/deploy_to_vps.sh --fast`

---

### Task 7: Creative Layout Studio Ergonomics (Focus, Typeset, and Omni Modes)

**Files:**
- Modify: `apps/web/src/features/writing/components/WritingWorkspace.tsx`
- Modify: `apps/web/src/features/writing/components/WritingHeaderBar.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Test: Layout tests

- [ ] **Step 1: Write unit tests for workspace mode toggles**
  - In `WritingWorkspace.test.tsx`: test mode switching between "Focus Drafting" (Editor + Assistant), "Typeset & Preview" (Editor + PDF), and "Omni Studio" (Tri-Pane).

- [ ] **Step 2: Implement seamless mode switcher in WritingHeaderBar & WritingWorkspace**
  - Add segmented control in header:
    - Focus Drafting (Dual: Editor + AI Assistant)
    - Typeset & Preview (Dual: Editor + PDF Preview)
    - Omni Studio (Tri-Pane: Editor + PDF Preview + AI Assistant)
  - Ensure editor and preview panes smoothly adapt their widths and ratio.

- [ ] **Step 3: Run tests and verify success**
  - Run: `npm --prefix apps/web run test -- src/features/writing/__tests__/WritingWorkspace.test.tsx --run`

- [ ] **Step 4: Commit and fast VPS sync**
  - `git add apps/web/src/features/writing/components/WritingWorkspace.tsx apps/web/src/features/writing/components/WritingHeaderBar.tsx apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
  - `git commit -m "feat(workspace): add ergonomic studio mode switcher for writing and graph"`
  - `bash scripts/deploy_to_vps.sh --fast`

---

### Task 8: The 4 Verification Gates & Documentation Protocol

**Files:**
- Modify: `docs/HANDOFF.md`
- Verify: Full verification suite

- [ ] **Step 1: Run the 4 Verification Gates**
  - Gate 1: `uv run ruff check . && uv run ruff format --check .`
  - Gate 2: `uv run pytest apps/api/tests/test_library_endpoints.py apps/api/tests/test_architecture_boundary.py`
  - Gate 3: `npm --prefix apps/web run test -- --run`
  - Gate 4: `npm --prefix apps/web run build`

- [ ] **Step 2: Update HANDOFF.md**
  - Record the completion of the 8-point international academic studio upgrade.

- [ ] **Step 3: Commit and fast VPS sync**
  - `git add docs/HANDOFF.md`
  - `git commit -m "docs(handoff): complete 8-point international academic studio upgrade"`
  - `bash scripts/deploy_to_vps.sh --fast`
