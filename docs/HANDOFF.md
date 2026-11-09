# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành (Dọn dẹp UI Slogan, Writing Starter Template & Wiki Graph Dropdown):**
  1. **Marketing Slogan Elimination:** Xóa bỏ hoàn toàn câu tiếp thị "Overleaf-grade LaTeX writing studio..." trên header `PaperProjectsShelf.tsx`, đồng bộ giao diện gọn gàng.
  2. **100% English Academic `/search` Overhaul:** Đổi "Khám phá" thành "Discovery", xóa tag thừa "arXiv • Semantic Scholar • Exa", xóa câu văn kể lể "Truy vấn dữ liệu mở...", đổi toàn bộ nút và nhãn sang tiếng Anh ("Upload PDF", "Open Access Literature", "Search Academic Literature", "Deep Read", "View Abstract", "Citations").
  3. **Minimalist Welcoming LaTeX Starter:** Thay thế bài báo giả lập tiếng Việt 106 dòng bằng template khởi đầu chuẩn mực 16 dòng tiếng Anh trong `academicTemplate.ts`.
  4. **Wiki Graph Category Dropdown Selector:** Thay thế dãy nút bấm ngang thô cứng bằng dropdown gọn gàng (`Category: [All Pages ▾]`, `Papers`, `Formulas & Concepts`, `Research Gaps`).
  5. **Zero-Junk Frontmatter Sanitization:** Bổ sung bộ lọc bóc tách sạch YAML frontmatter và header thô (`title: ... slug: ... source_document_id: ...`) trong `AcademicMarkdownRenderer` và `PaperLineageDossier`.
  6. **Cơ chế Chặn Cơ học (Zero Recurrence):** Khóa cứng danh sách cấm trong `test_architecture_boundary.py` (`test_no_engineering_brag_or_forbidden_copy_in_frontend`) và hiến pháp `.agents/AGENTS.md`.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors, 300 files formatted).
  2. `uv run pytest` (647/647 backend & boundary tests PASSED).
  3. `npm --prefix apps/web run test` (75/75 files, 399/399 frontend tests PASSED).
  4. `npm --prefix apps/web run build` (tsc -b && vite build PASSED in 2.08s).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Sẵn sàng bàn giao hoặc tiếp tục các tinh chỉnh trải nghiệm người dùng theo phản hồi tiếp theo.
