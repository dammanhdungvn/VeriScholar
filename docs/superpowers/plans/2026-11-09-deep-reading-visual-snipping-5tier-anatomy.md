# Deep Reading Visual Snipping & 5-Tier Math / 4D Architecture Anatomy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Phase 1 deep reading capabilities (P1.1 - P1.4): PDF Canvas Region Snipping tool, PyMuPDF high-DPI bbox page cropping, SocraticAgent 5-Tier Math Anatomy & 4D Architecture Anatomy tools and protocols, and dedicated academic markdown tier badges.

**Architecture:** PyMuPDF provides pixel-perfect page cropping via `page.get_pixmap(clip=rect, dpi=200)`. SocraticAgent tool definitions and prompt are extended with `bbox` support, a new `trace_symbol_definitions` tool, and 5-Tier Math / 4D Architecture systematic protocols conforming to OpenAI Responses API flat schemas. Frontend `PdfCanvasViewer` receives pointer-based region snipping mode with a floating `RegionSnipActionMenu`, while `ScholarSelectionMenu` and `AcademicMarkdownRenderer` are upgraded with 1-click math/architecture triggers and stylized tier callout cards.

**Tech Stack:** FastAPI, PyMuPDF, OpenAI Responses API flat schemas, React 19, TypeScript, Tailwind CSS, Zustand, Vitest, Pytest.

**Spec:** [docs/PRODUCT_NORTH_STAR.md](../../PRODUCT_NORTH_STAR.md) (P1.1 - P1.4) and [docs/specs/03-sessions-and-deep-reading-spec.md](../../specs/03-sessions-and-deep-reading-spec.md).

## Global Constraints

- 4 Official Models Only: `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`.
- OpenAI Responses API flat tool schemas only: `{"type": "function", "name": "...", "description": "...", "parameters": {...}}` (no `"function": {...}` wrapper).
- Hexagonal Isolation: `packages/core` pure domain (standard library + pydantic only; no imports from `apps/api`, database ORM, or web framework).
- Relative Markdown links only in `docs/` and `.agents/`.
- English UI Copy: All frontend buttons, labels, and tooltips must use concise, professional English.
- Zero DB Junk: Never create unprompted chat sessions on page mount.
- 4 Verification Gates must pass with 100% exit code 0 on completion.

## Review Focus

1. Bounding box normalization and edge clamping: Coordinates `[x0, y0, x1, y1]` outside `[0.0, 1.0]` or inverted `(x1 < x0 or y1 < y0)` must be normalized and clamped safely to page boundaries without PyMuPDF throwing errors.
2. High-DPI region cropping: Default to 200 DPI for cropped regions so formulas, Greek subscripts, and dense architecture diagram blocks remain crisp for vision inspection models.
3. Rapid cancel / dismiss of Region Snip: Clicking outside or pressing `Escape` clears active snip box and exits snipping mode smoothly without leaving stale DOM overlays.
4. Backward compatibility of `inspect_paper_page_visual`: Omitting `bbox` must preserve full-page rendering identically.
5. Markdown renderer handling of incomplete tier tokens during streaming: Regex parsing must not crash or swallow text when partial tokens like `[Tier 1:` stream in.

---

### Task 1: Backend — PyMuPDF Normalized Bbox Region Cropping

**Files:**
- Modify: `apps/api/src/api/services/visual_inspection_service.py`
- Modify: `apps/api/tests/unit/test_visual_inspection_service.py`

**Interfaces:**
- Consumes: PyMuPDF `doc.load_page()`, `page.rect`, `page.get_pixmap(clip=rect, dpi=dpi)`.
- Produces: `render_pdf_page_to_png_base64(pdf_bytes: bytes, page_number: int, dpi: int = 150, bbox: list[float] | None = None) -> str`.

- [ ] **Step 1: Write the failing tests for bbox cropping**

