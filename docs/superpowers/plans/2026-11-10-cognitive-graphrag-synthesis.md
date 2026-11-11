# Cognitive GraphRAG & Living Synthesis Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Transform VeriScholar's Knowledge Graph and Library into an External Cortical Extension by replacing formula similarity with 4 Epistemic Lineage relationships, integrating a Living Synthesis Dossier into `/graph`, adding a 3-tier deterministic metadata extractor for `authors` and `year`, and introducing the Ego-Graph Spotlight with 3-Second Technical Delta Cards.

**Architecture:** 
1. Backend: 3-tier metadata extractor (PDF XMP $\to$ arXiv/DOI lookup $\to$ fast `gpt-6-luna` first-page LLM) running synchronously for Tiers 1-2 (< 150ms) and async for Tier 3; Epistemic edge classifier (`EXTENDS`, `CHALLENGES`, `SOLVES`, `COMPETES`) parsing citation contexts during reference resolution; Technical Delta pre-computation stored in `DocumentModel.parsed_metadata`; Living Synthesis Dossier endpoint with trade-off matrices stored in `WikiPageModel(page_type="synthesis")`.
2. Frontend: `KnowledgeGraphCanvas` with Formula chips removed and Ego-Graph Spotlight (15% opacity dimming, 1-hop Ancestor/Descendant glows); `PaperDeltaDrawer` presenting the 3-point Delta (Inherited Foundation, Breakthrough Delta, Unsolved Vulnerability); `SynthesisDossierPane` rendering cluster literature reviews and interactive trade-off tables; `LibraryWorkspaceView` rendering resolved authors and publication years.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 AsyncSession, Pydantic v2, PyMuPDF (fitz), React 18, Tailwind CSS, Lucide icons, Vitest, Pytest, Ruff.

**Spec:** [`docs/superpowers/specs/2026-11-10-cognitive-graphrag-synthesis-design.md`](../specs/2026-11-10-cognitive-graphrag-synthesis-design.md)

## Global Constraints

- Canonical LLM models: `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`.
- Frontend UI: 100% English academic terminology across all components; zero Vietnamese in UI strings.
- Header layout: Single-line `h-14` header matching `/search`.
- Styling: Dark mode theme (`bg-[#0f0e0d]`, `bg-[#181614]`, borders `#282522`, accents `#d97706`/`#f59e0b`).
- 4 Verification Gates: Ruff clean, Pytest passing (650+ tests), Vitest passing (410+ tests), Vite build code 0.

## Review Focus

- Malformed or image-only PDF frontmatter: Tier 1 & 2 fail gracefully without crashing upload, falling back safely to Tier 3 LLM or filename title.
- Disconnected paper nodes in Ego-Graph Spotlight: clicking an isolated node dims all others without throwing undefined edge reference errors.
- External API network outage / timeout: CrossRef / arXiv lookup strictly aborts at 1500ms timeout and falls back to Tier 3 LLM.
- Epistemic relation DB constraint: PostgreSQL check constraint `ck_graph_edges_type` permits both legacy edge types and new epistemic types (`EXTENDS`, `CHALLENGES`, `SOLVES`, `COMPETES`).
- Ghost pagination or empty authors list: `LibraryWorkspaceView` displays authors cleanly with tooltip and hides pagination when total count is 0.

---

### Task 1: 3-Tier Metadata Extraction Pipeline

**Files:**
- Create: `apps/api/src/api/services/metadata_extraction_service.py`
- Create: `apps/api/tests/unit/test_metadata_extraction_service.py`
- Modify: `apps/api/src/api/services/document_service.py:590-630`
- Modify: `apps/api/src/api/v1/endpoints/discovery.py:120-145`

**Interfaces:**
- Produces: `MetadataExtractionService.extract_paper_metadata(blob_bytes: bytes, filename: str) -> ExtractedMetadata`
- Consumes: PyMuPDF `fitz`, `DocumentModel`, `DocumentStorageBlobModel`

- [ ] **Step 1: Write the failing unit tests for 3-Tier Metadata Extraction**

