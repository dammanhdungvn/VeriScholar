# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành (Toàn bộ 8 Điểm Nâng Cấp International Academic Studio Parity):**
  1. **Omnichannel Chatbot Standby Parity:** Loại bỏ dropdown lồng "Cuộc hội thoại" khỏi chatbot `/graph` và `/writing`; mặc định vào chế độ Standby Mode sạch sẽ; chỉ tạo session chính thức khi user gửi prompt đầu tiên; quản lý lịch sử duy nhất từ sidebar Taskbar `Recents`.
  2. **Draggable Resizing & Non-overlapping Ergonomics:** Nâng vị trí floating FAB trên `/graph` (`bottom-20 right-6`) tách biệt hoàn toàn dock zoom/reload; bổ sung thanh kéo chiều rộng resizable (320px–850px) cho Graph Assistant Drawer đồng nhất với `/writing`.
  3. **Radical Minimalism Model Selector:** Tinh giản triệt để `ModelSelectorPopover` chỉ gồm Tên Model, Tag Keyword, One-liner công năng bằng tiếng Anh, và dấu tích `✓` cho model đang hoạt động; loại bỏ triệt để giá tiền, context window, cutoff lines.
  4. **100% International Academic English:** Chuyển ngữ toàn bộ UI frontend sang tiếng Anh học thuật ("Papers", "Discovery", "Library", "Sessions", "Research Gaps", "Knowledge Graph", "AI Assistant", etc.).
  5. **Anti-Narrative Copy & 80/20 Standard:** Xóa bỏ toàn bộ văn phong kể lể giải thích thuật toán, chuẩn hóa nhãn công cụ ngắn gọn, chuyên nghiệp.
  6. **Ergonomic Studio Modes:** Hỗ trợ chuyển đổi chế độ làm việc linh hoạt trên `/writing` ("Focus Drafting: Code + AI", "Typeset & Preview: Code + PDF", "Omni Studio: 3-Pane", "Code Only", "PDF Only") và `/graph` (Spotlight Canvas vs Split View).
  7. **Overleaf-Grade Paper Projects Shelf:** Trang `/writing` hiển thị kho bài viết với tìm kiếm, ước lượng từ, thời gian sửa đổi, export `.tex`, xóa bài viết, và nút "+ New Paper"; cấm tuyệt đối việc ghi đè template mẫu làm mất code bản thảo cũ; tự động lưu debounced (2000ms) lên PostgreSQL với chỉ báo "Saved ✓".
  8. **Crisp Sans Typography:** Thay thế toàn bộ `font-mono` trên các nhãn điều hướng, tiêu đề dropdown ("Workspace Scope") bằng font Sans hiện đại; font mono chỉ dùng độc quyền cho LaTeX code, KaTeX và bảng dữ liệu.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (PASSED).
  2. `uv run pytest apps/api/tests/test_library_endpoints.py apps/api/tests/test_architecture_boundary.py` (32/32 PASSED).
  3. `npm --prefix apps/web run test -- --run` (74/74 files, 397/397 tests PASSED).
  4. `npm --prefix apps/web run build` (tsc -b && vite build PASSED).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Sẵn sàng bàn giao hoặc tiếp tục các tinh chỉnh trải nghiệm người dùng theo phản hồi tiếp theo.
