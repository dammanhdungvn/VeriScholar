# Design Document: Dedicated Cluster Synthesis & Academic Wiki Workspaces

**Date:** 2026-11-11  
**Status:** Ready for Approval  
**Target Routes:** `/graph/clusters/:clusterId`, `/wiki`, `/wiki/:slug`, `/graph`  
**Reference Products:** Elicit.com (Literature Review Matrix), Obsidian Publish / Notion Academic (Personal Knowledge Wiki), Perplexity Pages, Consensus.app  
**Writing Tone:** Academic Explainer (Inspired by Jay Alammar, Lilian Weng, Quanta Magazine — intuitive, grounded in empirical metrics and KaTeX formulas, explaining the "why", the broken past, core mechanism, and honest limitations).

---

## 1. Intent & The Why

### 1.1 Problem Statement
The Project Director identified two critical failures in the current knowledge synthesis product:
1. **Frontend Presentation Failure (UI/UX):**
   - The Cluster Synthesis Dossier's 5-column comparative matrix is crammed into a narrow 450px sidebar drawer, crushing table cells down to 60px wide and rendering long text unreadable.
   - The Wiki view dumps an unformatted "brick wall" of 50 raw orange badges (`[[Wikilinks]]`) with zero visual hierarchy, contextual previews, or structured navigation.
   - All experiences are trapped inside a single `/graph` URL, preventing tab-based multitasking, permalinks, and full horizontal breathing room.
2. **Content Strategy Failure (Barebones Placeholder Text):**
   - Wiki pages compiled from user PDFs currently take only the raw first chunk (`first_chunk[:1000]`) with generic placeholders (`"Nguồn trích xuất từ văn bản bài báo..."`), rather than generating a high-value, engaging, and accurate academic explainer article.
   - Users cannot readily discern the paper's actual breakthrough, historical context, or limitations.

### 1.2 User Intent & Scope
1. **Dedicated Workspaces Architecture (Option 1):**
   - Dedicated full-screen route `/graph/clusters/:clusterId` for Elicit-style cluster synthesis.
   - Dedicated full-screen route `/wiki` and `/wiki/:slug` for Obsidian/Notion-style personal academic knowledge base.
   - Seamless discovery on `/graph` with breadcrumbs and "Back to Graph" navigation.
2. **Academic Explainer Content Paradigm:**
   - Transform both individual Wiki articles and Cluster Dossiers into structured, engaging, and highly accurate ($\ge 85\%$ empirical precision) scholarly explainers.
   - Strict grounding in extracted document text, empirical metrics, and technical deltas to prevent hallucination.
   - International academic English for UI control elements (buttons, headers, chips); clear, engaging, intuitive explanations for article content.

---

## 2. Goals, Non-Goals & Anti-Goals

### 2.1 Goals
- **Full Horizontal Stage for Dossier (`/graph/clusters/:clusterId`):**
  - Top Breadcrumb navigation (`Knowledge Graph / Clusters / {Topic Name}`) and back navigation.
  - An **Executive Summary Bento Grid** summarizing the cluster's overarching problem, core breakthroughs, and shared technical bottlenecks.
  - A **Full-Width Comparative Matrix** (Elicit style) with sortable columns, advantage/limitation badge pills, and export actions (`Copy Academic Synthesis`, `Export CSV`).
  - An **Open Research Frontiers** section highlighting unresolved research gaps for thesis or paper drafting.
- **Dedicated Academic Wiki Workspace (`/wiki` and `/wiki/:slug`):**
  - Categorized sidebar navigation (Papers, Syntheses, Topics) with live search and `Compile Wiki from Library` action.
  - Academic reading pane with Table of Contents (TOC), KaTeX math rendering, and clean typography.
  - Replacement of the orange wikilink badge wall with **Connected Entity Cards** and **Interactive Hover Popovers** (3-second summary card on hover).
  - An interactive **Local Mini-Graph** widget showing immediate 1-hop and 2-hop topological neighbors.
