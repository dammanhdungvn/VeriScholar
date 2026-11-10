# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành (Header Counts, Starred Tab Removal & Accurate Pagination, VPS Deploy):**
  1. **Paper Projects & Library Header Alignment:** Loại bỏ dòng count subtitle nằm dưới tiêu đề, thay bằng pill badge `[15]` và `[102]` cùng hàng tiêu đề, chuẩn single-line (`h-14`) đồng bộ tuyệt đối với `/search`.
  2. **Removed Redundant Starred Tab & Added Inline Filter:** Tối giản tab thư viện chỉ còn `All Papers` và `Folders`. Thêm nút lọc `[★ Starred]` trực tiếp trong `All Papers`.
  3. **Decoupled is_starred & Starred 0-Count Pagination Fix:** Backend phân biệt độc lập `is_starred` và `is_persistent`. Ẩn thanh phân trang ảo khi không có bài viết (0 papers), thêm Empty State *"No starred papers yet"*.
  4. **Deploy thành công lên Live VPS:** Đã deploy và verify HTTP 200 tại `https://verischolar.duckdns.org`.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors, 305 files formatted).
  2. `uv run pytest` (653/653 backend & boundary tests PASSED in 54s).
  3. `npm --prefix apps/web run test` (75/75 files, 403/403 frontend tests PASSED in 22s).
  4. `npm --prefix apps/web run build` (tsc -b && vite build PASSED in 1.97s).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Sẵn sàng bàn giao hoặc tiếp tục các tinh chỉnh trải nghiệm người dùng theo phản hồi tiếp theo.
