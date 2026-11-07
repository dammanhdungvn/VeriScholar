# OpenAI Tool-Calling Socratic Agent & UI Modernization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor VeriScholar's core AI chat engine to an independent OpenAI Tool-Calling Agent (`SocraticAgent`) with first-class scholarly tools (`retrieve_paper_evidence`, `get_paper_structure`), modernize the reasoning trace UI into a ChatGPT/Claude-style thought monologue, fix model popover clipping & native tooltip collisions, and resolve Langfuse root trace attribution.

**Architecture:** An independent `SocraticAgent` (`apps/api/src/api/agents/socratic_agent.py`) executes standard OpenAI function calling with dynamic tools connecting to VeriScholar's internal Hybrid RAG (pgvector + BM25 + FlashRank), streaming SSE events (`reasoning`, `citations`, `token`). `SessionChatService` acts as the outer HTTP/persistence coordinator, deleting legacy raw chunk dumping fallbacks. On the frontend, `SocraticThinkingBlock` is redesigned with minimalist typography and soft accent borders, and container overflow clipping on the chat composer is resolved.

**Tech Stack:** FastAPI, Python 3.12, AsyncOpenAI, OpenTelemetry / Langfuse SDK, React 19, Tailwind CSS, Lucide React, Vitest, Pytest.

