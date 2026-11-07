# Paper Search Speed & Ranking, Dedicated URLs, Full AI Recovery, Dynamic OpenAI Model Selector & Streaming Reasoning Trace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade Paper Search speed and Open Access + Peer-Reviewed + arXiv ranking, decouple Deep Reading (`/reading/:sessionId`) and Paper Search (`/search`) URLs from `/dashboard`, eliminate all broken/hardcoded AI fallbacks across Session Chat, Writing Co-Author, Academic Wiki, and My Library GraphRAG, introduce a curated OpenAI Model Selector (`gpt-4o`, `gpt-4o-mini`, `o3-mini`, `o1` + `More...`), and stream multi-step Reasoning Traces in real time.

**Architecture:**
1. **Concurrent Search & Multi-Tier Quality Ranking (`ScholarlySearchAdapter`):** Run Exa and arXiv queries in parallel with `asyncio.gather`, apply in-memory TTL caching, filter out unverified junk records, and sort results by `(not (is_open_access_pdf and is_peer_reviewed), not is_open_access_pdf, not is_arxiv_pdf, not is_peer_reviewed, -relevance, -year)`.
2. **Semantic Frontend Routing (`routes.tsx` & Workspace Navigation):** Route Deep Reading sessions to `/reading/:sessionId` (redirecting legacy `/dashboard/:sessionId` and `/research/:sessionId`) and Paper Search to `/search` (aliasing `/discovery`).
3. **Dynamic OpenAI Model Registry & Reasoning Effort Propagation:** Create a reusable `ModelSelectorPopover` with primary OpenAI models (`gpt-4o`, `gpt-4o-mini`, `o3-mini`, `o1`) and a collapsible `More models` (`Xem thêm`) list (`gpt-4.1`, `gpt-4.1-mini`, `o1-mini`, `gpt-4-turbo`), propagating `model` and `reasoning_effort` through Zustand stores and FastAPI request schemas.
4. **Grounded Extractive AI & ReAct Co-Author Recovery:** Replace hardcoded dummy strings in `SessionChatService` with real chunk/abstract extraction (`[Cite:N]`) + user BYOK key lookup; expand `LatexCoauthorAgent` to handle Vietnamese/English author/title/abstract/section edits, guard `generate_final_answer` against false success claims when `main.tex` was not modified, and repair all `922233` / ASCII control-character corruption in `landmark_wiki_data.py` and PostgreSQL `wiki_pages`.
5. **Streaming Reasoning Trace:** Emit structured multi-step reasoning traces (`event: thought` / `event: reasoning`) across Session Chat and Writing Co-Author and render them inside collapsible `Thought for Xs` blocks.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0 (Async), PostgreSQL + pgvector, Langfuse SDK v4, React 19, TypeScript, Vite, TailwindCSS, Zustand, Vitest, Pytest.

---

## Expected Wish ("Expected Outcomes") Summary

1. **Wish 1 — Fast, Trusted Open Access Paper Search:** Searching any academic topic executes Exa + arXiv concurrently, filters out unverified junk results, and surfaces **Open Access PDF + Peer-Reviewed** papers (especially direct `arxiv.org` PDFs) at the very top.
2. **Wish 2 — Clean, Dedicated URLs Outside `/dashboard`:** Deep reading opens at `/reading/:sessionId` and Paper Search opens at `/search` (`?q=...`), never trapping deep reading or search inside `/dashboard`.
3. **Wish 3 — Session Chat AI Actually Reads the Active Paper:** Asking about the active paper (e.g., *"Abstract trong paper đang nói về điều gì?"*) returns a multi-step **Reasoning Trace** followed by an accurate, citation-grounded answer quoting the paper's actual Abstract/sections/pages with `[Cite:1]` badges—even if the server's default API key is expired.
4. **Wish 4 — Writing Co-Author Edits LaTeX, Compiles PDF, and Offers Reasoning + Model Controls:** Asking *"Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper"* updates `\author{...}` in `main.tex`, emits `content_update` to the editor, compiles the updated PDF, streams a Reasoning Trace, and never claims a successful update if no file changed. Users can switch Reasoning Effort (`Light`, `Medium`, `High`, `Extra High`) and OpenAI models directly inside the Writing Assistant input bar.
5. **Wish 5 — Academic Wiki & My Library AI Work Flawlessly:** All `922233` and broken control-character LaTeX strings in the Wiki (DPO, Transformer, Attention, LoRA, etc.) are repaired in both source and live DB, rendering clean KaTeX math; My Library GraphRAG synthesizes grounded answers from the user's library papers.
6. **Wish 6 — Curated OpenAI Model Selector with `More` Toggle:** Both Deep Reading Chat and Writing Co-Author provide an OpenAI model selector showing `GPT-4o`, `GPT-4o mini`, `o3-mini`, `o1` upfront and a `More models` (`Xem thêm`) expandable section (`GPT-4.1`, `GPT-4.1 mini`, `o1-mini`, `GPT-4 Turbo`).

---

## File Map

