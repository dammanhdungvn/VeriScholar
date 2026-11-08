# OpenAI Responses API Socratic Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the VeriScholar Socratic Agent to natively use the official OpenAI Responses API (`client.responses.create`) with active reasoning and scholarly tool calling, preserving 100% of PDF Bounding Box coordinates and eliminating raw unparsed chunk dumping.

**Architecture:** Refactor `SocraticAgent.execute_turn` to detect and use `client.responses.create` with flat function schemas and `previous_response_id` state chaining; map streaming Responses API events to frontend SSE events (`reasoning`, `citations`, `token`, `done`); provide dynamic fallback to `chat.completions.create` on HTTP 404/proxy environments; instantiate official `openai.AsyncOpenAI` in `SessionChatService`.

**Tech Stack:** Python 3.12, FastAPI, `openai >= 1.50.0`, `pydantic v2`, Pytest, SSE (Server-Sent Events), PostgreSQL with `pgvector`.

**Spec:** [`docs/superpowers/specs/2026-11-08-openai-responses-api-socratic-agent-design.md`](../specs/2026-11-08-openai-responses-api-socratic-agent-design.md)

## Global Constraints

- Never break or alter the client SSE protocol (`event: reasoning`, `event: citations`, `event: token`, `event: done`, `event: error`).
- Preserve 100% of PDF bounding box coordinates (`[ymin, xmin, ymax, xmax, page]`) emitted via `event: citations`.
- Relative Markdown links only in `docs/`, `.agents/`, and `AGENTS.md`. Zero machine-specific absolute paths.
- All 4 Verification Gates (Ruff, Pytest, Vitest, Vite Build) must pass 100% with exit code 0.
- Execute `bash scripts/deploy_to_vps.sh --fast` after each task commit.

## Review Focus

1. **Responses API flat tool schema compliance:** Responses API requires flat tool definitions with top-level `name`, `parameters` (unlike Chat Completions which nests them under `function`).
2. **Reasoning + Function calling concurrency:** Responses API must cleanly handle simultaneous `reasoning={"effort": "low"|"medium"|"high"}` without raising HTTP 400.
3. **Multi-turn tool loop state retention:** Sequential tool calls must either link `previous_response_id` or preserve all output items (including reasoning items) to prevent model confusion.
4. **Dynamic 404 fallback resiliency:** Connecting to custom base URLs / proxies that do not implement `/v1/responses` must dynamically fall back to `chat.completions.create` without stream corruption.
5. **Zero raw unparsed text dump:** The assistant must synthesize fluent academic Vietnamese with `[Cite:N]` citations; never output raw database snippet blocks.

---

### Task 1: Flat Tool Schemas for Responses API

**Files:**
- Modify: `apps/api/src/api/agents/socratic_agent.py`
- Test: `apps/api/tests/unit/test_socratic_agent.py`

**Interfaces:**
- Produces: `RESPONSES_SCHOLARLY_TOOLS: list[dict[str, Any]]` flat schema for Responses API.
- Consumes: `SCHOLARLY_TOOLS` from `apps/api/src/api/agents/socratic_agent.py`.

- [ ] **Step 1: Write failing test for flat tool schema**

In `apps/api/tests/unit/test_socratic_agent.py`:
```python
def test_responses_scholarly_tools_flat_schema_definition():
    from api.agents.socratic_agent import RESPONSES_SCHOLARLY_TOOLS
    tool_names = [t["name"] for t in RESPONSES_SCHOLARLY_TOOLS]
    assert "retrieve_paper_evidence" in tool_names
    assert "get_paper_structure" in tool_names

    evidence_tool = next(t for t in RESPONSES_SCHOLARLY_TOOLS if t["name"] == "retrieve_paper_evidence")
    assert evidence_tool["type"] == "function"
    assert "function" not in evidence_tool  # Must be flat, not nested
    assert "parameters" in evidence_tool
    assert "query" in evidence_tool["parameters"]["required"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_responses_scholarly_tools_flat_schema_definition" -v`
Expected: FAIL with `ImportError: cannot import name 'RESPONSES_SCHOLARLY_TOOLS'`

- [ ] **Step 3: Implement `RESPONSES_SCHOLARLY_TOOLS` in `apps/api/src/api/agents/socratic_agent.py`**

