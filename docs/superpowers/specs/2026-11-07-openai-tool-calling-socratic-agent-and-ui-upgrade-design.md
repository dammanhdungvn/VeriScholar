# OpenAI Tool-Calling Socratic Agent & UI Modernization Design Document

**Date:** 2026-11-07  
**Status:** DRAFT (Under Builder Check)  
**Author:** Antigravity AI & Dung Dam  
**Scope:** Full-stack Architecture (Backend Agent Core, Distributed Tracing, Frontend UI)

---

## 1. Intent & Problem Statement

The user reported four critical, recurring issues impacting the core research reading experience (`/reading/:sessionId`):
1. **Unusable AI Responses (Raw Chunk Dumping):** When asking for a comprehensive paper summary (e.g. *"Hãy tóm tắt ngắn gọn và toàn diện nội dung bài báo này (mục tiêu, phương pháp chính và kết luận)"* on the paper *"Ragas: Automated Evaluation of Retrieval Augmented Generation"*), the assistant returns an unreadable dump of verbatim text chunks categorized by page and citation bullets (`Dựa trên đối chiếu 1 bài báo... Tại Trang 1 [Cite:1]: ...`) instead of synthesizing an academic overview.
2. **Obsolete "Reasoning Trace" UI:** The current reasoning trace renders rigid, rectangular boxes with borders and brackets (`[Bước 1 — ...]`, `[Bước 2 — ...]`), looking like a low-level debug console rather than the clean, elegant thought monologue of ChatGPT, Claude, and DeepSeek.
3. **Broken Model Selector & Reasoning Controls:** The model selector dropdown (`ModelSelectorPopover`) is clipped by container overflow in the chat box, native HTML `title` tooltips collide awkwardly with UI icons, and reasoning effort controls fail to synchronize reliably across models.
4. **Missing Langfuse Trace Association:** Chat turns initiated in the reader view appear in Langfuse Cloud with an empty **Trace Name** column, failing to establish root-to-child hierarchy or link cleanly to the session.