- **Task 1 (Paper Search Speed & Quality Ranking):**
  - Modify: [scholarly_search_adapter.py](../../../apps/api/src/api/adapters/scholarly_search_adapter.py)
  - Modify: [UnifiedHeroWorkspace.tsx](../../../apps/web/src/features/dashboard/components/UnifiedHeroWorkspace.tsx)
  - Modify: [DiscoveryPage.tsx](../../../apps/web/src/features/discovery/components/DiscoveryPage.tsx)
  - Test: [test_scholarly_search_exa.py](../../../apps/api/tests/unit/test_scholarly_search_exa.py)
- **Task 2 (Dedicated Semantic URLs `/reading/:sessionId` & `/search`):**
  - Modify: [routes.tsx](../../../apps/web/src/app/routes.tsx)
  - Modify: [AppLayout.tsx](../../../apps/web/src/features/dashboard/components/AppLayout.tsx)
  - Modify: [DashboardContainer.tsx](../../../apps/web/src/features/dashboard/components/DashboardContainer.tsx)
  - Modify: [DashboardTaskbar.tsx](../../../apps/web/src/features/dashboard/components/DashboardTaskbar.tsx)
  - Modify: [UnifiedHeroWorkspace.tsx](../../../apps/web/src/features/dashboard/components/UnifiedHeroWorkspace.tsx)
  - Modify: [DiscoveryPage.tsx](../../../apps/web/src/features/discovery/components/DiscoveryPage.tsx)
  - Modify: [LibraryPage.tsx](../../../apps/web/src/features/library/components/LibraryPage.tsx)
  - Modify: [WikiGraphPage.tsx](../../../apps/web/src/features/wiki/components/WikiGraphPage.tsx)
  - Modify: [WritingWorkspace.tsx](../../../apps/web/src/features/writing/components/WritingWorkspace.tsx)
  - Test: [routes.test.tsx](../../../apps/web/src/app/__tests__/routes.test.tsx)
- **Task 3 (Dynamic OpenAI Model Selector & Reasoning Effort Propagation):**
  - Create: [ModelSelectorPopover.tsx](../../../apps/web/src/components/shared/ModelSelectorPopover.tsx)
  - Modify: [useDashboardStore.ts](../../../apps/web/src/features/dashboard/stores/useDashboardStore.ts)
  - Modify: [ReasoningPopover.tsx](../../../apps/web/src/features/dashboard/components/ReasoningPopover.tsx)
  - Modify: [DashboardChatInputBox.tsx](../../../apps/web/src/features/dashboard/components/DashboardChatInputBox.tsx)
  - Modify: [config.py](../../../apps/api/src/api/core/config.py)
  - Modify: [session.py](../../../apps/api/src/api/schemas/session.py)
  - Modify: [draft.py](../../../apps/api/src/api/schemas/draft.py)
  - Modify: [library.py](../../../apps/api/src/api/schemas/library.py)
  - Test: [ModelSelectorPopover.test.tsx](../../../apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx)
- **Task 4 (Session Chat Grounded Extractive Synthesis, BYOK & Multi-Step Reasoning Trace):**
  - Modify: [session_chat_service.py](../../../apps/api/src/api/services/session_chat_service.py)
  - Modify: [SocraticThinkingBlock.tsx](../../../apps/web/src/features/dashboard/components/SocraticThinkingBlock.tsx)
  - Test: [test_session_hybrid_rag_chat.py](../../../apps/api/tests/test_session_hybrid_rag_chat.py)
- **Task 5 (Writing Co-Author ReAct Agent Fix, Modification Guard, Reasoning Trace & Controls):**
  - Modify: [latex_agent.py](../../../apps/api/src/api/agents/latex_agent.py)
  - Modify: [draft_service.py](../../../apps/api/src/api/services/draft_service.py)
  - Modify: [drafts.py](../../../apps/api/src/api/v1/endpoints/drafts.py)
  - Modify: [draftsApi.ts](../../../apps/web/src/features/writing/api/draftsApi.ts)
  - Modify: [WritingAssistantPane.tsx](../../../apps/web/src/features/writing/components/WritingAssistantPane.tsx)
  - Test: [test_latex_coauthor_agent_fix.py](../../../apps/api/tests/test_latex_coauthor_agent_fix.py)
  - Test: [WritingAssistantPaneFix.test.tsx](../../../apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx)
- **Task 6 (Academic Wiki `922233` KaTeX Repair + Auto-DB Repair & Library GraphRAG AI Recovery):**
  - Modify: [landmark_wiki_data.py](../../../apps/api/src/api/services/landmark_wiki_data.py)
  - Modify: [landmark_papers_seeder.py](../../../apps/api/src/api/services/landmark_papers_seeder.py)
  - Modify: [wiki.py](../../../apps/api/src/api/v1/endpoints/wiki.py)
  - Modify: [graph_rag_service.py](../../../apps/api/src/api/services/graph_rag_service.py)
  - Modify: [GraphRagAssistantFab.tsx](../../../apps/web/src/features/library/components/GraphRagAssistantFab.tsx)
  - Test: [test_landmark_papers_seeding.py](../../../apps/api/tests/test_landmark_papers_seeding.py)
  - Test: [test_wiki_endpoints.py](../../../apps/api/tests/test_wiki_endpoints.py)