In `apps/api/tests/unit/test_visual_inspection_service.py`:
```python
def test_render_pdf_page_to_png_base64_with_bbox_crops_correctly():
    with open("data/papers/Attention Is All You Need.pdf", "rb") as f:
        pdf_bytes = f.read()
    # Crop top-left quadrant of page 3 (where formulas reside)
    data_url_full = render_pdf_page_to_png_base64(pdf_bytes, page_number=3, dpi=150)
    data_url_crop = render_pdf_page_to_png_base64(
        pdf_bytes, page_number=3, dpi=200, bbox=[0.1, 0.1, 0.5, 0.4]
    )
    assert data_url_crop.startswith("data:image/png;base64,")
    # Cropped region base64 should be distinct from full page and non-empty
    assert data_url_crop != data_url_full
    assert len(data_url_crop) > 500

def test_render_pdf_page_to_png_base64_with_inverted_or_out_of_bounds_bbox():
    with open("data/papers/Attention Is All You Need.pdf", "rb") as f:
        pdf_bytes = f.read()
    # Inverted coordinates [0.6, 0.5, 0.2, 0.1] and out-of-bounds [-0.1, 1.2]
    data_url = render_pdf_page_to_png_base64(
        pdf_bytes, page_number=1, bbox=[0.6, 0.5, -0.1, 1.2]
    )
    assert data_url.startswith("data:image/png;base64,")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_visual_inspection_service.py -k "test_render_pdf_page_to_png_base64_with_bbox" -v`
Expected: FAIL with `TypeError: render_pdf_page_to_png_base64() got an unexpected keyword argument 'bbox'`

- [ ] **Step 3: Implement `bbox` clamping & PyMuPDF clipping in `visual_inspection_service.py`**

In `apps/api/src/api/services/visual_inspection_service.py`:
Update `render_pdf_page_to_png_base64(pdf_bytes: bytes, page_number: int, dpi: int = 150, bbox: list[float] | None = None) -> str`:
1. If `bbox` is supplied:
   - Normalize and order coordinates: `x0, y0, x1, y1 = bbox[0], bbox[1], bbox[2], bbox[3]`.
   - Ensure `min_x = max(0.0, min(x0, x1))`, `min_y = max(0.0, min(y0, y1))`, `max_x = min(1.0, max(x0, x1))`, `max_y = min(1.0, max(y0, y1))`.
   - If width or height is negligible (`max_x - min_x < 0.005` or `max_y - min_y < 0.005`), fall back to full page clip.
   - Calculate clip rect: `clip = pymupdf.Rect(min_x * page.rect.width, min_y * page.rect.height, max_x * page.rect.width, max_y * page.rect.height)`.
   - Pass `clip=clip` to `page.get_pixmap(dpi=dpi, clip=clip)`.
2. Otherwise, call `page.get_pixmap(dpi=dpi)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_visual_inspection_service.py -v`
Expected: PASS (all tests pass)

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/visual_inspection_service.py apps/api/tests/unit/test_visual_inspection_service.py
git commit -m "feat(api): add normalized bbox region cropping in visual inspection service"
```

---

### Task 2: Backend — SocraticAgent Tools & 5-Tier Math / 4D Architecture Protocols

**Files:**
- Modify: `apps/api/src/api/agents/socratic_agent.py`
- Modify: `apps/api/src/api/services/session_chat_service.py`
- Modify: `apps/api/tests/unit/test_socratic_agent.py`

**Interfaces:**
- Consumes: `render_pdf_page_to_png_base64(..., bbox=...)`.
- Produces:
  - Tool `trace_symbol_definitions(symbols: list[str], document_id: str | None = None)` in `RESPONSES_SCHOLARLY_TOOLS`.
  - Tool `inspect_paper_page_visual(page_number: int, focus: str | None, document_id: str | None, bbox: list[float] | None)`.
  - Structured tier tokens in `SOCRATIC_SYSTEM_PROMPT`: `[Tier 1..5]` and `[Dimension 1..4]`.

- [ ] **Step 1: Write the failing tests for SocraticAgent tools and prompt protocols**

In `apps/api/tests/unit/test_socratic_agent.py`:
```python
def test_scholarly_tools_schema_conforms_to_responses_api_flat():
    from api.agents.socratic_agent import RESPONSES_SCHOLARLY_TOOLS

    tool_names = [t["name"] for t in RESPONSES_SCHOLARLY_TOOLS]
    assert "inspect_paper_page_visual" in tool_names
    assert "trace_symbol_definitions" in tool_names

    visual_tool = next(t for t in RESPONSES_SCHOLARLY_TOOLS if t["name"] == "inspect_paper_page_visual")
    assert "bbox" in visual_tool["parameters"]["properties"]

    trace_tool = next(t for t in RESPONSES_SCHOLARLY_TOOLS if t["name"] == "trace_symbol_definitions")
    assert "symbols" in trace_tool["parameters"]["properties"]
    assert "symbols" in trace_tool["parameters"]["required"]