**Spec:** [2026-11-07-openai-tool-calling-socratic-agent-and-ui-upgrade-design.md](file:///home/dammanhdungvn/Downloads/Workspace/VeriScholar/docs/superpowers/specs/2026-11-07-openai-tool-calling-socratic-agent-and-ui-upgrade-design.md)

## Global Constraints
- Strictly preserve PDF Bounding Box IoU coordinates (`[ymin, xmin, ymax, xmax, page]`) and page numbers for the dual-pane interactive PDF reader.
- Zero hardcoded personal paths (`/home/dammanhdungvn/...`).
- Dual-mode and reasoning models (`gpt-6-luna`, `gpt-6-astra`, `gpt-6.1-sol`, `gpt-6.1-terra`) must NEVER receive `temperature: 0.3`; omit temperature or pass default `1.0`.
- Pass all 4 Verification Gates (Ruff, Pytest, Vitest, Vite Build) with 100% exit code 0.
- Clean up obsolete files in `docs/`, outdated unit tests, and deprecated agents.

## Review Focus
1. **Model Parameter Dispatch for Flagship Models:** Calling `get_openai_dispatch_params` with `gpt-6-luna` or other dual-mode/reasoning models with effort `'light'`, `'low'`, or `'off'` must never output `temperature: 0.3`. 'light' must normalize to 'low'.
2. **Tool Execution & Bounding Box Preservation:** `retrieve_paper_evidence` tool execution must preserve `bounding_boxes` (`[ymin, xmin, ymax, xmax, page]`), register citations with sequential IDs (`cit_1`, `cit_2`), and emit `event: citations` before final answer tokens begin streaming.
3. **No Raw Chunk Text Dumps on Failure/Empty:** The legacy 1,000-line `_generate_answer_by_intent` raw chunk dumping must be permanently deleted. Refusals or sparse retrievals must yield fluent academic synthesis in natural Vietnamese.
4. **Langfuse Trace Attribution:** Root spans in `LangfuseTraceSpan.__enter__` must set `otel_span.set_attribute(A.TRACE_NAME, self.name)` and `otel_span.set_attribute(A.AS_ROOT, True)`, ensuring Langfuse Cloud displays the proper trace name.
5. **Popover Visibility & Tooltip Collisions:** `ModelSelectorPopover` must not be clipped by `chat-composer-container` or parent flexbox overflow, and buttons must not display overlapping native browser tooltips (`title` attributes removed).

---

### Task 1: Backend Parameter Sanitization & Langfuse Root Trace Attribution

**Files:**
- Modify: `apps/api/src/api/core/config.py:161-191`
- Modify: `apps/api/src/api/services/ai_tracing_service.py:308-333`
- Test: `apps/api/tests/unit/test_parameter_sanitization_and_tracing.py`

**Interfaces:**
- Consumes: `resolve_openai_model`, `is_reasoning_first_model`, `is_dual_mode_model` in `config.py`; `LangfuseOtelSpanAttributes` in `ai_tracing_service.py`.
- Produces: Sanitized parameters from `get_openai_dispatch_params` ensuring `gpt-6-luna` never receives `temperature: 0.3`; OpenTelemetry root attributes `A.TRACE_NAME` and `A.AS_ROOT` in `LangfuseTraceSpan`.

- [ ] **Step 1: Write failing test in `apps/api/tests/unit/test_parameter_sanitization_and_tracing.py`**

```python
from unittest.mock import MagicMock
from api.core.config import get_openai_dispatch_params
from api.services.ai_tracing_service import LangfuseTraceSpan


def test_get_openai_dispatch_params_sanitizes_flagship_and_dual_mode():
    # gpt-6-luna with light effort must map to low, not temperature
    params_light = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="light")
    assert params_light == {"reasoning_effort": "low"}
    assert "temperature" not in params_light

    # gpt-6-luna with off/none must not receive temperature 0.3
    params_off = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="off")
    assert params_off.get("temperature") != 0.3

    # gpt-6-astra must never have temperature
    params_astra = get_openai_dispatch_params("gpt-6-astra", reasoning_effort=None)
    assert "reasoning_effort" in params_astra
    assert "temperature" not in params_astra


def test_langfuse_trace_span_sets_trace_name_and_as_root():
    mock_client = MagicMock()
    mock_raw_span = MagicMock()
    mock_otel_span = MagicMock()
    mock_otel_span.is_recording.return_value = True
    mock_raw_span._otel_span = mock_otel_span
    mock_client.start_as_current_observation.return_value.__enter__.return_value = mock_raw_span

    span = LangfuseTraceSpan(
        client=mock_client,
        name="socratic_turn",
        as_type="chain",
        session_id="session-123",
        user_id="user-456",
    )
    with span:
        pass

    # Verify OpenTelemetry attributes were set for trace name and root
    set_calls = {call.args[0]: call.args[1] for call in mock_otel_span.set_attribute.call_args_list}
    assert "langfuse.trace.name" in set_calls or any("trace.name" in str(k) for k in set_calls)
    assert any("root" in str(k) and v is True for k, v in set_calls.items())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_parameter_sanitization_and_tracing.py -v`
Expected: FAIL due to `params_light == {'temperature': 0.3}` and missing trace name attribute calls.

- [ ] **Step 3: Implement parameter sanitization and Langfuse attribution**

In `apps/api/src/api/core/config.py`:
- Map `"light"` in `effort_raw` to `"low"`.
- In `is_dual_mode_model(m)`: when `effort_norm in ("low", "medium", "high")`, return `{"reasoning_effort": effort_norm}`. When disabled or off, omit `temperature` or return `{"temperature": 1.0}` (never `0.3`).

In `apps/api/src/api/services/ai_tracing_service.py` (`LangfuseTraceSpan.__enter__`):
- Import `LangfuseOtelSpanAttributes as A`.
- Set `otel_span.set_attribute(A.TRACE_NAME, self.name)`.
- If `self.as_type == "chain"` or `(self.context and self.context.get("is_root"))`, set `otel_span.set_attribute(A.AS_ROOT, True)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_parameter_sanitization_and_tracing.py -v`
Expected: PASS with 2 passed tests.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/core/config.py apps/api/src/api/services/ai_tracing_service.py apps/api/tests/unit/test_parameter_sanitization_and_tracing.py
git commit -m "fix(api): sanitize flagship model parameters and attribute root langfuse trace"
```

---

### Task 2: Build `SocraticAgent` Module & Scholarly Tools

**Files:**
- Create: `apps/api/src/api/agents/socratic_agent.py`
- Test: `apps/api/tests/unit/test_socratic_agent.py`

**Interfaces:**
- Consumes: `AsyncOpenAI`, `get_openai_dispatch_params`, `ai_tracing_service.start_observation`, document retrieval functions from `hybrid_search_service` or chunk queries.
- Produces: `SCHOLARLY_TOOLS` schema, `SocraticAgent` class with method `async def execute_turn(self, ...)` yielding SSE event dicts (`type="reasoning" | "citations" | "token" | "done" | "error"`).

- [ ] **Step 1: Write failing test in `apps/api/tests/unit/test_socratic_agent.py`**

```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from api.agents.socratic_agent import SocraticAgent, SCHOLARLY_TOOLS


def test_scholarly_tools_schema_definition():
    tool_names = [t["function"]["name"] for t in SCHOLARLY_TOOLS]
    assert "retrieve_paper_evidence" in tool_names
    assert "get_paper_structure" in tool_names


@pytest.mark.asyncio
async def test_socratic_agent_executes_tool_and_yields_citations_and_tokens():
    mock_openai = MagicMock()
    # Mock first response: tool call to retrieve_paper_evidence
    mock_tool_call = MagicMock()
    mock_tool_call.id = "call_abc123"
    mock_tool_call.function.name = "retrieve_paper_evidence"
    mock_tool_call.function.arguments = '{"query": "mục tiêu và phương pháp chính"}'

    # First turn: model decides to call tool
    first_chunk = MagicMock()
    first_chunk.choices = [
        MagicMock(delta=MagicMock(tool_calls=[mock_tool_call], content=None))
    ]

    # Second turn: model answers with citation marker [Cite:1]
    second_chunk = MagicMock()
    second_chunk.choices = [
        MagicMock(delta=MagicMock(tool_calls=None, content="Mục tiêu của nghiên cứu là... [Cite:1]"))
    ]

    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([first_chunk])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([second_chunk])))(),
        ]
    )

    retrieval_func = AsyncMock(return_value=[
        {
            "content": "Ragas framework evaluates RAG pipelines.",
            "document_id": "doc-1",
            "page_number": 1,
            "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 1]],
            "title": "Ragas: Automated Evaluation",
        }
    ])

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieval_func)
    events = []
    async for event in agent.execute_turn(
        user_query="Hãy tóm tắt bài báo này",
        session_id="sess-1",
        model="gpt-6-luna",
        reasoning_effort="low",
    ):
        events.append(event)

    event_types = [e["type"] for e in events]
    assert "reasoning" in event_types
    assert "citations" in event_types
    assert "token" in event_types
    # Verify citations have bounding box coordinates
    cit_event = next(e for e in events if e["type"] == "citations")
    assert cit_event["citations"][0]["bounding_boxes"] == [[0.1, 0.1, 0.9, 0.3, 1]]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -v`
Expected: FAIL with "ModuleNotFoundError: No module named 'api.agents.socratic_agent'".

- [ ] **Step 3: Implement `SocraticAgent` in `apps/api/src/api/agents/socratic_agent.py`**

- Define `SCHOLARLY_TOOLS` with `retrieve_paper_evidence` and `get_paper_structure`.
- Implement system prompt ensuring the model acts as an authoritative, objective scholarly assistant answering in natural Vietnamese and citing sources with sequential `[Cite:N]` tags.
- Implement the tool-calling loop:
  1. Emit progress reasoning (`event: reasoning`).
  2. Call OpenAI with tools and sanitized parameters.
  3. If tool calls received: execute `retrieve_paper_evidence` or `get_paper_structure`, populate citation registry with sequential IDs (`cit_1`, `cit_2`), emit `event: citations` containing coordinates, feed tool output back to conversation history, and call OpenAI for final synthesis.
  4. Stream synthesized tokens via `event: token`.
  5. In case of retrieval with no results, instruct the model to produce a courteous academic synthesis or refusal, never dumping raw chunk templates.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/agents/socratic_agent.py apps/api/tests/unit/test_socratic_agent.py
git commit -m "feat(api): create SocraticAgent with OpenAI tool-calling loop and scholarly tools"
```