- **Task 7 (Live Database Wiki Repair, Co-Location Skill Sync & 4 Verification Gates):**
  - Modify: [test_e2e_production_pipeline.py](../../../tests/test_e2e_production_pipeline.py)
  - Modify: [SKILL.md](../../../.agents/skills/verischolar-backend/SKILL.md)
  - Modify: [SKILL.md](../../../.agents/skills/verischolar-frontend/SKILL.md)

---

### Task 1: Paper Search Speed (`asyncio.gather` + TTL Cache) & Open Access + Peer-Reviewed + arXiv Priority Ranking

**Files:**
- Modify: `apps/api/src/api/adapters/scholarly_search_adapter.py`
- Modify: `apps/web/src/features/dashboard/components/UnifiedHeroWorkspace.tsx`
- Modify: `apps/web/src/features/discovery/components/DiscoveryPage.tsx`
- Test: `apps/api/tests/unit/test_scholarly_search_exa.py`

- [ ] **Step 1: Write failing unit tests in `apps/api/tests/unit/test_scholarly_search_exa.py`**
  Add tests verifying:
  1. `ScholarlySearchAdapter.search_papers` executes `_search_exa` and `_search_arxiv_api` concurrently via `asyncio.gather`.
  2. Results with `access_status == "open_access_pdf"` AND `is_peer_reviewed == True` are ranked strictly above abstract-only or non-peer-reviewed results.
  3. Among Open Access papers, direct `arxiv.org` PDFs (`arxiv_id` present or `"arxiv.org"` in `pdf_url`) rank above generic DOI links without direct arXiv PDF.
  4. Unverified junk entries (missing `pdf_url`, missing `arxiv_id`, missing `doi`, and `not is_peer_reviewed` with short/empty abstract) are filtered out.
  5. Repeated identical search queries hit the TTL cache cleanly.

- [ ] **Step 2: Run pytest to verify the new tests fail (RED)**
  Run: `uv run pytest apps/api/tests/unit/test_scholarly_search_exa.py -v`
  Expected: FAIL on new ranking/concurrency/filter assertions.

- [ ] **Step 3: Implement concurrent search, TTL cache, junk filtering, and 5-tier ranking in `ScholarlySearchAdapter`**
  In `apps/api/src/api/adapters/scholarly_search_adapter.py`:
  1. Extract `_search_arxiv_api(self, clean_query: str, limit: int, year_from: int | None, open_access_only: bool) -> list[ScholarlyPaperMetadata]` and run `asyncio.gather(self._search_exa(...), self._search_arxiv_api(...), return_exceptions=True)` concurrently when `source is None`.
  2. Add a lightweight in-memory TTL cache (`_SEARCH_CACHE: dict[tuple, tuple[float, list[ScholarlyPaperMetadata]]]`, TTL 300s) keyed by `(clean_query.lower(), limit, year_from, open_access_only, source)`.
  3. Filter out low-quality/unverified junk items where `not p.is_peer_reviewed and not p.arxiv_id and not p.pdf_url and len((p.abstract or "").strip()) < 80`.
  4. Sort `results` using the composite quality key:
     ```python
     def _rank_key(p: ScholarlyPaperMetadata) -> tuple:
         has_oa_pdf = p.access_status == "open_access_pdf" and bool(p.pdf_url)
         is_arxiv_oa = has_oa_pdf and bool(
             p.arxiv_id or (p.pdf_url and "arxiv.org" in p.pdf_url.lower())
         )
         return (
             0 if (has_oa_pdf and p.is_peer_reviewed) else 1,
             0 if is_arxiv_oa else 1,
             0 if has_oa_pdf else 1,
             0 if p.is_peer_reviewed else 1,
             -self._jaccard_similarity(q_tokens, self._tokenize(p.title)),
             -(p.citation_count or 0),
             -(p.year or 0),
         )
     ```
  5. In `UnifiedHeroWorkspace.tsx` and `DiscoveryPage.tsx`, display clear `arXiv PDF` / `Open Access PDF` + `Đã kiểm duyệt` badges and sort client-side suggestions consistently with the backend priority.

- [ ] **Step 4: Run tests to verify GREEN**
  Run: `uv run pytest apps/api/tests/unit/test_scholarly_search_exa.py -v`
  Expected: PASS.

- [ ] **Step 5: Commit Task 1**
  ```bash
  git add apps/api/src/api/adapters/scholarly_search_adapter.py apps/api/tests/unit/test_scholarly_search_exa.py apps/web/src/features/dashboard/components/UnifiedHeroWorkspace.tsx apps/web/src/features/discovery/components/DiscoveryPage.tsx
  git commit -m "feat(search): parallelize Exa+arXiv search and prioritize Open Access peer-reviewed arXiv PDFs"
  ```

