# Design Document: Cognitive GraphRAG & Unified Living Synthesis Workspace

- **Date:** 2026-11-10
- **Status:** Review Finalized (Pending User Approval)
- **Author:** Antigravity (AI Pair Programmer) & dungdam.gg15@gmail.com
- **Target Audience:** Full-stack builders, academic researchers, and system maintainers

---

## 1. Intent and the "Why" (Cognitive Neuroscience & Researcher Pain Points)

Modern academic discovery platforms suffer from severe cognitive misalignment:
1. **Visual Gimmickry vs. Cognitive Utility:** Force-directed 2D/3D graphs frequently render arbitrary mathematical formulas and uncurated concept bubbles that overwhelm human working memory without conveying semantic hierarchy.
2. **The Working Memory Bottleneck (Miller's Law 7±2 & Sweller's Cognitive Load Theory):** Researchers can process only 3–5 interconnected ideas at once. Presenting 50+ floating nodes creates high *extraneous cognitive load* and mental fatigue.
3. **Memory Interference & The Forgetting Curve (Ebbinghaus):** Researchers reading multiple papers suffer from proactive and retroactive memory interference. Returning to a paper, they do not want to re-read a 300-word abstract; they need an instant associative trigger answering: *What did this paper inherit, what single bottleneck did it break, and what vulnerability did it leave behind?*
4. **The "Orphaned Wiki" Dilemma:** A standalone wiki detached from the knowledge graph creates a jarring context switch and feels empty or vague. Spatial awareness (Graph) and deep synthesis (Wiki) belong together.

**Core Vision:** Transform VeriScholar from a naive document list and abstract visualizer into an **External Cortical Extension**—a unified knowledge workspace where the Knowledge Graph provides macro-spatial navigation, and the Living Synthesis Dossier provides immediate, high-density cognitive synthesis.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **G1: Epistemic Lineage Ontology:** Discard mathematical formula similarity AST matching. Re-architect the paper-to-paper graph around 4 epistemic relationships:
  - `EXTENDS` (Architectural lineage / Component substitution)
  - `CHALLENGES` (Empirical claim contestation / Metric debunking)
  - `SOLVES` (Direct resolution of an open limitation)
  - `COMPETES` (Pareto frontier rival on the same problem/benchmark)
- **G2: Unified Synthesis Dossier (Merged Wiki & Graph):** Replace the disconnected `/wiki` workspace with an integrated **Living Synthesis Dossier** side-drawer directly accessible within `/graph`. Clicking a thematic cluster or lineage stream generates or retrieves a synthesized literature review with a side-by-side trade-off matrix.
- **G3: Deterministic 3-Tier Metadata Extraction:** Ensure 100% precision for `authors` and `publication_year` in `/library`:
  - Tier 1: Embedded PDF XMP / Document Info metadata (< 10ms, synchronous on upload).
  - Tier 2: arXiv ID / DOI regex matcher with Crossref / arXiv REST API cache (< 150ms, synchronous on upload).
  - Tier 3: Fast first-page structured LLM extractor (`gpt-6-luna`, < 800 tokens, async background fallback).
  - Ensure search discovery saves persist `authors` and `publication_year` immediately.
- **G4: Ego-Graph Spotlight & 3-Second Technical Delta Card:**
  - Clicking a paper node dims 90% of unrelated nodes to 15% opacity.
  - Highlights 1-hop Ancestors (Blue) and 1-hop Descendants (Teal).
  - Displays the 3-point Delta Card: *Inherited Foundation*, *Breakthrough Delta*, *Unsolved Bottleneck*.

### Non-Goals
- Full-fledged block-based WYSIWYG rich text editor (e.g. recreating Notion/Obsidian inside the browser).
- Automatic LaTeX AST tree similarity calculator across arbitrary math equations (proven mathematically brittle and unhelpful to research workflows).
- Real-time multi-user live cursor collaboration on the canvas.

