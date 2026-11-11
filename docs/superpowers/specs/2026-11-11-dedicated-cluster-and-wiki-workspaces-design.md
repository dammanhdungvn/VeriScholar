# Design Document: Dedicated Cluster Synthesis & Academic Wiki Workspaces

**Date:** 2026-11-11  
**Status:** Ready for Approval  
**Target Routes:** `/graph/clusters/:clusterId`, `/wiki`, `/wiki/:slug`, `/graph`  
**Reference Products:** Elicit.com (Literature Review Matrix), Obsidian Publish / Notion Academic (Personal Knowledge Wiki)

---

## 1. Intent & The Why

### 1.1 Problem Statement
The Project Director identified a critical UX failure in the academic knowledge synthesis experience:
1. **Cluster Synthesis Dossier Clutter:** The comparative trade-off matrix (a 5-column academic table detailing Paper Title, Publication Year, Core Mechanism, Primary Advantage, and Major Limitation) is crammed into a narrow right-side drawer (~450px). Columns are crushed down to 60px wide, forcing multi-line vertical text wrapping and rendering the synthesis virtually unreadable.
2. **Graph Wiki Clutter:** The wiki view presents an unformatted "brick wall" of dozens of raw orange badge elements (`[[Wikilinks]]`) with no visual hierarchy, no contextual previews, and no clear explanation of what the page offers.
3. **Monolithic Canvas Constraint:** Everything is confined inside a single `/graph` URL, preventing deep-linking, tab-based multi-tasking, and proper horizontal breathing room for scholarly comparison.

### 1.2 User Intent & Scope
Transform these powerful backend AI synthesis capabilities into world-class frontend workspaces inspired by modern research products (Elicit and Obsidian Publish):
- Provide **dedicated full-screen workspace URLs** (`/graph/clusters/:clusterId` and `/wiki/:slug`) allowing scholarly comparison tables and digital gardens to breathe.
- Adopt **Elicit.com's Literature Review Matrix pattern** for Cluster Synthesis (Executive Summary Card + Full-Width Comparative Matrix + Open Research Frontiers).
- Adopt **Obsidian/Notion's Academic Wiki pattern** (Typography-rich Markdown reading, interactive Hover Preview popovers for internal wikilinks, and visual Connected Entity Cards replacing the raw badge wall).
- Standardize UI language: English for system controls (buttons, headers, navigation, status chips) while presenting descriptive academic insights, tooltips, and guides clearly in clean typography.

---

## 2. Goals, Non-Goals & Anti-Goals

### 2.1 Goals
- **Full Horizontal Stage for Dossier:** A dedicated route `/graph/clusters/:clusterId` featuring:
  - Top Breadcrumb navigation (`Knowledge Graph / Clusters / {Topic Name}`) and back navigation.
  - An **Executive Summary Bento Card** summarizing the cluster's overarching problem, core breakthroughs, and shared technical bottlenecks.
  - A **Full-Width Comparative Matrix** with sortable/filterable columns, clean typography, badge indicators for advantages/limitations, and export actions (`Copy Academic Synthesis`, `Export CSV`).
  - An **Open Research Frontiers** section highlighting unresolved research gaps for thesis or paper drafting.
- **Dedicated Academic Wiki Workspace:** A dedicated route `/wiki` (with deep-link `/wiki/:slug`) featuring:
  - Categorized sidebar navigation (Papers, Syntheses, Topics) with live search and `Compile Wiki from Library` action.
  - An academic reading pane with Table of Contents (TOC), KaTeX math rendering, and clean typography.
  - Replacement of the orange wikilink badge wall with **Connected Entity Cards** and **Interactive Hover Popovers** (3-second summary card on hover).
  - An interactive **Local Mini-Graph** widget showing immediate 1-hop and 2-hop topological neighbors.
- **Seamless Discovery from `/graph`:**
  - The `/graph` toolbar and community dropdown offer prominent actions to open the dedicated cluster workspace (in current tab or new browser tab).
  - Retain the fast 3-second preview drawer on the graph canvas for quick checks without forcing a page exit, but provide an "Expand to Full Workspace ↗" button.

### 2.2 Non-Goals
- Modifying backend GraphRAG or Leiden clustering algorithms (the existing backend services `POST /api/v1/wiki/synthesis/cluster`, `POST /api/v1/wiki:compile`, and `GET /api/v1/library/graph` are robust and already return the required data shapes).
- Rewriting the HTML5 Canvas force simulation for `/graph` (which already functions deterministically).

### 2.3 Anti-Goals
- Cramming complex multi-column tables back into narrow slide-over drawers.
- Dumping raw database arrays as unformatted badges or unstyled Markdown.
- Breaking browser history, tab navigation, or losing graph canvas state upon returning from a cluster workspace.

---

## 3. Approaches Considered & Selected

### Approach 1 (Selected): Dedicated Workspaces Architecture (Elicit + Obsidian Pattern)
- Create distinct, dedicated full-page routes:
  - `/graph/clusters/:clusterId`: Full-screen Cluster Synthesis Workspace.
  - `/wiki` and `/wiki/:slug`: Full-screen Academic Wiki Knowledge Base.