---

### Task 2: Dedicated Semantic Frontend URLs (`/reading/:sessionId` & `/search`)

**Files:**
- Modify: `apps/web/src/app/routes.tsx`
- Modify: `apps/web/src/features/dashboard/components/AppLayout.tsx`
- Modify: `apps/web/src/features/dashboard/components/DashboardContainer.tsx`
- Modify: `apps/web/src/features/dashboard/components/DashboardTaskbar.tsx`
- Modify: `apps/web/src/features/dashboard/components/UnifiedHeroWorkspace.tsx`
- Modify: `apps/web/src/features/discovery/components/DiscoveryPage.tsx`
- Modify: `apps/web/src/features/library/components/LibraryPage.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphPage.tsx`
- Modify: `apps/web/src/features/writing/components/WritingWorkspace.tsx`
- Create/Modify: `apps/web/src/app/__tests__/routes.test.tsx`

- [ ] **Step 1: Write failing route & navigation tests in `apps/web/src/app/__tests__/routes.test.tsx`**
  Test that:
  1. `/reading/:sessionId` renders the Deep Reading workspace (`DashboardContainer` with `sessionId`).
  2. `/search` renders the Paper Search / Discovery workspace (`DiscoveryPage`).
  3. Navigating to a session from `AppLayout`, `DashboardContainer`, `DiscoveryPage`, `LibraryPage`, `WikiGraphPage`, or `WritingWorkspace` pushes `/reading/${sessionId}` instead of `/dashboard/${sessionId}`.
  4. Legacy `/dashboard/:sessionId` and `/research/:sessionId` redirect or resolve cleanly to `/reading/:sessionId`.

- [ ] **Step 2: Run Vitest to confirm RED**
  Run: `npm --prefix apps/web run test -- --run src/app/__tests__/routes.test.tsx`
  Expected: FAIL.

- [ ] **Step 3: Update `routes.tsx` and all session/search navigation calls**
  1. In `apps/web/src/app/routes.tsx`:
     - Add canonical Deep Reading route `/reading/:sessionId` (and `/reading` redirecting to `/dashboard`).
     - Add legacy redirect loader or route wrapper so `/dashboard/:sessionId` and `/research/:sessionId` redirect to `/reading/:sessionId`.
     - Add canonical Paper Search route `/search` rendering `<DiscoveryPage />` (keeping `/discovery` working as an alias).
  2. Update session navigation in `AppLayout.tsx`, `DashboardContainer.tsx`, `DashboardTaskbar.tsx`, `UnifiedHeroWorkspace.tsx`, `DiscoveryPage.tsx`, `LibraryPage.tsx`, `WikiGraphPage.tsx`, and `WritingWorkspace.tsx` to use `/reading/${sessionId}` for Deep Reading sessions and `/search` for full paper search.

- [ ] **Step 4: Run frontend test suite to verify GREEN**
  Run: `npm --prefix apps/web run test -- --run`
  Expected: PASS.

- [ ] **Step 5: Commit Task 2**
  ```bash
  git add apps/web/src/app/routes.tsx apps/web/src/app/__tests__/routes.test.tsx apps/web/src/features/dashboard/ apps/web/src/features/discovery/ apps/web/src/features/library/ apps/web/src/features/wiki/ apps/web/src/features/writing/
  git commit -m "feat(routing): decouple /reading/:sessionId and /search from /dashboard"
  ```

---

### Task 3: Dynamic OpenAI Model Selector (`gpt-4o`, `gpt-4o-mini`, `o3-mini`, `o1` + `More...`) & Reasoning Effort Propagation

**Files:**
- Create: `apps/web/src/components/shared/ModelSelectorPopover.tsx`
- Create: `apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx`
- Modify: `apps/web/src/features/dashboard/stores/useDashboardStore.ts`
- Modify: `apps/web/src/features/dashboard/components/ReasoningPopover.tsx`
- Modify: `apps/web/src/features/dashboard/components/DashboardChatInputBox.tsx`
- Modify: `apps/api/src/api/core/config.py`
- Modify: `apps/api/src/api/schemas/session.py`
- Modify: `apps/api/src/api/schemas/draft.py`
- Modify: `apps/api/src/api/schemas/library.py`

- [ ] **Step 1: Write failing unit tests for `ModelSelectorPopover` and schema validation**
  In `apps/web/src/components/shared/__tests__/ModelSelectorPopover.test.tsx`:
  1. Verify primary OpenAI models (`gpt-4o-mini`, `gpt-4o`, `o3-mini`, `o1`) render immediately when opening the popover.
  2. Verify secondary OpenAI models (`gpt-4.1`, `gpt-4.1-mini`, `o1-mini`, `gpt-4-turbo`) are hidden initially and revealed when clicking the `Xem thêm` / `More models` button.
  3. Verify selecting a model updates `selectedModel` via callback / Zustand store.

- [ ] **Step 2: Run Vitest to confirm RED**
  Run: `npm --prefix apps/web run test -- --run src/components/shared/__tests__/ModelSelectorPopover.test.tsx`
  Expected: FAIL.