### Anti-Goals
- Gimmicky formula nodes floating disconnectedly without conceptual context.
- Blocking PDF uploads for 30+ seconds while waiting for heavy LLMs (Tier 1 & 2 execute in < 200ms; Tier 3 is strictly async fallback).
- Introducing Vietnamese text to the frontend UI (strictly 100% English academic terminology across all interfaces).

---

## 3. Architectural Constraints & System Boundaries

1. **LLM Models:** Strictly restricted to the 4 canonical models:
   - `gpt-6-luna` (Fast extraction, delta generation, metadata parsing)
   - `gpt-6.1-terra` (Balanced synthesis, literature reviews, dossier generation)
   - `gpt-6.1-sol` (Deep mathematical verification, complex citation graphs)
   - `gpt-6-astra` (Multi-modal figure analysis, scanned document OCR)
2. **Frontend Standards:**
   - Single-line header (`h-14`) with count badges matching `/search`.
   - Dark theme styling: `bg-[#0f0e0d]`, `bg-[#181614]`, borders `#282522`, primary accent amber `#d97706`/`#f59e0b`.
   - React 18 / Lucide icons / Tailwind CSS / Vitest unit tests for all components.
3. **Backend Standards:**
   - FastAPI + SQLAlchemy 2.0 AsyncSession + Pydantic v2.
   - Clean architecture: Router $\to$ Service $\to$ Repository / Adapter.
   - Zero breaking changes to existing `/api/v1/documents` and `/api/v1/graph` consumer contracts.
4. **Verification Gates:**
   - Ruff lint & format clean.
   - Pytest unit and integration suite passing (650+ tests).
   - Vitest frontend suite passing (410+ tests).
   - Production Vite TypeScript build (`npm run build`) passing with code 0.

---

## 4. Approaches Considered & Trade-offs

| Aspect | Approach 1: Unified Knowledge & Synthesis Workspace (CHOSEN) | Approach 2: Dual Split-Screen Workspace (REJECTED) |
| :--- | :--- | :--- |
| **UX Architecture** | Wiki is embedded as a slide-over **Living Synthesis Dossier** inside `/graph`. Graph is the primary canvas; dossier provides deep cluster synthesis. | Two independent routes (`/graph` and `/wiki`) with an optional 50/50 horizontal split-screen view. |
| **Cognitive Load** | **Minimal.** Zero route jumping; spatial awareness and synthesized reading happen in one contextual flow. | **High.** Split view cramps canvas and text on screens < 15", causing visual overwhelm. |
| **Graph Semantics** | Replaces formula nodes with 4 Epistemic Lineage relationships (`EXTENDS`, `CHALLENGES`, `SOLVES`, `COMPETES`). | Keeps formula nodes as secondary filters alongside concept nodes. |
| **Maintenance** | Single cohesive codebase for graph and synthesis; unified state management. | Dual state synchronization between standalone wiki models and graph state. |

**Decision:** The user explicitly chose **Approach 1**.

---

## 5. Detailed Component Specifications

### 5.1. Backend: 3-Tier Metadata Extraction Pipeline
File: `apps/api/src/api/services/metadata_extraction_service.py`
- **Method:** `async def extract_paper_metadata(blob_bytes: bytes, filename: str) -> ExtractedPaperMetadata`
- **Execution Lifecycle:**
  1. *Tier 1 (XMP/DocInfo) [Synchronous during upload, < 10ms]:*
     PyMuPDF `fitz.open(stream=blob_bytes)` inspection for `title`, `author`, `creationDate`.
  2. *Tier 2 (Header Regex & API Lookup) [Synchronous during upload, < 150ms]:*
     Extract first page text header. Check regex for:
     - `arXiv:([0-9]{4}\.[0-9]{4,5}(v[0-9]+)?)`
     - `10\.\d{4,9}/[-._;()/:A-Z0-9]+` (DOI)
     If arXiv ID or DOI is found: query internal Crossref/arXiv resolver or adapter cache with a 1.5s timeout. If resolved, populate `authors` and `publication_year` immediately.
  3. *Tier 3 (Fast LLM First-Page Fallback) [Asynchronous background task, ~1.5s]:*
     If and only if Tier 1 and Tier 2 return null authors/year, queue background task passing the first 800 tokens to `gpt-6-luna`:
     ```json
     {
       "title": "Attention Is All You Need",
       "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit"],
       "publication_year": 2017
     }
     ```
  4. Automatically update `DocumentModel.authors`, `DocumentModel.publication_year`, and `DocumentModel.title`.
