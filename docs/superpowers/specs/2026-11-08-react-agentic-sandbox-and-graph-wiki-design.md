# ReAct Agentic Architecture with Sandbox & Skills Management, Library List Mode, and GraphRAG vs GraphWiki Dual Experience

- **Date:** 2026-11-08
- **Author:** Senior Production Architect & Antigravity Pair
- **Status:** Draft for Review
- **Document Path:** `docs/superpowers/specs/2026-11-08-react-agentic-sandbox-and-graph-wiki-design.md`

---

## 1. Executive Summary & Intent

### 1.1 Context & Problem Statement
VeriScholar's current implementation suffers from architectural bottlenecks across three key modules:
1. **`/library` (Document Storage):** Defaulted to an oversized `Grid` view with an intrusive floating AI assistant FAB (`GraphRagAssistantFab`) that adds visual noise and duplicates functionality found in Reading and Graph workspaces.
2. **`/writing` (AI Co-Author):** The existing `LatexCoauthorAgent` is a monolithic 2,200+ line implementation (`latex_agent.py`) relying on Chat Completions and raw JSON regex parsing. It regenerates entire multi-thousand-line `main.tex` files on every turn, causing token exhaustion, truncated files, broken LaTeX delimiters, high latency, and frequent runtime failures ("NOT WORKING").
3. **`/graph` (GraphRAG & GraphWiki):** Lacks a persistent, production-grade AI research assistant. While GraphRAG (Canvas visualization) and GraphWiki (structured encyclopedia) represent two complementary viewpoints of the knowledge graph, they lack bidirectional synchronization, semantic discovery (when users cannot remember exact paper titles or formulas), and visual graph orchestration when the library scales to hundreds of papers (the "hairball" problem).
4. **System Prompts & Agent "Limbs":** System prompts across the system are monolithic and rigid. Agents lack real actuators ("tay chân") to manipulate files, run compilers in an isolated sandbox (E2B / local CLSI), and lack modular, specialized skills (typography, tables, citations, compiler healing) needed for disciplined execution without hallucinations ("hoạt động luyên thuyên").

### 1.2 Goals, Non-Goals, and Anti-Goals
- **Goals:**
  - Make `/library` default to `List` view with `localStorage` persistence, clear bulk actions, and eliminate the floating AI FAB.
  - Establish a unified **ReAct Agentic Sandbox Architecture** for `/writing`: equip the agent with real filesystem actuators (`read_file`, `write_file`, `edit_file_block`, `list_directory`, `run_latex_compiler`, `inspect_compiler_log`, `search_bibtex_keys`, `query_library_evidence`) running inside an isolated sandbox with self-healing compilation.
  - Implement a **Modular Skills Management System** where specialized markdown skills (`typography`, `tables-figures`, `bibtex`, `clsi-healing`, `literature-synthesis`) are loaded dynamically on demand.
  - Unify `/graph` with a dedicated AI Research Sidebar supporting semantic discovery, Knowledge Graph Canvas Spotlight & Camera Auto-Fit (extending existing high-performance D3-force canvas in `KnowledgeGraphCanvas.tsx`), and synchronized Article Navigation with smooth section anchor scrolling (GraphWiki).
  - Migrate interactive conversational AI agents (`LatexCoauthorAgent` in `/writing` and `GraphAgent` in `/graph`, complementing the existing `SocraticAgent`) to the modern **OpenAI Responses API (`POST /v1/responses`)** with native function calling, streaming `reasoning` thoughts, structured tool call cycles, and robust error handling.
  - Pass all 4 Monorepo Verification Gates (Ruff, Pytest, Vitest, Vite Build) at every phase.
- **Non-Goals:**
  - Rewriting the core PDF viewer canvas (`PdfPageCanvas`).
  - Replacing PostgreSQL/pgvector storage backends.
- **Anti-Goals:**
  - Blind deletion of legacy code or unit tests before new replacements are verified, which would break monorepo gates.
  - Full-file regeneration of LaTeX documents during co-authoring turns.

---

## 2. Pillar 1: `/library` Clean Document Management

### 2.1 UX & State Specifications
1. **Default View Mode:**
   - Change default `viewLayout` from `"grid"` to `"list"`.
   - Read from `localStorage.getItem("verischolar:library:layout") || "list"`.
   - On user toggle, persist selection to `localStorage`.
2. **Removal of Floating AI FAB:**
   - Completely remove `<GraphRagAssistantFab />` from `LibraryWorkspaceView.tsx`.
   - The `/library` route becomes a clean, distraction-free document management environment.
