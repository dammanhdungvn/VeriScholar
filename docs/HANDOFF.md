# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `fix/reference-table-layout` (đang hoàn thiện chuỗi nâng cấp Reference Table / PDF Reader mượt mà + Overleaf-style Repo Assets & Chat Reliability trên `/writing` và `/graph`).
* **Tiến độ vừa hoàn thành:**
  1. **Reference Modal & PDF Reading UX (`/reading`):** Chuẩn hóa giao diện danh sách Reference đồng bộ My Library (thêm nút Star lưu bài + badge PDF), phân giải chính xác tài liệu tham khảo (tránh nuốt Appendix không tiêu đề, tách đúng Author-Year, không cắt cụt tên tác giả có chữ viết tắt tên đệm, gắn nhãn `unverified` khi thiếu link PDF), ổn định cuộn trang & phóng to/thu nhỏ mượt mà trên `PdfCanvasViewer`.
  2. **Overleaf-style Repo Upload & PostgreSQL Assets (`/writing`):** Hỗ trợ upload file LaTeX (`.png, .jpg, .jpeg, .webp, .pdf, .eps, .bib, .cls, .sty, .tex, .bst`), thư mục (`webkitdirectory` & kéo thả đệ quy), và `.zip` giải nén giữ nguyên cấu trúc thư mục tương đối vào `draft_assets` + đĩa; bỏ ép caption `"Biểu đồ ..."` và nút `+ Chèn vào bài`; hiển thị cây thư mục trong `WritingSidebar`.
  3. **PDF Compile Lock & Preview Stability (`/writing`):** Thêm lock theo `draft_id` ở `CLSILatexCompiler` và `DraftService.get_draft_preview_pdf`, bỏ prefetch raw `/preview.pdf` trước khi có blob hợp lệ, xóa `loadError` khi biên dịch thành công và hiển thị rõ lỗi LaTeX.
  4. **AI Chat Thread Preservation & Sandbox Assets (`/writing`, `/graph`):** Sửa lỗi mất tin nhắn đang stream khi `onThreadCreated` đồng bộ `?thread=`, xử lý lỗi SSE và cho phép dừng sinh nội dung, hỗ trợ `LatexCoauthorAgent` nạp file từ `storage_path`.
* **Xác minh:** Chạy đầy đủ 4 cổng sau chỉnh sửa cuối cùng.

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Flat Responses API schema, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Zero-key fallback hoạt động qua `mock_llm.py`.
* **Pure Knowledge Graph (`/graph`):** Canvas Cytoscape, `PaperDeltaDrawer`, Ego-Graph spotlighting, header chuẩn `Knowledge Graph`.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, bảo toàn hợp đồng upload & kiểm tra định dạng LaTeX an toàn.

## 3. Việc Kế Tiếp
* Review diff trên nhánh `fix/reference-table-layout` và commit/merge vào nhánh chính theo nhu cầu người dùng.