### Root Cause Analysis
- **The "Dump Raw Chunks" Fallback Trap:** Log investigation revealed OpenAI returned `HTTP 400: Unsupported value: 'temperature' does not support 0.3 with this model. Only the default (1) value is supported.` because `get_openai_dispatch_params` was passing `temperature: 0.3` to reasoning/flagship models (`gpt-6-luna`, `gpt-6-astra`, `gpt-6.1-terra`, `gpt-6.1-sol`). When OpenAI rejected the call, the streaming loop aborted, leaving `answer_parts` empty. This silently triggered a 1,000-line legacy fallback method `_generate_answer_by_intent` in `session_chat_service.py` that concatenates raw text chunks into bullet points.
- **Monolithic Spaghetti Architecture:** `session_chat_service.py` currently spans **4,630 lines** of imperative Python code trying to micromanage intent detection, heuristic formula parsing, CRAG evaluation, and prompt generation manually.
- **Omission of OpenTelemetry Trace Name:** In `ai_tracing_service.py`, `start_as_current_observation` never set `otel_span.set_attribute(A.TRACE_NAME, self.name)` or `A.AS_ROOT`, leaving Langfuse Cloud unable to label the trace or connect child spans.
- **Parent Container Overflow:** `ModelSelectorPopover` used `bottom-full` relative positioning inside a footer container with constrained overflow and lower z-index, causing clipping.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Architect an Independent OpenAI Tool-Calling Agent (`SocraticAgent`):** Extract the chat engine into [`apps/api/src/api/agents/socratic_agent.py`](file:///home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/api/src/api/agents/socratic_agent.py) conforming to OpenAI's official Tool Calling standard (`tools=[{"type": "function", ...}]`).
- **Provide 2 First-Class Scholarly Tools:**
  1. `retrieve_paper_evidence(query: str, target_section: str | None = None)`: Queries the internal Hybrid RAG engine (pgvector + BM25 + FlashRank Reranker) and returns clean passage text with exact **Bounding Boxes (`[ymin, xmin, ymax, xmax, page]`)**, page numbers, and document metadata.
  2. `get_paper_structure(document_id: str | None = None)`: Returns paper title, authors, year, abstract, and section table of contents.
- **Model-Aware Parameter Sanitization:** Ensure `get_openai_dispatch_params` omits `temperature` (or passes default `1.0`) and passes normalized `reasoning_effort` (`low`, `medium`, `high`) for all flagship models.
- **Delete Monolithic Fallbacks:** Remove the fragile text-dumping templates from `_generate_answer_by_intent` so the agent always produces natural, high-fidelity academic synthesis.
- **Redesign Reasoning Trace UI:** Upgrade `SocraticThinkingBlock.tsx` and `ReasoningThinkingAccordion.tsx` into a flowing, minimalist thought accordion (soft left accent border, natural typography, smooth chevron, live elapsed timer) identical to ChatGPT and Claude.
- **Fix Model Popover & Tooltip Collisions:** Position `ModelSelectorPopover` with high z-index (`z-50`), remove conflicting browser native `title` tooltips, and sync reasoning effort with model capabilities.
- **Ensure Complete Langfuse Trace Attribution:** Set `A.TRACE_NAME` and `A.AS_ROOT` on root traces so every turn appears with its named trace and nested tool spans in Langfuse Cloud.

### Non-Goals
- Replacing internal pgvector/PostgreSQL with OpenAI hosted `file_search` (which would strip PDF bounding box coordinates and violate lab data retention policies).
- Altering the LaTeX coauthor agent (`latex_agent.py`) or discovery search ranking algorithms.
- Changing the database schema or modifying active session persistence contracts.

### Anti-Goals
- Never lose Bounding Box IoU coordinates or PDF page numbers needed by the dual-pane reader.
- Never hardcode personal machine paths (`/home/dammanhdungvn/...`).
- Never silently catch API failures and dump raw text chunks.

---

## 3. Approaches Considered & Trade-Offs

### Approach 1 (Selected): Independent OpenAI Tool-Calling Agent (`SocraticAgent`)
- **Description:** Encapsulate the AI agent logic into a dedicated class using OpenAI standard function calling. The model acts as an autonomous agent that invokes internal retrieval tools and synthesizes fluent responses.
- **Pros:** 
  - Resolves the root cause of bad responses; eliminates 1,000+ lines of brittle imperative fallback code.
  - Keeps 100% of VeriScholar's bounding box coordinates and local database control.
  - Seamlessly integrates with Langfuse tool-level observation tracking.
- **Cons:** Requires updating chat unit tests to test tool-calling flows rather than legacy regex intent branches.

### Approach 2 (Rejected): Monolithic In-Place Patching of `session_chat_service.py`
- **Description:** Keep the 4,630-line service file and patch the HTTP call with tools.
- **Pros:** Fewer new files created.
- **Cons:** Retains massive technical debt; imperative regexes and fallbacks remain fragile and prone to future regressions.

### Approach 3 (Rejected): 100% Hosted OpenAI Agents API (`file_search` & Hosted Threads)
- **Description:** Migrate all documents and state to OpenAI's hosted Assistant/Agent threads.
- **Pros:** Zero retrieval code in backend.
- **Cons:** **Dealbreaker.** OpenAI `file_search` does not return PDF bounding box coordinates, completely breaking VeriScholar's core split-screen interactive reading experience.

---

## 4. Technical Architecture & Component Specification

```
                                      [User Query via Web Client]
                                                  │
                                                  ▼
                                      [FastAPI SSE Endpoint]
                                                  │
                                                  ▼
                                      [SessionChatService]
                         (DB Sessions, Turns Persistence, RFC 8895 SSE)
                                                  │
                                                  ▼
                                        [SocraticAgent]
                           (OpenAI Tool-Calling Runtime Loop)
                                                  │
                                  ┌───────────────┴───────────────┐
                                  │ (OpenAI Chat API with Tools)  │
                                  ▼                               ▼
                 Tool Call: retrieve_paper_evidence       Tool Call: get_paper_structure
                                  │                               │
                                  ▼                               ▼
                     [Hybrid RAG Engine]             [Document Section Hierarchy]
                 (pgvector + BM25 + FlashRank)            (Metadata & Chunks)
                                  │                               │
                                  └───────────────┬───────────────┘
                                                  ▼
                                    [Context & Bounding Boxes]
                                                  │
                                                  ▼
                                       [Final Fluent Synthesis]
                                                  │
                                                  ▼
                                   [SSE Stream: reasoning, citations, tokens]
```

### 4.1 Backend Architecture: Delegation & Tool-Calling Runtime
1. **Delegation Boundary (`SessionChatService` $\rightarrow$ `SocraticAgent`):**
   - `SessionChatService` maintains its existing role as the outer HTTP/SSE coordinator: managing database transactions, `SessionTurnModel` persistence, token accounting, RFC 8895 reconnection cache, and disconnect guards (`request.is_disconnected`).
   - `SocraticAgent` ([`apps/api/src/api/agents/socratic_agent.py`](file:///home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/api/src/api/agents/socratic_agent.py)) is a clean, testable agent runner responsible for:
     * Building OpenAI tool declarations (`retrieve_paper_evidence`, `get_paper_structure`).
     * Executing dynamic tool calls against the session's documents.
     * Managing an incremental citation registry and yielding structured agent events.
2. **Scholarly Tool Definitions (OpenAI JSON Schema):**
   ```python
   SCHOLARLY_TOOLS = [
       {
           "type": "function",
           "function": {
               "name": "retrieve_paper_evidence",
               "description": "Truy xuất các đoạn trích dẫn chứng học thuật liên quan từ bài báo trong phiên nghiên cứu kèm tọa độ bounding box trên PDF.",
               "parameters": {
                   "type": "object",
                   "properties": {
                       "query": {
                           "type": "string",
                           "description": "Câu truy vấn ngữ nghĩa tập trung vào nội dung cần tìm kiếm.",
                       },
                       "target_section": {
                           "type": "string",
                           "description": "Phần bài báo cần tập trung (e.g., 'methodology', 'results', 'conclusion', 'introduction').",
                       },
                   },
                   "required": ["query"],
               },
           },
       },
       {
           "type": "function",
           "function": {
               "name": "get_paper_structure",
               "description": "Lấy tổng quan cấu trúc bài báo bao gồm tiêu đề, tác giả, năm, tóm tắt và danh mục các phần chính.",
               "parameters": {
                   "type": "object",
                   "properties": {
                       "document_id": {
                           "type": "string",
                           "description": "ID tài liệu cần lấy cấu trúc. Bỏ trống nếu muốn lấy toàn bộ tài liệu trong phiên.",
                       }
                   },
               },
           },
       },
   ]
   ```
3. **Citation Registry & SSE Synchronization:**
   - As soon as `retrieve_paper_evidence` finishes executing, the agent registers the extracted chunks into an incremental registry (`cit_1`, `cit_2`, etc.) and immediately emits `event: citations` containing full bounding box coordinates (`[ymin, xmin, ymax, xmax, page]`), document IDs, and snippets.
   - The tool output returned to the model labels snippets sequentially as `[Cite:1]`, `[Cite:2]`, ensuring the model's generated text aligns 100% with the frontend PDF reader's bounding box highlight system.
4. **Intermediate Tool Execution UX:**
   - While tools are executing (1.5–2.5s), the server emits subtle progress reasoning via `event: reasoning` (e.g., *"Đang đối chiếu tài liệu và trích xuất dẫn chứng..."*) along with SSE keepalives, driving the live stopwatch in `SocraticThinkingBlock` without freezing the screen or breaking proxy connections.
5. **Strict Error Handling & Clean Refusals:**
   - Upstream API failures (HTTP 429, 500, network timeout) immediately emit standard `event: error` (`{ "code": "...", "message": "..." }`) and abort cleanly.
   - Insufficient evidence / active abstention generates an in-character academic response in natural Vietnamese (e.g., *"Dựa trên bài báo trong phiên, tài liệu không cung cấp đủ căn cứ để kết luận về..."*) as normal tokens. The legacy `_generate_answer_by_intent` raw snippet dumping is deleted permanently.

### 4.2 Backend: Parameter Sanitization in `config.py`
- Update `get_openai_dispatch_params(model, reasoning_effort)`:
  - If `is_reasoning_first_model(model)` or `is_dual_mode_model(model)`:
    - Never include `"temperature": 0.3`.
    - If reasoning is active (`low`, `medium`, `high`, `xhigh`), pass `reasoning_effort` and omit `temperature`.
    - If reasoning is disabled or off, omit `temperature` or pass `1.0` (OpenAI standard default).

### 4.3 Backend: Langfuse Tracing Enhancement
- In `LangfuseTraceSpan.__enter__` ([`ai_tracing_service.py`](file:///home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/api/src/api/services/ai_tracing_service.py)):
  ```python
  if otel_span and hasattr(otel_span, "is_recording") and otel_span.is_recording():
      from langfuse import LangfuseOtelSpanAttributes as A
      otel_span.set_attribute(A.TRACE_NAME, self.name)
      if self.as_type == "chain" or (self.context and self.context.get("is_root")):
          otel_span.set_attribute(A.AS_ROOT, True)
  ```

### 4.4 Frontend: Reasoning Trace Redesign (`SocraticThinkingBlock.tsx`)
- **Visual Style:**
  - Header: Clickable button with subtle text `Thought for {seconds}s`, an animated sparkle/brain icon, and a smooth rotating chevron (`ChevronDown`).
  - Monologue Body: Soft left accent line (`border-l-2 border-stone-200 dark:border-stone-800 pl-3.5 my-2`), muted text color (`text-zinc-600 dark:text-zinc-400`), smooth line height (`leading-relaxed font-sans text-xs`).
  - Remove all rigid `[Bước N]` badge boxes, border wrappers, and raw debug labels.

### 4.5 Frontend: Model Selector & Popover Fixes
- In `DashboardChatInputBox.tsx`:
  - Remove browser native `title` attributes that trigger native tooltips overlapping the buttons.
  - Position `ModelSelectorPopover` with `z-50` and ensure parent container styles do not clip popover elements (`overflow-visible` on action bar).

---

## 5. Verification & Testing Strategy

1. **Gate 1 (Ruff Linter & Formatter):** `uv run ruff check . && uv run ruff format --check .` (100% clean).
2. **Gate 2 (Pytest Backend):**
   - New unit tests for `SocraticAgent`:
     * Test tool declaration schema.
     * Test tool execution for `retrieve_paper_evidence` with bounding box extraction.
     * Test parameter dispatch for `gpt-6-luna` ensuring no `temperature: 0.3` is emitted.
   - Total backend suite must pass (535+ tests green).
3. **Gate 3 (Vitest Frontend):**
   - Unit tests for upgraded `SocraticThinkingBlock`:
     * Verify collapsible accordion toggle.
     * Verify elegant typography and absence of rigid `[Bước N]` boxes.
   - Unit tests for `ModelSelectorPopover` ensuring no tooltip collision.
   - Total frontend suite must pass (284+ tests green).
4. **Gate 4 (Vite Production Build):** `npm --prefix apps/web run build` (Exit code 0).
5. **Live Verification:** Test the conversational query on *"Ragas"* in `/reading/:sessionId` to confirm the assistant synthesizes a comprehensive academic summary without raw chunk dumping.

---

## 6. What's Left to the Builder
- Detailed internal prompt engineering for the Socratic system prompt within `SocraticAgent`.
- Fine-tuning exact Tailwind transition durations for the accordion expansion.
- Deprecating uncalled legacy helper methods inside `session_chat_service.py` while ensuring backward compatibility for other modules.