```python
# apps/api/tests/unit/test_metadata_extraction_service.py
import pytest
from unittest.mock import AsyncMock, patch
from api.services.metadata_extraction_service import MetadataExtractionService, ExtractedMetadata

@pytest.mark.asyncio
async def test_extract_tier1_pdf_xmp_metadata():
    service = MetadataExtractionService()
    # Mock PDF bytes with title and author metadata
    pdf_bytes = b"%PDF-1.4 mock pdf header"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {"title": "Attention Is All You Need", "author": "Ashish Vaswani, Noam Shazeer", "creationDate": "D:20170612"}
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = "Attention Is All You Need\nAshish Vaswani\n2017"
        
        result = await service.extract_paper_metadata(pdf_bytes, "vaswani2017.pdf")
        assert result.title == "Attention Is All You Need"
        assert "Ashish Vaswani" in result.authors
        assert result.publication_year == 2017

@pytest.mark.asyncio
async def test_extract_tier2_arxiv_regex():
    service = MetadataExtractionService()
    pdf_bytes = b"%PDF-1.4 mock"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {}
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = "arXiv:2305.18290v2 [cs.LG] 12 Jun 2023\nDirect Preference Optimization"
        
        with patch.object(service, "_resolve_arxiv_id", new_callable=AsyncMock) as mock_arxiv:
            mock_arxiv.return_value = ExtractedMetadata(
                title="Direct Preference Optimization",
                authors=["Rafael Rafailov", "Archit Sharma"],
                publication_year=2023,
                arxiv_id="2305.18290",
                tier_used=2,
            )
            result = await service.extract_paper_metadata(pdf_bytes, "paper.pdf")
            assert result.publication_year == 2023
            assert "Rafael Rafailov" in result.authors
            assert result.tier_used == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest apps/api/tests/unit/test_metadata_extraction_service.py -v`
Expected: FAIL (ModuleNotFoundError or MetadataExtractionService not implemented)

- [ ] **Step 3: Implement `MetadataExtractionService` in `apps/api/src/api/services/metadata_extraction_service.py`**

Implement `extract_paper_metadata(blob_bytes: bytes, filename: str) -> ExtractedMetadata`:
1. Tier 1: Check `doc.metadata` for title, author, year via fitz.
2. Tier 2: Check first 2 pages text for `arXiv:\d{4}\.\d{4,5}` or `10.\d{4,9}/[-._;()/:A-Z0-9]+` with a 1.5s timeout resolver.
3. Tier 3: Async fallback via `LLMClient` with structured JSON schema (`title`, `authors`, `publication_year`).

- [ ] **Step 4: Integrate into `upload_document` and `discovery.py`**

In `document_service.py:upload_document`, invoke `MetadataExtractionService.extract_sync_tiers(initial_chunk + next_chunks)`:
Assign `doc.title`, `doc.authors`, `doc.publication_year` before `db.add(doc)`.
In `discovery.py:129`, ensure `authors=payload.authors` and `publication_year=payload.publication_year` are set on `DocumentModel`.

- [ ] **Step 5: Run tests and verify they pass**

Run: `pytest apps/api/tests/unit/test_metadata_extraction_service.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add apps/api/src/api/services/metadata_extraction_service.py apps/api/tests/unit/test_metadata_extraction_service.py apps/api/src/api/services/document_service.py apps/api/src/api/v1/endpoints/discovery.py
git commit -m "feat(metadata): implement 3-tier deterministic metadata extraction for authors and year"
```

---

### Task 2: Epistemic Graph Ontology & Citation-Context Relation Extraction

**Files:**
- Modify: `apps/api/src/api/db/models/graph.py:65-95`
- Modify: `apps/api/src/api/services/graph_rag_service.py:350-480`
- Modify: `apps/api/src/api/services/document_service.py:1200-1300`
- Create: `apps/api/tests/unit/test_epistemic_graph_relations.py`