---

### Task 3: Integrate `SessionChatService` with `SocraticAgent` & Delete Raw Fallback Dump

**Files:**
- Modify: `apps/api/src/api/services/session_chat_service.py:3170-3350`
- Test: `apps/api/tests/unit/test_session_chat_socratic_delegation.py`
- Verify: `tests/unit/api/test_model_connection.py`

**Interfaces:**
- Consumes: `SocraticAgent` from `api.agents.socratic_agent`.
- Produces: Clean SSE generator in `SessionChatService.stream_chat` delegating to `SocraticAgent.execute_turn`, managing DB turn persistence (`SessionTurnModel`), RFC 8895 reconnection cache, and token metrics.

- [ ] **Step 1: Write failing test in `apps/api/tests/unit/test_session_chat_socratic_delegation.py`**

```python
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from api.schemas.session_chat import SessionChatMessageRequest


@pytest.mark.asyncio
async def test_session_chat_service_delegates_to_socratic_agent_without_raw_chunk_dump():
    # Verify that stream_chat yields clean agent events and never produces raw chunk fallback headers
    mock_db = MagicMock()
    service = SessionChatService(db=mock_db)

    with patch.object(service, "_resolve_active_model_and_client") as mock_resolve:
        mock_client = MagicMock()
        mock_resolve.return_value = ("gpt-6-luna", mock_client)
        with patch("api.agents.socratic_agent.SocraticAgent.execute_turn") as mock_agent_turn:
            async def fake_events(*args, **kwargs):
                yield {"type": "reasoning", "content": "Đang phân tích câu hỏi..."}
                yield {"type": "token", "content": "Bài báo đề xuất khung đánh giá Ragas."}

            mock_agent_turn.side_effect = fake_events

            req = SessionChatMessageRequest(content="Hãy tóm tắt bài báo này")
            events = []
            async for sse_raw in service.stream_chat(
                session_id=uuid4(),
                user_id=uuid4(),
                request=req,
                is_disconnected=AsyncMock(return_value=False),
            ):
                events.append(sse_raw)

            # Must not contain raw dump header
            raw_text = "".join(events)
            assert "Dựa trên đối chiếu" not in raw_text
            assert "tổng hợp trực tiếp từ các phân đoạn nguồn" not in raw_text
            assert "Bài báo đề xuất khung đánh giá Ragas." in raw_text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_session_chat_socratic_delegation.py -v`
