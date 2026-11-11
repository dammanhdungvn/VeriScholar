# Design Specification: On-Demand Visual Page Inspection for Socratic Research Agent

- **Date:** 2026-11-08
- **Status:** Approved (Builder-Checked)
- **Author:** Socratic Agent Engineering Team
- **Location:** `docs/superpowers/specs/2026-11-08-visual-page-inspection-socratic-agent-design.md`
- **Related Issues / PRs:** Feature branch `feat/production-rag-langfuse-graphrag-coauthor`

---

## 1. Intent and The "Why"

VeriScholar's Socratic Research Agent assists scholars in deep analysis of academic research papers. While standard text-based Hybrid RAG (Vector Embeddings + BM25 Full-Text Search) performs well for prose paragraphs (e.g., Abstract, Introduction, Related Work), it fundamentally fails when processing complex 2D visual structures:
- **Borderless Tables:** LaTeX `booktabs` (e.g., Table 2 in "Attention Is All You Need") lacking explicit grid lines.
- **Hierarchical Column Headers:** Multi-level headers (e.g., `BLEU` splitting into `EN-DE` and `EN-FR`, `Training Cost` splitting into `EN-DE` and `EN-FR`).
- **Mathematical Exponents & Notations:** $1.0 \cdot 10^{20}$, $2.3 \cdot 10^{19}$, sub-layer dropout notations.
- **Scientific Architecture Diagrams & Experimental Plots:** e.g., the Transformer model architecture diagram, training loss curves, attention heatmaps.

When such documents are parsed into 1D linear text chunks, table captions become detached from table bodies, numbers become flattened strings without column alignment, and visual diagrams are lost. The Socratic Agent currently knows which page contains the table (e.g., "Table 2 nằm ở trang 8 của bài báo"), but cannot read the table numbers because it cannot "see" the page.

Rather than adding brittle, maintenance-heavy regex rules or heavy server-side deep learning OCR pipelines, this feature equips the Socratic Agent with an **On-Demand Visual Page Inspection Tool** (`inspect_paper_page_visual`). Frontier models (GPT-6 Luna, Terra, Sol) are natively multimodal vision-language models capable of flawless visual table and diagram comprehension directly from page images.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
1. **Flawless Table & Figure Extraction:** Enable Socratic Agent to transcribe complete academic tables into clean GitHub-Flavored Markdown (GFM) tables with 100% column/row fidelity, exact numbers, and scientific exponents.
2. **On-Demand & Cost-Efficient:** Zero vision token consumption during normal text-only queries; visual inspection is invoked *only* when the agent specifically needs to inspect a table, figure, or complex layout on a targeted page.
3. **Sub-100ms Rendering Performance:** Render any PDF page into a high-DPI image in `< 100ms` using the already installed C-based `pymupdf` library, incurring 0% GPU requirement and zero RAM bloat on VPS.
4. **100% Canvas Highlight Preservation:** Preserve PDF bounding box coordinates (`[ymin, xmin, ymax, xmax, page]`) and automatically emit SSE `citations` events so the frontend PDF reader immediately navigates to and highlights the inspected page.
5. **Full Multi-Turn Responses API & Chat Completions Compatibility:** Work seamlessly with the newly migrated OpenAI Responses API (`/v1/responses`) and preserve fallback to Chat Completions.
6. **Robust Multi-Doc & Non-Vision Model Resiliency:** Handle title-based paper resolution, text-only model fallback to `gpt-6-luna`, and unified token accounting.

### Non-Goals
1. **Full-Document Pre-Rasterization:** We do not render all pages of a PDF to images during upload. Upload remains instantaneous (`< 1s`).
2. **Replacing Text RAG:** Text RAG remains the primary, cost-effective retrieval mechanism for 95% of conceptual queries. Visual inspection is a targeted tool, not a replacement.

### Anti-Goals
1. **No Hand-Crafted Regex Heuristics:** We will not write regexes or coordinate rules trying to parse table rows from raw text streams.
2. **No Heavy PyTorch / Local OCR Dependencies:** No installation of `docling`, `torch`, `easyocr`, or `tesseract` on the VPS host.

---

## 3. Approaches Considered & Tradeoffs