- **Search Discovery Save Integration:**
  In `apps/api/src/api/v1/endpoints/discovery.py:129`, ensure `authors=payload.authors` and `publication_year=payload.publication_year` are persisted and exposed in `DocumentResponseData`.

### 5.2. Backend: Epistemic Graph Ontology & Edge Lifecycle
Files: `apps/api/src/api/services/graph_rag_service.py`, `apps/api/src/api/db/models/graph.py`
- **Remove Formula Nodes:** Remove formula entity extraction from primary graph nodes. Math formulas remain attributes inside paper summaries rather than disconnected graph entities.
- **Edge Type Coexistence & DB Constraints:**
  Legacy edge types (`PROPOSES`, `EVALUATED_ON`, `ACHIEVES`, `REQUIRES`, `CITES`) are preserved for Method and Benchmark connections.
  Paper-to-paper edges are specialized into 4 Epistemic types:
  ```python
  class EpistemicRelationType(str, Enum):
      EXTENDS = "EXTENDS"                     # Builds on top of architecture/technique
      CHALLENGES = "CHALLENGES"               # Disproves or limits previous claim
      SOLVES = "SOLVES"                       # Resolves explicit flaw in prior work
      COMPETES = "COMPETES"                   # Pareto frontier rival on same benchmark
  ```
  The PostgreSQL check constraint `ck_graph_edges_type` is expanded to include `('EXTENDS', 'CHALLENGES', 'SOLVES', 'COMPETES')`.
- **Edge Extraction Lifecycle:**
  Epistemic edges are identified during citation context resolution (`resolve_references`) using the surrounding citation sentence (`citation_context`), avoiding expensive $O(N^2)$ cross-library comparisons.

### 5.3. Backend: Technical Delta Engine
Files: `apps/api/src/api/services/graph_rag_service.py`, `apps/api/src/api/v1/endpoints/graph.py`
- **Storage:** Persisted in `DocumentModel.parsed_metadata["technical_delta"]`.
- **Computation:** Pre-computed during background graph extraction using `gpt-6-luna`. If accessed for an older paper without delta metadata, a lazy cache-aside generation computes and persists it on first read.
- **Endpoint:** `GET /api/v1/graph/documents/{document_id}/technical-delta`
- **Response Schema:**
  ```json
  {
    "document_id": "86e50ea5-fb9b-4aff-a1ae-319857e6c8a4",
    "title": "Attention Is All You Need",
    "publication_year": 2017,
    "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit"],
    "technical_delta": {
      "inherited_foundation": "Sequence-to-sequence recurrence and encoder-decoder alignment from Bahdanau et al.",
      "breakthrough_delta": "Complete elimination of recurrent and convolutional layers in favor of parallel multi-head self-attention.",
      "unsolved_bottleneck": "Quadratic O(N^2) memory complexity in sequence length; lacks efficient local memory access."
    },
    "ancestors": [{"id": "...", "title": "Neural Machine Translation...", "relation": "EXTENDS"}],
    "descendants": [{"id": "...", "title": "FlashAttention...", "relation": "SOLVES"}]
  }
  ```

### 5.4. Backend: Living Synthesis Dossier Engine
Files: `apps/api/src/api/services/wiki_service.py`, `apps/api/src/api/v1/endpoints/wiki.py`
- **Endpoint:** `POST /api/v1/wiki/synthesis/cluster`
- **Request Body:**
  ```json
  {
    "cluster_id": "community-0",
    "topic_name": "Attention Mechanisms & Foundation Models",
    "document_ids": ["uuid-1", "uuid-2", "uuid-3"]
  }
  ```