- **Academic Explainer Synthesis Pipeline:**
  - Standardized 5-part structure for individual Wiki paper articles.
  - Standardized 4-part structure for Cluster Synthesis Dossiers (Consensus & Debate, Evolutionary Trajectory, Comparative Matrix, Open Frontiers).
  - Rigorous grounding guardrail: claims must derive from actual PDF chunks, key findings, and technical deltas in PostgreSQL.

### 2.2 Non-Goals
- Modifying backend GraphRAG or Leiden graph topology algorithms (the existing backend services return the required data shapes).
- Rewriting the HTML5 Canvas force simulation for `/graph` (which already functions deterministically).

### 2.3 Anti-Goals
- Cramming complex multi-column tables back into narrow slide-over drawers.
- Dumping raw database arrays as unformatted badges or unstyled Markdown.
- Allowing AI to generate generic or hallucinated filler text without specific empirical grounding.

---

## 3. UI/UX Architecture & Layout Specifications

### 3.1 Route Hierarchy (`apps/web/src/app/routes.tsx`)
```
/graph                         -> WikiGraphWorkspaceView (Knowledge Graph mode, default)
/graph/clusters/:clusterId     -> ClusterSynthesisWorkspacePage (Elicit pattern)
/wiki                          -> WikiKnowledgeBasePage (Obsidian/Notion pattern, default page)
/wiki/:slug                    -> WikiKnowledgeBasePage (Specific wiki article by slug)
```

### 3.2 Cluster Cold-Load Resolution & Data Hydration
- Direct navigation to `/graph/clusters/:clusterId` (via URL bookmark or new tab):
  1. The page queries `libraryApi.getGraph()` (cached by TanStack React Query with `staleTime: 5 * 60 * 1000`).
  2. The community corresponding to `clusterId` (parsed as integer or string match) is resolved from `graphData.communities`.
  3. If found, the page automatically invokes `libraryApi.getClusterSynthesis({ cluster_id, topic_name: community.label, document_ids: community.node_ids })`.
  4. If not found, renders an elegant fallback: *"Cluster not found in current library"* with a 1-click button *"Back to Knowledge Graph"*.

### 3.3 Executive Summary Bento Grid
- Hydrated directly from `ClusterSynthesisResponse`:
  - **Card A (Core Topic & Scope):** Displays `topic_name`, paper count, and the executive intro extracted from `synthesis_narrative_markdown`.
  - **Card B (Primary Breakthroughs):** Top distinct advantages highlighted from `trade_off_matrix[].primary_advantage`.
  - **Card C (Critical Bottlenecks & Frontiers):** Aggregated limitations from `trade_off_matrix[].major_limitation` plus the top item from `open_frontiers`.
- A toggle button *"Read Full Narrative Thesis"* renders the complete Markdown narrative with KaTeX formula support.

### 3.4 Entity Resolution & Actions for Comparative Matrix
- In the Comparative Synthesis Matrix (`TradeOffMatrixTable`):
  - Each row's `paper_title` is checked against the user's library (`libraryApi.getDocuments()`).
  - **In Library:** Displays a green *"In Library"* pill with active actions:
    - `Read Paper`: Opens `/reading/:sessionId` (or initiates a session).
    - `View in Graph`: Navigates to `/graph` with spotlight focused on that node.
  - **Cited External Paper:** Displays an outline badge *"Cited Landmark"* with action:
    - `Discover`: Opens `/search?q={paper_title}` in a new tab.

### 3.5 Wiki Connected Entities & Popovers
- Replaces the raw orange badge wall with two clean elements:
  1. **Inline Hover Popover:** Any `[[...]]` wikilink inside the Markdown text is wrapped in a popover component. On hover, it displays a 3-second summary card: title, category chip, and 2-line snippet.
  2. **Connected Entities Bento Grid:** Below the article, linked entities from `activeWikiPage.wikilinks` are displayed as structured cards with title, year badge, and category tag. If publication year is earlier than current page, categorized under *"Foundational References"*; if later, under *"Derived Lineages"*.