| Approach | Description | Accuracy | Ingestion Speed | Token Cost | Server Overhead | Decision |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Option 1: Rule-Based Heuristic Stitching** | Write regexes in `chunk_extractor.py` to guess table boundaries and stitch rows into caption chunks. | 3/10 (Breaks on borderless / 2-column tables) | Fast (1s) | Low | Low | ❌ **Rejected:** Whack-a-mole maintenance trap; code bloat without solving root cause. |
| **Option 2: Heavy Ingest-Time VLM Parser (Docling/Marker)** | Run vision layout models (DocLayNet/TableFormer) during PDF upload to convert all tables to Markdown. | 9/10 | Slow (20-30s per paper) | High | Very High (Requires 2GB+ RAM / PyTorch) | ❌ **Rejected:** High VPS memory usage, slows down upload, wastes tokens on unread tables. |
| **Option 3: On-Demand Agentic Visual Inspection** *(Selected)* | Socratic Agent calls `inspect_paper_page_visual(document_id, page_number, focus)` when encountering table/figure queries. Backend renders page image via PyMuPDF in 60ms and feeds it to GPT-6 Vision. | **10/10** | **Fast (< 1s)** | **Optimal (Pay-as-you-go)** | **Zero (63ms PyMuPDF)** | ✅ **Selected:** Maximum accuracy, lowest cost, sub-second latency, zero code bloat. |

---

## 4. Architectural & System Design (Builder-Refined)

### 4.1 Tool Schema Definition

In `apps/api/src/api/agents/socratic_agent.py`:
Add `inspect_paper_page_visual` to `SCHOLARLY_TOOLS` (nested schema for Chat Completions) and `RESPONSES_SCHOLARLY_TOOLS` (flat schema for Responses API).

```json
{
  "type": "function",
  "name": "inspect_paper_page_visual",
  "description": "Render and visually inspect a specific paper page (image) to accurately read tables, figures, architecture diagrams, benchmark numbers, or complex equations with 100% fidelity.",
  "parameters": {
    "type": "object",
    "properties": {
      "page_number": {
        "type": "integer",
        "description": "1-based page number where the table, figure, or diagram is located."
      },
      "focus": {
        "type": "string",
        "description": "Specific element to transcribe or analyze (e.g. 'Table 2: BLEU scores and Training Cost' or 'Figure 1: Model Architecture')."
      },
      "document_id": {
        "type": "string",
        "description": "Optional UUID or title of target document. If omitted, uses active document in session."
      }
    },
    "required": ["page_number"]
  }
}
```

### 4.2 Document Resolution Strategy (Builder Ruling)
To resolve `document_id` safely without crashes:
1. **Direct UUID Match:** If `document_id` is a valid UUID matching a session document, select it.
2. **Title / Filename Fuzzy Match:** If `document_id` is a string (e.g., `"Attention Is All You Need"`), case-insensitively match against `session_documents.title` and `filename`.
3. **Turn Citations Context:** If omitted or unmatched, inspect the preceding citations collected during the current turn and adopt the referenced `document_id`.
4. **Session Active Document Fallback:** Fallback to `session.active_document_id` or the first session document if only 1 document is attached.
5. If no document can be resolved, return a structured tool error: `"Tài liệu không xác định. Vui lòng cung cấp tên hoặc ID tài liệu hợp lệ."`

### 4.3 Vision Model Routing & Resiliency (Builder Ruling)
1. **Vision Capability Check:**
   - Check if `model` supports vision (`gpt-6-luna`, `gpt-6-terra`, `gpt-6-sol`, `gpt-6-astra`, `gpt-4o`, `gpt-4o-mini`).
   - If the active session model is text-only (e.g., `o3-mini`, `o1-mini`, or text-only BYOK endpoint), automatically route the visual sub-call to `gpt-6-luna` (or `settings.OPENAI_MODEL`).
2. **Safe Fallback:**
   - If rendering or vision call fails, catch the exception, log a warning, and return an explanatory tool output so the Socratic Agent synthesizes using available text chunks without breaking the SSE stream.

