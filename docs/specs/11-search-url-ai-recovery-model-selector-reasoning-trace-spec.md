# Spec 11: Paper Search Optimization, Dedicated Semantic URLs, Full AI Recovery, Dynamic OpenAI Model Selector & Streaming Reasoning Trace

**Date:** 2026-11-07
**Status:** Approved by User
**Related Files:**
- [scholarly_search_adapter.py](../../apps/api/src/api/adapters/scholarly_search_adapter.py)
- [session_chat_service.py](../../apps/api/src/api/services/session_chat_service.py)
- [latex_agent.py](../../apps/api/src/api/agents/latex_agent.py)
- [landmark_wiki_data.py](../../apps/api/src/api/services/landmark_wiki_data.py)
- [graph_rag_service.py](../../apps/api/src/api/services/graph_rag_service.py)
- [routes.tsx](../../apps/web/src/app/routes.tsx)
- [useDashboardStore.ts](../../apps/web/src/features/dashboard/stores/useDashboardStore.ts)
- [WritingAssistantPane.tsx](../../apps/web/src/features/writing/components/WritingAssistantPane.tsx)

---

## 1. Executive Summary & Root-Cause Diagnosis

Following live user testing on the VeriScholar workspace, five critical engineering pillars were identified through systematic debugging:

1. **Paper Search Latency & Ranking Quality (`ScholarlySearchAdapter`, `UnifiedHeroWorkspace.tsx`, `DiscoveryPage.tsx`):**
   - **Root Cause:** `_search_exa` and `export.arxiv.org/api/query` were executed sequentially instead of concurrently, adding unnecessary round-trip latency. Furthermore, the ranking key only sorted by `(0 if p.is_peer_reviewed else 1, -jaccard, -year)` without prioritizing `access_status == "open_access_pdf"` or direct `arxiv.org` PDFs over paywalled/abstract-only DOI links.
   - **Solution:** Execute multi-provider searches concurrently via `asyncio.gather` with TTL caching, filter out unverified/junk entries, and rank papers by a 5-tier quality tuple prioritizing **Open Access PDF + Peer-Reviewed + arXiv PDF availability** first.

2. **Dedicated Semantic Frontend URLs (`/reading/:sessionId` and `/search`):**
   - **Root Cause:** Deep reading sessions and paper search/discovery were coupled to `/dashboard` and `/dashboard/:sessionId`, making URLs ambiguous and overloading `/dashboard`.
   - **Solution:** Decouple routes so Deep Reading lives at `/reading/:sessionId` (with backward-compatible redirects from `/dashboard/:sessionId` and `/research/:sessionId`) and Paper Search lives at `/search` (with `/discovery` aliased/supported), while `/dashboard` remains the clean workspace landing page.

3. **Full AI Subsystem Recovery (Session Chat, Writing Co-Author, Academic Wiki, My Library GraphRAG):**
   - **Session Chat Root Cause:** `.env` configured a non-existent model (`OPENAI_MODEL=gpt-5.4-mini`) and an expired key (`401 expired_secret_key`). When the LLM HTTP request failed, `_generate_answer_by_intent` ignored `selected_chunks` and returned a hardcoded dummy sentence (`"Các tác giả đã áp dụng phương pháp kiểm chứng độc lập..."`), and `_generate_thought_by_intent` returned a 1-line placeholder.
   - **Writing Co-Author Root Cause:** `LatexCoauthorAgent.reason_and_plan` only matched narrow regexes for author replacement (`thay đổi tên tác giả thành...`) and missed natural Vietnamese/English edit intents (`"Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper"`). It then fell through to default E2B compilation and `generate_final_answer` falsely claimed `"Bản thảo đã được cập nhật thành công..."` even when `edit_latex_files` was never invoked. Additionally, `WritingAssistantPane.tsx` rendered a static `<div>Socratic Reasoning</div>` without reasoning effort or model selection controls.
   - **Academic Wiki Root Cause:** `landmark_wiki_data.py` contained corrupted math delimiters (`922233` from unquoted bash `$$` PID expansion, missing `$Q$`, `$K$`, `$V$`, and ASCII control characters `\t`+`ext`, `\x0crac`, `\x08eta`, `\x07lpha`), which were persisted into the `wiki_pages` PostgreSQL table.
   - **My Library AI Root Cause:** `GraphRAGService` lacked user BYOK key resolution, dynamic model selection, reasoning trace streaming, and rich multi-chunk extractive synthesis when operating in local/fallback mode.

