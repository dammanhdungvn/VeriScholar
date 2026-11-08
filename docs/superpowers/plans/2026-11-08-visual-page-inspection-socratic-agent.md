# Visual Page Inspection for Socratic Research Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Equip SocraticAgent with an on-demand `inspect_paper_page_visual` tool that renders PDF pages into images via PyMuPDF in < 100ms and leverages GPT-6 Vision to transcribe complex academic tables and figures into clean Markdown with 100% fidelity.

**Architecture:** The SocraticAgent detects queries requiring visual or tabular comprehension, resolves the target page and document, and invokes `inspect_paper_page_visual`. The backend renders the target page at 150 DPI into PNG base64, dispatches a focused sub-call to GPT-6 Vision, returns structured GFM Markdown tables directly into the tool conversation context, and immediately emits an SSE citation to highlight the page on the frontend PDF canvas.

**Tech Stack:** Python 3.12, PyMuPDF (fitz), FastAPI, OpenAI Python SDK (`AsyncOpenAI` Responses & Chat APIs), pytest, Langfuse AI Tracing.

**Spec:** `docs/superpowers/specs/2026-11-08-visual-page-inspection-socratic-agent-design.md`

## Global Constraints

- **Preserve Spatial Bounding Boxes:** All visual citations must register full-page coordinates `[[0.0, 0.0, 1.0, 1.0, page_number]]` so the UI canvas navigates and highlights the inspected page.
- **Sub-100ms Page Rendering:** Use PyMuPDF `page.get_pixmap(dpi=150)` for fast rendering without local deep learning or GPU requirements.
- **Zero Raw Chunk Dumping:** Never dump unparsed raw text blocks into the chat stream.
- **Unified Token Accounting:** Accumulate nested vision sub-call tokens into `current_usage` and persist in `SessionTurnModel`.
- **4 Verification Gates:** All 4 gates (Ruff, Pytest, Vitest, Vite Build) must pass 100% exit code 0.
- **Documentation Rules:** Use relative markdown links only (`../specs/...`, `../plans/...`). Zero machine-specific absolute paths.

## Review Focus

1. **Non-UUID Document Identifier Handling:** LLM passes paper title `"Attention Is All You Need"` or filename instead of UUID; resolver must map to document record without raising `ValueError`.
2. **Text-Only Model Fallback:** Active model is `o3-mini` or text-only BYOK endpoint; vision sub-call must route to `gpt-6-luna` or return clean error without crashing SSE stream.
3. **Multi-Turn State Retention:** Tool iteration chaining across Responses API (`previous_response_id`) and Chat Completions must preserve citation context.
4. **Token Usage Accumulation:** Nested vision tokens must be added to outer `current_usage` so `done` event and DB turn record reflect full cost.
5. **Turn Budget Exhaustion:** `max_tool_iterations` increased to 4 so multi-step retrieval + visual inspection does not hit forced synthesis prematurely.

---

### Task 1: Tool Definition & SocraticAgent Schema Registration

**Files:**
- Modify: `apps/api/src/api/agents/socratic_agent.py`
- Test: `apps/api/tests/unit/test_socratic_agent.py`

**Interfaces:**
- Produces: `SCHOLARLY_TOOLS` and `RESPONSES_SCHOLARLY_TOOLS` containing `inspect_paper_page_visual`.
- Produces: `SocraticAgent.__init__(inspect_page_visual_fn=...)` accepting visual inspection callback.
- Produces: `SocraticAgent._execute_turn_responses_api` and `_execute_turn_chat_completions` handling `inspect_paper_page_visual` tool calls, citation emission, and token accumulation.

- [ ] **Step 1: Write failing test for `inspect_paper_page_visual` schema and execution**

In `apps/api/tests/unit/test_socratic_agent.py`:
```python
@pytest.mark.asyncio
async def test_socratic_agent_registers_and_executes_visual_page_inspection():
    from api.agents.socratic_agent import RESPONSES_SCHOLARLY_TOOLS, SCHOLARLY_TOOLS, SocraticAgent

    # 1. Verify schema definitions
    responses_tool_names = [t["name"] for t in RESPONSES_SCHOLARLY_TOOLS if t.get("type") == "function"]
    assert "inspect_paper_page_visual" in responses_tool_names

    chat_tool_names = [t["function"]["name"] for t in SCHOLARLY_TOOLS if t.get("type") == "function"]
    assert "inspect_paper_page_visual" in chat_tool_names

    # 2. Verify agent execution calling visual inspection
    mock_visual_fn = AsyncMock(
        return_value=(
            "| Model | BLEU |\n|---|---|\n| Transformer | 28.4 |",
            {"prompt_tokens": 1500, "completion_tokens": 120},
            {"page_number": 8, "title": "Attention Paper", "document_id": "doc-123"},
        )
    )
    mock_openai = MagicMock()
    mock_fc = MagicMock(
        id="call_vis_1",
        function=MagicMock(
            name="inspect_paper_page_visual",
            arguments='{"page_number": 8, "focus": "Table 2"}',
        ),
    )
    chunk_call = MagicMock(choices=[MagicMock(delta=MagicMock(tool_calls=[mock_fc], content=None))])
    chunk_synth = MagicMock(choices=[MagicMock(delta=MagicMock(tool_calls=None, content="Bảng số liệu Table 2:"))])
    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_call])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_synth])))(),
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai, inspect_page_visual_fn=mock_visual_fn)
    events = []
    async for evt in agent.execute_turn(user_query="Số liệu Table 2", session_id="s1", model="gpt-6-luna"):
        events.append(evt)

    types = [e["type"] for e in events]
    assert "citations" in types
    assert "token" in types
    assert mock_visual_fn.called
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_socratic_agent_registers_and_executes_visual_page_inspection" -v`
Expected: FAIL with `AssertionError: assert 'inspect_paper_page_visual' in responses_tool_names`.

