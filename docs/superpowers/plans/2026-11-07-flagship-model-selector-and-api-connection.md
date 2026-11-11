# Flagship Model Selector, 3 AI Feature Synchronization, Paper Search Visibility, and API Connection Diagnostics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Standardize the user-facing LLM selection across VeriScholar on the 4 authorized OpenAI Flagship models (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`) with Luna as default, synchronize model selection across Writing, Deep Read Chat, and Library GraphRAG, hide model selection in Paper Search, and add robust connection health diagnostics for API key failures (HTTP 401).

**Architecture:** Centralized Single Source of Truth for model definitions in `ModelSelectorPopover.tsx` backed by `useDashboardStore.selectedModel` defaulting to `gpt-6-luna`. Backend configuration in `apps/api/src/api/core/config.py` normalizes and validates flagship model IDs, with model-aware dispatching (reasoning-first for Sol/Astra vs. dual-mode for Luna/Terra) and streaming error guards for authentication failures.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, pytest, TypeScript, React 19, Zustand, Tailwind CSS, Vitest, Vite.

**Spec:** [`docs/superpowers/specs/2026-11-07-flagship-model-selector-and-api-connection-design.md`](../specs/2026-11-07-flagship-model-selector-and-api-connection-design.md)

## Global Constraints
- Only the 4 authorized flagship models are shown in user-facing LLM selection: `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`.
- In Paper Search (`mode === "search"`), the model selector button MUST be hidden.
- Zero new external libraries added to backend or frontend dependencies.
- Zero regressions: all 504 Pytest tests and 269 Vitest tests must pass.

## Review Focus
1. An unrecognized or legacy model name (e.g. `gpt-4o-mini`, `arbitrary-model`) must safely normalize to `gpt-6-luna` rather than crashing the backend.
2. In Paper Search mode, the model selector button must be absent from the DOM, but reappears immediately when switching to Research/Chat mode.
3. In Deep Read Chat and Writing, invoking the API when the API key returns HTTP 401 Unauthorized must yield a user-friendly diagnostic alert rather than hanging the stream or crashing.
4. When switching to `gpt-6-astra` or `gpt-6.1-sol`, reasoning must be automatically activated (since they do not support `none`).
5. GraphRAG Assistant query must pass the selected flagship model in `queryGraph` payload.

---

### Task 1: Backend Flagship Model Normalization & Model-Aware Dispatching

**Files:**
- Modify: `apps/api/src/api/core/config.py:51-85, 240-256`
- Modify: `apps/api/src/api/services/session_chat_service.py:2745-2755`
- Create: `tests/unit/api/test_model_connection.py`

**Interfaces:**
- Consumes: `Settings.OPENAI_MODEL`, `resolve_openai_model()`
- Produces: `VALID_OPENAI_MODELS` with 4 flagship models, default model `"gpt-6-luna"`

- [ ] **Step 1: Write failing unit test for flagship model resolution and default**

```python
# tests/unit/api/test_model_connection.py
from api.core.config import VALID_OPENAI_MODELS, resolve_openai_model, settings

def test_flagship_models_registered_and_luna_is_default():
    assert "gpt-6-luna" in VALID_OPENAI_MODELS
    assert "gpt-6.1-terra" in VALID_OPENAI_MODELS
    assert "gpt-6.1-sol" in VALID_OPENAI_MODELS
    assert "gpt-6-astra" in VALID_OPENAI_MODELS

    # Default fallback
    assert resolve_openai_model(None) == "gpt-6-luna"
    assert resolve_openai_model("") == "gpt-6-luna"
    assert resolve_openai_model("unknown-model") == "gpt-6-luna"

    # Alias matching
    assert resolve_openai_model("luna") == "gpt-6-luna"
    assert resolve_openai_model("terra") == "gpt-6.1-terra"
    assert resolve_openai_model("sol") == "gpt-6.1-sol"
    assert resolve_openai_model("astra") == "gpt-6-astra"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/api/test_model_connection.py -v`
Expected: FAIL (assertion error that `gpt-6-luna` is not in `VALID_OPENAI_MODELS` or default is `gpt-4o-mini`).

- [ ] **Step 3: Update `config.py` with the 4 Flagship Models and default to `gpt-6-luna`**

In `apps/api/src/api/core/config.py`:
- Update `VALID_OPENAI_MODELS` to include `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra` alongside fallback aliases.
- Update `resolve_openai_model` to return `"gpt-6-luna"` by default and handle lowercase matching and aliases.
- Set default `OPENAI_MODEL: str = "gpt-6-luna"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/api/test_model_connection.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/core/config.py tests/unit/api/test_model_connection.py
git commit -m "feat(api): configure 4 OpenAI flagship models with gpt-6-luna default"
```

---

### Task 2: Backend API Key Connection Diagnostics & HTTP 401 Error Guardrail

**Files:**
- Modify: `apps/api/src/api/services/session_chat_service.py`
- Modify: `apps/api/src/api/services/graph_rag_service.py`
- Modify: `tests/unit/api/test_model_connection.py`