- [ ] **Step 3: Implement `ModelSelectorPopover` and update Zustand store + FastAPI schemas**
  1. Create `apps/web/src/components/shared/ModelSelectorPopover.tsx` with:
     - Primary models:
       - `gpt-4o-mini` (`GPT-4o mini` — badge `Fast`)
       - `gpt-4o` (`GPT-4o` — badge `Flagship`)
       - `o3-mini` (`o3-mini` — badge `Reasoning`)
       - `o1` (`o1` — badge `Deep Think`)
     - Expandable `More models` (`Xem thêm`) section:
       - `gpt-4.1` (`GPT-4.1` — badge `New`)
       - `gpt-4.1-mini` (`GPT-4.1 mini` — badge `Balanced`)
       - `o1-mini` (`o1-mini` — badge `STEM`)
       - `gpt-4-turbo` (`GPT-4 Turbo` — badge `Legacy`)
  2. In `apps/web/src/features/dashboard/stores/useDashboardStore.ts`:
     - Change default `selectedModel` from `"5.6 Luna"` to `"gpt-4o-mini"`.
     - Pass `model: state.selectedModel` and `reasoning_effort: state.reasoningEffort` in `sendMessage` request body to `/api/v1/sessions/${sessionId}/chat`.
  3. Replace the old model dropdown in `ReasoningPopover.tsx` / `DashboardChatInputBox.tsx` with `ModelSelectorPopover`.
  4. In `apps/api/src/api/core/config.py`, normalize `OPENAI_MODEL` default to `"gpt-4o-mini"` and add a helper `resolve_openai_model(requested_model: str | None) -> str` that maps invalid/legacy aliases (`gpt-5.4-mini`, `5.6 Luna`) to valid OpenAI models (`gpt-4o-mini`).
  5. Add optional `model: str | None = Field(default=None)` and `reasoning_effort: str | None = Field(default="medium")` to `SessionChatMessageRequest` (`session.py`), `DraftChatStreamRequest` (`draft.py`), and `GraphQueryRequest` (`library.py`).

- [ ] **Step 4: Run Vitest and Pytest to confirm GREEN**
  Run: `npm --prefix apps/web run test -- --run src/components/shared/__tests__/ModelSelectorPopover.test.tsx`
  Expected: PASS.

- [ ] **Step 5: Commit Task 3**
  ```bash
  git add apps/web/src/components/shared/ apps/web/src/features/dashboard/ apps/api/src/api/core/config.py apps/api/src/api/schemas/
  git commit -m "feat(models): add curated OpenAI ModelSelectorPopover with More toggle and propagate model+reasoning_effort"
  ```

---

### Task 4: Session Chat Real Extractive Grounding, BYOK Resolution & Streaming Reasoning Trace

**Files:**
- Modify: `apps/api/src/api/services/session_chat_service.py`
- Modify: `apps/web/src/features/dashboard/components/SocraticThinkingBlock.tsx`
- Test: `apps/api/tests/test_session_hybrid_rag_chat.py`

- [ ] **Step 1: Write failing tests in `apps/api/tests/test_session_hybrid_rag_chat.py`**
  Test that:
  1. When asking `"Abstract trong paper đang nói về điều gì?"` on a session containing *Attention Is All You Need* chunks (even when OpenAI API returns HTTP 401 or is unavailable), `SessionChatService.stream_chat_response` NEVER returns `"Các tác giả đã áp dụng phương pháp kiểm chứng độc lập"`.
  2. Instead, it extracts and synthesizes the actual content from `selected_chunks` / `active_documents` (including `"Transformer"`, `"28.4 BLEU"`, `[Cite:1]`, page numbers) and streams a multi-step **Reasoning Trace** (`Step 1`, `Step 2`, `Step 3`, `Step 4`) via `thought` events.
  3. When a user has an active BYOK OpenAI key in `UserApiKeyRepository`, `SessionChatService` resolves and uses that decrypted key before falling back to `settings.OPENAI_API_KEY`.

- [ ] **Step 2: Run pytest to confirm RED**
  Run: `uv run pytest apps/api/tests/test_session_hybrid_rag_chat.py -v`
  Expected: FAIL (currently returns the hardcoded `"Các tác giả đã áp dụng phương pháp kiểm chứng độc lập..."` string).