- Retain `/graph` as the visual topological entry point with prominent "Open Full Workspace ↗" buttons.
- **Trade-offs:** Requires introducing 2 new route handlers and specialized workspace components, but delivers maximum horizontal breathing room, full URL shareability/bookmarkability, and matches the gold standard of leading research tools.

### Approach 2 (Rejected): The Adaptive Split-Screen Studio
- Keep all operations inside `/graph` by splitting the screen dynamically (35% graph canvas on the left, 65% workspace on the right).
- **Trade-offs:** Avoids route changes, but severely limits horizontal space on standard 13"-15" laptops; a 5-column academic table cannot achieve optimal readability in 65% of screen width while sharing space with a sidebar.

---

## 4. Architectural Specifications & Builder Decisions

### 4.1 Route Hierarchy (`apps/web/src/app/routes.tsx`)
```
/graph                         -> WikiGraphWorkspaceView (Knowledge Graph mode, default)
/graph/clusters/:clusterId     -> ClusterSynthesisWorkspacePage (Elicit pattern)
/wiki                          -> WikiKnowledgeBasePage (Obsidian/Notion pattern, default page)
/wiki/:slug                    -> WikiKnowledgeBasePage (Specific wiki article by slug)
```

### 4.2 Cluster Cold-Load Resolution & Data Hydration (Builder Decision 1)
- When a user navigates directly to `/graph/clusters/:clusterId` (via URL bookmark or new tab):
  1. The page queries `libraryApi.getGraph()` (cached by TanStack React Query with `staleTime: 5 * 60 * 1000`).
  2. The community corresponding to `clusterId` (parsed as integer or string match) is resolved from `graphData.communities`.
  3. If found, the page automatically invokes `libraryApi.getClusterSynthesis({ cluster_id, topic_name: community.label, document_ids: community.node_ids })`.
  4. If not found (e.g. invalid ID or empty library), renders an elegant fallback: *"Cluster not found in current library"* with a 1-click button *"Back to Knowledge Graph"*.

### 4.3 Executive Summary Bento Grid Hydration (Builder Decision 2)
- Zero backend schema modifications required (preserving Non-Goal 2.2).
- The 3 Bento Cards are hydrated directly from the rich payload returned by `POST /api/v1/wiki/synthesis/cluster`:
  - **Card A (Core Topic & Scope):** Displays `topic_name`, paper count, and the executive intro extracted from `synthesis_narrative_markdown`.
  - **Card B (Primary Breakthroughs):** Top 3 distinct advantages highlighted from `trade_off_matrix[].primary_advantage`.
  - **Card C (Critical Bottlenecks & Frontiers):** Aggregated limitations from `trade_off_matrix[].major_limitation` plus the top item from `open_frontiers`.
- A toggle button *"Read Full Narrative Thesis"* renders the complete Markdown narrative with KaTeX formula support.

### 4.4 Entity Resolution & Actions for Comparative Matrix (Builder Decision 3)
- In the Comparative Synthesis Matrix (`TradeOffMatrixTable`):
  - Each row's `paper_title` is checked against the user's library (`libraryApi.getDocuments()`).
  - **In Library:** Displays a green *"In Library"* pill with active actions:
    - `Read Paper`: Opens `/reading/:sessionId` (or initiates a session).
    - `View in Graph`: Navigates to `/graph` with spotlight focused on that node.
  - **Cited External Paper:** Displays an outline badge *"Cited Landmark"* with action:
    - `Discover`: Opens `/search?q={paper_title}` in a new tab.

### 4.5 Wiki Connected Entities & Popovers (Builder Decision 4)
- Replaces the raw orange badge wall with two clean elements:
  1. **Inline Hover Popover:** Any `[[...]]` wikilink inside the Markdown text is wrapped in a popover component. On hover, it displays a 3-second summary card: title, category chip, and 2-line snippet.
  2. **Connected Entities Bento Grid:** Below the article, linked entities from `activeWikiPage.wikilinks` are displayed as structured cards with title, year badge, and category tag. If publication year is earlier than current page, categorized under *"Foundational References"*; if later, under *"Derived Lineages"*.

### 4.6 Wiki Local Mini-Graph (Builder Decision 5)
- Uses the lightweight SVG force visualizer (adapting `MiniEgoGraph.tsx`), displaying the Wiki Hyperlink Network:
  - Center node: Active wiki page (`slug`).
  - 1-hop nodes: Pages linked via `wikilinks`.
  - Clicking a neighbor node navigates seamlessly to `/wiki/:neighborSlug`.

---

## 5. Constraints & Verification Gates

1. **Language Rule:** Control labels (buttons, taskbar, headers, status indicators) must use concise, international academic English. Descriptive summaries and guides must be clear and intuitive.
2. **Verification Gates:**
   - Gate 1: `uv run ruff check . && uv run ruff format --check .`
   - Gate 2: `uv run pytest`
   - Gate 3: `npm --prefix apps/web run test`
   - Gate 4: `npm --prefix apps/web run build`
3. **No Regressions:** Existing tests in `apps/web/src/features/library/__tests__/` and `apps/web/src/features/wiki/__tests__/` must continue to pass 100%.
