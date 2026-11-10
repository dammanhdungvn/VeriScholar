# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành (Writing Shelf Header, Minimal Placeholders, English Chats & Tasks):**
  1. **Paper Projects Header Alignment:** Đồng bộ header trang `/writing` projects với `/search` và `/library` (thanh header `h-14`, icon thương hiệu đất nung `#c15f3e` trên nền `bg-[#c15f3e]/10`, bộ đếm manuscript, ô tìm kiếm nhỏ gọn).
  2. **Minimal Modern AI Placeholders:** Chuẩn hóa toàn bộ placeholder ô tìm kiếm và khung chat AI theo phong cách tối giản (ChatGPT, Claude, Perplexity): `"Search papers..."`, `"How can I help you?"`, `"Ask a follow-up..."`, `"Ask a question..."`. Loại bỏ hoàn toàn văn bản dài dòng và tiếng Việt sót lại.
  3. **100% English Overhaul for Chats & Tasks (`/sessions`):** Đổi tiêu đề thành `"Chats & Tasks"`, tabs `"All"`, `"Reading"`, `"Writing"`, `"Graph"`, `"Archived"`, nút `"New Session"`, menu thao tác (`Open`, `Rename`, `Archive`, `Restore`, `Delete`), trạng thái trống chuẩn tiếng Anh, thời gian `"Just now"`.
  4. **High-Contrast Button Styling for "Select all":** Nâng cấp "Select all" / "Deselect all" từ text chìm thành button nổi bật có viền, nền tương phản, icon `CheckSquare` trực quan.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors, 305 files formatted).
  2. `uv run pytest` (653/653 backend & boundary tests PASSED in 53s).
  3. `npm --prefix apps/web run test` (75/75 files, 401/401 frontend tests PASSED in 24s).
  4. `npm --prefix apps/web run build` (tsc -b && vite build PASSED in 2.35s).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Sẵn sàng bàn giao hoặc tiếp tục các tinh chỉnh trải nghiệm người dùng theo phản hồi tiếp theo.