- **Response Contract:**
  ```json
  {
    "cluster_id": "community-0",
    "topic_name": "Attention Mechanisms & Foundation Models",
    "synthesis_narrative_markdown": "# Evolution of Attention Mechanisms\n...",
    "trade_off_matrix": [
      {
        "paper_title": "Attention Is All You Need",
        "year": 2017,
        "core_mechanism": "Scaled Dot-Product Self-Attention",
        "primary_advantage": "Full parallelization across sequence length",
        "major_limitation": "O(N^2) memory ceiling"
      },
      {
        "paper_title": "FlashAttention",
        "year": 2022,
        "core_mechanism": "Tiled SRAM exact attention",
        "primary_advantage": "2-4x speedup, linear memory I/O",
        "major_limitation": "Single-GPU SRAM boundary"
      }
    ],
    "open_frontiers": [
      "Sub-quadratic associative recall without precision degradation",
      "Exact long-context retrieval across multi-million token sequences"
    ]
  }
  ```
- **Persistence & Caching:** Saved as `WikiPageModel(page_type="synthesis")` in PostgreSQL and cached in Redis with a 24-hour TTL keyed by document ID hash.

### 5.5. Frontend: Knowledge Graph Canvas & Ego-Graph Spotlight
File: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- **Toolbar Refinement:**
  - Remove "Formulas" toggle chip and legend entry.
  - Retain "Papers", "Methods & Concepts", and "Show Benchmarks".
- **Ego-Graph Spotlight Mode:**
  - When node $N$ is selected:
    - Non-connected nodes smoothly transition to `opacity: 0.15` and grayscale.
    - 1-hop inbound edges (Ancestors) glow vibrant blue (`#38bdf8`).
    - 1-hop outbound edges (Descendants) glow teal (`#2dd4bf`).
    - Canvas click outside any node resets spotlight to 100%.

### 5.6. Frontend: 3-Second Technical Delta Drawer
File: `apps/web/src/features/library/components/PaperDeltaDrawer.tsx`
- Slide-over drawer from right (`w-[440px]`).
- Clean badges: Title, Authors list, Year, Citations.
- **Three High-Density Visual Cards:**
  1. 🟦 **Inherited Foundation:** Key assumptions and foundations borrowed.
  2. 🟩 **Breakthrough Delta:** The exact architectural or mathematical deviation.
  3. 🟧 **Unsolved Vulnerability:** Open bottleneck ripe for future work.
- Actions: `[Open in Reader →]`, `[Open Studio / Co-Author →]`, `[Synthesize Cluster Dossier]`.

### 5.7. Frontend: Living Synthesis Dossier Side-Panel
File: `apps/web/src/features/library/components/SynthesisDossierPane.tsx`
- Slide-over panel over graph canvas on demand when clicking "Cluster Dossier".
- Renders `synthesis_narrative_markdown` with KaTeX and interactive `TradeOffMatrixTable`.
- Action: `[Copy Literature Review Snippet (LaTeX / Markdown)]`.

### 5.8. Frontend: Library Table Auto-Population
File: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`
- Display `doc.authors` as clean comma-separated list or "+X others" tooltip.
- Display `doc.publication_year` as formatted year badge (e.g., `2023`).
- When upload completes, synchronous Tier 1 & 2 metadata renders immediately without delay.

---

## 6. What's Left to the Builder (Settled Calls)

- **Animation:** CSS transition `transition: opacity 300ms ease, filter 300ms ease` for Ego-Graph dimming.
- **Timeouts:** CrossRef/arXiv external API calls timeout strictly at 1500ms before fallback to Tier 3 LLM.
- **CI / Testing:** Mock adapter for Crossref/arXiv resolvers during test suite execution to ensure offline reliability.
- **Migration Script:** A lightweight background backfill script `python -m api.scripts.backfill_paper_deltas` to populate metadata and technical deltas for existing legacy papers.