3. **List View Optimization:**
   - Display clear metadata table columns: Title & Primary Author, Year, Folder Badge, Star / Bookmark, Index Status, Actions (`Open in Reading`, `Move to Folder`, `Delete`).
   - Add responsive selection checkboxes for batch operations.
4. **Bulk Action Bar:**
   - When 1 or more documents are selected, display floating bottom action bar:
     - `Move to Folder` modal trigger.
     - `Export BibTeX` (copies or downloads aggregated `.bib` entries).
     - `Delete Selected` with confirmation modal.

---

## 3. Pillar 2: `/graph` Dual-View & AI Orchestrator

### 3.1 Understanding GraphRAG vs GraphWiki
- **GraphRAG View (Spatial / Relational Canvas):** An interactive network visualization built on high-performance HTML5 Canvas with `d3-force` simulation (`KnowledgeGraphCanvas.tsx`), rendering papers, seminal concepts, and citations as nodes and edges with halo communities. Best for understanding structural topology, bridges, and citation clusters.
- **GraphWiki View (Narrative / Deep Read):** A structured academic encyclopedia rendering synthesized Markdown articles, formula derivations, and interlinked concepts with `[[wikilinks]]`. Best for deep comprehension and linear reading.
- **Core Principle:** Both views are two synchronized lenses onto the **same underlying Knowledge Graph**.

### 3.2 Solving the "Hairball" Problem with Hundreds of Papers
When a user library contains 100–500+ papers, force-directed graphs degrade into an unreadable "hairball".
1. **Hierarchical Community Clustering (Louvain Algorithm in D3):**
   - At zoom level `< 0.6`, collapse individual paper nodes into high-level Thematic Community Metanodes (e.g., `Attention & Transformers`, `Generative Diffusion`, `Graph Representation Learning`).
   - Clicking a metanode or zooming in (`>= 0.6`) smoothly expands the community into individual paper and concept nodes.
2. **Directed Evolutionary Graph Walk:**
   - When a user asks about historical origins (e.g. *"What paper or formula led to modern LLMs?"*), the agent does not merely highlight disjointed nodes.
   - The agent returns a chronological directed path:
     `Bahdanau Attention (2014) ──[1]──> Vaswani Transformer (2017) ──[2]──> Radfort GPT-1 (2018) ──[3]──> Kaplan Scaling Laws (2020)`.
   - Canvas animates glowing directional edges numbered `1 -> 2 -> 3` using the existing D3 simulation render loop.

### 3.3 Bidirectional View Navigation & State Preservation
1. **GraphRAG ➔ GraphWiki:**
   - Double-clicking or clicking "Read Wiki Article" on any node opens the GraphWiki tab, automatically loading the corresponding article (e.g. `slug: attention-is-all-you-need` or `slug: scaled-dot-product`).
2. **GraphWiki ➔ GraphRAG:**
   - Clicking a `[[wikilink]]` in any article offers an inline option "Show on Graph" which switches view to GraphRAG, highlights the node, and smoothly pans/zooms the camera.
3. **Cross-View Search State:**
   - If the AI Assistant highlights a subgraph while in GraphRAG view, switching to GraphWiki view **pins the highlighted entities to the top of the Wiki sidebar** so the user does not lose their search context.

### 3.4 AI Research Assistant in `/graph` & Canvas Event Transport
Replace the floating bubble with a dedicated, collapsible **Right Sidebar AI Assistant** (`GraphAssistantPane`):
- **Tools Available to Graph Agent:**
  1. `search_knowledge_graph(query, mode="hybrid")`: Semantic vector search + Cypher graph traversal.
  2. `spotlight_canvas_subgraph(node_ids, edge_ids, path_order)`: Sends structured UI events to dim unrelated nodes to 15% opacity, glow target nodes, and smoothly pan/zoom camera to fit.
  3. `open_wiki_section(slug, heading_anchor)`: Commands the Wiki viewer to load an article and smooth-scroll to a specific formula or heading.
  4. `search_academic_web_arxiv(query)`: If the library lacks the relevant seminal paper, queries ArXiv/Semantic Scholar and returns metadata with a `[+ Import to Library & Graph]` one-click trigger.
