# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành:**
  * **Redesign Trang Khám phá (`/search` & `/discovery`) - Phương án Warm Academic Minimalist:**
    * Hero centered layout khi chưa có query: typography serif ấm áp, search bar trung tâm bóng mờ thanh lịch, chip gợi ý đề tài nghiên cứu.
    * Curated 2x2 Landmark Papers Showcase (`Attention Is All You Need`, `Direct Preference Optimization`, `Retrieval-Augmented Generation`, `ResNet`): hiển thị tag, trực giác 1 dòng, 1-click "Mở Đọc Sâu" (trực tiếp tạo session và chuyển trang `/reading/{id}`) và "Xem liên quan".
    * Thanh tìm kiếm sticky trên top khi có kết quả hoặc đang tải kèm bộ lọc Filter Pills (Tất cả, Open Access PDF, Đã bình duyệt).
    * Nút "Trang khám phá" đưa người dùng trở lại màn hình Hero bất cứ lúc nào.
  * **Backend & 3 Trợ Lý AI Đã Chuẩn Hóa:** OpenAI Responses API schema phẳng, client injection, normalize reasoning, persist chat localStorage.
* **4 Cổng Kiểm Thử Đều XANH 100%:**
  1. `uv run ruff check .agents/hooks . && uv run ruff format --check .agents/hooks .` (PASSED).
  2. `uv run pytest` (619/619 PASSED).
  3. `npm --prefix apps/web run test` (64 files / 312 tests PASSED).
  4. `npm --prefix apps/web run build` (PASSED trong 2.38s).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Tuyệt đối tuân thủ OpenAI Responses API schema phẳng, chỉ dùng 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Giao diện Discovery/Search:** Trải nghiệm Warm Academic Minimalist, hỗ trợ cả Open Access PDF và Abstract Only, phân luồng mở phiên đọc an toàn qua `discoveryApi.openReading`.
* **Ranh giới Kiến trúc (`apps/api/tests/test_architecture_boundary.py`):** Cô lập Hexagonal `packages/core`, cấm `aiosqlite/sqlite3/neo4j`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Tiếp tục hoàn thiện các tính năng mở rộng theo bản đồ 23 Painpoints trong [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) (GraphWiki multi-hop synthesis, LaTeX diff preview & compile logs refinement).
