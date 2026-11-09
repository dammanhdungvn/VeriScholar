# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành (Seeding 100 Paper, Folder Pagination, Graph Scaling & 10 AI Co-Author Drafts):**
  1. **Folder Pagination & Page Size Control in `/library`:** Backend `DocumentService.list_documents` hỗ trợ `folder_id` filter ở cấp SQL. Frontend chuyển đổi mượt mà giữa các tab/thư mục, reset về trang 1.
  2. **Authors, Year & Status Badges:** Backend `DocumentListItem` serializer trả về `authors` và `publication_year`. Frontend `/library` hiển thị đầy đủ tác giả, năm và huy hiệu trạng thái sống động (completed: xanh lá, indexing: vàng, failed: đỏ).
  3. **Page Size Selector Options:** Chuyển cỡ trang mặc định thành 15 bài báo, với các tùy chọn `[15, 30, 50, 100]`.
  4. **Seeding 100 Landmark Papers across 5 Folders:** Nạp 100 bài báo kinh điển kèm CAS PDF blobs, chunks, 112 graph nodes và 187 citation edges cho tài khoản `dungdam.gg15@gmail.com`.
  5. **Knowledge Graph & GraphAgent Verification:** `/api/v1/library/graph` phản hồi nhanh (<250ms) với >100 nodes/edges; `GraphAgent` tổng hợp chuỗi tiến hóa Attention $\rightarrow$ MoE và phân tích điểm nghẽn bộ nhớ $O(N^2)$ / KV-cache chính xác.
  6. **10 Papers Authored via `LatexCoauthorAgent`:** Khởi tạo và biên soạn 10 bản thảo học thuật hoàn chỉnh (Abstract, Sections, Equation, Booktabs Table, BibTeX) hoàn toàn qua AI Co-Author sandbox actuators (`write_file`), nâng cấp lên version 2 và biên dịch thành công qua Overleaf CLSI.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors, 305 files formatted).
  2. `uv run pytest` (653/653 backend & boundary tests PASSED).
  3. `npm --prefix apps/web run test` (75/75 files, 401/401 frontend tests PASSED).
  4. `npm --prefix apps/web run build` (tsc -b && vite build PASSED in 2.12s).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Sẵn sàng bàn giao hoặc tiếp tục các tinh chỉnh trải nghiệm người dùng theo phản hồi tiếp theo.