Expected: FAIL due to missing integration with `SocraticAgent`.

- [ ] **Step 3: Refactor `SessionChatService.stream_chat`**

- In `apps/api/src/api/services/session_chat_service.py`:
  - Instantiate `SocraticAgent` with the active OpenAI client and session retrieval functions.
  - Delete `_generate_answer_by_intent` raw snippet dump logic (lines 3172-3204).
  - Stream events from `agent.execute_turn(...)` directly into standard SSE events (`event: reasoning`, `event: citations`, `event: token`, `event: done`).
  - Keep `SessionTurnModel` database persistence and RFC 8895 reconnection cache.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_session_chat_socratic_delegation.py tests/unit/api/test_model_connection.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/session_chat_service.py apps/api/tests/unit/test_session_chat_socratic_delegation.py
git commit -m "refactor(api): delegate session chat stream to SocraticAgent and delete raw chunk dump"
```

---

### Task 4: Modernize Reasoning Trace UI (ChatGPT / Claude Style Thought Monologue)

**Files:**
- Modify: `apps/web/src/features/dashboard/components/SocraticThinkingBlock.tsx`
- Modify: `apps/web/src/features/reader/components/ReasoningThinkingAccordion.tsx`
- Test: `apps/web/src/features/dashboard/__tests__/SocraticThinkingBlock.test.tsx`
- Test: `apps/web/src/features/reader/__tests__/ReasoningThinkingAccordion.test.tsx`

**Interfaces:**
- Consumes: `ChatMessage` in `SocraticThinkingBlock`, `thoughtContent` and `isStreaming` in `ReasoningThinkingAccordion`.
- Produces: Collapsible thought monologue accordion with soft left accent border (`border-l-2 border-stone-200 dark:border-stone-800`), clean typography, live stopwatch timer, and no rigid rectangular `[Bước N]` badge boxes.

- [ ] **Step 1: Write failing test in `apps/web/src/features/dashboard/__tests__/SocraticThinkingBlock.test.tsx`**

```tsx
it("renders thought monologue with clean left border and no rigid debug border boxes", () => {
  const message: ChatMessage = {
    id: "msg-thought-1",
    role: "assistant",
    content: "Final answer",
    thought: "[Bước 1 — Phân tích]: Xác định yêu cầu.\n[Bước 2 — Tra cứu]: Đã trích xuất tài liệu.",
    is_streaming: false,
    thought_duration_seconds: 4,
  };
  const { container } = render(<SocraticThinkingBlock message={message} />);
  
  // Click to expand
  fireEvent.click(screen.getByText(/thought for 4s/i));

  // Verify text is present in clean typography
  expect(screen.getByText(/Xác định yêu cầu/i)).toBeInTheDocument();
  // Verify no rigid border class 'border-[#e5dfd4]/60' or debug box wrappers
  expect(container.querySelectorAll(".border-\\[\\#e5dfd4\\]\\/60").length).toBe(0);
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test -- SocraticThinkingBlock.test.tsx`
Expected: FAIL because current implementation renders `.border-[#e5dfd4]/60` badge boxes.

- [ ] **Step 3: Refactor `SocraticThinkingBlock.tsx` and `ReasoningThinkingAccordion.tsx`**

- In `SocraticThinkingBlock.tsx`:
  - Render a clean header button: `Thought for {seconds}s` with a smooth rotating `ChevronDown` and subtle icon.
  - In expanded view: Render thought text as a flowing monologue wrapped in a container with `border-l-2 border-stone-200 dark:border-stone-800 pl-3.5 my-2 text-xs text-zinc-600 dark:text-zinc-400 font-sans leading-relaxed`.
  - Strip rigid `[Bước N]` badge boxes and convert step lines into clean paragraph prose or subtle bullet points.
- Align `ReasoningThinkingAccordion.tsx` to match the same clean aesthetic.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test -- SocraticThinkingBlock.test.tsx ReasoningThinkingAccordion.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/dashboard/components/SocraticThinkingBlock.tsx apps/web/src/features/reader/components/ReasoningThinkingAccordion.tsx apps/web/src/features/dashboard/__tests__/SocraticThinkingBlock.test.tsx
git commit -m "feat(web): modernize reasoning trace into clean ChatGPT/Claude style thought monologue"
```

---

### Task 5: Fix Model Selector Popover Clipping & Tooltip Collisions

**Files:**
- Modify: `apps/web/src/features/dashboard/components/DashboardChatInputBox.tsx:300-350`
- Modify: `apps/web/src/features/dashboard/components/DashboardWorkspace.tsx:1325-1335`
- Modify: `apps/web/src/features/dashboard/components/DashboardChatStreamView.tsx:250-265`
- Modify: `apps/web/src/components/shared/ModelSelectorPopover.tsx:165-180`
- Test: `apps/web/src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx`
- Test: `apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx`

**Interfaces:**
- Consumes: `useDashboardStore`, `FLAGSHIP_MODELS`.
- Produces: Full unclipped visibility of `ModelSelectorPopover` when opened, with zero conflicting native browser tooltips (`title` attributes).

- [ ] **Step 1: Write failing test in `apps/web/src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx`**

```tsx
it("does not render conflicting native browser title attributes on model and reasoning buttons", () => {
  render(
    <DashboardChatInputBox
      inputText=""
      onChangeText={vi.fn()}
      onSend={vi.fn()}
      isGenerating={false}
    />
  );
  const modelBtn = screen.getByTestId("model-selector-btn");
  expect(modelBtn).not.toHaveAttribute("title");

  const reasoningBtn = screen.getByTestId("toggle-reasoning-btn");
  expect(reasoningBtn).not.toHaveAttribute("title");
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test -- DashboardChatInputBox.test.tsx`
Expected: FAIL because buttons have `title="..."` attributes.

- [ ] **Step 3: Fix popover clipping and remove native title tooltips**

- In `DashboardChatInputBox.tsx`:
  - Remove `title` attributes on `model-selector-btn` and `toggle-reasoning-btn` (relying exclusively on `aria-label` for accessibility).
- In `DashboardWorkspace.tsx` and `DashboardChatStreamView.tsx`:
  - Change `overflow-x-hidden` on `chat-composer-container` to `overflow-visible` so that absolutely positioned popovers extending upward are not clipped by the container boundary.
- In `ModelSelectorPopover.tsx`:
  - Set `max-h-[min(480px,calc(100vh-140px))] overflow-y-auto scrollbar-thin` and `z-50` to guarantee all 4 models are visible and scrollable if vertical space is constrained.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test -- DashboardChatInputBox.test.tsx ModelSelectorPopover.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/dashboard/components/DashboardChatInputBox.tsx apps/web/src/features/dashboard/components/DashboardWorkspace.tsx apps/web/src/features/dashboard/components/DashboardChatStreamView.tsx apps/web/src/components/shared/ModelSelectorPopover.tsx apps/web/src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx
git commit -m "fix(web): prevent popover clipping and remove native title tooltip collisions"
```

---

### Task 6: Deprecation Cleanup, Full 4-Gate Verification & Live End-to-End Test

**Files:**
- Delete / Clean: Obsolete or dead fallback mock files in `docs/` and outdated unit tests.
- Verify: Full test suites and production build.

- [ ] **Step 1: Clean up obsolete files**

Check `apps/api/src/api/agents/`, `docs/`, and tests for obsolete/orphaned artifacts and remove or update them.

- [ ] **Step 2: Gate 1 — Ruff linter & formatting**

Run: `uv run ruff check . && uv run ruff format --check .`
Expected: All checks pass, 0 errors.

- [ ] **Step 3: Gate 2 — Pytest backend suite**

Run: `uv run pytest -q`
Expected: 535+ tests passed with exit code 0.

- [ ] **Step 4: Gate 3 — Vitest frontend suite**

Run: `npm --prefix apps/web run test`
Expected: 284+ tests passed with exit code 0.

- [ ] **Step 5: Gate 4 — Production Vite build**

Run: `npm --prefix apps/web run build`
Expected: Build succeeds with 0 TypeScript/asset errors.

- [ ] **Step 6: Live End-to-End Test & Langfuse Trace Verification**

- Send a live chat query to session `1b60d965-ff0f-4b82-b184-59e23672a47d`:
  `"Hãy tóm tắt ngắn gọn và toàn diện nội dung bài báo này (mục tiêu, phương pháp chính và kết luận)."`
- Verify that:
  1. The response is a fluent academic synthesis in Vietnamese with citation markers.
  2. No raw chunk dumping (`Dựa trên đối chiếu 1 bài báo... Tại Trang 1 [Cite:1]: ...`) appears.
  3. The Langfuse Cloud trace name is populated (not empty).
- Commit:

```bash
git add -A
git commit -m "chore: complete tool-calling agent refactoring, UI modernization and verification gates"
```