- [ ] **Step 3: Replace hardcoded dummy fallbacks with real chunk-extractive synthesis, multi-step Reasoning Trace, and BYOK resolution in `SessionChatService`**
  1. In `apps/api/src/api/services/session_chat_service.py`:
     - Add `_resolve_effective_openai_credentials(self, user_id: str | None, requested_model: str | None) -> tuple[str | None, str, str]` that checks `UserApiKeyRepository` for an active OpenAI/compatible key, falls back to `settings.OPENAI_API_KEY`, and normalizes the model via `resolve_openai_model`.
     - Replace `_generate_thought_by_intent` with `_build_structured_reasoning_trace(question, intent, active_documents, selected_chunks, model, reasoning_effort)` that produces a multi-step academic Reasoning Trace:
       - `• [Bước 1 — Phân tích ý định & câu hỏi]: ... (Model: {model}, Reasoning: {reasoning_effort})`
       - `• [Bước 2 — Truy xuất ngữ cảnh tài liệu (Hybrid RAG)]: Đã đối chiếu {len(active_documents)} bài báo ({doc_titles}) và trích xuất {len(selected_chunks)} phân đoạn có độ tương đồng cao nhất...`
       - `• [Bước 3 — Kiểm chứng dẫn chứng & tọa độ PDF]: Xác thực nội dung tại Trang {pages}...`
       - `• [Bước 4 — Tổng hợp phản hồi học thuật]: Đóng gói câu trả lời kèm trích dẫn [Cite:N].`
     - Rewrite `_generate_answer_by_intent` so that for ANY question (`abstract`, `methodology`, `result`, `summary`, or `general`), it inspects `selected_chunks` (and if `selected_chunks` lacks abstract text when asking about abstract/overview, prioritizes chunks matching `abstract`/`introduction` or page 1) and synthesizes a structured, citation-grounded response quoting the actual passages from `selected_chunks` with `[Cite:1]`, `[Cite:2]` badges. Remove the hardcoded `"Các tác giả đã áp dụng phương pháp kiểm chứng độc lập..."` string completely!
  2. Enhance `SocraticThinkingBlock.tsx` to format multi-step reasoning trace lines (`[Bước 1...]`, bullet steps, model/effort badge) cleanly inside the collapsible `Thought for Xs` drawer.

- [ ] **Step 4: Run pytest to verify GREEN**
  Run: `uv run pytest apps/api/tests/test_session_hybrid_rag_chat.py -v`
  Expected: PASS.

- [ ] **Step 5: Commit Task 4**
  ```bash
  git add apps/api/src/api/services/session_chat_service.py apps/web/src/features/dashboard/components/SocraticThinkingBlock.tsx apps/api/tests/test_session_hybrid_rag_chat.py
  git commit -m "fix(session-chat): replace dummy fallback with real chunk-extractive synthesis, BYOK lookup, and multi-step reasoning trace"
  ```

---

### Task 5: Writing Co-Author ReAct Agent Fix (Author/Section Edits, Modification Guard, Reasoning Trace & Model/Reasoning Controls)

**Files:**
- Modify: `apps/api/src/api/agents/latex_agent.py`
- Modify: `apps/api/src/api/services/draft_service.py`
- Modify: `apps/api/src/api/v1/endpoints/drafts.py`
- Modify: `apps/web/src/features/writing/api/draftsApi.ts`
- Modify: `apps/web/src/features/writing/components/WritingAssistantPane.tsx`
- Create: `apps/api/tests/test_latex_coauthor_agent_fix.py`
- Create: `apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`

- [ ] **Step 1: Write failing backend & frontend tests for Writing Co-Author**
  1. In `apps/api/tests/test_latex_coauthor_agent_fix.py`:
     - Test `"Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper"` (and `"Bổ sung tác giả Nguyễn Văn A"`, `"Đổi tên tác giả thành..."`): verify `LatexCoauthorAgent.run()` calls `edit_latex_files`, inserts `"Đàm Mạnh Dũng"` into `\author{...}` in `main.tex`, emits `content_update`, and compiles PDF.
     - Test `"Thêm section Kết luận (Conclusion) vào bài báo"` and `"Cập nhật abstract: ..."`: verify `main.tex` is mutated and `content_update` is emitted.
     - Test modification guard: if a user asks an edit question that did not modify `main_tex` or `bib_content`, `generate_final_answer` MUST NOT claim `"Bản thảo đã được cập nhật thành công"`.
     - Test that `LatexCoauthorAgent.run()` yields `reasoning` / `thought` events containing the ReAct Reasoning Trace (`Observation -> Thought -> Action -> Verification`).
  2. In `apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`:
     - Verify `WritingAssistantPane` renders interactive Reasoning Effort (`ReasoningPopover`) and Model Selector (`ModelSelectorPopover`) controls instead of a static `<div>Socratic Reasoning</div>`.
     - Verify `draftsApi.streamDraftChat` forwards `model` and `reasoning_effort` and renders incoming `reasoning` / `thought` trace steps inside the assistant message card.

- [ ] **Step 2: Run Pytest and Vitest to confirm RED**
  Run:
  - `uv run pytest apps/api/tests/test_latex_coauthor_agent_fix.py -v`
  - `npm --prefix apps/web run test -- --run src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`
  Expected: FAIL.

