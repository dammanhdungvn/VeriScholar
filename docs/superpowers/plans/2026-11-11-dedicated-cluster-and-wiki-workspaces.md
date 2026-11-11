# Dedicated Cluster Synthesis & Academic Wiki Workspaces Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build dedicated full-screen workspaces for Cluster Synthesis (`/graph/clusters/:clusterId`) and Personal Academic Wiki (`/wiki`, `/wiki/:slug`) with Elicit and Obsidian UX patterns, powered by a grounded "Academic Explainer" LLM content synthesis pipeline.

**Architecture:** 
1. Backend enhances `LivingSynthesisService` and `WikiService` to generate structured 4-part and 5-part Academic Explainer narratives strictly grounded in document text, metrics, and technical deltas.
2. React Router registers dedicated full-screen routes (`/graph/clusters/:clusterId` and `/wiki/:slug`) with breadcrumbs and back navigation.
3. Frontend provides Elicit-style Executive Summary Bento Grids, full-width Comparative Synthesis Matrices, CSV/Markdown export, and Obsidian-style interactive Hover Popovers for `[[wikilinks]]` replacing the raw badge wall.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (asyncpg), Pydantic v2, React 19, TypeScript, Tailwind CSS, Lucide Icons, KaTeX, TanStack React Query, Vitest, Pytest.