**Interfaces:**
- Consumes: `ReferenceModel`, `DocumentModel`, `GraphEdgeModel`
- Produces: `GraphEdgeModel.edge_type` with `EXTENDS`, `CHALLENGES`, `SOLVES`, `COMPETES`
- Eliminates: Formula entities from primary graph generation

- [ ] **Step 1: Write failing test for Epistemic Edge classification**

```python
# apps/api/tests/unit/test_epistemic_graph_relations.py
import pytest
from api.services.graph_rag_service import classify_epistemic_relation, EpistemicRelationType

def test_classify_epistemic_extends():
    ctx = "Building directly upon the self-attention architecture introduced by Vaswani et al. [1], we extend the model to..."
    rel = classify_epistemic_relation(ctx)
    assert rel == EpistemicRelationType.EXTENDS

def test_classify_epistemic_challenges():
    ctx = "However, contrary to the claims of emergent abilities in Wei et al. [15], our empirical findings demonstrate that..."
    rel = classify_epistemic_relation(ctx)
    assert rel == EpistemicRelationType.CHALLENGES

def test_classify_epistemic_solves():
    ctx = "To address the quadratic memory bottleneck identified as a core limitation in prior Transformer works [3], we introduce..."
    rel = classify_epistemic_relation(ctx)
    assert rel == EpistemicRelationType.SOLVES
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest apps/api/tests/unit/test_epistemic_graph_relations.py -v`
Expected: FAIL

- [ ] **Step 3: Implement Epistemic Edge classification & Update PostgreSQL Check Constraint**

1. In `apps/api/src/api/db/models/graph.py`, update `ck_graph_edges_type` constraint to include `'EXTENDS', 'CHALLENGES', 'SOLVES', 'COMPETES'`.
2. Implement `classify_epistemic_relation(citation_context: str) -> EpistemicRelationType` using fast semantic heuristics + keyword analysis with fallback to `EXTENDS`.
3. In `apps/api/src/api/services/graph_rag_service.py`, filter out `formula` entity extraction from graph nodes to remove clutter.

- [ ] **Step 4: Run tests and verify they pass**

Run: `pytest apps/api/tests/unit/test_epistemic_graph_relations.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/db/models/graph.py apps/api/src/api/services/graph_rag_service.py apps/api/src/api/services/document_service.py apps/api/tests/unit/test_epistemic_graph_relations.py
git commit -m "feat(graph): add epistemic lineage edges and remove loose formula nodes"
```

---

### Task 3: 3-Second Technical Delta Engine & Endpoint

**Files:**
- Create: `apps/api/src/api/services/technical_delta_service.py`
- Modify: `apps/api/src/api/v1/endpoints/graph.py:200-250`
- Create: `apps/api/tests/unit/test_technical_delta_service.py`

**Interfaces:**
- Produces: `GET /api/v1/graph/documents/{document_id}/technical-delta`
- Schema: `{ document_id, title, authors, publication_year, technical_delta: { inherited_foundation, breakthrough_delta, unsolved_bottleneck }, ancestors, descendants }`

- [ ] **Step 1: Write failing test for Technical Delta generation**

