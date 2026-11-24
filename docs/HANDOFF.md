# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Worktree / Nhánh:** `.worktrees/track-1b-assistant-quality-and-history` (`feat/track-1b-assistant-quality-and-history`).
* **Đã hoàn thành (Verified 4 gates + Live Chrome E2E + Real LLM Production Benchmark):**
  1. **Phase 1 & Track 2A (`55e96db`..`555847a`):** Context menu Reader, Graph/PDF cache, Vitest `maxWorkers=2`, `/notes` CRUD/OCC & 103 grounded notes, `/reading` 5-color citation pills + `Ctrl+F` + scope pill, `/writing` Header `Assistant` & 4-mode Layout.
  2. **Wave 2 — Track 2B (`5708979`..`e368ce6`):** Tái tổ chức 101 persistent papers vào **7 domain folders** (`LLMs`, `Computer Vision`, `RAG`, `Graph ML`, `AI Systems`, `Distributed Systems`, `Software Engineering`) + đồng bộ 103 auto-seeded notes; `/graph` tô màu theo domain (`All Papers`) / sub-cluster (folder scope), Interactive Domain Legend, topic labels 2–4 từ (0 hậu tố `" Cluster"`), Quick Search jump, Fit View, header `Assistant`; `Sources (N)` provenance + Tiered Cold-Start (`Library/Graph -> ArXiv Live`) + persistent `Save to Library`; `/writing` `Cite` Picker chèn `\cite{key}` & upsert `references.bib`.
  3. **Wave 2 — Track 2C (`bd222ca`..`ede40cd`):** Bỏ `bottom-hint-chip` tĩnh + thêm `FollowUpSuggestionsBar` (`↳ ...` điền ô chat không tự gửi) qua SSE `done` & history; Multi-quote inline queueing (`QuoteChipsBar` ở composer & sent user bubble) trên `/reading` & `/writing`; Vision image/formula upload (`ChatAttachmentModel`, `/api/v1/attachments:upload` + `/api/v1/attachments/{id}` private storage, `input_image` chỉ lượt hiện tại + text summary lượt cũ) + pipeline 2 bước tìm công thức `search_formula_in_graph` trên `/graph`.
  4. **Wave 2 — Track 2D & Hardening (A1 + A2):** Bổ sung **A1 Strict `folder_id` Graph Isolation** (`0` cross-folder leaks) và **A2 Tier 1 Cold-Start Similarity/Lexical Threshold** (`DEFAULT_MIN_SIMILARITY=0.45`) trên `GraphRAGService`.
  5. **Wave 3 — Workspace Hierarchy & UX Polish (`a3d0096`..`c7b1794`):** Quality gate PDF thật (`>=2` pages, `>=1500` chars) trên mọi luồng `is_persistent=True` + script dọn 99 synthetic stub (`cleanup_synthetic_library.py`) + phân trang `AddDocumentModal` (`25/page` + `{N} papers`); thuật toán **3-Stage Contrastive c-TF-IDF Community Labeling** trong `GraphCommunityService` + collapsible `Domains` / `Clusters` legend (`✕`) trên `/graph`; phân cấp **Project -> Sub-threads** (Taskbar `top_level_only=true`, `/sessions/hub` accordion an toàn cho Draft/Folder, `/reading` sub-threads `session_threads` + thread switcher); `/reading` Floating Selection Bar 100% English (`Ask AI | Note | Translate | Copy`), inline `Translate` (Responses API + BYOK), multi-color highlights dưới `.textLayer`, on-demand `Refine` (`Accept`/`Discard`), bỏ PDF context menu; `/notes` gom `Reading Project -> Paper`, State A Note Inspector vs State B Synthesis + `ReasoningPopover` cô lập + deep-link `Open in Session`.

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **Typography & Copy:** 100% English academic UI trên controls/buttons/chrome, cấm `font-mono` trên UI chrome, dùng `font-sans tabular-nums` cho số đếm/ngày giờ.
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Flat Responses API schema (`client.responses.create`), 4 model GPT-6 (`gpt-6-luna` default), BYOK + mock fallback qua `resolve_user_async_openai_client`, Langfuse Observability Gate, private attachment auth gate, `maxWorkers=2` Vitest.
* **Không chạm:** File dirty có sẵn `report-datn/main.pdf`.

## 3. Việc Kế Tiếp
* Quyết định phương án tích hợp nhánh `feat/track-1b-assistant-quality-and-history` (chưa merge vào `main`; chọn giữ nguyên / tạo PR / merge cục bộ cùng `fix/reference-table-layout`).
