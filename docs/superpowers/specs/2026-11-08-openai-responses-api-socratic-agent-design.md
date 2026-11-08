# Design Spec: OpenAI Responses API Migration for Socratic Research Agent

> **Status:** Draft for Review  
> **Target Date:** 2026-11-08  
> **Author:** Antigravity  
> **Scope:** `apps/api/src/api/agents/socratic_agent.py`, `apps/api/src/api/services/session_chat_service.py`, `apps/api/tests/`

---

## 1. Intent & Context

VeriScholar is an end-to-end AI research assistant designed for scholars and graduate students. Its signature capability is the **interactive PDF canvas highlight**: when a user asks a question about an academic paper, the assistant autonomously retrieves evidence, answers fluently in Vietnamese, and links every claim to a precise citation `[Cite:N]` with bounding box coordinates (`[ymin, xmin, ymax, xmax, page]`) allowing the reader to click and immediately zoom to the exact source sentence on the original PDF.

### Problem Statement
In OpenAI's legacy `/v1/chat/completions` endpoint, function tool calling with active `reasoning_effort` is rejected with `HTTP 400: Function tools with reasoning_effort are not supported for gpt-6.1-terra in /v1/chat/completions. To use function tools, use /v1/responses or set reasoning_effort to 'none'`. As documented in the official OpenAI Guides (`https://developers.openai.com/api/docs/guides/function-calling?api-mode=responses`), OpenAI's flagship frontier models (GPT-6 Astra, GPT-6.1 Sol, GPT-6.1 Terra, GPT-6 Luna) require the **Responses API** (`/v1/responses`) to support simultaneous reasoning and tool calling.

---

## 2. Goals & Anti-Goals

### Goals
1. **Full Responses API Native Integration:** Upgrade `SocraticAgent` to interface with `client.responses.create` whenever available on the OpenAI client, natively supporting frontier reasoning (`effort: low|medium|high`) combined with scholarly tool calling (`retrieve_paper_evidence`, `get_paper_structure`).
2. **Deterministic Bounding Box Preservation:** Guarantee 100% fidelity of PDF bounding box coordinates (`[ymin, xmin, ymax, xmax, page]`) for every retrieved evidence chunk, emitted immediately via SSE `event: citations`.
3. **Radical Minimalism & Zero Verbatim Dumps:** Synthesize natural, fluent academic Vietnamese with contextual grounding and citations `[Cite:N]`. Eliminate all unparsed raw English chunk dumping and deprecated prefix strings.
4. **Seamless Backward Compatibility & Fallback:** If the client lacks `client.responses` (e.g. legacy mocks or test environments), gracefully fall back to `client.chat.completions.create` with `reasoning_effort="none"` when tools are active.

### Anti-Goals
1. **No External Cloud Vector Migration:** Do not outsource PDF chunking and vector storage to OpenAI-managed File Search, as that would break local PDF coordinate tracking and compromise data sovereignty.
2. **No Breaking Changes to Client SSE Contract:** The frontend SSE events (`event: reasoning`, `event: citations`, `event: token`, `event: done`, `event: error`) must remain completely unchanged.

---

## 3. Approaches Considered

### Approach 1: Full Cloud Migration to OpenAI Agents API & File Search
* **Description:** Upload PDFs to OpenAI Vector Stores, using `client.beta.agents.sessions.create` and built-in `file_search`.
* **Trade-offs:** Outsources session management to OpenAI, but **fails the core product requirement**: OpenAI File Search does not emit page bounding boxes (`[ymin, xmin, ymax, xmax]`), completely disabling VeriScholar's PDF canvas highlight navigation.
* **Verdict:** Rejected.

### Approach 2 (Selected): OpenAI Responses API with Custom Scholarly Function Calling
* **Description:** Upgrade `SocraticAgent` to use `client.responses.create`. Define flat tool schemas for `retrieve_paper_evidence` and `get_paper_structure`. Translate `response.output_item.added`, `response.function_call_arguments.delta`, `response.output_text.delta`, and `response.reasoning_text.delta` into VeriScholar SSE events.
* **Trade-offs:** Modern 2026 production standard, supports active reasoning with tools without HTTP 400 errors, preserves 100% of local PostgreSQL/pgvector Hybrid RAG bounding box coordinates.
* **Verdict:** Selected.

### Approach 3: Two-Pass Pipeline on Chat Completions
* **Description:** Execute turn 1 with reasoning and no tools to analyze query $\rightarrow$ backend executes local RAG $\rightarrow$ execute turn 2 with text-only synthesis.
* **Trade-offs:** Doubles latency (TTFB) and token costs; removes autonomous multi-step tool decision making.
* **Verdict:** Rejected.