### 4.4 Token Accounting & Tracing (Builder Ruling)
1. **Unified Token Accumulation:**
   - The visual extraction helper returns `(content_markdown: str, usage: dict[str, int])`.
   - `SocraticAgent` adds the nested vision call's prompt and completion tokens to `current_usage["prompt_tokens"]` and `current_usage["completion_tokens"]`.
   - The SSE `done` event and persisted `SessionTurnModel` record 100% accurate turn token metrics.
2. **Langfuse Tracing:**
   - The vision sub-call is wrapped in an `ai_tracing.span(name="inspect_paper_page_visual", as_type="generation")` block, capturing input image metadata and token usage.

### 4.5 Turn Iteration Budget Adjustment (Builder Ruling)
- Increase `max_tool_iterations` default from `3` to `4` in `SocraticAgent.execute_turn` and `SessionChatService`.
- This provides ample budget for:
  - Iteration 1: `retrieve_paper_evidence` (discovers target page).
  - Iteration 2: `inspect_paper_page_visual` (extracts table/diagram).
  - Iteration 3: Optional follow-up search or verification.
  - Iteration 4: Forced synthesis (`tool_choice="none"`).

### 4.6 Backend Visual Page Renderer Implementation

In `apps/api/src/api/services/session_chat_service.py` (via `inspect_page_visual_fn` injected into `SocraticAgent`):

1. **Retrieve Binary from CAS Storage:**
   - Query `DocumentModel.storage_path` or blob hash, read bytes from storage.
2. **Render Page Image (Sub-100ms):**
   ```python
   doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
   page = doc[page_number - 1]
   # 150 DPI provides optimal balance of crisp 2D text resolution and low image payload (~300KB)
   pix = page.get_pixmap(dpi=150)
   png_bytes = pix.tobytes("png")
   base64_data = base64.b64encode(png_bytes).decode("utf-8")
   image_url = f"data:image/png;base64,{base64_data}"
   ```
3. **Execute Focused Visual Extraction with Active Model:**
   - Call OpenAI Vision:
     - System: *"You are an expert scientific document visual analyst. Transcribe the requested table into a clean GitHub-Flavored Markdown table with complete rows, columns, exact numbers, and mathematical notations. If asked about a diagram/figure, provide a rigorous structural explanation."*
     - Prompt: `focus` or `"Transcribe all tables and figures on this page with exact values."`
     - Image: `image_url`.
4. **Return Structured Content & Register Citation:**
   - Return Markdown text directly into agent tool output.
   - Automatically create and register citation:
     - `page_number`: `page_number`
     - `bounding_boxes`: `[[0.0, 0.0, 1.0, 1.0, page_number]]` (full-page canvas highlight)
     - `snippet`: Extracted Markdown table title / preview.
   - Immediately emit SSE `citations` event so frontend PDF canvas updates instantly.

---

## 5. Verification & Testing Strategy

1. **Unit Tests (`apps/api/tests/unit/test_visual_page_inspection.py`):**
   - Test tool schema definitions in `SCHOLARLY_TOOLS` and `RESPONSES_SCHOLARLY_TOOLS`.
   - Test `inspect_paper_page_visual` handler with mocked PDF bytes and mocked Vision client.
   - Test document resolution by UUID, title, and turn citation context.
   - Test token usage aggregation into `current_usage`.
   - Verify citation registration with exact `page_number` and bounding box format.
2. **Integration Test with Live PDF:**
   - Test rendering `data/papers/Attention Is All You Need.pdf` page 8 into PNG within `< 100ms`.
   - Verify GFM Markdown table extraction contains `ByteNet`, `GNMT`, `ConvS2S`, `Transformer (big)`, `28.4`, `41.8`.
3. **All 4 Mandatory Verification Gates:**
   - Gate 1: Ruff linter & formatter (`uv run ruff check . && uv run ruff format --check .`).
   - Gate 2: Full Pytest backend suite (`uv run pytest -q`).
   - Gate 3: Vitest frontend suite (`npm --prefix apps/web run test`).
   - Gate 4: Vite production build (`npm --prefix apps/web run build`).
4. **Documentation Rule Compliance:**
   - Relative links only (`../specs/...`, `../plans/...`). Zero machine-specific absolute paths.