def test_socratic_system_prompt_enforces_5tier_and_4d_protocols():
    from api.agents.socratic_agent import SOCRATIC_SYSTEM_PROMPT

    assert "[Tier 1: Cross-Page Symbols]" in SOCRATIC_SYSTEM_PROMPT
    assert "[Tier 2: Mathematical Essence & Intuition]" in SOCRATIC_SYSTEM_PROMPT
    assert "[Tier 3: Hidden Derivations & 2x2 Example]" in SOCRATIC_SYSTEM_PROMPT
    assert "[Tier 4: Tensor Shape Flow & Code]" in SOCRATIC_SYSTEM_PROMPT
    assert "[Tier 5: Engineering Design Rationale]" in SOCRATIC_SYSTEM_PROMPT

    assert "[Dimension 1: Backbone vs Novel]" in SOCRATIC_SYSTEM_PROMPT
    assert "[Dimension 2: Training vs Inference]" in SOCRATIC_SYSTEM_PROMPT
    assert "[Dimension 3: Ablation Evidence]" in SOCRATIC_SYSTEM_PROMPT
    assert "[Dimension 4: Algorithm Simulation]" in SOCRATIC_SYSTEM_PROMPT
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_scholarly_tools_schema_conforms_to_responses_api_flat or test_socratic_system_prompt_enforces_5tier_and_4d_protocols" -v`
Expected: FAIL

- [ ] **Step 3: Update `socratic_agent.py` and `session_chat_service.py`**

1. In `apps/api/src/api/agents/socratic_agent.py`:
   - Add `bbox` parameter to `inspect_paper_page_visual` in `SCHOLARLY_TOOLS`.
   - Add `trace_symbol_definitions` tool in `SCHOLARLY_TOOLS` and update `RESPONSES_SCHOLARLY_TOOLS`.
   - Add `trace_symbols_fn: Callable[..., Any] | None = None` to `SocraticAgent.__init__`.
   - Implement `_execute_trace_symbols(self, args: dict[str, Any], session_id: str, document_ids: list[str] | None)`:
     If `self.trace_symbols_fn` provided, call it; otherwise query `retrieve_evidence_fn` for variable definition keywords (`"let {sym} denote"`, `"where {sym} is"`, etc.) and return parsed definitions table.
   - Update `_execute_inspect_page_visual`: pass `bbox=args.get("bbox")` to `self.inspect_page_visual_fn`.
   - Update `SOCRATIC_SYSTEM_PROMPT` with clear, rigid instructions for 5-Tier Math Anatomy and 4D Architecture Anatomy formatting.
2. In `apps/api/src/api/services/session_chat_service.py`:
   - In `_inspect_page_visual_for_agent`: extract `bbox = kwargs.get("bbox")` and pass `bbox=bbox, dpi=200 if bbox else 150` to `render_pdf_page_to_png_base64`.
   - Wire `trace_symbols_fn` in `SocraticAgent` creation callback.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/agents/socratic_agent.py apps/api/src/api/services/session_chat_service.py apps/api/tests/unit/test_socratic_agent.py
