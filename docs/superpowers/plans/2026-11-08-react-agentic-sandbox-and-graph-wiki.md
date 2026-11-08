# ReAct Agentic Sandbox, Library List View, and Graph-Wiki Dual Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Establish a modular ReAct agentic architecture with real filesystem sandbox actuators and self-healing compilation for `/writing`, implement a dual-view GraphRAG/GraphWiki AI orchestrator with canvas spotlighting in `/graph`, and refine `/library` with default List layout and no floating AI FAB.

**Architecture:** 
1. `/library` defaults to List layout with `localStorage` persistence and eliminates the floating AI bubble.
2. Modular Markdown Skills (`apps/api/src/api/skills/`) managed by `SkillManagerService` dynamically injected into OpenAI Responses API instructions.
3. Ephemeral turn sandbox for `/writing` with filesystem actuators (`read_file`, `write_file`, `edit_file_block`, `run_latex_compiler`, `inspect_compiler_log`, `search_bibtex_keys`, `query_library_evidence`) operating on `main.tex` and `references.bib` with self-healing compile loops.
4. `/graph` dedicated AI Research Assistant streaming canvas spotlighting and Wiki navigation events to the D3-force canvas in `KnowledgeGraphCanvas.tsx`.

**Tech Stack:** Python 3.12 (FastAPI, Pydantic v2, OpenAI Python SDK v1.65+, SQLAlchemy, asyncpg), React 19, TypeScript 5.8, Tailwind CSS v4, D3-force Canvas, Vitest, Pytest, Ruff.

**Spec:** `docs/superpowers/specs/2026-11-08-react-agentic-sandbox-and-graph-wiki-design.md`

## Global Constraints
- **Model Standard:** Use OpenAI Responses API (`POST /v1/responses`) for interactive conversational agents (`LatexCoauthorAgent` and `GraphAgent`).
- **2-File Draft Scope:** Strictly maintain the 2-file persistence contract (`main.tex` and `references.bib` in PostgreSQL `DraftModel`) plus image assets.
- **Canvas Preserved:** Extend existing `d3-force` HTML5 `<canvas>` in `KnowledgeGraphCanvas.tsx` with spotlighting and camera interpolation; do not rewrite into Cytoscape.js.
- **4 Verification Gates:** Every task deliverable must pass Ruff (`uv run ruff check . && uv run ruff format --check .`), Pytest (`uv run pytest -q`), Vitest (`npm --prefix apps/web run test`), and Vite build (`npm --prefix apps/web run build`).

## Review Focus
1. **Concurrency and State Isolation:** Ephemeral turn sandboxes must never leak temporary files or race across simultaneous drafts.
2. **Whitespace and LaTeX Escaping in Block Edits:** `edit_file_block` must handle multiline LaTeX blocks with braces `{}` without regex corruption.
3. **Empty / Failed Compilation Fallback:** If `latexmk` fails repeatedly, agent must gracefully return error diagnostic details without destroying valid drafts.
4. **Canvas Dimming Performance:** Alpha dimming to 15% on 500+ nodes must not drop 60fps frame rates on high-DPI displays.
5. **No Broken Legacy Imports:** Deprecating `latex_agent.py` must not leave dangling imports in `draft_service.py` or unit tests.

---

### Task 1: `/library` Refinement (Default List View & Remove AI Assistant FAB)