- [ ] **Step 3: Implement `LatexCoauthorAgent` natural edit intents, modification guard, Reasoning Trace SSE, and `WritingAssistantPane` controls**
  1. In `apps/api/src/api/agents/latex_agent.py`:
     - Expand author edit detection to support **adding/appending** an author (`thêm tên tác giả "X" vào paper`, `bổ sung tác giả X`, `add author X`) as well as replacing (`đổi tên tác giả thành X`). When adding an author to an existing `\author{...}` block, preserve existing authors or prepend/append `\textbf{Đàm Mạnh Dũng}` cleanly inside `\author{...}`.
     - Support natural Vietnamese/English section/abstract/title edits (`thêm section/mục ...`, `sửa/cập nhật abstract ...`, `thêm tài liệu tham khảo/citation ...`).
     - Track `files_modified: bool` across the ReAct loop (`main_tex != initial_main_tex or bib_content != initial_bib_content`).
     - In `generate_final_answer`, only emit `"Bản thảo đã được cập nhật thành công và biên dịch ra PDF..."` when `files_modified` is `True`! If `files_modified` is `False`, clearly explain what was analyzed or compiled without falsely claiming an edit occurred.
     - Yield structured `{"type": "reasoning", "text": "..."}` events at each ReAct node (`load_context`, `reason_and_plan`, `execute_tool`, `compile_and_verify`, `generate_final_answer`).
  2. In `apps/api/src/api/services/draft_service.py` and `apps/api/src/api/v1/endpoints/drafts.py`:
     - Accept `model` and `reasoning_effort` from `DraftChatStreamRequest` and pass them into `LatexCoauthorAgent`.
     - Forward `event: reasoning` SSE frames to the client.
  3. In `apps/web/src/features/writing/api/draftsApi.ts` and `WritingAssistantPane.tsx`:
     - Add `onReasoning?: (text: string) => void`, `model?: string`, and `reasoningEffort?: string` to `streamDraftChat`.
     - Render collapsible **Reasoning Trace** (`Thought for Xs`) inside each assistant message in `WritingAssistantPane.tsx`.
     - Replace the static `<div>Socratic Reasoning</div>` badge in `WritingAssistantPane.tsx` with interactive `ReasoningPopover` + `ModelSelectorPopover` triggers synced with `useDashboardStore`.

- [ ] **Step 4: Run Pytest and Vitest to confirm GREEN**
  Run:
  - `uv run pytest apps/api/tests/test_latex_coauthor_agent_fix.py -v`
  - `npm --prefix apps/web run test -- --run src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`
  Expected: PASS.

- [ ] **Step 5: Commit Task 5**
  ```bash
  git add apps/api/src/api/agents/latex_agent.py apps/api/src/api/services/draft_service.py apps/api/src/api/v1/endpoints/drafts.py apps/api/tests/test_latex_coauthor_agent_fix.py apps/web/src/features/writing/
  git commit -m "fix(writing-agent): support author/section LaTeX edits, guard false success claims, and add reasoning+model controls"
  ```

---

### Task 6: Academic Wiki KaTeX Formula Repair (`922233` Removal + Auto-DB Repair) & My Library GraphRAG AI Synthesis

**Files:**
- Modify: `apps/api/src/api/services/landmark_wiki_data.py`
- Modify: `apps/api/src/api/services/landmark_papers_seeder.py`
- Modify: `apps/api/src/api/v1/endpoints/wiki.py`
- Modify: `apps/api/src/api/services/graph_rag_service.py`
- Modify: `apps/web/src/features/library/components/GraphRagAssistantFab.tsx`
- Test: `apps/api/tests/test_landmark_papers_seeding.py`
- Test: `apps/api/tests/test_wiki_endpoints.py`

- [ ] **Step 1: Write failing tests for Wiki formula integrity and auto-repair**
  In `apps/api/tests/test_landmark_papers_seeding.py` and `apps/api/tests/test_wiki_endpoints.py`:
  1. Assert that NO wiki page in `LANDMARK_WIKI_PAGES` contains `"922233"`, ASCII control characters (`\x07`, `\x08`, `\x0c`), or broken `\pi_{ ext{ref}}` / `rac{` tokens.
  2. Assert that every display math block in `LANDMARK_WIKI_PAGES` uses balanced `$$...$$` delimiters and valid LaTeX commands (`\text{ref}`, `\frac`, `\beta`, `\theta`, `\alpha`, `$Q$`, `$K$`, `$V$`).
  3. Assert that `GET /api/v1/library/wiki` automatically repairs any existing database `WikiPageModel` rows that still contain `"922233"` or corrupted control characters.

- [ ] **Step 2: Run pytest to confirm RED**
  Run: `uv run pytest apps/api/tests/test_landmark_papers_seeding.py apps/api/tests/test_wiki_endpoints.py -v`
  Expected: FAIL (`landmark_wiki_data.py` currently has 18 occurrences of `922233` and control characters).