- **Frontend Event Transport Architecture:**
  - Graph Agent tool execution emits typed SSE event: `event: graph_spotlight` with `{ node_ids: string[], edge_ids: string[], path_order?: string[] }`.
  - Handled by a shared Zustand store (`useWikiGraphStore`) which updates `spotlightNodeIds` in `KnowledgeGraphCanvas`, triggering alpha dimming and smooth camera tweening (`pan`/`zoom` interpolation) within the canvas render loop.
  - Cross-view behavior: When the user is on the `Wiki` view tab and AI triggers a spotlight, a floating banner/pill appears: `[ 🗺️ Xem cụm liên quan trên đồ thị (N nút) ]`. Clicking it smoothly switches to `graph` mode and focuses the camera.
  - ArXiv Import trigger: When user clicks `[+ Import to Library & Graph]`, frontend invokes the existing `documentsApi.ingestDocument({ source_type: "arxiv_id", url_or_doi: arxiv_id })` pipeline, automatically triggering background chunking, embedding, and node generation.

---

## 4. Pillar 3: ReAct Agentic Sandbox (`/writing` Co-Author & CLSI)

### 4.1 ReAct Loop with Real Filesystem Limbs ("Tay Chân")
Instead of text generation in a vacuum, the new `LatexCoauthorAgent` operates as a ReAct agent inside the draft's workspace sandbox (E2B sandbox or local CLSI workspace).

```mermaid
flowchart TD
    User["User Prompt in /writing"] --> Agent["LatexCoauthorAgent (Responses API)"]
    Agent --> SkillManager["Skill Manager (Injects targeted skills)"]
    SkillManager --> Agent
    
    subgraph Sandbox["Sandbox Execution Boundary (E2B / CLSI Workspace)"]
        FS["Draft Filesystem: main.tex, references.bib, figures/"]
        Compiler["CLSI Engine: latexmk / pdflatex / xelatex"]
    end
    
    Agent -->|"read_file(path, start, end)"| FS
    Agent -->|"edit_file_block(path, target, replacement)"| FS
    Agent -->|"write_file(path, content)"| FS
    Agent -->|"list_directory(path)"| FS
    Agent -->|"run_latex_compiler(engine)"| Compiler
    Compiler -->|"compiler stdout/stderr & log"| Agent
    
    Agent -->|"Self-Correction if errors detected"| Agent
    Agent -->|"SSE Stream: reasoning, tool_call, observation, token"| Client["Frontend WritingWorkspace"]
```

### 4.2 Actuator Tool Definitions & 2-File Draft Scope
The draft model maintains a clean, robust 2-file persistence model (`DraftModel.content` = `main.tex`, `DraftModel.bib_content` = `references.bib`) plus associated figure assets.
1. `read_file`:
   - `path: str` (`main.tex` or `references.bib`)
   - `start_line: int | null`
   - `end_line: int | null`
2. `write_file`:
   - `path: str`
   - `content: str`
3. `edit_file_block`:
   - `path: str`
   - `target_block: str` (exact contiguous string to replace)
   - `replacement_block: str` (drop-in replacement content)
4. `list_directory`:
   - `path: str` (default `"."`, lists `main.tex`, `references.bib`, and asset images in `figures/`)
5. `run_latex_compiler`:
   - `engine: "pdflatex" | "xelatex" | "auto"`
   - `synctex: bool` (default `True`)
6. `inspect_compiler_log`:
   - `filter: "errors_only" | "all" | "warnings"`
7. `search_bibtex_keys`:
   - `query: str` (returns existing keys in `references.bib` to prevent undefined citations)