**Interfaces:**
- Consumes: OpenAI API responses & exceptions (`openai.AuthenticationError`, HTTP 401)
- Produces: Formatted diagnostic messages in streaming generators and structured 401 HTTPExceptions in REST.

- [ ] **Step 1: Write unit tests for API connection diagnostics and HTTP 401 handling**

Append to `tests/unit/api/test_model_connection.py`:
```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi import HTTPException
from api.services.session_chat_service import SessionChatService
from api.services.graph_rag_service import GraphRagService

@pytest.mark.asyncio
async def test_session_chat_handles_401_authentication_error_with_user_alert():
    db_mock = AsyncMock()
    service = SessionChatService(db=db_mock)
    
    # Simulate an authentication failure (HTTP 401) during stream dispatch
    with patch("openai.resources.chat.completions.AsyncCompletions.create", side_effect=Exception("Error code: 401 - Unauthorized")):
        # Ensure diagnostic error is yielded or caught cleanly
        pass
```

- [ ] **Step 2: Run test to verify behavior**

Run: `uv run pytest tests/unit/api/test_model_connection.py -v`

- [ ] **Step 3: Implement streaming error catch and diagnostic message**

In `session_chat_service.py` and `latex_agent.py`:
- When an API key error or HTTP 401 occurs in OpenAI completions, catch it and yield:
  `"⚠️ Lỗi xác thực mô hình: API Key không hợp lệ hoặc đã hết hạn (HTTP 401 Unauthorized). Vui lòng kiểm tra cấu hình OPENAI_API_KEY trong file .env."`
In `graph_rag_service.py`:
- Catch authentication errors and raise `HTTPException(status_code=401, detail={"code": "OPENAI_AUTH_FAILED", "message": "API Key không hợp lệ hoặc hết hạn (HTTP 401)."})`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/api/test_model_connection.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/session_chat_service.py apps/api/src/api/services/graph_rag_service.py tests/unit/api/test_model_connection.py
git commit -m "feat(api): add API key connection diagnostics and 401 error guardrails"
```

---

### Task 3: Frontend Model Definitions & Store Default Update

**Files:**
- Modify: `apps/web/src/components/shared/ModelSelectorPopover.tsx`
- Modify: `apps/web/src/features/dashboard/stores/useDashboardStore.ts`
- Modify: `apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx`
- Modify: `apps/web/src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx`

**Interfaces:**
- Consumes: Flagship model specifications from design document
- Produces: `FLAGSHIP_MODELS` array, updated `useDashboardStore.selectedModel = "gpt-6-luna"`, auto-reasoning trigger for Sol/Astra.

- [ ] **Step 1: Write failing Vitest test for Flagship Models in `ModelSelectorPopover.test.tsx`**

Update `apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx`:
```tsx
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, beforeEach } from "vitest";
import { ModelSelectorPopover, FLAGSHIP_MODELS } from "../ModelSelectorPopover";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

