# Design Document: Flagship Model Selector, 3 AI Feature Synchronization, Paper Search Visibility, and API Connection Diagnostics

- **Date:** 2026-11-07
- **Status:** Approved by Builder Check • Ready for Partner Approval
- **Author:** Antigravity AI Pair Programmer
- **Target Branch:** `feat/production-rag-langfuse-graphrag-coauthor`

---

## 1. Intent & The "Why"

Users interacting with VeriScholar need transparent, accurate control over the AI model powering their academic workflows. The previous configuration contained arbitrary or legacy model options (e.g., `gpt-4o-mini`, `gpt-4.1`, `o1-mini`) that did not align with the authorized next-generation OpenAI Flagship models.

This feature standardizes the user-facing LLM selection across the entire application on the **4 OpenAI Flagship Models** specified by the user:
1. **GPT-6 Luna (`gpt-6-luna`)** — **System Default**: Ultra-cost-efficient ($0.10 input / $0.50 output per MTok), 128K max output, 1.05M context window, reasoning effort `none` to `max`. Optimized for focused, high-volume academic interactions.
2. **GPT-6.1 Terra (`gpt-6.1-terra`)**: Fast and efficient ($1 input / $5 output per MTok) for visual reasoning, precise PDF layout grounding, and natural LaTeX drafting. Reasoning `none` to `max`.
3. **GPT-6.1 Sol (`gpt-6.1-sol`)**: Near-Astra performance ($2 input / $10 output per MTok) for multi-document scientific synthesis and literature mapping. Reasoning `low` to `max`.
4. **GPT-6 Astra (`gpt-6-astra`)**: Frontier flagship ($10 input / $50 output per MTok) for demanding deep proofs, thesis defense critiques, and theorem verification. Reasoning `low` to `max`.

---

## 2. Scope & Goals

### In-Scope Goals
1. **Model Selector Standardization**:
   - Update `ModelSelectorPopover.tsx` to showcase only the 4 Flagship Models with exact metadata (specs, prices, descriptions, and reasoning levels).
   - Set **GPT-6 Luna (`gpt-6-luna`)** as the default selected model application-wide.
2. **Synchronize Across 3 AI Subsystems**:
   - **Writing Workspace (`WritingAssistantPane.tsx`)**: Allow switching models and forward the active model to the `/api/v1/drafts/coauthor` endpoint.
   - **Deep Read / Socratic Chat (`DashboardChatInputBox.tsx` & `useStreamingChat.ts`)**: Forward the selected model to `/api/v1/sessions/chat`.
   - **My Library GraphRAG Assistant (`GraphRagAssistantFab.tsx`)**: Replace the legacy `<select>` with `ModelSelectorPopover` synced with `useDashboardStore`, and forward the model to `/api/v1/library/graph/query`.
3. **Paper Search UI Cleanliness**:
   - In `DashboardChatInputBox.tsx` and `UnifiedHeroWorkspace.tsx`, ensure the model selector button is **hidden** when `mode === "search"`. It is only visible when `mode === "chat"`.
4. **Backend Normalization & Resolution**:
   - Update `VALID_OPENAI_MODELS` and `resolve_openai_model()` in `apps/api/src/api/core/config.py` to recognize the 4 flagship models, defaulting unrecognized requests to `gpt-6-luna`.
   - Update `OPENAI_MODEL` default to `gpt-6-luna`.
5. **API Connection Diagnostics & Unit Testing**:
   - Create comprehensive unit tests verifying model resolution, model parameter propagation across all 3 AI services, and connection behavior (valid dispatch vs. HTTP 401 Unauthorized handling).

### Anti-Goals & Constraints
- **Anti-Goal**: Do not expose unsupported third-party or legacy models in the user-facing dropdown.
- **Anti-Goal**: Do not show model selection in Paper Search mode.
- **Constraint**: Zero external dependencies added to either Python backend or React frontend.
- **Constraint**: All 504 Pytest backend tests and 269 Vitest frontend tests must remain passing.

---

## 3. Builder Check Resolution & Architecture Decisions

During the independent Builder Check, 4 technical integration questions were reviewed and settled:

### Decision 1: Model-Aware Parameter Dispatching & Reasoning Effort Mapping
*(Builder Call)*
- Flagship models are recognized by model ID prefixes:
  - `gpt-6-astra` and `gpt-6.1-sol` are **Reasoning-First models**: they always receive `reasoning_effort` (mapped to `"low"`, `"medium"`, or `"high"`) and omit `temperature`.
  - `gpt-6-luna` and `gpt-6.1-terra` are **Dual-Mode models**: when reasoning is enabled (`"low"`, `"medium"`, `"high"`), they omit `temperature` and send `reasoning_effort`. When reasoning is disabled (`"off"` / `"none"`), they pass standard `temperature` without `reasoning_effort`.
