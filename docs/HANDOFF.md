# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Workspace & Nhánh Git:** Nhánh `feat/fix-notes-and-graph-history` (từ `main` `7eeacf6`, sau PR #68 & #69):
  - **PR #69 (`7eeacf6`):** Đã sửa triệt để 5 Root Causes làm giảm pass rate autotest 4 trợ lý AI (Judge rubric `PASS`/`WARN`/`FAIL` & hợp đồng `prompt ↔ expected_facts` 76 ca, loại bỏ LLM query rewrite dư thừa + cô lập `GIT_*`, gỡ nút thắt `max_tool_iterations=2` ở `/reading`, thu hẹp truy xuất `/writing` theo `references.bib`, tách Rule 3 trung tính ở `/notes` & hợp nhất `socratic_agent.yaml`).
  - **Bản vá Lịch sử Phiên AI Notes & `/graph`:** Đưa `workspace_type="notes"` (`Study Studio`) vào `GET /api/v1/sessions/hub`, `SessionsManagerPage` (`View all` tab `Notes` + nút `Open Studio`), bộ lọc `DashboardTaskbar` (`Notes` & `Graph`), đồng bộ URL `/notes?thread=<id>` + nút `Study History` dạng pill trên `/notes`, và gắn `&thread=<latest_id>` trực tiếp vào route `Open Graph` kèm `effectiveThreadId` chống race khi mở lịch sử `/graph`.
* **Tăng tốc Agent (`agy-fast`):** Đã cài đặt plugin MCP cục bộ `agy-fast v0.3.2` tại [`.agents/plugins/agy-fast/`](../.agents/plugins/agy-fast/plugin.json) (`batch_search`, `apply_edits`, `read_slices`, `quick_outline`, `run_checks` + `SessionStart` snapshot hook; `agy plugin validate --strict` PASSED).
* **Trạng thái Live DB & Corpus (`dungdam.gg15@gmail.com`):**
  - **100 PDF arXiv thật** trên đủ 7 domain folders (`AI Systems: 14`, `Computer Vision: 15`, `Distributed Systems: 14`, `Graph ML: 14`, `LLMs: 15`, `RAG: 14`, `Software Engineering: 14`).
  - `22,438/22,438` `document_chunks` và `2,652/2,652` `graph_nodes` đủ 1536d embeddings (`0` NULL), `2,243` `graph_edges`, `7` `folder_community_summaries`, `19` `research_notes`, `3` `study_lessons`, `28` `drafts`; toàn bộ blobs & writing workspaces đã đồng bộ về `storage/`.
* **Trạng thái Langfuse Release Gate (`>= 90%`):**
  - Đã đo sạch từng suite trên kiến trúc tổng quát trước khi OpenAI billing chạm `$0` (`429 - You have no credits remaining`): `notes = 26/32 (81.25%, F=0.97, R=0.99)`, `graph = 32/40 (80.0%, F=0.98, R=0.99)`, `writing = 22/32 (68.75% + 4 false-positive read_file đã vá offline)`, `reading = 19/40 (47.5%, F=0.94, R=0.97)`, `qc_faults = 100%`. Chứng nhận cuối `--mode full` trên bộ `76` checkpoint **đang tạm hoãn chờ nạp credit OpenAI API hợp lệ** (`release_gate_receipt.json` cũ chưa đạt ngưỡng `>= 90%`).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **4 Mô hình Chính thức DUY NHẤT:** `gpt-6-luna` (Default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra` (cấm `gpt-4o` / `Claude`). Flat Responses API tool schema (`client.responses.create`).
* **Langfuse QC 5 Bước & Dual Memory:** Root traces `reading.chat.turn`, `notes.study.turn`, `graph.assistant.turn`, `writing.coauthor.turn` (`session_id = str(thread_id)`); `memory_summary` lưu trên `session_threads` & `research_sessions` (cấm chạm `drafts` tránh `trg_drafts_occ`).
* **Ranh giới Kiến trúc & LaTeX:** Cô lập `packages/core`, chỉ dùng `CLSILatexCompiler` (cấm `tectonic`), giữ `BenchmarkRunnerService`, cấm `file:///` trong Markdown, không sửa `report-datn/main.pdf`.

## 3. Việc Kế Tiếp Khi Có Credit / Key OpenAI Mới
1. Chạy `uv run python apps/api/evals/langfuse_dataset_sync.py` để đồng bộ `76` checkpoint lên Langfuse Cloud (tự archive các item cũ).
2. Kiểm tra nhanh bằng `--case-id` hoặc `--mode smoke` (`15` ca), tinh chỉnh nếu cần rồi chạy 1 lượt `uv run python apps/api/scripts/run_langfuse_release_gate.py --mode full --verify-langfuse --save-review-artifacts` và `uv run python scripts/verify_ai_release_gate.py`.
3. Chi tiết kế hoạch & thiết kế: [`docs/superpowers/specs/2026-11-28-4ai-90pct-quality-and-langfuse-release-gate-design.md`](./superpowers/specs/2026-11-28-4ai-90pct-quality-and-langfuse-release-gate-design.md).
