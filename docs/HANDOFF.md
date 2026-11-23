# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code.

## 1. Trạng thái & Điểm neo Hiện tại
* **Worktree / Nhánh:** `/home/dammanhdungvn/Downloads/Workspace/VeriScholar/.worktrees/track-1b-assistant-quality-and-history` (`feat/track-1b-assistant-quality-and-history`, HEAD sau `7ab6846` + fix `maxWorkers` Vitest).
* **Đã hoàn thành (Verified 4 gates + Live Chrome E2E):**
  1. **Phase 1 (Track 3 & 4 + Live Audit, `55e96db`):** Context menu Reader, Graph/PDF cache + Range streaming + Vite splitting + logout auth fixes.
  2. **Wave 2 — Track 2A (`015134b`..`7ab6846`):** Fix `--text-2xs`/`--text-3xs` & purge `font-mono` UI chrome; `/notes` framed resizable split-pane, full-text `q`, `PaperCombobox` (101 papers), full CRUD (OCC), `Export .md`, và `POST /api/v1/notes:auto-seed` (đã seed **103 grounded notes** thật cho `dungdam.gg15@gmail.com`); `/reading` tab-synced 5-color citation pills (zero `Page N` trên mặt pill), `Ctrl+F` search, RAG scope pill (`multi_paper` ↔ `single_paper`), 1-click Save to Notes; `/writing` Header `Assistant` toggle + 4-mode Layout menu.
  3. **Low-RAM Safeguard (`apps/web/vite.config.ts`):** Cap `vitest` `maxWorkers` mặc định `2` (tránh spike ~1.8 GB RAM trên máy 8 GB).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **Typography & Copy:** 100% English academic UI, cấm `font-mono` trên UI chrome (chỉ dùng cho LaTeX/code/BibTeX/DOI/JSON/compile log), dùng `font-sans tabular-nums` cho số đếm/ngày giờ.
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Flat Responses API schema, 4 model GPT-6 (`gpt-6-luna` default, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`), Langfuse Observability Gate bắt buộc.
* **Không chạm:** File dirty có sẵn `report-datn/main.pdf`.

## 3. Lộ trình Wave 2 Kế Tiếp (Mở conversation mới cho nhẹ RAM!)
* **Track 2B (Tiếp theo ngay):**
  1. Tái tổ chức 101 papers của `dungdam.gg15@gmail.com` vào **7 folder ngắn gọn** (`LLMs`, `Computer Vision`, `RAG`, `Graph ML`, `AI Systems`, `Distributed Systems`, `Software Engineering`), đồng bộ lại `frozen_snapshot["folder_id"]` & tag cho `103` note gắn nhãn `"auto-seeded"`.
  2. `/graph`: tô màu node theo domain folder + Interactive Legend ở `All Papers` (sub-cluster colors khi lọc 1 folder), thay tên `"<Title> Cluster"` bằng topic ngắn 2–4 từ, thêm Quick Search Node & Fit/Reset View; `/writing` thêm Insert Citation Picker (`\cite{...}`) vào `references.bib`.
  3. Grounded `Sources (N)` provenance + Cold-Start **Phương án A (Tiered Grounding: Library/Graph trước → fallback `ArXiv Live`)** cho `/writing` & `/graph`.
* **Track 2C:** Follow-up `↳ ...` điền ô chat **không tự gửi** *(Ảnh 7)* + bỏ `bottom-hint-chip` tĩnh; Antigravity multi-quote inline composer/bubble *(Ảnh 8–9)*; Vision image/formula upload (**Phương án 1: private attachment + tóm tắt text lượt cũ**) & pipeline 2 bước tìm công thức trên `/graph`.
* **Track 2D:** Tạo session `/reading` 5 papers thật + Benchmark suite Dễ → Khó đo toàn diện `/reading` (1→5 bài), `/writing`, `/graph` (kèm clustering benchmark), `/notes` — đánh giá trung thực 0 gian dối.