8. `query_library_evidence`:
   - `query: str` (queries the user's personal scholar library knowledge graph to retrieve evidence, author insights, and BibTeX snippets for cross-referencing)

### 4.4 Sandbox State Lifecycle & Database Synchronization Contract
To guarantee consistency across asynchronous user editing in CodeMirror and agent execution:
1. **Turn Initialization (Ephemeral Sandbox Isolation):**
   - At turn start, `DraftService` pulls current `content` and `bib_content` (or accepts unsaved client buffer if newer) and unpacks all draft assets into an isolated directory `/tmp/verischolar_sandboxes/{draft_id}_{turn_id}`.
2. **Tool Execution Phase:**
   - Agent executes ReAct cycles exclusively within this sandbox filesystem boundary.
   - Any edits made via `edit_file_block` or `write_file` modify the sandbox directory directly.
   - Compilations (`run_latex_compiler`) execute against the real filesystem in this directory.
3. **Turn Finalization & Atomic Commit:**
   - Once the agent succeeds and verifies compilation, `DraftService` reads back `main.tex` and `references.bib` from the sandbox.
   - Commits changes to PostgreSQL (`DraftModel`) with OCC version increment (`version = version + 1`).
   - Emits SSE event `content_update` / `done` containing `{ main_tex: str, bib_content: str, version: int }`.
   - Frontend `WritingAssistantPane` receives the event and updates CodeMirror editor buffers and triggers re-rendering of the PDF preview.
   - The ephemeral directory is cleaned up.

---

## 5. Pillar 4: Modular Skills Management Architecture

### 5.1 Skill Repository Structure
Skills are stored as versioned, focused markdown specification files in `apps/api/src/api/skills/`:

```
apps/api/src/api/skills/
├── typography/
│   └── academic_typography.md       # Paragraph spacing, \vspace, \linespread, IEEE/ACM page budgets
├── styling/
│   ├── tables_and_figures.md        # booktabs standard, column alignment, subfloats, multirow
│   └── math_formatting.md           # KaTeX/LaTeX math environments (align, gather, equation, bmatrix)
├── references/
│   └── bibtex_standard.md           # Academic citation keys, @article/@inproceedings schema, DOI
├── compiler/
│   └── clsi_self_healing.md         # Diagnostic heuristics for common Tectonic/pdflatex log errors
└── graph/
    └── literature_synthesis.md      # Methodological gap identification, cross-paper comparison matrix
```

### 5.2 Dynamic Skill Manager & Prompt Assembly
A dedicated service `SkillManagerService` in `apps/api/src/api/services/skill_manager.py`:
- Caches markdown skills in memory, loaded via `pathlib.Path(__file__).parent.parent / "skills"` for reliable container packaging.
- Exposes `get_skills_for_task(task_type: str, requested_skills: list[str]) -> str`.
- When `/writing` requests co-authoring: automatically loads `academic_typography`, `tables_and_figures`, `bibtex_standard`, and `clsi_self_healing`.
- When `/graph` requests research synthesis: loads `literature_synthesis`.
- **Responses API Assembly:**
  - For `POST /v1/responses`, the `instructions` field receives:
    ```
    base_system_prompt
    
    ## ACTIVE SPECIALIZED SKILLS & CONSTRAINTS
    {concatenated_markdown_skills}
    ```
  - Eliminates token bloat while giving the agent clear, structured guidance on line spacing, equation numbering, and compiler healing.

---

## 6. Phased Implementation Roadmap & Verification Gates

### Phase 1: `/library` Refinement (Quick-Win)
- Update `LibraryWorkspaceView.tsx`: default to `list`, add `localStorage` persistence, remove `GraphRagAssistantFab`.
- Verify list view styling, folder navigation, and document selection.
- Run Gates: Vitest, Vite Build.

### Phase 2: Modular Skills System & Sandbox Tools
- Create `apps/api/src/api/skills/` with the 5 core academic skills.
- Implement `SkillManagerService`.
- Build the ReAct sandbox toolset (`read_file`, `write_file`, `edit_file_block`, `list_directory`, `run_latex_compiler`, `inspect_compiler_log`).
- Unit test tools against local temporary CLSI workspace directories.
- Run Gates: Ruff, Pytest.

### Phase 3: New `/writing` LatexCoauthorAgent (OpenAI Responses API)
- Create new `LatexCoauthorAgent` using `POST /v1/responses` with function calling, self-healing compilation loop, and structured streaming events.
- Wire into `DraftService.stream_chat_assist`.
- Update frontend `WritingAssistantPane` to handle targeted diff patches and compile status badges seamlessly.
- Run Gates: Ruff, Pytest, Vitest, Vite Build.

### Phase 4: `/graph` Assistant & Visual Orchestration
- Build `GraphAssistantPane` in frontend with responsive right drawer / sidebar.
- Implement backend `GraphAgent` supporting Cytoscape spotlighting tools (`spotlight_canvas_subgraph`, `open_wiki_section`, `search_knowledge_graph`).
- Wire Cytoscape canvas camera auto-fit animations and node dimming.
- Run Gates: Vitest, Vite Build, Pytest.

### Phase 5: Safe Cleanup & Monorepo Gates Verification
- Deprecate dead monolithic code in `latex_agent.py`.
- Update all outdated tests to reflect new Responses API and tool execution contracts.
- Verify 100% pass across all 4 Verification Gates:
  1. `uv run ruff check . && uv run ruff format --check .`
  2. `uv run pytest -q`
  3. `npm --prefix apps/web run test`
  4. `npm --prefix apps/web run build`