Define `RESPONSES_SCHOLARLY_TOOLS` as flat tool definitions extracted from `SCHOLARLY_TOOLS` where `name`, `description`, and `parameters` are top-level properties under `type: "function"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_responses_scholarly_tools_flat_schema_definition" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/agents/socratic_agent.py apps/api/tests/unit/test_socratic_agent.py
git commit -m "feat(agent): add flat tool schemas for OpenAI Responses API"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 2: Native Responses API Streaming & Event Translation in SocraticAgent

**Files:**
- Modify: `apps/api/src/api/agents/socratic_agent.py`
- Test: `apps/api/tests/unit/test_socratic_agent.py`

**Interfaces:**
- Consumes: `client.responses.create`, `RESPONSES_SCHOLARLY_TOOLS`.
- Produces: `SocraticAgent.execute_turn` supporting `client.responses.create` with event translation (`reasoning`, `citations`, `token`, `done`).

- [ ] **Step 1: Write failing test for Responses API execution**

In `apps/api/tests/unit/test_socratic_agent.py`:
```python
@pytest.mark.asyncio
async def test_socratic_agent_executes_responses_api_with_native_reasoning_and_tools():
    mock_openai = MagicMock()
    # Mock responses.create
    mock_item_fc = MagicMock(type="function_call", call_id="resp_call_1", name="retrieve_paper_evidence")
    chunk_item_added = MagicMock(type="response.output_item.added", item=mock_item_fc)
    chunk_arg_delta = MagicMock(type="response.function_call_arguments.delta", delta='{"query": "mục tiêu"}')
    chunk_arg_done = MagicMock(type="response.function_call_arguments.done")
    chunk_item_done = MagicMock(type="response.output_item.done", item=mock_item_fc)

    chunk_token = MagicMock(type="response.output_text.delta", delta="Khung đánh giá Ragas [Cite:1]")
    chunk_completed = MagicMock(type="response.completed", response=MagicMock(usage={"total_tokens": 100}, id="resp_123"))

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_item_added, chunk_arg_delta, chunk_arg_done, chunk_item_done])))(),
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk_token, chunk_completed])))(),
        ]
    )

    retrieval_func = AsyncMock(
        return_value=[
            {
                "content": "Ragas framework evaluates RAG pipelines.",
                "document_id": "doc-1",
                "page_number": 1,
                "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 1]],
                "title": "Ragas: Automated Evaluation",
            }
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieval_func)
    events = []
    async for event in agent.execute_turn(
        user_query="Tóm tắt bài báo Ragas",
        session_id="sess-resp-1",
        model="gpt-6-luna",
        reasoning_effort="low",
    ):
        events.append(event)

    types = [e["type"] for e in events]
    assert "citations" in types
    assert "token" in types
    assert "done" in types
    assert any("Khung đánh giá Ragas [Cite:1]" in e.get("content", "") for e in events if e["type"] == "token")
    # Verify responses.create was called with reasoning effort
    first_call_kwargs = mock_openai.responses.create.call_args_list[0].kwargs
    assert first_call_kwargs.get("reasoning") == {"effort": "low"}
    assert first_call_kwargs.get("tools") == RESPONSES_SCHOLARLY_TOOLS
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_socratic_agent_executes_responses_api_with_native_reasoning_and_tools" -v`
Expected: FAIL because `SocraticAgent` does not yet call `mock_openai.responses.create`.

- [ ] **Step 3: Implement `_execute_turn_responses_api` in `apps/api/src/api/agents/socratic_agent.py`**

1. If `hasattr(self.openai_client, "responses")` and `callable(getattr(self.openai_client.responses, "create", None))`:
   Call `_execute_turn_responses_api(...)`.
2. Format `tools=RESPONSES_SCHOLARLY_TOOLS`, `reasoning={"effort": effort_norm}`, `instructions=effective_system`.
3. Process streaming chunks:
   - `response.reasoning_text.delta` -> yield `reasoning` event.
   - `response.output_item.added` / `response.function_call_arguments.delta` -> accumulate tool calls.
   - Execute tools -> yield `citations` event with `bounding_boxes`.
   - Next iteration passes `previous_response_id=res.id` (or output items) and `{"type": "function_call_output", "call_id": t_id, "output": content}`.
   - Final iteration passes `tool_choice="none"`.
   - `response.output_text.delta` -> yield `token` event.
   - `response.completed` -> yield `done` event.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_socratic_agent_executes_responses_api_with_native_reasoning_and_tools" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/agents/socratic_agent.py apps/api/tests/unit/test_socratic_agent.py
git commit -m "feat(agent): implement native Responses API streaming and tool calling"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 3: Dynamic 404 Resiliency and Transparent Chat Completions Fallback

**Files:**
- Modify: `apps/api/src/api/agents/socratic_agent.py`
- Test: `apps/api/tests/unit/test_socratic_agent.py`

**Interfaces:**
- Consumes: `openai.NotFoundError` / HTTP 404 response.
- Produces: Transparent re-routing to `_execute_turn_chat_completions`.

- [ ] **Step 1: Write failing test for 404 dynamic fallback**

In `apps/api/tests/unit/test_socratic_agent.py`:
```python
@pytest.mark.asyncio
async def test_socratic_agent_responses_api_404_dynamically_falls_back_to_chat_completions():
    import openai
    mock_openai = MagicMock()
    # responses.create raises NotFoundError (HTTP 404: /v1/responses not supported on proxy)
    mock_openai.responses.create = AsyncMock(
        side_effect=openai.NotFoundError("Endpoint /v1/responses not found", response=MagicMock(status_code=404), body={})
    )
    # chat.completions.create succeeds
    chunk = MagicMock()
    chunk.choices = [MagicMock(delta=MagicMock(tool_calls=None, content="Fallback chat completion success."))]
    mock_openai.chat.completions.create = AsyncMock(
        side_effect=[
            AsyncMock(__aiter__=AsyncMock(return_value=iter([chunk])))(),
        ]
    )

    agent = SocraticAgent(openai_client=mock_openai)
    events = []
    async for event in agent.execute_turn(
        user_query="Kiểm tra fallback 404",
        session_id="sess-fallback-404",
        model="gpt-6-luna",
    ):
        events.append(event)

    types = [e["type"] for e in events]
    assert "token" in types
    assert any("Fallback chat completion success." in e.get("content", "") for e in events if e["type"] == "token")
    assert mock_openai.chat.completions.create.called
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_socratic_agent_responses_api_404_dynamically_falls_back_to_chat_completions" -v`
Expected: FAIL because `execute_turn` does not catch `openai.NotFoundError` to route to chat completions.

- [ ] **Step 3: Implement dynamic 404 exception handler in `socratic_agent.py`**

Wrap `_execute_turn_responses_api` invocation in a try/except for `openai.NotFoundError` (or status code 404). If caught, log a warning and delegate directly to `_execute_turn_chat_completions(...)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_socratic_agent.py -k "test_socratic_agent_responses_api_404_dynamically_falls_back_to_chat_completions" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/agents/socratic_agent.py apps/api/tests/unit/test_socratic_agent.py
git commit -m "fix(agent): add dynamic 404 fallback from Responses API to Chat Completions"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 4: Native AsyncOpenAI Client Instantiation in SessionChatService

**Files:**
- Modify: `apps/api/src/api/services/session_chat_service.py`
- Test: `apps/api/tests/unit/test_session_chat_socratic_delegation.py`

**Interfaces:**
- Consumes: `openai.AsyncOpenAI`, `settings.OPENAI_API_KEY`, `settings.OPENAI_BASE_URL`.
- Produces: `SessionChatService._resolve_active_model_and_client` returning `(resolved_model, AsyncOpenAI)`.

- [ ] **Step 1: Write failing test for AsyncOpenAI instantiation**

In `apps/api/tests/unit/test_session_chat_socratic_delegation.py`:
```python
def test_resolve_active_model_and_client_instantiates_async_openai():
    from openai import AsyncOpenAI
    service = SessionChatService(db=MagicMock())
    model, client = service._resolve_active_model_and_client(user_id=uuid4(), requested_model="gpt-6-luna")
    assert isinstance(client, AsyncOpenAI)
    assert hasattr(client, "responses")
    assert hasattr(client, "chat")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_session_chat_socratic_delegation.py -k "test_resolve_active_model_and_client_instantiates_async_openai" -v`
Expected: FAIL because `client` is currently `_OpenAICompatibleClientAdapter`.

- [ ] **Step 3: Refactor `_resolve_active_model_and_client` in `session_chat_service.py`**

In `apps/api/src/api/services/session_chat_service.py:2770-2850`:
Instantiate `AsyncOpenAI(api_key=api_key, base_url=base_url)` directly instead of `_OpenAICompatibleClientAdapter`. Preserve existing `_OpenAICompatibleClientAdapter` only as a secondary fallback if `AsyncOpenAI` initialization fails.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_session_chat_socratic_delegation.py -k "test_resolve_active_model_and_client_instantiates_async_openai" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/session_chat_service.py apps/api/tests/unit/test_session_chat_socratic_delegation.py
git commit -m "refactor(chat): instantiate official AsyncOpenAI in SessionChatService"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 5: End-to-End Verification and 4 Verification Gates

**Files:**
- Test: All tests across backend and frontend monorepo.

- [ ] **Step 1: Run Gate 1 (Ruff Linter & Formatter)**

Run: `uv run ruff check . && uv run ruff format --check .`
Expected: Clean exit code 0 (`All checks passed!`).

- [ ] **Step 2: Run Gate 2 (Pytest Test Suite)**

Run: `uv run pytest -q`
Expected: 550+ tests passed, 0 failed.

- [ ] **Step 3: Run Gate 3 (Vitest Frontend Test Suite)**

Run: `npm --prefix apps/web run test`
Expected: 292 tests passed across 63 test files.

- [ ] **Step 4: Run Gate 4 (Vite Production Build)**

Run: `npm --prefix apps/web run build`
Expected: Successful build in `< 3s`.

- [ ] **Step 5: Run VPS Sync**

Run: `bash scripts/deploy_to_vps.sh --fast`
Expected: Clean exit code 0.