- [ ] **Step 3: Implement `inspect_paper_page_visual` schema and dispatch in `socratic_agent.py`**

1. Add `inspect_paper_page_visual` definition to `SCHOLARLY_TOOLS` and `RESPONSES_SCHOLARLY_TOOLS`.
2. Update `SocraticAgent.__init__` to accept `inspect_page_visual_fn: Callable[..., Any] | None = None`.
3. In `_execute_turn_chat_completions` and `_execute_turn_responses_api`, when tool name is `"inspect_paper_page_visual"`, invoke `self.inspect_page_visual_fn(...)`, emit `citations` event with `[[0.0, 0.0, 1.0, 1.0, page_number]]`, add usage tokens to `current_usage`, and format tool output.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_socratic_agent_registers_and_executes_visual_page_inspection" -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/agents/socratic_agent.py apps/api/tests/unit/test_socratic_agent.py
git commit -m "feat(agent): register inspect_paper_page_visual tool and handle visual execution"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 2: Backend Visual Page Renderer & Document Resolver

**Files:**
- Create: `apps/api/src/api/services/visual_inspection_service.py`
- Test: `apps/api/tests/unit/test_visual_inspection_service.py`

**Interfaces:**
- Produces: `render_pdf_page_to_png_base64(pdf_bytes: bytes, page_number: int, dpi: int = 150) -> str`
- Produces: `resolve_session_document(document_id_or_title: str | None, session_documents: list[Any], default_document: Any | None = None) -> Any | None`

- [ ] **Step 1: Write failing test for page rendering and document resolution**

In `apps/api/tests/unit/test_visual_inspection_service.py`:
```python
from uuid import uuid4
import pytest
from unittest.mock import MagicMock
from api.services.visual_inspection_service import render_pdf_page_to_png_base64, resolve_session_document

def test_render_pdf_page_to_png_base64_renders_valid_png():
    with open("data/papers/Attention Is All You Need.pdf", "rb") as f:
        pdf_bytes = f.read()
    data_url = render_pdf_page_to_png_base64(pdf_bytes, page_number=8, dpi=150)
    assert data_url.startswith("data:image/png;base64,")
    assert len(data_url) > 1000

def test_resolve_session_document_by_uuid_and_title():
    doc1_id = uuid4()
    doc1 = MagicMock(id=doc1_id, title="Attention Is All You Need", filename="attention.pdf")
    doc2_id = uuid4()
    doc2 = MagicMock(id=doc2_id, title="Deep Residual Learning", filename="resnet.pdf")
    docs = [doc1, doc2]

    # Match by exact UUID
    assert resolve_session_document(str(doc1_id), docs) == doc1
    # Match by partial / case-insensitive title
    assert resolve_session_document("attention is all you need", docs) == doc1
    assert resolve_session_document("resnet.pdf", docs) == doc2
    # Fallback to default
    assert resolve_session_document(None, docs, default_document=doc1) == doc1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_visual_inspection_service.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'api.services.visual_inspection_service'`.

- [ ] **Step 3: Implement `visual_inspection_service.py`**

1. `render_pdf_page_to_png_base64`: Open PDF via PyMuPDF, validate `1 <= page_number <= len(doc)`, extract `pix = page.get_pixmap(dpi=dpi)`, return `data:image/png;base64,{base64.b64encode(pix.tobytes("png")).decode("utf-8")}`.
2. `resolve_session_document`: Check UUID parsing match, then check case-insensitive match against `doc.title` and `doc.filename`, then fallback to `default_document` or first element if single document.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_visual_inspection_service.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/visual_inspection_service.py apps/api/tests/unit/test_visual_inspection_service.py
git commit -m "feat(services): implement visual page rendering and document resolution"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 3: Vision Sub-Call Execution, Model Routing & Session Integration

**Files:**
- Modify: `apps/api/src/api/services/visual_inspection_service.py`
- Modify: `apps/api/src/api/services/session_chat_service.py`
- Modify: `apps/api/src/api/agents/socratic_agent.py` (increase default `max_tool_iterations` to 4)
- Test: `apps/api/tests/unit/test_visual_inspection_service.py`
- Test: `apps/api/tests/unit/test_session_chat_socratic_delegation.py`

