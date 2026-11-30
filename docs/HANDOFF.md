# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Workspace & Nhánh Git:** Nhánh `main` (sau PR #71 `e4bd732`, PR #72 `21ec21d` & bản vá History `/graph`):
  - **PR #71 (`e4bd732`):** Đã sửa triệt để 18 lỗi hệ thống trên 5 không gian `/sessions` (`+ DashboardTaskbar`), `/writing`, `/graph`, `/reading`, `/notes` (`4/4` GitHub Actions CI xanh).
  - **PR #72 (`21ec21d`) & Bản vá History `/graph`:**
    1. **Viewport Lock & Mermaid (`AppLayout`, `MermaidRenderer`):** Khóa `fixed inset-0 overflow-clip` chống trôi mất Header; tuần tự hóa `mermaid.render`, tự động dọn sạch `#dmermaid-svg-*` trên `document.body` và tự giãn chiều cao `<foreignObject>` chống cắt chữ cuối ô sơ đồ.
    2. **Chống đứt gãy GPU khi cuộn nhanh PDF (`PdfPageCanvas`, `pdfRenderQueue`):** Bật offscreen double-buffer ngay từ lần render đầu tiên, chuyển filter đảo màu xuống riêng `<canvas>`, bỏ `will-change` tràn 30 trang, bổ sung `updatePriority` động và thu hồi bộ nhớ trang xa.
    3. **Kiến trúc 2D Spatial Line-Quads (`text-layer-order`, `selection-bbox`, `BboxHighlightLayer`):** Tách & khóa chọn watermark dọc xoay 90° (`arXiv:...`), lọc hành lang 2D loại bỏ số dòng lề, và hiển thị các dải highlight khít từng dòng chữ thay cho 1 khung chữ nhật đứt nét bao trùm.
    4. **Citation Pills, Translate Fallback & `/graph` History / Communities:** Thay nhãn văn xuôi tiếng Việt trên pill bài báo tiếng Anh bằng keyword kỹ thuật chuẩn; tích hợp bộ dịch neural dự phòng tự động khi OpenAI chạm `429`; ẩn các cụm `paper_count == 0` trên `/graph`; đồng bộ nút `<History />` (`triggerVariant="icon"`), gỡ đóng băng `propSessions` trên `AppLayout` -> `DashboardTaskbar`, và cô lập sạch phiên kiểm thử `[Eval QC]%` khỏi lịch sử người dùng.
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