**Files:**
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx:40-60,520-530`
- Test: `apps/web/src/features/library/__tests__/LibraryWorkspaceViewFix.test.tsx`

- [x] **Step 1:** Write the failing Vitest test in `LibraryWorkspaceViewFix.test.tsx` checking that `LibraryWorkspaceView` defaults to List view layout (reading from `localStorage`), toggling layout persists to `localStorage`, and `GraphRagAssistantFab` is not present in the DOM.
- [x] **Step 2:** Run `npm --prefix apps/web run test -- src/features/library/__tests__/LibraryWorkspaceViewFix.test.tsx` to confirm failure.
- [x] **Step 3:** In `LibraryWorkspaceView.tsx`, remove `import { GraphRagAssistantFab }` and its JSX element; update `viewLayout` state initialization to read from `localStorage.getItem("verischolar:library:layout") || "list"`; persist on toggle.
- [x] **Step 4:** Re-run Vitest test to ensure it passes.
- [x] **Step 5:** Run `npm --prefix apps/web run test` and `npm --prefix apps/web run build` to ensure no regressions.
- [x] **Step 6:** Commit with message: `feat(library): default to list view with localStorage persistence and remove floating AI assistant`

---

### Task 2: Modular Academic Skills Management System

**Files:**
- Create: `apps/api/src/api/skills/typography/academic_typography.md`
- Create: `apps/api/src/api/skills/styling/tables_and_figures.md`
- Create: `apps/api/src/api/skills/references/bibtex_standard.md`
- Create: `apps/api/src/api/skills/compiler/clsi_self_healing.md`
- Create: `apps/api/src/api/skills/graph/literature_synthesis.md`
- Create: `apps/api/src/api/services/skill_manager.py`
- Test: `apps/api/tests/unit/test_skill_manager.py`

- [x] **Step 1:** Write the failing Pytest test in `apps/api/tests/unit/test_skill_manager.py` verifying `SkillManagerService` loads skills from the skills directory, caches them, assembles structured prompt text with `## ACTIVE SPECIALIZED SKILLS`, and handles unknown skill names gracefully.
- [x] **Step 2:** Run `uv run pytest apps/api/tests/unit/test_skill_manager.py -q` to confirm failure.
- [x] **Step 3:** Create the 5 markdown skill files with concise, high-impact academic rules (spacing, `booktabs`, BibTeX formatting, compiler error patterns, and literature gap analysis).
- [x] **Step 4:** Implement `SkillManagerService` in `skill_manager.py` using `pathlib.Path(__file__).parent.parent / "skills"` and in-memory dict caching.
- [x] **Step 5:** Re-run `uv run pytest apps/api/tests/unit/test_skill_manager.py -q` to ensure all tests pass.
- [x] **Step 6:** Run `uv run ruff check apps/api/src/api/services/skill_manager.py && uv run ruff format --check apps/api/src/api/services/skill_manager.py`.
- [x] **Step 7:** Commit with message: `feat(skills): implement modular academic skills repository and SkillManagerService`

---

### Task 3: ReAct Sandbox Actuator Toolset & File Operations

**Files:**
- Create: `apps/api/src/api/agents/sandbox_tools.py`
- Test: `apps/api/tests/unit/test_sandbox_tools.py`

- [x] **Step 1:** Write the failing Pytest test in `apps/api/tests/unit/test_sandbox_tools.py` verifying all 8 sandbox tools in a temporary directory:
  1. `read_file(path, start_line, end_line)`
  2. `write_file(path, content)`
  3. `edit_file_block(path, target_block, replacement_block)`
  4. `list_directory(path)`
  5. `run_latex_compiler(engine)`
  6. `inspect_compiler_log(filter)`
  7. `search_bibtex_keys(query)`
  8. `query_library_evidence(query)`
- [x] **Step 2:** Run `uv run pytest apps/api/tests/unit/test_sandbox_tools.py -q` to confirm failure.
- [x] **Step 3:** Implement `SandboxWorkspace` and tool handlers in `apps/api/src/api/agents/sandbox_tools.py` with boundary checks preventing path traversal outside the sandbox directory.
- [x] **Step 4:** Re-run `uv run pytest apps/api/tests/unit/test_sandbox_tools.py -q` to ensure all 8 tool tests pass.
- [x] **Step 5:** Run Ruff check and format check.
- [x] **Step 6:** Commit with message: `feat(agent): implement ReAct sandbox filesystem actuators and compiler tools`

---

### Task 4: OpenAI Responses API `LatexCoauthorAgent` & Self-Healing Compile Loop

**Files:**
- Create: `apps/api/src/api/agents/latex_coauthor_agent.py`
- Modify: `apps/api/src/api/services/draft_service.py:930-1010`
- Test: `apps/api/tests/unit/test_latex_coauthor_agent.py`

- [x] **Step 1:** Write the failing Pytest test in `apps/api/tests/unit/test_latex_coauthor_agent.py` testing the full ReAct turn:
  - Agent receives user edit instruction.
  - Agent calls `read_file` -> `edit_file_block` -> `run_latex_compiler`.
  - Self-healing scenario: first compile fails, agent reads compiler log, fixes error via `edit_file_block`, second compile succeeds.
  - Emits SSE events (`reasoning`, `tool_call`, `observation`, `content_update`, `done`).
- [x] **Step 2:** Run `uv run pytest apps/api/tests/unit/test_latex_coauthor_agent.py -q` to confirm failure.
- [x] **Step 3:** Implement `LatexCoauthorAgent` in `latex_coauthor_agent.py` conforming to OpenAI Responses API (`POST /v1/responses` with function calling, tool execution loop, and skill injection).
- [x] **Step 4:** Wire `LatexCoauthorAgent` into `DraftService.stream_chat_assist` in `draft_service.py` to create the ephemeral turn sandbox `/tmp/verischolar_sandboxes/{draft_id}_{turn_id}` and commit updated `content` and `bib_content` on completion.
- [x] **Step 5:** Re-run Pytest test to verify 100% pass.
- [x] **Step 6:** Run monorepo Ruff checks.
- [x] **Step 7:** Commit with message: `feat(writing): implement LatexCoauthorAgent using OpenAI Responses API and self-healing compile loop`