**Interfaces:**
- Consumes: `render_pdf_page_to_png_base64`, `resolve_session_document`, `openai.AsyncOpenAI`.
- Produces: `VisualInspectionService.inspect_page(...) -> tuple[str, dict[str, int], dict[str, Any]]`.
- Produces: `SessionChatService` injecting visual inspection callback into `SocraticAgent` with Langfuse tracing.

- [ ] **Step 1: Write failing test for Vision sub-call execution and text-only fallback**

In `apps/api/tests/unit/test_visual_inspection_service.py`:
```python
@pytest.mark.asyncio
async def test_execute_vision_extraction_routes_and_transcribes():
    from api.services.visual_inspection_service import execute_vision_extraction

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.choices = [
        MagicMock(
            message=MagicMock(content="| Model | BLEU |\n|---|---|\n| Transformer (big) | 28.4 |")
        )
    ]
    mock_resp.usage = MagicMock(prompt_tokens=1200, completion_tokens=150)
    mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

    content, usage = await execute_vision_extraction(
        openai_client=mock_client,
        image_data_url="data:image/png;base64,dummy",
        model="gpt-6-luna",
        focus="Table 2",
    )
    assert "Transformer (big)" in content
    assert usage["prompt_tokens"] == 1200
    assert usage["completion_tokens"] == 150
    # Verify vision model call payload includes image_url
    call_args = mock_client.chat.completions.create.call_args.kwargs
    messages = call_args["messages"]
    assert any("image_url" in str(m) for m in messages)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_visual_inspection_service.py -k "test_execute_vision_extraction_routes_and_transcribes" -v`
Expected: FAIL with `ImportError: cannot import name 'execute_vision_extraction'`.

- [ ] **Step 3: Implement `execute_vision_extraction` and wire into `SessionChatService`**

1. In `visual_inspection_service.py`:
   - Implement `execute_vision_extraction(openai_client, image_data_url, model, focus, system_prompt)`:
     - Check `supports_vision(model)`. If text-only (e.g. `o3-mini`, `o1-mini`), route to `"gpt-6-luna"`.
     - Dispatch vision call with image content block.
     - Extract content and usage.
2. In `session_chat_service.py`:
   - Create `_inspect_page_visual_for_agent`: resolves document, fetches PDF bytes from storage, renders page, executes vision extraction, wraps in `ai_tracing.span(as_type="generation")`, and returns `(markdown, usage, citation_meta)`.
   - Pass `inspect_page_visual_fn=_inspect_page_visual_for_agent` into `SocraticAgent(...)`.
   - Update `_build_socratic_system_prompt` to instruct agent to use `inspect_paper_page_visual` when asked about tables, figures, or diagrams.
   - Set `max_tool_iterations = 4` by default.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_visual_inspection_service.py apps/api/tests/unit/test_session_chat_socratic_delegation.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/visual_inspection_service.py apps/api/src/api/services/session_chat_service.py apps/api/src/api/agents/socratic_agent.py apps/api/tests/unit/test_visual_inspection_service.py apps/api/tests/unit/test_session_chat_socratic_delegation.py
git commit -m "feat(chat): wire on-demand visual page inspection into SessionChatService and SocraticAgent"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 4: End-to-End Live Integration Verification & 4 Verification Gates

**Files:**
- Test: All unit and integration test suites across backend and frontend.

- [ ] **Step 1: Write and run integration test with Attention Paper Table 2**

In `apps/api/tests/test_visual_page_inspection_e2e.py`:
```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from api.services.visual_inspection_service import render_pdf_page_to_png_base64

def test_page_8_attention_paper_renders_crisp_png_fast():
    import time
    t0 = time.time()
    with open("data/papers/Attention Is All You Need.pdf", "rb") as f:
        pdf_bytes = f.read()
    data_url = render_pdf_page_to_png_base64(pdf_bytes, page_number=8, dpi=150)
    render_ms = (time.time() - t0) * 1000
    assert render_ms < 150  # Must be fast (< 150ms)
    assert data_url.startswith("data:image/png;base64,")
```

- [ ] **Step 2: Run Gate 1 (Ruff Linter & Formatter)**

Run: `uv run ruff check . && uv run ruff format --check .`
Expected: Clean exit code 0 (`All checks passed!`).

- [ ] **Step 3: Run Gate 2 (Full Pytest Suite)**

Run: `uv run pytest -q`
Expected: 560+ passed, 0 failed.

- [ ] **Step 4: Run Gate 3 (Vitest Frontend Test Suite)**

Run: `npm --prefix apps/web run test`
Expected: 292 passed across 63 test files.

- [ ] **Step 5: Run Gate 4 (Vite Production Build)**

Run: `npm --prefix apps/web run build`
Expected: Successful build in `< 3s`.

- [ ] **Step 6: Commit and VPS Sync**

```bash
git add apps/api/tests/test_visual_page_inspection_e2e.py
git commit -m "test(visual): add end-to-end integration test for visual page inspection"
bash scripts/deploy_to_vps.sh --fast
```