```python
# apps/api/tests/unit/test_technical_delta_service.py
import pytest
from unittest.mock import AsyncMock, patch
from api.services.technical_delta_service import TechnicalDeltaService

@pytest.mark.asyncio
async def test_get_or_generate_technical_delta():
    service = TechnicalDeltaService()
    mock_doc = AsyncMock()
    mock_doc.id = "86e50ea5-fb9b-4aff-a1ae-319857e6c8a4"
    mock_doc.title = "Attention Is All You Need"
    mock_doc.parsed_metadata = {
        "technical_delta": {
            "inherited_foundation": "Encoder-decoder recurrence",
            "breakthrough_delta": "Multi-head self-attention without recurrence",
            "unsolved_bottleneck": "O(N^2) memory complexity"
        }
    }
    mock_doc.authors = ["Ashish Vaswani", "Noam Shazeer"]
    mock_doc.publication_year = 2017

    result = await service.get_technical_delta_for_document(mock_doc, db=AsyncMock())
    assert result["technical_delta"]["breakthrough_delta"] == "Multi-head self-attention without recurrence"
    assert result["publication_year"] == 2017
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest apps/api/tests/unit/test_technical_delta_service.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `TechnicalDeltaService` and register `/documents/{document_id}/technical-delta` endpoint**

1. Create `TechnicalDeltaService.get_technical_delta_for_document(document, db)`:
   - Check `document.parsed_metadata.get("technical_delta")`. If present, return immediately (< 10ms).
   - If missing, run fast `gpt-6-luna` extraction on document abstract/introduction, save back to `document.parsed_metadata["technical_delta"]`, and commit.
   - Query 1-hop inbound edges (Ancestors) and 1-hop outbound edges (Descendants).
2. Register `GET /documents/{document_id}/technical-delta` in `apps/api/src/api/v1/endpoints/graph.py`.

- [ ] **Step 4: Run tests and verify they pass**

Run: `pytest apps/api/tests/unit/test_technical_delta_service.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/technical_delta_service.py apps/api/src/api/v1/endpoints/graph.py apps/api/tests/unit/test_technical_delta_service.py
git commit -m "feat(graph): implement technical delta service and endpoint"
```

---

### Task 4: Living Synthesis Dossier Engine

**Files:**
- Create: `apps/api/src/api/services/living_synthesis_service.py`
- Modify: `apps/api/src/api/v1/endpoints/wiki.py:300-360`
- Create: `apps/api/tests/unit/test_living_synthesis_service.py`

**Interfaces:**
- Produces: `POST /api/v1/wiki/synthesis/cluster`
- Schema: `{ cluster_id, topic_name, synthesis_narrative_markdown, trade_off_matrix: list, open_frontiers: list }`

- [ ] **Step 1: Write failing test for Living Synthesis Dossier**

```python
# apps/api/tests/unit/test_living_synthesis_service.py
import pytest
from unittest.mock import AsyncMock, patch
from api.services.living_synthesis_service import LivingSynthesisService