- [ ] **Step 3: Repair `landmark_wiki_data.py`, add DB auto-repair in `wiki.py`, and upgrade `GraphRAGService`**
  1. In `apps/api/src/api/services/landmark_wiki_data.py`:
     - Use raw strings (`r"""..."""`) or properly escaped backslashes (`\\text`, `\\frac`, `\\beta`, `\\theta`, `\\alpha`, `\\sigma`, `\\pi`) for all 15 landmark wiki pages.
     - Replace every `922233` with `$$` and restore missing `$Q$`, `$K$`, `$V$`, `$d_k$`, `$r$`, `$\alpha$` inline math variables.
  2. In `apps/api/src/api/services/landmark_papers_seeder.py` and `apps/api/src/api/v1/endpoints/wiki.py`:
     - Add `repair_corrupted_landmark_wiki_pages(session)` so that when `list_wiki_pages` or `compile_wiki` runs, any existing `WikiPageModel` whose slug matches `LANDMARK_WIKI_PAGES` and whose content contains `"922233"` or control characters is immediately updated in PostgreSQL with the clean canonical markdown.
  3. In `apps/api/src/api/services/graph_rag_service.py` and `apps/web/src/features/library/components/GraphRagAssistantFab.tsx`:
     - Support `model` and `reasoning_effort` in `GraphRAGService.query_Write_Assist` / `query_graph`.
     - Resolve user BYOK API key when available, and when falling back to local synthesis, build a rich citation-grounded synthesis from the matched library documents, entities, and chunks (including a structured `reasoning_trace`).

- [ ] **Step 4: Run pytest to verify GREEN**
  Run: `uv run pytest apps/api/tests/test_landmark_papers_seeding.py apps/api/tests/test_wiki_endpoints.py -v`
  Expected: PASS.

- [ ] **Step 5: Commit Task 6**
  ```bash
  git add apps/api/src/api/services/landmark_wiki_data.py apps/api/src/api/services/landmark_papers_seeder.py apps/api/src/api/v1/endpoints/wiki.py apps/api/src/api/services/graph_rag_service.py apps/web/src/features/library/components/GraphRagAssistantFab.tsx apps/api/tests/test_landmark_papers_seeding.py apps/api/tests/test_wiki_endpoints.py
  git commit -m "fix(wiki-graphrag): repair 922233 KaTeX corruption in landmark wiki pages and upgrade GraphRAG synthesis"
  ```

---

### Task 7: Live Database Wiki Repair, Co-Location Skill Sync & 4 Verification Gates

**Files:**
- Modify: `tests/test_e2e_production_pipeline.py`
- Modify: `.agents/skills/verischolar-backend/SKILL.md`
- Modify: `.agents/skills/verischolar-frontend/SKILL.md`

- [ ] **Step 1: Extend E2E verification in `tests/test_e2e_production_pipeline.py` and repair live PostgreSQL `wiki_pages`**
  1. Add E2E assertions verifying:
     - Concurrent search ranking (`open_access_pdf` + `is_peer_reviewed` + `arxiv.org` at top).
     - Session Chat extractive synthesis & multi-step Reasoning Trace without hardcoded dummy strings.
     - Writing Co-Author `"Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper"` mutating `main.tex` and emitting `content_update` + `reasoning`.
     - Wiki pages free of `922233` in both static seed and live DB endpoint response.
  2. Execute a one-shot DB repair against the local PostgreSQL database (`GET /api/v1/library/wiki` or seeder repair script) so the running dev server at `http://localhost:8000` immediately serves clean Wiki formulas.

- [ ] **Step 2: Update Co-Located Architecture Skills (`.agents/skills/`)**
  Update `.agents/skills/verischolar-backend/SKILL.md` and `.agents/skills/verischolar-frontend/SKILL.md` (using relative markdown links only) to document:
  - Dedicated semantic routes (`/reading/:sessionId` and `/search`).
  - Curated `ModelSelectorPopover` and `resolve_openai_model` fallback rules.
  - Multi-step Reasoning Trace SSE contract (`event: thought` / `event: reasoning`).
  - `ScholarlySearchAdapter` concurrent search + 5-tier Open Access + Peer-Reviewed + arXiv ranking.

- [ ] **Step 3: Run All 4 Mandatory Verification Gates**
  1. **Gate 1 (Unit & Integration Tests):**
     - `uv run pytest`
     - `npm --prefix apps/web run test -- --run`
  2. **Gate 2 (Type & Lint Check):**
     - `uv run ruff check .`
     - `npm --prefix apps/web run build`
  3. **Gate 3 (Architecture & Boundary Audit):**
     - Verify `packages/core/` has zero upward imports from `apps/api/`.
     - Verify zero machine-specific absolute paths in any repo `.md` files.
  4. **Gate 4 (Live Server & VPS Readiness Check):**
     - Verify `http://localhost:8000/api/v1/library/wiki` returns zero `922233` strings and `http://localhost:5173` serves `/search` and `/reading/:sessionId`.

- [ ] **Step 4: Commit Task 7**
  ```bash
  git add tests/test_e2e_production_pipeline.py .agents/skills/ docs/specs/11-search-url-ai-recovery-model-selector-reasoning-trace-spec.md docs/superpowers/plans/2026-11-07-search-url-ai-recovery-model-selector-reasoning-trace.md
  git commit -m "test(e2e): verify search ranking, semantic URLs, AI recovery, model selector, and reasoning trace"
  ```
