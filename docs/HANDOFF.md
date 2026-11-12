# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `main`
* **Tiến độ vừa hoàn thành (Frontend UI/UX Cosmic Galaxy Refinements):**
  1. **Knowledge Graph (`/graph`):** Header badge pill "KNOWLEDGE GRAPH", consolidated controls dropdown, dynamic legend node counts, và trợ lý AI mặc định thu gọn dạng FAB.
  2. **Galaxy Physics & Idle Twinkle:** Bounding force simulation chống trôi node, hiệu ứng ánh sao nhấp nháy thiên hà (idle twinkle pulse) và elevated metrics pill.
  3. **Paper Projects (`/writing`):** Loại bỏ word count ở status bar, tinh chỉnh typography và tích hợp cosmic ambient background đồng bộ.
  4. **My Library (`/library`):** Header icon badge màu đất nung (terracotta), badge phân loại tài liệu đa sắc trong bảng và cosmic ambient background.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors).
  2. `uv run pytest` (Backend & boundary tests PASSED).
  3. `npm --prefix apps/web run test` (Frontend unit tests PASSED).
  4. `npm --prefix apps/web run build` (Vite production build PASSED).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Pure Knowledge Graph (`/graph`):** Canvas Cytoscape tương tác cao, PaperDeltaDrawer 3 giây (Foundation, Delta, Bottleneck), Ego-Graph spotlighting, không redirect sang `/reading` khi click canvas node.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Khi người dùng bật VPS (hoặc muốn deploy lên VPS), chạy `bash scripts/deploy_to_vps.sh` để cập nhật bản build mới nhất lên `https://verischolar.duckdns.org`.