- For incoming effort values `xhigh` and `max`, they are normalized to `"high"` when dispatching to the OpenAI API client, preserving full compatibility with the existing backend schema while allowing rich UI badges.

### Decision 2: GraphRAG Assistant FAB UI & Test Backward Compatibility
*(Builder Call)*
- In `GraphRagAssistantFab.tsx`, the legacy `<select>` is replaced with a button trigger rendering `ModelSelectorPopover`.
- The trigger button retains `data-testid="graphrag-model-select"` and displays the current model name, maintaining accessibility and ensuring backward compatibility with existing test selectors.
- State is coupled to `useDashboardStore.selectedModel` so choosing a model anywhere applies globally, while also supporting an optional local override if desired.

### Decision 3: Error Diagnostic Contract for HTTP 401 / Invalid API Keys
*(Builder Call)*
- **SSE Streaming Endpoints (`/sessions/chat`, `/drafts/coauthor`)**: When an `AuthenticationError` (HTTP 401) is encountered, the generator yields a diagnostic markdown message directly into the content stream before closing:
  `"⚠️ Lỗi xác thực mô hình: API Key không hợp lệ hoặc đã hết hạn (HTTP 401 Unauthorized). Vui lòng kiểm tra cấu hình OPENAI_API_KEY trong file .env."`
  This ensures the user sees an informative in-chat alert rather than an empty drop or silent network freeze.
- **Synchronous REST Endpoint (`/library/graph/query`)**: Raises `HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"code": "OPENAI_AUTH_FAILED", "message": "API Key không hợp lệ hoặc hết hạn."})` which the frontend catches and displays in the error banner.

### Decision 4: Model Selection Coercion for Reasoning
*(Builder Call)*
- When user switches to `gpt-6-astra` or `gpt-6.1-sol` in `useDashboardStore.setSelectedModel`, the store automatically checks `isReasoningEnabled`: if reasoning was previously off, it smoothly activates reasoning at `"medium"` because these models require reasoning tokens.
- When switching back to `gpt-6-luna` or `gpt-6.1-terra`, the user can toggle reasoning off freely.

---

## 4. Detailed Component Design

### 4.1 Frontend

#### A. Model Definitions (`apps/web/src/components/shared/ModelSelectorPopover.tsx`)
```typescript
export interface FlagshipModelOption {
  id: string;
  name: string;
  badge: string;
  description: string;
  pricing: string; // e.g. "$0.1 / $0.5 MTok"
  contextWindow: string; // "1.05M"
  cutoff: string;
  reasoningEfforts: string[];
  badgeColorClass: string;
  icon: typeof Sparkles;
}

export const FLAGSHIP_MODELS: FlagshipModelOption[] = [
  {
    id: "gpt-6-luna",
    name: "GPT-6 Luna",
    badge: "Default • Efficient",
    description: "Our most efficient model for focused, high-volume tasks.",
    pricing: "$0.1 / $0.5 MTok",
    contextWindow: "1.05M",
    cutoff: "May 18, 2026",
    reasoningEfforts: ["none", "low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-emerald-400 bg-emerald-400/10 border-emerald-400/25",
    icon: Moon,
  },
  {
    id: "gpt-6.1-terra",
    name: "GPT-6.1 Terra",
    badge: "Writing & Visual",
    description: "A fast, efficient model for visual reasoning, precise computer use, and clear, natural writing.",
    pricing: "$1 / $5 MTok",
    contextWindow: "1.05M",
    cutoff: "Jun 1, 2026",
    reasoningEfforts: ["none", "low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-teal-400 bg-teal-400/10 border-teal-400/25",
    icon: Globe,
  },
  {
    id: "gpt-6.1-sol",
    name: "GPT-6.1 Sol",
    badge: "Near-Astra",
    description: "Near-Astra performance for complex work at a lower cost.",
    pricing: "$2 / $10 MTok",
    contextWindow: "1.05M",
    cutoff: "Apr 30, 2026",
    reasoningEfforts: ["low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-amber-400 bg-amber-400/10 border-amber-400/25",
    icon: Sun,
  },
  {
    id: "gpt-6-astra",
    name: "GPT-6 Astra",
    badge: "Flagship Frontier",
    description: "Our most capable model for the most demanding work.",
    pricing: "$10 / $50 MTok",
    contextWindow: "1.05M",
    cutoff: "Apr 30, 2026",
    reasoningEfforts: ["low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-purple-400 bg-purple-400/10 border-purple-400/25",
    icon: Sparkles,
  },
];
```