---

## 4. Architectural & Implementation Specifications

### 4.1 Schema Normalization for Responses API vs Chat Completions
The Responses API expects flat tool definitions:
```python
RESPONSES_SCHOLARLY_TOOLS = [
    {
        "type": "function",
        "name": "retrieve_paper_evidence",
        "description": (
            "Truy xuất các đoạn trích dẫn chứng học thuật liên quan từ bài báo trong phiên "
            "nghiên cứu kèm tọa độ bounding box trên PDF."
        ),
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
    {
        "type": "function",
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
]
```

### 4.2 Stream Resolution & Event Translation Matrix
`SocraticAgent.execute_turn` maps streaming events from `client.responses.create`:

| Responses API Event / Item | Socratic Agent Action | VeriScholar SSE Event |
| :--- | :--- | :--- |
| `item.type == "reasoning"` / `response.reasoning_text.delta` | Stream internal chain of thought | `event: reasoning` (`{"thought": delta}`) |
| `item.type == "function_call"` | Accumulate `call_id`, `name`, `arguments` | Internal accumulator |
| Function execution (`retrieve_paper_evidence`) | Query Hybrid RAG, extract citations with bboxes | `event: citations` (`{"citations": [...]}`) |
| Function output submission | Use `previous_response_id=res.id` (or full item replay) | Trigger next synthesis turn |
| `item.type == "message"` / `response.output_text.delta` | Stream synthesized text tokens | `event: token` (`{"token": delta}`) |
| `response.completed` | Extract token usage | `event: done` (`{"usage": {...}}`) |

### 4.3 Autonomous Tool-Loop Control & State Management
1. **Loop Limit:** `max_tool_iterations = 3`.
2. **State Management in Responses API:**
   - Primary: Utilize `previous_response_id = response.id` with `input = [{"type": "function_call_output", "call_id": tc_id, "output": tool_content}]`. This natively preserves reasoning context and model thoughts across iterations with minimum payload overhead.
   - Secondary / Stateless Fallback: If `previous_response_id` is unavailable, preserve all prior items from `response.output` (including reasoning items and message commentary) to prevent frontier model context collapse.
3. **Forced Synthesis on Final Iteration:** If `_iteration == max_tool_iterations - 1`, tools are omitted or `tool_choice="none"` to guarantee that the model produces the final synthesized response rather than getting stuck in a tool loop.
4. **Direct Synthesis Fallback:** If all iterations conclude with citations gathered but `full_synthesized_content` is empty, an immediate single-pass completion is executed to stream the final answer.

### 4.4 Client Instantiation & Dynamic 404 Fallback
1. **Official SDK Client:** In `SessionChatService._resolve_active_model_and_client()`, instantiate official `openai.AsyncOpenAI(api_key=api_key, base_url=base_url)` directly rather than using a custom `httpx` wrapper.
2. **Dynamic 404 Resiliency:** If `client.responses.create` is invoked against a custom proxy or BYOK base URL that does not implement `/v1/responses` (raising `openai.NotFoundError` / HTTP 404), dynamically catch the error and fall back cleanly to `client.chat.completions.create` with `reasoning_effort="none"`.

---

## 5. Verification & Testing Strategy

1. **Unit Tests (`test_socratic_agent.py`):**
   - Test tool calling loop with `responses.create` stream mocks.
   - Test parameter dispatch: `instructions`, `input`, `tools`, `reasoning`.
   - Test graceful fallback to `chat.completions.create` when `responses` is unavailable.
   - Test citation bounding box preservation.
2. **Integration Tests (`test_session_chat_socratic_delegation.py`):**
   - Verify SSE stream events: `reasoning` $\rightarrow$ `citations` $\rightarrow$ `token` $\rightarrow$ `done`.
   - Verify absence of raw unparsed chunk dumps (`Theo ghi nhận tại Trang`, `Dựa trên đối chiếu`).
3. **The 4 Verification Gates:**
   - Gate 1: `uv run ruff check . && uv run ruff format --check .` (0 errors)
   - Gate 2: `uv run pytest` (550+ tests passing)
   - Gate 3: `npm --prefix apps/web run test` (292 tests passing)
   - Gate 4: `npm --prefix apps/web run build` (production build successful)
4. **VPS In-Plan Sync Protocol:**
   - `bash scripts/deploy_to_vps.sh --fast` executed after each commit.