**Spec:** [`docs/superpowers/specs/2026-11-11-dedicated-cluster-and-wiki-workspaces-design.md`](file:///home/dammanhdungvn/Downloads/Workspace/VeriScholar/docs/superpowers/specs/2026-11-11-dedicated-cluster-and-wiki-workspaces-design.md)

## Global Constraints

- Zero Vietnamese on frontend UI control labels (buttons, taskbar, headers, status indicators strictly use concise international academic English).
- Explanations, summaries, and guides in synthesized content follow the **Academic Explainer** tone (engaging, intuitive, grounded in empirical metrics with KaTeX math).
- Verification Gates:
  - Gate 1: `uv run ruff check . && uv run ruff format --check .`
  - Gate 2: `uv run pytest`
  - Gate 3: `npm --prefix apps/web run test`
  - Gate 4: `npm --prefix apps/web run build`
- No regressions on existing routes (`/graph`, `/reading`, `/search`, `/library`).

## Review Focus

1. **Direct URL Cold Load:** Directly visiting `/graph/clusters/:clusterId` with an uncached ID must handle loading gracefully and show a helpful fallback if the cluster ID does not exist.
2. **External Landmark Paper Actions:** Papers in the Comparative Matrix that are cited external landmarks (not in the user's PDF library) must display a "Discover" action to `/search?q={title}` instead of a broken reading session.
3. **Empty Cluster / Empty Library:** A folder with 0 papers or a community with missing documents must render empty state messaging rather than crashing the table renderer.
4. **Wikilink Syntax Edge Cases:** `[[...]]` popover parser must handle punctuation, nested braces, and non-existent page slugs without breaking the parent Markdown renderer.
5. **CSV Export Escaping:** Paper titles containing commas, double quotes, or newlines must be safely escaped in client-side CSV downloads.

---

### Task 1: Academic Explainer Cluster Dossier Prompt & Service Enhancement

**Files:**
- Modify: `apps/api/src/api/services/living_synthesis_service.py:395-446`
- Test: `apps/api/tests/test_living_synthesis_explainer.py`

**Interfaces:**
- Consumes: `_synthesize_cluster_llm(cluster_id: str, topic_name: str, docs: list[dict[str, Any]])`
- Produces: Enhanced `synthesis_narrative_markdown` featuring sections: `## 1. Scientific Consensus & Active Debates`, `## 2. Evolutionary Trajectory & Milestones`, and `## 3. Executive Paradigm Takeaways`.

- [ ] **Step 1: Write the failing backend test for Academic Explainer cluster synthesis**

```python
# apps/api/tests/test_living_synthesis_explainer.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from api.services.living_synthesis_service import LivingSynthesisService

@pytest.mark.asyncio
async def test_cluster_synthesis_explainer_prompt_structure():
    mock_openai = MagicMock()
    mock_choices = [
        MagicMock(
            message=MagicMock(
                content='{"synthesis_narrative_markdown": "## 1. Scientific Consensus & Active Debates\\nAll papers agree on attention mechanisms.\\n\\n## 2. Evolutionary Trajectory & Milestones\\nFrom RNNs to Transformers.\\n\\n## 3. Executive Paradigm Takeaways\\nParallel training achieved.", "trade_off_matrix": [{"paper_title": "Attention Is All You Need", "year": 2017, "core_mechanism": "Multi-Head Attention", "primary_advantage": "O(1) sequential operations", "major_limitation": "O(N^2) memory footprint"}], "open_frontiers": ["Sub-quadratic attention"]}'
            )
        )
    ]
    mock_openai.chat.completions.create = AsyncMock(
        return_value=MagicMock(choices=mock_choices)
    )

    service = LivingSynthesisService(openai_client=mock_openai)
    sample_docs = [
        {
            "id": "doc-1",
            "title": "Attention Is All You Need",
            "year": 2017,
            "abstract": "The dominant sequence models are based on complex recurrent or convolutional neural networks...",
            "technical_delta": {"inherited_foundation": "Seq2Seq", "breakthrough_delta": "Self-attention", "unsolved_bottleneck": "Memory"}
        }
    ]

    result = await service.generate_cluster_dossier(
        cluster_id="cluster-attention",
        topic_name="Attention Mechanisms",
        docs=sample_docs,
    )

    assert "Scientific Consensus & Active Debates" in result["synthesis_narrative_markdown"]
    assert "Evolutionary Trajectory & Milestones" in result["synthesis_narrative_markdown"]
    assert len(result["trade_off_matrix"]) == 1
    assert result["trade_off_matrix"][0]["primary_advantage"] == "O(1) sequential operations"
    assert "Sub-quadratic attention" in result["open_frontiers"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/test_living_synthesis_explainer.py -v`  
Expected: FAIL (or verify prompt formatting assertions)

- [ ] **Step 3: Update `_synthesize_cluster_llm` system prompt in `apps/api/src/api/services/living_synthesis_service.py`**

Upgrade `system_prompt` to explicitly demand the Academic Explainer structure:
1. `## 1. Scientific Consensus & Active Debates` (Highlighting points of 100% consensus vs divergence).
2. `## 2. Evolutionary Trajectory & Milestones` (Genesis -> Optimizations -> Modern variants).
3. `## 3. Executive Paradigm Takeaways` (Impact on practical model design).
Enforce KaTeX formula formatting for mathematical expressions.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_living_synthesis_explainer.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/living_synthesis_service.py apps/api/tests/test_living_synthesis_explainer.py
git commit -m "feat(api): upgrade cluster dossier synthesis to academic explainer standard"
```

---

### Task 2: Academic Explainer Wiki Page Compilation Pipeline

**Files:**
- Modify: `apps/api/src/api/services/wiki_service.py:650-710`
- Modify: `apps/api/src/api/v1/endpoints/wiki.py:650-685`
- Test: `apps/api/tests/test_wiki_explainer_compiler.py`

**Interfaces:**
- Consumes: Document metadata (`parsed_metadata`, `abstract`, `technical_delta`, `chunks`)
- Produces: `WikiPageDraft` populated with 5-part Academic Explainer Markdown content:
  - `> **The 1-Minute Takeaway:**`
  - `## 1. Context & The Broken Past`
  - `## 2. Core Mechanism & Intuition` (with KaTeX)
  - `## 3. The Technical Delta: What Actually Changed`
  - `## 4. Honest Limitations & Failure Modes`

- [ ] **Step 1: Write the failing backend test for Wiki explainer compilation**

```python
# apps/api/tests/test_wiki_explainer_compiler.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from api.services.wiki_service import build_academic_explainer_wiki_markdown

def test_build_academic_explainer_wiki_markdown_structure():
    doc_info = {
        "title": "BERT: Pre-training of Deep Bidirectional Transformers",
        "year": 2018,
        "abstract": "We introduce a new language representation model called BERT...",
        "technical_delta": {
            "inherited_foundation": "Transformer encoder",
            "breakthrough_delta": "Masked Language Modeling (MLM)",
            "unsolved_bottleneck": "Pre-training compute expense"
        },
        "key_findings": ["Outperformed prior models on 11 NLP tasks, achieving 80.5% on GLUE."]
    }

    markdown = build_academic_explainer_wiki_markdown(doc_info)

    assert "> **The 1-Minute Takeaway:**" in markdown
    assert "## 1. Context & The Broken Past" in markdown
    assert "## 2. Core Mechanism & Intuition" in markdown
    assert "## 3. The Technical Delta" in markdown
    assert "## 4. Honest Limitations & Failure Modes" in markdown
    assert "Masked Language Modeling (MLM)" in markdown
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/test_wiki_explainer_compiler.py -v`  
Expected: FAIL with `ImportError: cannot import name 'build_academic_explainer_wiki_markdown'`

- [ ] **Step 3: Implement `build_academic_explainer_wiki_markdown` in `apps/api/src/api/services/wiki_service.py`**

Implement the deterministic synthesis formatter assembling the 5 sections from document metadata, abstract, key findings, and `technical_delta`. Wire it into `compile_all_wiki_pages` in `apps/api/src/api/v1/endpoints/wiki.py` so compiled pages receive structured Explainer Markdown rather than raw 1000-character slices.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_wiki_explainer_compiler.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/wiki_service.py apps/api/src/api/v1/endpoints/wiki.py apps/api/tests/test_wiki_explainer_compiler.py
git commit -m "feat(api): implement 5-part academic explainer markdown generator for wiki pages"
```

---

### Task 3: Cluster Synthesis Full-Screen Workspace (`/graph/clusters/:clusterId`)

**Files:**
- Create: `apps/web/src/features/library/components/ClusterSynthesisWorkspacePage.tsx`
- Modify: `apps/web/src/features/library/components/SynthesisDossierPane.tsx:40-98` (Add full-width class support)
- Modify: `apps/web/src/app/routes.tsx:70-75` (Register route)
- Test: `apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx`

**Interfaces:**
- Consumes: `libraryApi.getGraph()`, `libraryApi.getClusterSynthesis()`, `useParams<{ clusterId: string }>()`
- Produces: Full-screen React component featuring:
  - Top Breadcrumb with `Back to Graph` navigation
  - Executive Summary Bento Grid (Problem, Breakthroughs, Bottlenecks)
  - Full-width `TradeOffMatrixTable` with sortable columns and green/amber badges
  - Open Research Frontiers cards with `Copy` and `Draft Exploration` buttons
  - Client-side `Export CSV` utility with RFC 4180 escaping

- [ ] **Step 1: Write the failing component test for ClusterSynthesisWorkspacePage**

```tsx
// apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx
import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ClusterSynthesisWorkspacePage } from "../components/ClusterSynthesisWorkspacePage";
import { libraryApi } from "../api/libraryApi";

vi.mock("../api/libraryApi", () => ({
  libraryApi: {
    getGraph: vi.fn(),
    getClusterSynthesis: vi.fn(),
    getDocuments: vi.fn().mockResolvedValue([]),
  },
}));

describe("ClusterSynthesisWorkspacePage", () => {
  it("renders executive summary bento grid, trade-off matrix, and export actions", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue({
      nodes: [],
      edges: [],
      total_nodes: 2,
      total_edges: 1,
      communities: [
        { id: 1, label: "Attention Mechanisms Cluster", paper_count: 2, node_ids: ["p1", "p2"] }
      ]
    });

    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue({
      cluster_id: "1",
      topic_name: "Attention Mechanisms Cluster",
      synthesis_narrative_markdown: "## 1. Scientific Consensus\nAttention scales efficiently.",
      trade_off_matrix: [
        {
          paper_title: "Attention Is All You Need",
          year: 2017,
          core_mechanism: "Self-Attention",
          primary_advantage: "Parallel training",
          major_limitation: "Quadratic memory"
        }
      ],
      open_frontiers: ["Sub-quadratic sequence scaling"]
    });

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Attention Mechanisms Cluster/i)).toBeInTheDocument();
      expect(screen.getByText(/Back to Knowledge Graph/i)).toBeInTheDocument();
      expect(screen.getByText(/Export CSV/i)).toBeInTheDocument();
      expect(screen.getByText(/Self-Attention/i)).toBeInTheDocument();
      expect(screen.getByText(/Parallel training/i)).toBeInTheDocument();
      expect(screen.getByText(/Sub-quadratic sequence scaling/i)).toBeInTheDocument();
    });
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test -- src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx`  
Expected: FAIL with component not found

- [ ] **Step 3: Implement `ClusterSynthesisWorkspacePage.tsx` and register route in `routes.tsx`**

1. Build `ClusterSynthesisWorkspacePage.tsx` containing:
   - Header with Breadcrumb and Action Buttons (`Back to Knowledge Graph`, `Copy Academic Synthesis`, `Export CSV`).
   - Bento Grid (3 cards: Paradigm, Breakthroughs, Bottlenecks).
   - Full-width `TradeOffMatrixTable` wrapping `matrix`.
   - Open Research Frontiers card deck.
   - CSV export helper properly quoting fields: `csvContent = rows.map(r => r.map(c => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n")`.
2. Register `/graph/clusters/:clusterId` in `apps/web/src/app/routes.tsx`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test -- src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/library/components/ClusterSynthesisWorkspacePage.tsx apps/web/src/app/routes.tsx apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx
git commit -m "feat(web): add dedicated full-screen cluster synthesis workspace page"
```

---

### Task 4: Link Discovery Between Knowledge Graph and Cluster Synthesis Workspace

**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx:690-750`
- Modify: `apps/web/src/features/library/components/SynthesisDossierPane.tsx:120-160`
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx:1225-1260`
- Test: `apps/web/src/features/library/__tests__/KnowledgeGraphClusterNavigation.test.tsx`

**Interfaces:**
- Consumes: Active `selectedCommunityId` from community dropdown or graph node selection.
- Produces:
  - "Open Cluster Synthesis ↗" button in top toolbar and inside `SynthesisDossierPane`.
  - Seamless navigation to `/graph/clusters/:clusterId`.

- [ ] **Step 1: Write the failing navigation test**

```tsx
// apps/web/src/features/library/__tests__/KnowledgeGraphClusterNavigation.test.tsx
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { SynthesisDossierPane } from "../components/SynthesisDossierPane";

describe("SynthesisDossierPane Navigation", () => {
  it("renders 'Full Screen Workspace ↗' button with valid cluster link", () => {
    const onOpenFullScreen = vi.fn();
    render(
      <MemoryRouter>
        <SynthesisDossierPane
          clusterId="1"
          topicName="Attention Cluster"
          isOpen={true}
          onClose={() => {}}
          onOpenFullScreen={onOpenFullScreen}
        />
      </MemoryRouter>
    );

    const fullScreenBtn = screen.getByRole("button", { name: /Full Screen Workspace/i });
    expect(fullScreenBtn).toBeInTheDocument();
    fireEvent.click(fullScreenBtn);
    expect(onOpenFullScreen).toHaveBeenCalledWith("1");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test -- src/features/library/__tests__/KnowledgeGraphClusterNavigation.test.tsx`  
Expected: FAIL with button not found

- [ ] **Step 3: Add `onOpenFullScreen` and full-screen button to `SynthesisDossierPane.tsx` and toolbar**

1. In `SynthesisDossierPane.tsx`, add top action button `"Full Screen Workspace ↗"` navigating to `/graph/clusters/${clusterId}`.
2. In `WikiGraphWorkspaceView.tsx`, when a community is selected in the dropdown, render a subtle pill button next to the dropdown: `"Open Cluster Synthesis ↗"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test -- src/features/library/__tests__/KnowledgeGraphClusterNavigation.test.tsx`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/library/components/SynthesisDossierPane.tsx apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/library/__tests__/KnowledgeGraphClusterNavigation.test.tsx
git commit -m "feat(web): add one-click navigation from graph canvas to full-screen cluster workspace"
```

---

### Task 5: Interactive Wikilink Popovers & Connected Entities Grid

**Files:**
- Create: `apps/web/src/features/wiki/components/WikiWikilinkPopover.tsx`
- Create: `apps/web/src/features/wiki/components/WikiConnectedEntitiesGrid.tsx`
- Test: `apps/web/src/features/wiki/__tests__/WikiConnectedEntities.test.tsx`

**Interfaces:**
- Consumes: `wikilinks: string[]`, `allPages: WikiPageItem[]`
- Produces:
  - `WikiWikilinkPopover`: inline hover card displaying paper title, category tag, 2-line snippet, and quick navigation.
  - `WikiConnectedEntitiesGrid`: structured 2-column or 3-column card deck dividing linked papers into "Foundational References" (older/precedents) and "Derived Lineages & Adaptations" (newer/subsequent).

- [ ] **Step 1: Write the failing test for Connected Entities Grid and Popover**

```tsx
// apps/web/src/features/wiki/__tests__/WikiConnectedEntities.test.tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { WikiConnectedEntitiesGrid } from "../components/WikiConnectedEntitiesGrid";
import type { WikiPageItem } from "@/features/library/types";

describe("WikiConnectedEntitiesGrid", () => {
  it("renders structured cards for foundational and derived works instead of raw badges", () => {
    const mockCurrentPage: WikiPageItem = {
      slug: "bert-pretraining",
      title: "BERT: Pre-training of Deep Bidirectional Transformers",
      page_type: "paper",
      wikilinks: ["attention-is-all-you-need", "roberta-optimization"],
      created_at: "2026-11-10T00:00:00Z",
      updated_at: "2026-11-10T00:00:00Z",
    };

    const mockAllPages: WikiPageItem[] = [
      mockCurrentPage,
      {
        slug: "attention-is-all-you-need",
        title: "Attention Is All You Need",
        page_type: "paper",
        wikilinks: [],
        yaml_metadata: { publication_year: 2017 },
        created_at: "2026-11-10T00:00:00Z",
        updated_at: "2026-11-10T00:00:00Z",
      },
      {
        slug: "roberta-optimization",
        title: "RoBERTa: A Robustly Optimized BERT Pretraining Approach",
        page_type: "paper",
        wikilinks: [],
        yaml_metadata: { publication_year: 2019 },
        created_at: "2026-11-10T00:00:00Z",
        updated_at: "2026-11-10T00:00:00Z",
      },
    ];

    render(
      <MemoryRouter>
        <WikiConnectedEntitiesGrid
          currentPage={mockCurrentPage}
          allPages={mockAllPages}
        />
      </MemoryRouter>
    );

    expect(screen.getByText(/Foundational References/i)).toBeInTheDocument();
    expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
    expect(screen.getByText(/Derived Lineages & Adaptations/i)).toBeInTheDocument();
    expect(screen.getByText(/RoBERTa/i)).toBeInTheDocument();
    // Verify no raw orange bracket badges like [[attention-is-all-you-need]]
    expect(screen.queryByText(/\[\[attention-is-all-you-need\]\]/)).not.toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test -- src/features/wiki/__tests__/WikiConnectedEntities.test.tsx`  
Expected: FAIL with components not found

- [ ] **Step 3: Implement `WikiWikilinkPopover.tsx` and `WikiConnectedEntitiesGrid.tsx`**

1. Build `WikiConnectedEntitiesGrid.tsx`:
   - Categorize items based on `publication_year` relative to current paper (precedents vs subsequent).
   - Render clean card containers with academic serif titles, year chips, and summary snippets.
2. Build `WikiWikilinkPopover.tsx`:
   - Tooltip/popover wrapping `[[...]]` with a 3-second summary card.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test -- src/features/wiki/__tests__/WikiConnectedEntities.test.tsx`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/wiki/components/WikiWikilinkPopover.tsx apps/web/src/features/wiki/components/WikiConnectedEntitiesGrid.tsx apps/web/src/features/wiki/__tests__/WikiConnectedEntities.test.tsx
git commit -m "feat(web): implement structured connected entity cards and wikilink popovers"
```

---

### Task 6: Dedicated Academic Wiki Knowledge Base Workspace (`/wiki`, `/wiki/:slug`)

**Files:**
- Create: `apps/web/src/features/wiki/components/WikiKnowledgeBasePage.tsx`
- Modify: `apps/web/src/app/routes.tsx:75-78` (Register `/wiki` and `/wiki/:slug`)
- Test: `apps/web/src/features/wiki/__tests__/WikiKnowledgeBasePage.test.tsx`

**Interfaces:**
- Consumes: `libraryApi.listWikiPages()`, `libraryApi.getWikiPage(slug)`, `useParams<{ slug?: string }>()`
- Produces: Full-screen Knowledge Base page featuring:
  - Left navigation sidebar (`w-72`) with category filter tabs and search
  - Center reading stage with Table of Contents and `AcademicMarkdownRenderer`
  - Right context rail with `MiniEgoGraph` (interactive SVG local graph) and TOC
  - Replaces raw badge brick wall with `WikiConnectedEntitiesGrid`

- [ ] **Step 1: Write the failing test for WikiKnowledgeBasePage**

```tsx
// apps/web/src/features/wiki/__tests__/WikiKnowledgeBasePage.test.tsx
import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { WikiKnowledgeBasePage } from "../components/WikiKnowledgeBasePage";
import { libraryApi } from "@/features/library/api/libraryApi";

vi.mock("@/features/library/api/libraryApi", () => ({
  libraryApi: {
    listWikiPages: vi.fn(),
    getWikiPage: vi.fn(),
    compileWikiPages: vi.fn().mockResolvedValue([]),
    getGraph: vi.fn().mockResolvedValue({ nodes: [], edges: [], communities: [] }),
  },
}));

describe("WikiKnowledgeBasePage", () => {
  it("renders academic reading stage with TOC, metadata, and connected entity cards", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue([
      {
        slug: "attention-is-all-you-need",
        title: "Attention Is All You Need",
        page_type: "paper",
        wikilinks: [],
        created_at: "2026-11-10T00:00:00Z",
        updated_at: "2026-11-10T00:00:00Z",
      }
    ]);

    vi.mocked(libraryApi.getWikiPage).mockResolvedValue({
      slug: "attention-is-all-you-need",
      title: "Attention Is All You Need",
      page_type: "paper",
      markdown_content: "# Attention Is All You Need\n\n> **The 1-Minute Takeaway:** Transformers replace recurrence.\n\n## 1. Context & The Broken Past\nRNNs were slow.",
      wikilinks: [],
      created_at: "2026-11-10T00:00:00Z",
      updated_at: "2026-11-10T00:00:00Z",
    });

    render(
      <MemoryRouter initialEntries={["/wiki/attention-is-all-you-need"]}>
        <Routes>
          <Route path="/wiki/:slug" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Academic Wiki/i)).toBeInTheDocument();
      expect(screen.getByText(/The 1-Minute Takeaway:/i)).toBeInTheDocument();
      expect(screen.getByText(/Context & The Broken Past/i)).toBeInTheDocument();
    });
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test -- src/features/wiki/__tests__/WikiKnowledgeBasePage.test.tsx`  
Expected: FAIL with component not found

- [ ] **Step 3: Implement `WikiKnowledgeBasePage.tsx` and register routes in `routes.tsx`**

1. Build `WikiKnowledgeBasePage.tsx` using 3-pane responsive layout:
   - Left: Categorized search sidebar.
   - Center: Reading stage with `AcademicMarkdownRenderer` and `WikiConnectedEntitiesGrid`.
   - Right: Local mini-graph and Table of Contents outline.
2. In `routes.tsx`, map `/wiki` and `/wiki/:slug` to `WikiKnowledgeBasePage`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test -- src/features/wiki/__tests__/WikiKnowledgeBasePage.test.tsx`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/wiki/components/WikiKnowledgeBasePage.tsx apps/web/src/app/routes.tsx apps/web/src/features/wiki/__tests__/WikiKnowledgeBasePage.test.tsx
git commit -m "feat(web): add dedicated academic wiki knowledge base page at /wiki"
```

---

### Task 7: Full 4-Gate Verification & Remote VPS Rollout

**Files:**
- Verify: Full codebase
- Deploy: `scripts/deploy_to_vps.sh`

**Interfaces:**
- Gate 1: Ruff check & format
- Gate 2: Pytest
- Gate 3: Vitest
- Gate 4: Vite production build
- Remote VPS: `https://verischolar.duckdns.org`

- [ ] **Step 1: Execute Gate 1 (Python lint & format)**

Run: `uv run ruff check . && uv run ruff format --check .`  
Expected: `All checks passed!`

- [ ] **Step 2: Execute Gate 2 (Python tests)**

Run: `uv run pytest`  
Expected: All tests pass (0 failures)

- [ ] **Step 3: Execute Gate 3 (Frontend test suite)**

Run: `npm --prefix apps/web run test`  
Expected: All Vitest suites pass

- [ ] **Step 4: Execute Gate 4 (Production build)**

Run: `npm --prefix apps/web run build`  
Expected: Build succeeds with 0 errors

- [ ] **Step 5: Deploy to Remote VPS**

Run: `bash scripts/deploy_to_vps.sh --fast`  
Verify: `curl -s https://verischolar.duckdns.org/health` returns `{"status":"ok"}`

- [ ] **Step 6: Commit all remaining touches and hand over**

```bash
git status
git commit -am "chore(release): complete dedicated cluster and academic wiki workspaces rollout"
```