#### B. Store Default (`apps/web/src/features/dashboard/stores/useDashboardStore.ts`)
- Default `selectedModel: "gpt-6-luna"`.
- `setSelectedModel: (model) => set({ selectedModel: model, ...(model === "gpt-6-astra" || model === "gpt-6.1-sol" ? { isReasoningEnabled: true, reasoningEffort: "medium" } : {}) })`.
- `reset()` resets `selectedModel` to `"gpt-6-luna"`.

#### C. Paper Search Visibility Guard (`apps/web/src/features/dashboard/components/DashboardChatInputBox.tsx`)
```tsx
{mode === "chat" && (
  <div className="relative">
    <button
      type="button"
      onClick={() => setIsModelSelectorOpen((prev) => !prev)}
      data-testid="model-selector-btn"
      aria-label={`Chọn mô hình AI (hiện tại: ${selectedModel})`}
      className="..."
    >
      <span data-testid="model-selector-label" className="max-w-[100px] truncate">
        {getModelDisplayName(selectedModel)}
      </span>
      <ChevronDown className="w-3 h-3 opacity-60" />
    </button>
    <ModelSelectorPopover
      isOpen={isModelSelectorOpen}
      onClose={() => setIsModelSelectorOpen(false)}
    />
  </div>
)}
```

#### D. My Library GraphRAG Assistant (`apps/web/src/features/library/components/GraphRagAssistantFab.tsx`)
- Renders button trigger with `data-testid="graphrag-model-select"` opening `ModelSelectorPopover`.
- Synchronized with `useDashboardStore.selectedModel` and forwards `model` in `queryGraph`.

---

### 4.2 Backend

#### A. Configuration & Model Normalization (`apps/api/src/api/core/config.py`)
```python
VALID_OPENAI_MODELS: frozenset[str] = frozenset(
    {
        "gpt-6-luna",
        "gpt-6.1-terra",
        "gpt-6.1-sol",
        "gpt-6-astra",
        # Backwards compatibility fallbacks
        "gpt-4o",
        "gpt-4o-mini",
    }
)

def resolve_openai_model(requested_model: str | None) -> str:
    """Resolve and normalize requested OpenAI model to the 4 Flagship models.
    Defaults to 'gpt-6-luna'.
    """
    if not requested_model:
        return "gpt-6-luna"
    cleaned = requested_model.strip().lower()
    if cleaned in VALID_OPENAI_MODELS:
        return cleaned
    if "luna" in cleaned:
        return "gpt-6-luna"
    if "terra" in cleaned:
        return "gpt-6.1-terra"
    if "sol" in cleaned:
        return "gpt-6.1-sol"
    if "astra" in cleaned:
        return "gpt-6-astra"
    return "gpt-6-luna"
```

#### B. API Dispatching & Error Diagnostics
- Services (`session_chat_service.py`, `latex_coauthor_agent.py`, `graph_rag_service.py`):
  - Pass resolved model (`gpt-6-luna` by default, or user-selected `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`) to the LLM client.
  - When OpenAI returns HTTP 401 Unauthorized or authentication failure, safely yield/raise user-friendly diagnostic errors without crashing.

---

## 5. Verification & Testing Strategy

### 5.1 Backend Unit Tests (`tests/unit/api/test_model_connection.py`)
1. **Resolution Test**: Verify all 4 flagship model IDs resolve directly, and legacy or unknown names fallback to `gpt-6-luna`.
2. **Switching Test**: Verify that sending `model="gpt-6-astra"` or `model="gpt-6.1-sol"` routes to the respective model in chat turns and LaTeX drafting payloads.
3. **Connection Diagnostics Test**:
   - Mock OpenAI client returning successful generation for `gpt-6-luna`.
   - Mock OpenAI client raising `AuthenticationError` (HTTP 401) and verify the service safely catches it, records diagnostic logs, and yields diagnostic error without crashing.

### 5.2 Frontend Vitest Tests
1. Verify `ModelSelectorPopover` lists the 4 Flagship Models with `gpt-6-luna` selected by default.
2. Verify clicking each model updates `selectedModel` in `useDashboardStore`.
3. Verify in `DashboardChatInputBox` that the model selector button is present when `mode === "chat"` and absent when `mode === "search"`.
4. Verify `GraphRagAssistantFab` lists and sends the flagship model in `queryGraph`.

---

## 6. Review & Handoff Checklist
- [x] Builder Check performed via subagent.
- [ ] User approval of this design document.
- [ ] Invoke `superpowers:writing-plans` to generate atomic implementation tasks.
