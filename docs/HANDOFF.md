# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Workspace & Nhánh Git:** Đã hợp nhất PR [#67](https://github.com/dammanhdungvn/VeriScholar/pull/67) vào `main` (`bd04f63`+) và dọn sạch toàn bộ worktree/branch/stash cũ; repo hiện chạy trực tiếp trên nhánh `main`.
* **Tăng tốc Agent (`agy-fast`):** Đã cài đặt plugin MCP cục bộ `agy-fast v0.3.2` tại [`.agents/plugins/agy-fast/`](../.agents/plugins/agy-fast/plugin.json) (`batch_search`, `apply_edits`, `read_slices`, `quick_outline`, `run_checks` + `SessionStart` snapshot hook; `agy plugin validate --strict` PASSED). Mở phiên mới sẽ tự động nạp.
* **Trạng thái Live DB & Corpus (`dungdam.gg15@gmail.com`):**
  - **100 PDF arXiv thật** trên đủ 7 domain folders (`AI Systems: 14`, `Computer Vision: 15`, `Distributed Systems: 14`, `Graph ML: 14`, `LLMs: 15`, `RAG: 14`, `Software Engineering: 14`).
  - `22,438/22,438` `document_chunks` và `2,652/2,652` `graph_nodes` đủ 1536d embeddings (`0` NULL), `2,243` `graph_edges`, `7` `folder_community_summaries`, `19` `research_notes`, `3` `study_lessons`, `28` `drafts`; toàn bộ blobs & writing workspaces đã đồng bộ về `storage/`.
* **Điểm Baseline Hiện Tại (103 Checkpoints Live — Tổng thể ~82% / 100%):**
  - Báo cáo cục bộ tại `apps/api/evals/reports/latest_4ai_eval.md`: `46 PASS (44.7%) | 43 WARN (41.7%) | 14 FAIL (13.6%)` (`PASS+WARN = 86.4%`), `Faithfulness = 84.2%`, `Relevance = 90.1%`, `Memory Retention = 84.7%`, `Langfuse V2 Audit = 99.0% (102/103)`.

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **4 Mô hình Chính thức DUY NHẤT:** `gpt-6-luna` (Default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra` (cấm `gpt-4o` / `Claude`). Flat Responses API tool schema (`client.responses.create`).
* **Langfuse QC 5 Bước & Dual Memory:** Root traces `reading.chat.turn`, `notes.study.turn`, `graph.assistant.turn`, `writing.coauthor.turn` (`session_id = str(thread_id)`); `memory_summary` lưu trên `session_threads` & `research_sessions` (cấm chạm `drafts` tránh `trg_drafts_occ`).
* **Ranh giới Kiến trúc & LaTeX:** Cô lập `packages/core`, chỉ dùng `CLSILatexCompiler` (cấm `tectonic`), giữ `BenchmarkRunnerService`, cấm `file:///` trong Markdown, không sửa `report-datn/main.pdf`.

## 3. Việc Kế Tiếp Cho Phiên Coding Mới (Ưu Tiên Số 1)
* Triển khai **Phương án A** nâng toàn bộ tiêu chí & `Strict PASS` từng bộ lên **`>= 90.0%`** trên **220 checkpoints** + **Cổng Pre-Production `Langfuse.run_experiment` Release Gate**:
  1. Đọc kỹ Thiết kế: [`docs/superpowers/specs/2026-11-28-4ai-90pct-quality-and-langfuse-release-gate-design.md`](./superpowers/specs/2026-11-28-4ai-90pct-quality-and-langfuse-release-gate-design.md)
  2. Thực thi tuần tự 6 Tasks trong Kế hoạch (qua `superpowers:subagent-driven-development` hoặc `superpowers:executing-plans`): [`docs/superpowers/plans/2026-11-28-4ai-90pct-quality-and-langfuse-release-gate-plan.md`](./superpowers/plans/2026-11-28-4ai-90pct-quality-and-langfuse-release-gate-plan.md)
