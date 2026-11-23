# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Worktree / Nhánh:** `/home/dammanhdungvn/Downloads/Workspace/VeriScholar/.worktrees/track-1b-assistant-quality-and-history` (`feat/track-1b-assistant-quality-and-history`).
* **Đã hoàn thành (Verified 4 gates + Live Chrome E2E + Real LLM Production Benchmark):**
  1. **Phase 1 & Track 2A (`55e96db`..`555847a`):** Context menu Reader, Graph/PDF cache, Vitest `maxWorkers=2`, `/notes` CRUD/OCC & 103 grounded notes, `/reading` 5-color citation pills + `Ctrl+F` + scope pill, `/writing` Header `Assistant` & 4-mode Layout.
  2. **Wave 2 — Track 2B (`5708979`..`e368ce6`):** Tái tổ chức 101 persistent papers vào **7 domain folders** (`LLMs`, `Computer Vision`, `RAG`, `Graph ML`, `AI Systems`, `Distributed Systems`, `Software Engineering`) + đồng bộ 103 auto-seeded notes; `/graph` tô màu theo domain (`All Papers`) / sub-cluster (folder scope), Interactive Domain Legend, topic labels 2–4 từ (0 hậu tố `" Cluster"`), Quick Search jump, Fit View, header `Assistant`; `Sources (N)` provenance + Tiered Cold-Start (`Library/Graph -> ArXiv Live`) + persistent `Save to Library`; `/writing` `Cite` Picker chèn `\cite{key}` & upsert `references.bib`.
  3. **Wave 2 — Track 2C (`bd222ca`..`ede40cd`):** Bỏ `bottom-hint-chip` tĩnh + thêm `FollowUpSuggestionsBar` (`↳ ...` điền ô chat không tự gửi) qua SSE `done` & history; Multi-quote inline queueing (`QuoteChipsBar` ở composer & sent user bubble) trên `/reading` & `/writing`; Vision image/formula upload (`ChatAttachmentModel`, `/api/v1/attachments:upload` + `/api/v1/attachments/{id}` private storage, `input_image` chỉ lượt hiện tại + text summary lượt cũ) + pipeline 2 bước tìm công thức `search_formula_in_graph` trên `/graph`.
  4. **Wave 2 — Track 2D (Production Benchmark):** Tạo session `/reading` 5 papers thật (`e79f4c6a-b2a5-444a-bc75-ccc1b32a3b8c`), benchmark thực tế `gpt-6-luna` qua `/reading` (1→5 bài), `/writing`, `/graph` (phân cụm/filter), và `/notes` (FTS + OCC).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **Typography & Copy:** 100% English academic UI trên controls/buttons/chrome, cấm `font-mono` trên UI chrome, dùng `font-sans tabular-nums` cho số đếm/ngày giờ.
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Flat Responses API schema, 4 model GPT-6 (`gpt-6-luna` default), Langfuse Observability Gate (`tracer.tool`), private attachment auth gate, `maxWorkers=2` Vitest.
* **Không chạm:** File dirty có sẵn `report-datn/main.pdf`.

## 3. Lưu ý Kỹ thuật & Việc Kế Tiếp
* **Phát hiện trung thực từ Benchmark 2D:**
  - `GET /library/graph?folder_id=...` vẫn kéo 1–7 node `Paper` hàng xóm qua `CITES` edge ra ngoài folder (cross-folder context vs strict filter).
  - Cold-start với `gpt-6-luna` + pgvector top-k vẫn trả về chunks/nodes gần nhất dù lệch chủ đề, nhưng agent tự fallback gọi `search_arxiv_live` / `search_academic_web_arxiv`.
* **Kế tiếp:** Review tổng nhánh `feat/track-1b-assistant-quality-and-history` và merge vào `main` theo quyết định của người dùng.