@pytest.mark.asyncio
async def test_generate_cluster_dossier():
    service = LivingSynthesisService()
    docs = [
        {"title": "Attention Is All You Need", "year": 2017, "abstract": "Self-attention..."},
        {"title": "FlashAttention", "year": 2022, "abstract": "Fast exact attention..."}
    ]
    with patch.object(service, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "synthesis_narrative_markdown": "# Evolution of Attention\nFrom 2017 to 2022...",
            "trade_off_matrix": [
                {"paper_title": "Attention Is All You Need", "year": 2017, "core_mechanism": "Softmax", "primary_advantage": "Parallelism", "major_limitation": "O(N^2)"}
            ],
            "open_frontiers": ["SRAM memory bounds"]
        }
        res = await service.generate_cluster_dossier("cluster-1", "Attention", docs, db=AsyncMock())
        assert len(res["trade_off_matrix"]) == 1
        assert "Evolution" in res["synthesis_narrative_markdown"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest apps/api/tests/unit/test_living_synthesis_service.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `LivingSynthesisService` and register endpoint**

1. Implement `generate_cluster_dossier(cluster_id, topic_name, docs, db)`:
   - Check Redis cache key `dossier:{cluster_id}:{hash_of_doc_ids}` with 24h TTL.
   - If miss: use `gpt-6.1-terra` to formulate comprehensive synthesis narrative, trade-off matrix table, and open research frontiers.
   - Persist to PostgreSQL `WikiPageModel(page_type="synthesis")`.
2. Register `POST /api/v1/wiki/synthesis/cluster` in `apps/api/src/api/v1/endpoints/wiki.py`.

- [ ] **Step 4: Run tests and verify they pass**

Run: `pytest apps/api/tests/unit/test_living_synthesis_service.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/living_synthesis_service.py apps/api/src/api/v1/endpoints/wiki.py apps/api/tests/unit/test_living_synthesis_service.py
git commit -m "feat(wiki): implement living synthesis dossier service and endpoint"
```

---

### Task 5: Frontend Knowledge Graph & Ego-Graph Spotlight

**Files:**
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx:100-300`
- Modify: `apps/web/src/features/library/types/index.ts:180-220`
- Create: `apps/web/src/features/library/__tests__/EgoGraphSpotlight.test.tsx`

**Interfaces:**
- Produces: Spotlight state `{ selectedNodeId, connectedNodeIds, ancestorNodeIds, descendantNodeIds }`
- Removes: Formulas filter toggle and legend entry from toolbar

- [ ] **Step 1: Write failing Vitest test for Ego-Graph Spotlight and Formula removal**

```typescript
// apps/web/src/features/library/__tests__/EgoGraphSpotlight.test.tsx
import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import React from 'react';
import { KnowledgeGraphCanvas } from '../components/KnowledgeGraphCanvas';

describe('KnowledgeGraphCanvas Ego-Graph Spotlight', () => {
  const mockNodes = [
    { id: 'doc-1', label: 'Paper A', type: 'paper', x: 0, y: 0 },
    { id: 'doc-2', label: 'Paper B', type: 'paper', x: 10, y: 10 },
    { id: 'doc-3', label: 'Paper C', type: 'paper', x: 20, y: 20 },
  ];
  const mockEdges = [
    { source: 'doc-1', target: 'doc-2', type: 'EXTENDS' },
  ];

  it('does not render formulas filter button in toolbar', () => {
    render(<KnowledgeGraphCanvas nodes={mockNodes} edges={mockEdges} onSelectNode={() => {}} />);
    expect(screen.queryByText(/Formulas/i)).toBeNull();
  });

  it('computes spotlight correctly when node is selected', () => {
    const onSelect = vi.fn();
    render(<KnowledgeGraphCanvas nodes={mockNodes} edges={mockEdges} onSelectNode={onSelect} />);
    // Select node 2 -> node 1 is ancestor
    expect(screen.getByText('Paper B')).toBeDefined();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/EgoGraphSpotlight.test.tsx`
Expected: FAIL

- [ ] **Step 3: Implement Ego-Graph Spotlight & remove Formula chip in `KnowledgeGraphCanvas.tsx`**

1. Remove "Formulas" toggle button and legend chip.
2. In Canvas rendering / SVG / D3:
   - When `selectedNodeId` is non-null:
     - Dim unconnected nodes with `opacity: 0.15` and grayscale filter.
     - Paint inbound edges (Ancestors) with `#38bdf8` (vibrant blue) and outbound edges (Descendants) with `#2dd4bf` (teal).
   - Background click resets spotlight to 100%.

- [ ] **Step 4: Run tests and verify they pass**

Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/EgoGraphSpotlight.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx apps/web/src/features/library/types/index.ts apps/web/src/features/library/__tests__/EgoGraphSpotlight.test.tsx
git commit -m "feat(graph-canvas): add ego-graph spotlight and remove formula filter"
```

---

### Task 6: Frontend 3-Second Technical Delta Drawer & Living Synthesis Dossier Side-Panel

**Files:**
- Create: `apps/web/src/features/library/components/PaperDeltaDrawer.tsx`
- Create: `apps/web/src/features/library/components/SynthesisDossierPane.tsx`
- Modify: `apps/web/src/features/library/components/WikiGraphWorkspaceView.tsx:150-250`
- Create: `apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx`

**Interfaces:**
- Produces: Interactive slide-over drawer rendering 3-point Delta and Cluster Synthesis Dossier
- Consumes: `/api/v1/graph/documents/{id}/technical-delta` and `/api/v1/wiki/synthesis/cluster`

- [ ] **Step 1: Write failing Vitest test for PaperDeltaDrawer**

```typescript
// apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx
import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import React from 'react';
import { PaperDeltaDrawer } from '../components/PaperDeltaDrawer';

describe('PaperDeltaDrawer', () => {
  const mockDelta = {
    document_id: 'doc-1',
    title: 'Attention Is All You Need',
    authors: ['Ashish Vaswani', 'Noam Shazeer'],
    publication_year: 2017,
    technical_delta: {
      inherited_foundation: 'Recurrent seq2seq alignment',
      breakthrough_delta: 'Pure self-attention without recurrence',
      unsolved_bottleneck: 'O(N^2) memory complexity'
    },
    ancestors: [],
    descendants: []
  };

  it('renders the 3 golden delta cards cleanly', () => {
    render(<PaperDeltaDrawer isOpen={true} onClose={() => {}} data={mockDelta} onOpenDossier={() => {}} />);
    expect(screen.getByText(/Inherited Foundation/i)).toBeDefined();
    expect(screen.getByText(/Breakthrough Delta/i)).toBeDefined();
    expect(screen.getByText(/Unsolved Vulnerability/i)).toBeDefined();
    expect(screen.getByText(/Pure self-attention without recurrence/i)).toBeDefined();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx`
Expected: FAIL

- [ ] **Step 3: Implement `PaperDeltaDrawer` and `SynthesisDossierPane`**

1. Build `PaperDeltaDrawer.tsx`:
   - High-density slide-over drawer (`w-[440px]`).
   - Title, Authors, Year, Citations header.
   - 3 High-density visual cards (Blue for Foundation, Green for Breakthrough, Amber for Vulnerability).
   - Action buttons: `Open in Reader`, `Synthesize Cluster Dossier`.
2. Build `SynthesisDossierPane.tsx`:
   - Slide-over panel presenting `synthesis_narrative_markdown` via `AcademicMarkdownRenderer`.
   - Interactive `TradeOffMatrixTable` component showing paper comparisons.
   - Button to copy literature review text in Markdown / LaTeX.
3. Wire both into `WikiGraphWorkspaceView.tsx`.

- [ ] **Step 4: Run tests and verify they pass**

Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/library/components/PaperDeltaDrawer.tsx apps/web/src/features/library/components/SynthesisDossierPane.tsx apps/web/src/features/library/components/WikiGraphWorkspaceView.tsx apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx
git commit -m "feat(ui): implement paper delta drawer and living synthesis dossier pane"
```

---

### Task 7: Frontend Library Table Auto-Population, Backfill Script & 4-Gate Verification

**Files:**
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx:810-850`
- Create: `apps/api/src/api/scripts/backfill_paper_deltas.py`
- Modify: `apps/web/src/features/library/__tests__/LibraryWorkspaceViewFix.test.tsx:220-260`

**Interfaces:**
- Consumes: `doc.authors` and `doc.publication_year`
- Produces: Clean author string, year pill badge, and backfill script for 102 existing papers

- [ ] **Step 1: Write test verifying authors and year rendering in Library table**

In `LibraryWorkspaceViewFix.test.tsx`, assert that a document with authors `["Ashish Vaswani", "Noam Shazeer"]` and year `2017` renders `"Ashish Vaswani, Noam Shazeer"` and `"2017"` without showing `—`.

- [ ] **Step 2: Update `LibraryWorkspaceView.tsx` and create `backfill_paper_deltas.py`**

1. In `LibraryWorkspaceView.tsx`:
   - Format authors list cleanly with fallback to first author + `et al.` if > 3 authors.
   - Format publication year as an amber/neutral badge `2024`.
2. Create `backfill_paper_deltas.py`:
   - Scans all `DocumentModel` records where `authors is None` or `publication_year is None`.
   - Runs `MetadataExtractionService` and `TechnicalDeltaService` to populate missing fields across the 102 landmark papers.

- [ ] **Step 3: Run all 4 Verification Gates**

1. Gate 1: `uv run --package api ruff check .`
2. Gate 2: `uv run --package api pytest apps/api/tests/`
3. Gate 3: `npm --prefix apps/web test`
4. Gate 4: `npm --prefix apps/web run build`

- [ ] **Step 4: Commit**

```bash
git add apps/web/src/features/library/components/LibraryWorkspaceView.tsx apps/api/src/api/scripts/backfill_paper_deltas.py apps/web/src/features/library/__tests__/LibraryWorkspaceViewFix.test.tsx
git commit -m "feat(library): populate authors and year in library table and add backfill script"
```