4. **Dynamic OpenAI Model Selector (`ModelSelectorPopover.tsx`):**
   - **Requirement:** Replace fixed model strings with an interactive OpenAI Model Selector featuring curated flagship models (`gpt-4o`, `gpt-4o-mini`, `o3-mini`, `o1`) upfront and an expandable **"More models" (`Xem thêm`)** section (`gpt-4.1`, `gpt-4.1-mini`, `o1-mini`, `gpt-4-turbo`), propagated end-to-end across Session Chat, Writing Co-Author, and Library GraphRAG.

5. **Real-Time Streaming Reasoning Trace (`event: reasoning` / `event: thought`):**
   - **Requirement:** Every AI interaction in Session Chat and Writing Co-Author must stream structured, multi-step **Reasoning Traces** (*Step 1: Intent & Query Analysis $\rightarrow$ Step 2: Document/Chunk Evidence Retrieval $\rightarrow$ Step 3: Cross-Checking & Citation Grounding $\rightarrow$ Step 4: Synthesis / LaTeX Action Plan*) into a collapsible `Thought for Xs` Reasoning Trace UI block and record them in Langfuse generation metadata.

---

## 2. Expected Outcomes ("Expected Wish") Matrix

| Pillar | Feature / Subsystem | Expected Outcome ("Expected Wish") |
| :--- | :--- | :--- |
| **1. Paper Search** | `ScholarlySearchAdapter` & Search UI | 1. Concurrent multi-source search (`asyncio.gather` + TTL cache) cuts search latency by 40–60%.<br>2. Papers with **`access_status == "open_access_pdf"` AND `is_peer_reviewed == True`** always appear at the top.<br>3. Direct `arxiv.org` PDFs are prioritized over abstract-only DOI links.<br>4. Unverified junk/empty records (no abstract + no PDF + no venue/DOI/arXiv) are filtered out. |
| **2. Semantic URLs** | React Router & Workspace Navigation | 1. Opening or creating a Deep Reading session navigates to `/reading/:sessionId`.<br>2. Searching papers navigates to `/search?q=...` (outside `/dashboard`).<br>3. Legacy links `/dashboard/:sessionId` and `/research/:sessionId` cleanly redirect to `/reading/:sessionId`. |
| **3. Session Chat AI** | `SessionChatService` & `SocraticThinkingBlock` | 1. Asking `"Abstract trong paper đang nói về điều gì?"` on *Attention Is All You Need* extracts and synthesizes the actual Abstract/chunks from the active PDF with `[Cite:1]` page/bbox grounding.<br>2. Never emits the hardcoded `"Các tác giả đã áp dụng phương pháp kiểm chứng độc lập..."` string.<br>3. Automatically uses user BYOK API key if configured, and defaults to valid OpenAI models (`gpt-4o-mini`). |
| **4. Writing Co-Author** | `LatexCoauthorAgent` & `WritingAssistantPane` | 1. Prompting `"Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper"` mutates `\author{...}` in `main.tex`, emits `content_update` to update the Monaco editor live, and triggers PDF compilation.<br>2. Never claims `"Bản thảo đã được cập nhật thành công..."` unless `main.tex` or `references.bib` actually changed.<br>3. `WritingAssistantPane` includes interactive **Reasoning Effort** (`Light`, `Medium`, `High`, `Extra High`) and **OpenAI Model Selector** popovers, plus a collapsible **Reasoning Trace** block on assistant messages. |
| **5. Academic Wiki & Library AI** | `landmark_wiki_data.py`, `WikiService`, `GraphRAGService` | 1. Zero occurrences of `922233` or control characters (`\x0c`, `\x08`, `\x07`) in `landmark_wiki_data.py` or live PostgreSQL `wiki_pages`.<br>2. DPO, Transformer, Scaled Dot-Product Attention, and LoRA formulas render cleanly with KaTeX `$$...$$` and inline `$...$`.<br>3. My Library GraphRAG Assistant answers questions using actual library documents, citations, and reasoning trace. |
| **6. Model Selector** | `ModelSelectorPopover.tsx` & API Schemas | 1. Clean popover showing primary OpenAI models (`GPT-4o`, `GPT-4o mini`, `o3-mini`, `o1`) with badges and a `More models` (`Xem thêm`) toggle revealing `GPT-4.1`, `GPT-4.1 mini`, `o1-mini`, `GPT-4 Turbo`.<br>2. Selected `model` and `reasoning_effort` are sent in `SessionChatMessageRequest`, `DraftChatStreamRequest`, and `GraphQueryRequest`. |
| **7. Reasoning Trace** | Backend SSE & Frontend Accordion | 1. Multi-step structured Reasoning Trace streamed via SSE (`event: reasoning` / `event: thought`) showing real document titles, matched sections/pages, and verification steps.<br>2. Rendered in collapsible `Thought for Xs` accordion in both Session Chat and Writing Co-Author, and logged to Langfuse. |