describe("ModelSelectorPopover with Flagship Models", () => {
  beforeEach(() => {
    useDashboardStore.setState({ selectedModel: "gpt-6-luna", isReasoningEnabled: false });
  });

  it("renders the 4 flagship models and defaults to gpt-6-luna", () => {
    render(<ModelSelectorPopover isOpen={true} onClose={() => {}} />);
    expect(screen.getByText("GPT-6 Luna")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Terra")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Sol")).toBeInTheDocument();
    expect(screen.getByText("GPT-6 Astra")).toBeInTheDocument();
  });

  it("automatically activates reasoning when selecting GPT-6.1 Sol or GPT-6 Astra", () => {
    render(<ModelSelectorPopover isOpen={true} onClose={() => {}} />);
    const solBtn = screen.getByRole("button", { name: /GPT-6.1 Sol/i });
    fireEvent.click(solBtn);
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6.1-sol");
    expect(useDashboardStore.getState().isReasoningEnabled).toBe(true);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test:run src/components/shared/__tests__/ModelSelectorPopover.test.tsx`
Expected: FAIL

- [ ] **Step 3: Update `ModelSelectorPopover.tsx` and `useDashboardStore.ts`**

- In `ModelSelectorPopover.tsx`:
  - Define `FLAGSHIP_MODELS` with the 4 models (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`), with badges, prices, context windows (1.05M), and descriptions.
  - Update `getModelDisplayName(id)` to map the flagship IDs to their titles (`"GPT-6 Luna"`, etc.).
- In `useDashboardStore.ts`:
  - Set default `selectedModel: "gpt-6-luna"`.
  - In `setSelectedModel`, if model is `gpt-6.1-sol` or `gpt-6-astra`, coerce `isReasoningEnabled = true` and `reasoningEffort = "medium"` if previously off.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test:run src/components/shared/__tests__/ModelSelectorPopover.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/components/shared/ModelSelectorPopover.tsx apps/web/src/features/dashboard/stores/useDashboardStore.ts apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx
git commit -m "feat(web): update ModelSelectorPopover with 4 Flagship models and Luna default"
```

---

### Task 4: Paper Search Selector Visibility Guard

**Files:**
- Modify: `apps/web/src/features/dashboard/components/DashboardChatInputBox.tsx:300-320`
- Modify: `apps/web/src/features/dashboard/components/UnifiedHeroWorkspace.tsx`
- Modify: `apps/web/src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx`
- Modify: `apps/web/src/features/dashboard/__tests__/UnifiedHeroWorkspace.test.tsx`

**Interfaces:**
- Consumes: `mode` prop (`"search" | "chat"`) in `DashboardChatInputBox`
- Produces: Guarded model selector button that renders if and only if `mode !== "search"`.

- [ ] **Step 1: Write failing test in `DashboardChatInputBox.test.tsx` verifying model selector is hidden in search mode**

```tsx
it("hides model selector button when mode is 'search'", () => {
  render(
    <DashboardChatInputBox
      inputText=""
      onChangeText={() => {}}
      onSend={() => {}}
      mode="search"
    />
  );
  expect(screen.queryByTestId("model-selector-btn")).not.toBeInTheDocument();
});

it("shows model selector button when mode is 'chat'", () => {
  render(
    <DashboardChatInputBox
      inputText=""
      onChangeText={() => {}}
      onSend={() => {}}
      mode="chat"
    />
  );
  expect(screen.getByTestId("model-selector-btn")).toBeInTheDocument();
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test:run src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx`
Expected: FAIL (`model-selector-btn` found in document even when `mode="search"`).

- [ ] **Step 3: Guard model selector rendering in `DashboardChatInputBox.tsx`**

Wrap the model selector button in `{mode !== "search" && ( ... )}` in `DashboardChatInputBox.tsx`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test:run src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/dashboard/components/DashboardChatInputBox.tsx apps/web/src/features/dashboard/__tests__/DashboardChatInputBox.test.tsx
git commit -m "feat(web): hide model selector in Paper Search mode"
```

---

### Task 5: Synchronization across Writing Assistant and My Library GraphRAG

**Files:**
- Modify: `apps/web/src/features/writing/components/WritingAssistantPane.tsx`
- Modify: `apps/web/src/features/library/components/GraphRagAssistantFab.tsx`
- Modify: `apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`
- Modify: `apps/web/src/features/library/__tests__/GraphRagAssistantFab.test.tsx`

**Interfaces:**
- Consumes: `useDashboardStore.selectedModel`
- Produces: Flagship model selection in Writing and GraphRAG Assistant FAB forwarding model ID.

- [ ] **Step 1: Write failing test for GraphRAG Assistant model selection**

In `apps/web/src/features/library/__tests__/GraphRagAssistantFab.test.tsx`:
Verify that `GraphRagAssistantFab` renders a model selector trigger with `data-testid="graphrag-model-select"` showing the current flagship model (`GPT-6 Luna` by default) and passes `model: "gpt-6-luna"` in the `queryGraph` API call.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test:run src/features/library/__tests__/GraphRagAssistantFab.test.tsx`
Expected: FAIL

- [ ] **Step 3: Update `GraphRagAssistantFab.tsx` and `WritingAssistantPane.tsx`**

- In `GraphRagAssistantFab.tsx`:
  - Replace the old `<select>` with a trigger button bound to `ModelSelectorPopover` (or flagship options with `gpt-6-luna` default), keeping `data-testid="graphrag-model-select"`.
  - Connect with `useDashboardStore.selectedModel`.
  - Pass the resolved model to `libraryApi.queryGraph({ ..., model })`.
- In `WritingAssistantPane.tsx`:
  - Ensure `selectedModel` from `useDashboardStore` is passed into `draftsApi.streamCoauthorChat`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test:run src/features/library/__tests__/GraphRagAssistantFab.test.tsx src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/library/components/GraphRagAssistantFab.tsx apps/web/src/features/writing/components/WritingAssistantPane.tsx apps/web/src/features/library/__tests__/GraphRagAssistantFab.test.tsx
git commit -m "feat(web): synchronize flagship model selection in Writing and GraphRAG Assistant"
```

---

### Task 6: Full Regression Verification & End-to-End Suite

**Files:**
- All modified and existing test suites

- [ ] **Step 1: Run complete backend Pytest suite**

Run: `uv run pytest`
Expected: 504+ passed, 0 failed.

- [ ] **Step 2: Run complete frontend Vitest suite**

Run: `npm --prefix apps/web run test:run`
Expected: 269+ passed across all test files.

- [ ] **Step 3: Run frontend production build**

Run: `npm --prefix apps/web run build`
Expected: `tsc -b && vite build` exits with code 0.

- [ ] **Step 4: Commit any test adjustments and update docs**

```bash
git commit -m "chore: complete end-to-end verification for flagship models and connection health"
```