---

### Task 5: `/graph` AI Research Assistant Backend (`GraphAgent`) & Canvas Tooling

**Files:**
- Create: `apps/api/src/api/agents/graph_agent.py`
- Modify: `apps/api/src/api/v1/endpoints/library.py` (add `/graph/chat:stream` route)
- Test: `apps/api/tests/unit/test_graph_agent.py`

- [x] **Step 1:** Write the failing Pytest test in `apps/api/tests/unit/test_graph_agent.py` testing `GraphAgent`:
  - `search_knowledge_graph` tool call.
  - `spotlight_canvas_subgraph` emitting `event: graph_spotlight` with node/edge IDs and chronological path order.
  - `open_wiki_section` emitting `event: open_wiki` with slug and heading anchor.
  - `search_academic_web_arxiv` returning paper metadata for import.
- [x] **Step 2:** Run `uv run pytest apps/api/tests/unit/test_graph_agent.py -q` to confirm failure.
- [x] **Step 3:** Implement `GraphAgent` in `graph_agent.py` with OpenAI Responses API and the `literature_synthesis` skill.
- [x] **Step 4:** Add streaming endpoint `POST /api/v1/library/graph/chat:stream` in `library.py` (or dedicated router).
- [x] **Step 5:** Re-run Pytest test to ensure all tests pass.
- [x] **Step 6:** Run monorepo Ruff check and format check.
- [x] **Step 7:** Commit with message: `feat(graph): implement GraphAgent with canvas spotlighting and wiki navigation tools`

---

### Task 6: Frontend `/graph` AI Assistant Pane, Canvas Spotlight & Wiki Sync

**Files:**
- Create: `apps/web/src/features/wiki/components/GraphAssistantPane.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx:150-300`
- Test: `apps/web/src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx`

- [x] **Step 1:** Write the failing Vitest test in `GraphAssistantAndSpotlight.test.tsx` verifying:
  - Collapsible `GraphAssistantPane` renders in `/graph`.
  - When `graph_spotlight` event is received, `spotlightNodeIds` updates on canvas.
  - Camera animation is triggered to focus on spotlighted nodes.
  - Floating pill `[ 🗺️ Xem cụm liên quan trên đồ thị ]` appears when on Wiki tab.
- [x] **Step 2:** Run `npm --prefix apps/web run test -- src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx` to confirm failure.
- [x] **Step 3:** In `KnowledgeGraphCanvas.tsx`, add `spotlightNodeIds?: string[]` prop; in the render loop, set `ctx.globalAlpha = 0.15` for non-spotlighted nodes and draw glowing halos on spotlighted nodes; add camera tweening (`pan`/`zoom` interpolation).
- [x] **Step 4:** Build `GraphAssistantPane.tsx` with streaming chat UI, model selector, and event handling for spotlighting and wiki anchor navigation.
- [x] **Step 5:** Integrate `GraphAssistantPane` into `WikiGraphWorkspaceView.tsx`.
- [x] **Step 6:** Re-run Vitest test to ensure 100% pass.
- [x] **Step 7:** Run `npm --prefix apps/web run build` to verify clean build.
- [x] **Step 8:** Commit with message: `feat(graph): add GraphAssistantPane with canvas spotlighting and bidirectional wiki sync`

---

### Task 7: Monorepo Safe Cleanup & 4 Verification Gates

**Files:**
- Deprecate/Clean: Remove dead monolithic code from `apps/api/src/api/agents/latex_agent.py`
- Modify: Update any tests or imports referencing deprecated classes
- Verification: Monorepo 4 Gates check

- [ ] **Step 1:** Remove dead legacy classes from `latex_agent.py` while ensuring all endpoints now cleanly route to `latex_coauthor_agent.py`.
- [ ] **Step 2:** Gate 1: Run `uv run ruff check . && uv run ruff format --check .` and ensure 0 errors.
- [ ] **Step 3:** Gate 2: Run `uv run pytest -q` across all backend tests and ensure 100% pass.
- [ ] **Step 4:** Gate 3: Run `npm --prefix apps/web run test` across all frontend tests and ensure 100% pass.
- [ ] **Step 5:** Gate 4: Run `npm --prefix apps/web run build` and ensure production build completes with 0 TypeScript/bundler errors.
- [ ] **Step 6:** Commit with message: `refactor(cleanup): deprecate legacy monolithic latex agent and verify all 4 gates`