git commit -m "feat(api): implement 5-tier math and 4d architecture tools and protocols for SocraticAgent"
```

---

### Task 3: Frontend — Region Snipping Canvas & Action Menu

**Files:**
- Modify: `apps/web/src/features/reader/stores/useReaderStore.ts`
- Modify: `apps/web/src/features/reader/components/ViewportControls.tsx`
- Modify: `apps/web/src/features/reader/components/PdfCanvasViewer.tsx`
- Create: `apps/web/src/features/reader/components/RegionSnipActionMenu.tsx`
- Create: `apps/web/src/features/reader/__tests__/PdfCanvasViewerRegionSnip.test.tsx`

**Interfaces:**
- Consumes: `useReaderStore` state (`isSnippingMode`, `setIsSnippingMode`, `activeSnipRegion`, `setActiveSnipRegion`).
- Produces:
  - Interactive drag-to-snip canvas overlay on PDF pages.
  - Floating `RegionSnipActionMenu` with 1-click triggers: "∑ 5-Tier Math", "🏛️ 4D Architecture", "Ask AI About Region", "Dismiss".

- [ ] **Step 1: Write the failing tests for Region Snipping state and menu**

In `apps/web/src/features/reader/__tests__/PdfCanvasViewerRegionSnip.test.tsx`:
```tsx
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { RegionSnipActionMenu } from "../components/RegionSnipActionMenu";
import { useReaderStore } from "../stores/useReaderStore";