### 3.6 Wiki Local Mini-Graph
- Uses the lightweight SVG force visualizer (adapting `MiniEgoGraph.tsx`), displaying the Wiki Hyperlink Network:
  - Center node: Active wiki page (`slug`).
  - 1-hop nodes: Pages linked via `wikilinks`.
  - Clicking a neighbor node navigates seamlessly to `/wiki/:neighborSlug`.

---

## 4. Content Architecture: The Academic Explainer Paradigm

### 4.1 Individual Wiki Paper Article (5-Part Standard)
When an individual paper is compiled into a Wiki page, the LLM generates a structured Markdown document following this exact template:

```markdown
# [Paper Title]

> **The 1-Minute Takeaway:** [Core problem tackled, key innovation, and highest-impact empirical result with exact metric/dataset numbers].

## 1. Context & The Broken Past
[What was the prevailing paradigm before this work? Why did previous methods reach a performance ceiling or computational wall? e.g., RNN recurrence prevented parallel training].

## 2. Core Mechanism & Intuition
[Intuitive step-by-step breakdown of how the architecture/method works. Include central mathematical equations in KaTeX ($...$ or $$...$$)].

## 3. The Technical Delta: What Actually Changed
- **Inherited Foundation:** [Prior work or architecture it built upon].
- **Key Architectural Delta:** [The exact modification, trick, or formulation introduced].
- **Empirical Validation:** [Concrete performance numbers, ablation findings, and speedups].

## 4. Honest Limitations & Failure Modes
[Where does this method struggle or break down? e.g., quadratic memory complexity, sensitivity to hyperparameters, out-of-distribution fragility].

## 5. Connections & Lineage
[Cross-references to foundational papers and subsequent adaptations using [[Wikilinks]]].
```

### 4.2 Cluster Synthesis Dossier (4-Part Standard)
When synthesizing a community cluster of 5–20 papers, `LivingSynthesisService` produces:

1. **Consensus & Scientific Debate:**
   - *Consensus:* Core axioms and architectural choices universally accepted by papers in this cluster.
   - *Active Debates:* Where researchers diverge (e.g., Sparse vs Dense, Pre-training vs Post-training alignments).
2. **Evolutionary Trajectory & Milestones:**
   - Narrative tracing the lineage from genesis papers to modern scalable variants.
3. **The Comparative Matrix (Elicit Style):**
   - Standardized 5-column table (`paper_title`, `year`, `core_mechanism`, `primary_advantage`, `major_limitation`).
4. **Open Research Frontiers & Thesis Opportunities:**
   - 3–5 specific, actionable research gaps where current literature has not converged, formatted as potential thesis/paper directions for the researcher.

### 4.3 Grounding Guardrail ($\ge 85\%$ Empirical Precision)
- **Source Constraints:** The synthesis prompt explicitly ingests `abstract`, `key_findings`, `chunks`, and `technical_delta` from PostgreSQL.
- **Hallucination Penalty:** The prompt forbids unsubstantiated claims; any empirical claim (speedup, benchmark score) must be explicitly tied to a cited document. If a metric is absent from the text, the model must output qualitative descriptions rather than inventing numbers.

---

## 5. Constraints & Verification Gates

1. **Language Rule:** Control labels (buttons, taskbar, headers, status indicators) must use concise, international academic English. Descriptive summaries and guides must be clear, intuitive, and written in engaging academic explainer style.
2. **Verification Gates:**
   - Gate 1: `uv run ruff check . && uv run ruff format --check .`
   - Gate 2: `uv run pytest`
   - Gate 3: `npm --prefix apps/web run test`
   - Gate 4: `npm --prefix apps/web run build`
3. **No Regressions:** Existing tests in `apps/web/src/features/library/__tests__/` and `apps/web/src/features/wiki/__tests__/` must continue to pass 100%.

---

## 6. What Is Left to the Builder

- Exact CSS color tokens matching VeriScholar's warm academic palette (`#c15f3e` terracotta primary, `#fbf9f5` cream light background, `#181715` obsidian dark background).
- CSV serialization utility formatting headers and escaping commas/quotes.
- Local storage or URL query param persistence for active category filters in the Wiki sidebar.