describe("Region Snipping Tool & Action Menu", () => {
  it("toggles snipping mode in useReaderStore", () => {
    expect(useReaderStore.getState().isSnippingMode).toBe(false);
    useReaderStore.getState().setIsSnippingMode(true);
    expect(useReaderStore.getState().isSnippingMode).toBe(true);
    useReaderStore.getState().setIsSnippingMode(false);
  });

  it("renders RegionSnipActionMenu and triggers 5-Tier Math Anatomy action", () => {
    const onAskChat = vi.fn();
    const onDismiss = vi.fn();

    render(
      <RegionSnipActionMenu
        pageNumber={3}
        bbox={[0.1, 0.2, 0.8, 0.45]}
        coord={{ x: 250, y: 150 }}
        onAskChat={onAskChat}
        onDismiss={onDismiss}
      />
    );

    const mathBtn = screen.getByTestId("snip-math-anatomy-btn");
    expect(mathBtn).toBeInTheDocument();
    expect(mathBtn).toHaveTextContent("5-Tier Math");

    fireEvent.click(mathBtn);
    expect(onAskChat).toHaveBeenCalledTimes(1);
    expect(onAskChat.mock.calls[0][0]).toContain("[Tier 1: Cross-Page Symbols]");
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("renders 4D Architecture Anatomy action and triggers inspection prompt", () => {
    const onAskChat = vi.fn();
    const onDismiss = vi.fn();

    render(
      <RegionSnipActionMenu
        pageNumber={1}
        bbox={[0.05, 0.1, 0.95, 0.8]}
        coord={{ x: 200, y: 100 }}
        onAskChat={onAskChat}
        onDismiss={onDismiss}
      />
    );

    const archBtn = screen.getByTestId("snip-arch-anatomy-btn");
    fireEvent.click(archBtn);
    expect(onAskChat).toHaveBeenCalledTimes(1);
    expect(onAskChat.mock.calls[0][0]).toContain("[Dimension 1: Backbone vs Novel]");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test apps/web/src/features/reader/__tests__/PdfCanvasViewerRegionSnip.test.tsx`
Expected: FAIL with `Cannot find module '../components/RegionSnipActionMenu'`

- [ ] **Step 3: Implement `useReaderStore` snipping state, `RegionSnipActionMenu`, and `PdfCanvasViewer` drag marquee**

1. In `useReaderStore.ts`:
   - Add `isSnippingMode: boolean`, `activeSnipRegion: { page: number; bbox: [number, number, number, number]; pixelRect?: { x: number; y: number; width: number; height: number } } | null`.
   - Add `setIsSnippingMode: (enabled: boolean) => void`, `setActiveSnipRegion: (region: ...) => void`.
2. In `ViewportControls.tsx`:
   - Import `ScanLine` from `lucide-react`.
   - Add button toggling `isSnippingMode` with `data-testid="toggle-region-snip-btn"` and tooltip `"Region Snip (Formula & Figure Anatomy)"`.
3. Create `RegionSnipActionMenu.tsx`:
   - Floating card positioned relative to snip bounding rectangle.
   - Buttons:
     - `∑ 5-Tier Math` (`data-testid="snip-math-anatomy-btn"`): dispatches prompt instructing AI to use `inspect_paper_page_visual` with `page_number` and `bbox` to produce 5-tier math anatomy.
     - `🏛️ 4D Architecture` (`data-testid="snip-arch-anatomy-btn"`): dispatches prompt instructing AI to dissect model architecture diagram across 4 dimensions.
     - `Ask AI` (`data-testid="snip-ask-ai-btn"`): general visual inspection prompt.
     - `Dismiss` (`data-testid="snip-dismiss-btn"`).
4. In `PdfCanvasViewer.tsx`:
   - When `isSnippingMode` is true:
     - Cursor set to `crosshair`.
     - Pointer event handlers track marquee drag start and current positions on the targeted page.
     - On pointer up: if selection width and height > 15px, calculate normalized `[x0, y0, x1, y1]` relative to the page and open `RegionSnipActionMenu`.
     - Pressing Escape or clicking Cancel resets snip region and turns off `isSnippingMode`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test apps/web/src/features/reader/__tests__/PdfCanvasViewerRegionSnip.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/reader/stores/useReaderStore.ts apps/web/src/features/reader/components/ViewportControls.tsx apps/web/src/features/reader/components/RegionSnipActionMenu.tsx apps/web/src/features/reader/components/PdfCanvasViewer.tsx apps/web/src/features/reader/__tests__/PdfCanvasViewerRegionSnip.test.tsx
git commit -m "feat(reader): implement interactive PDF region snipping tool and action menu"
```

---

### Task 4: Frontend — ScholarSelectionMenu Math & Architecture Triggers

**Files:**
- Modify: `apps/web/src/features/reader/components/ScholarSelectionMenu.tsx`
- Modify: `apps/web/src/features/reader/__tests__/ScholarSelectionMenuCopy.test.tsx`
- Create: `apps/web/src/features/reader/__tests__/ScholarSelectionMenu.test.tsx`

**Interfaces:**
- Consumes: Text selection `selectedText`, `pageNumber`, `bbox`, `onAskChat`.
- Produces: 1-click `"∑ Math Anatomy"` and `"🏛️ 4D Architecture"` buttons in `ScholarSelectionMenu` and fully English labels (`Add to Chat`, `Add to Notes`, `Copy`, `Copied`, `Cite`).

- [ ] **Step 1: Write the failing tests for ScholarSelectionMenu buttons**

In `apps/web/src/features/reader/__tests__/ScholarSelectionMenu.test.tsx`:
```tsx
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { ScholarSelectionMenu } from "../components/ScholarSelectionMenu";

describe("ScholarSelectionMenu Math & Architecture Triggers", () => {
  it("renders Math Anatomy and Architecture buttons and triggers appropriate prompts", () => {
    const onAskChat = vi.fn();
    const onClear = vi.fn();

    render(
      <ScholarSelectionMenu
        selectedText="Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V"
        coord={{ x: 200, y: 150 }}
        pageNumber={4}
        documentTitle="Attention Is All You Need"
        onAddToNote={vi.fn()}
        onAskChat={onAskChat}
        onClearSelection={onClear}
      />
    );

    const mathBtn = screen.getByTestId("selection-math-anatomy-btn");
    expect(mathBtn).toBeInTheDocument();
    expect(mathBtn).toHaveTextContent("Math Anatomy");

    fireEvent.click(mathBtn);
    expect(onAskChat).toHaveBeenCalledTimes(1);
    expect(onAskChat.mock.calls[0][0]).toContain("5-Tier Math Anatomy");
    expect(onAskChat.mock.calls[0][0]).toContain("softmax(QK^T / sqrt(d_k))V");
    expect(onClear).toHaveBeenCalledTimes(1);
  });

  it("renders English copy labels consistently", () => {
    render(
      <ScholarSelectionMenu
        selectedText="Sample passage"
        coord={{ x: 100, y: 100 }}
        pageNumber={1}
        onAddToNote={vi.fn()}
        onClearSelection={vi.fn()}
      />
    );

    expect(screen.getByTestId("selection-add-note-btn")).toHaveTextContent("Add to Notes");
    expect(screen.getByTestId("selection-copy-raw-btn")).toHaveTextContent("Copy");
    expect(screen.getByTestId("selection-copy-citation-btn")).toHaveTextContent("Cite");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test apps/web/src/features/reader/__tests__/ScholarSelectionMenu.test.tsx`
Expected: FAIL with missing buttons and label mismatches

- [ ] **Step 3: Update `ScholarSelectionMenu.tsx` and legacy copy test**

1. In `apps/web/src/features/reader/components/ScholarSelectionMenu.tsx`:
   - Replace Vietnamese labels with concise English:
     - `"Add to Chat"` (was `"Đưa vào Chat"`)
     - `"Add to Notes"` (was `"Vào sổ tay"`)
     - `"Copy"` / `"Copied"` (was `"Sao chép"` / `"Đã chép"`)
     - `"Cite"` (was `"Trích dẫn"`)
   - Add `"∑ Math Anatomy"` (`data-testid="selection-math-anatomy-btn"`):
     Dispatches prompt requesting 5-tier math anatomy for the selected text formula.
   - Add `"🏛️ Architecture"` (`data-testid="selection-arch-anatomy-btn"`):
     Dispatches prompt requesting 4D architecture breakdown for the selected text component.
2. In `apps/web/src/features/reader/__tests__/ScholarSelectionMenuCopy.test.tsx`:
   - Update assertions from `"Sao chép"` / `"Đã chép"` to `"Copy"` / `"Copied"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test apps/web/src/features/reader/__tests__/ScholarSelectionMenu*.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/reader/components/ScholarSelectionMenu.tsx apps/web/src/features/reader/__tests__/ScholarSelectionMenuCopy.test.tsx apps/web/src/features/reader/__tests__/ScholarSelectionMenu.test.tsx
git commit -m "feat(reader): add 1-click math and architecture anatomy triggers to ScholarSelectionMenu"
```

---

### Task 5: Frontend — AcademicMarkdownRenderer Tier Badges & Verification Gates

**Files:**
- Modify: `apps/web/src/components/shared/AcademicMarkdownRenderer.tsx`
- Create: `apps/web/src/components/shared/__tests__/AcademicMarkdownRendererTiers.test.tsx`
- Modify: `docs/HANDOFF.md`

**Interfaces:**
- Consumes: SocraticAgent output containing `[Tier 1..5: ...]` and `[Dimension 1..4: ...]`.
- Produces: Beautiful, styled academic callout cards with icons and color accents for 5-tier math anatomy and 4D architecture anatomy.

- [ ] **Step 1: Write the failing tests for Tier and Dimension badge rendering**

In `apps/web/src/components/shared/__tests__/AcademicMarkdownRendererTiers.test.tsx`:
```tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { AcademicMarkdownRenderer } from "../AcademicMarkdownRenderer";

describe("AcademicMarkdownRenderer 5-Tier Math and 4D Architecture Badges", () => {
  it("renders 5-Tier Math Anatomy callout badges with distinct styling", () => {
    const markdown = `
### Equation 1 Breakdown
[Tier 1: Cross-Page Symbols]
- $Q, K, V$: Queries, keys, and values from page 2.

[Tier 2: Mathematical Essence & Intuition]
Cosine similarity measuring semantic relevance between token vectors.

[Tier 3: Hidden Derivations & 2x2 Example]
Let $Q = [[1, 0], [0, 1]]$.

[Tier 4: Tensor Shape Flow & Code]
Input shape: \`(B, T, D)\`.

[Tier 5: Engineering Design Rationale]
Dividing by $\\sqrt{d_k}$ prevents gradient vanishing.
`;

    render(<AcademicMarkdownRenderer content={markdown} />);

    expect(screen.getByTestId("academic-tier-badge-1")).toHaveTextContent("Tier 1: Cross-Page Symbols");
    expect(screen.getByTestId("academic-tier-badge-2")).toHaveTextContent("Tier 2: Mathematical Essence & Intuition");
    expect(screen.getByTestId("academic-tier-badge-3")).toHaveTextContent("Tier 3: Hidden Derivations & 2x2 Example");
    expect(screen.getByTestId("academic-tier-badge-4")).toHaveTextContent("Tier 4: Tensor Shape Flow & Code");
    expect(screen.getByTestId("academic-tier-badge-5")).toHaveTextContent("Tier 5: Engineering Design Rationale");
  });

  it("renders 4D Architecture Anatomy badges", () => {
    const markdown = `
[Dimension 1: Backbone vs Novel]
Standard Transformer encoder combined with MoE routing.

[Dimension 2: Training vs Inference]
During training, auxiliary load-balancing loss is applied.
`;

    render(<AcademicMarkdownRenderer content={markdown} />);

    expect(screen.getByTestId("academic-dimension-badge-1")).toHaveTextContent("Dimension 1: Backbone vs Novel");
    expect(screen.getByTestId("academic-dimension-badge-2")).toHaveTextContent("Dimension 2: Training vs Inference");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test apps/web/src/components/shared/__tests__/AcademicMarkdownRendererTiers.test.tsx`
Expected: FAIL

- [ ] **Step 3: Implement Tier & Dimension badge recognition in `AcademicMarkdownRenderer.tsx`**

In `apps/web/src/components/shared/AcademicMarkdownRenderer.tsx`:
1. In `parseInlineCitationsAndMath`:
   Add regex pattern to match:
   `(\[(?:Tier\s*[1-5]|Dimension\s*[1-4]):\s*[^\]]+\])`
2. For matched Tier tokens:
   Extract tier number (1..5) and title, rendering an aesthetic callout card:
   - Header badge with icon (`🔤` / `💡` / `📐` / `⚡` / `🎯`)
   - `data-testid={`academic-tier-badge-${num}`}`
   - Border accents (Tier 1 indigo, Tier 2 amber, Tier 3 emerald, Tier 4 violet, Tier 5 rose).
3. For matched Dimension tokens:
   Extract dimension number (1..4) and title, rendering an aesthetic callout card:
   - Header badge with icon (`🧩` / `🔄` / `📊` / `💻`)
   - `data-testid={`academic-dimension-badge-${num}`}`
   - Border accents (Dim 1 blue, Dim 2 amber, Dim 3 emerald, Dim 4 violet).

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test apps/web/src/components/shared/__tests__/AcademicMarkdownRendererTiers.test.tsx`
Expected: PASS

- [ ] **Step 5: Run all 4 Verification Gates**

Run:
1. `uv run ruff check . && uv run ruff format --check .`
2. `uv run pytest`
3. `npm --prefix apps/web run test`
4. `npm --prefix apps/web run build`
Expected: All 4 gates pass with 100% exit code 0.

- [ ] **Step 6: Update `docs/HANDOFF.md` and commit**

```bash
git add apps/web/src/components/shared/AcademicMarkdownRenderer.tsx apps/web/src/components/shared/__tests__/AcademicMarkdownRendererTiers.test.tsx docs/HANDOFF.md
git commit -m "feat(reader): render 5-tier math and 4d architecture callout cards and verify gates"
bash scripts/deploy_to_vps.sh --fast
```
