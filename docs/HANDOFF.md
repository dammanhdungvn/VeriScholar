# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `main` (đã merge `feat/reading-references-and-pdf-retrieval` vào `main`)
* **Tiến độ vừa hoàn thành (Smart References Table & Open-Access PDF Retrieval Milestones):**
  1. **Standardized English Status Badges (Task 1):** Tạo component `AccessStatusBadge` với từ khóa tiếng Anh (`OPEN ACCESS`, `UNVERIFIED`, `IN SESSION`, `PAYWALLED`, `ABSTRACT ONLY`, `PEER REVIEWED`), đồng bộ hóa nhãn trên thẻ tìm kiếm và bảng tham khảo.
  2. **Multi-Source Free-First OA PDF Resolver (Task 2):** Khám phá toàn văn PDF miễn phí qua OpenReview regex, ACL Anthology regex, Semantic Scholar OA API (bảo toàn tóm tắt gốc) và HTML meta tag trước khi dùng Exa AI; fallback an toàn cho file seeded trong `LocalStorageAdapter`.
  3. **UI Polish Discovery & Graph (User Refinements):** Đưa `DashboardAmbientBackground` vào `/search` (`DiscoveryPage`), chuyển thanh chọn Thư mục từ header xuống giữa nút `Papers` và bộ lọc cộng đồng trên canvas Knowledge Graph (`/graph`), và xử lý markdown abstract cho card kết quả tìm kiếm (preview 2 dòng sạch, mở rộng render Markdown chuẩn).
  4. **Smart References Table & Pagination (Task 3):** Chuyển modal tham khảo thành bảng dữ liệu 5 cột (`Document`, `Authors`, `Year`, `Status`, `Actions`) có tìm kiếm tức thì và phân trang (10, 15, 20 kết quả/trang) với kiến trúc JIT không lãng phí request.
  5. **URL Query Param Sync (Task 4):** Đồng bộ hóa trạng thái mở/đóng drawer tham khảo với tham số URL `?view=references`, bảo toàn nguyên vẹn các search params khác khi mở hoặc đóng drawer.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors, 310 files formatted).
  2. `uv run pytest` (699 tests backend & architecture boundary PASSED).
  3. `npm --prefix apps/web run test -- --run` (79 files, 445 tests frontend PASSED).
  4. `npm --prefix apps/web run build` (Vite production build PASSED).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Pure Knowledge Graph (`/graph`):** Canvas Cytoscape tương tác cao, PaperDeltaDrawer 3 giây (Foundation, Delta, Bottleneck), Ego-Graph spotlighting, header chuẩn `Knowledge Graph`, folder scope toolbar tích hợp.
* **Smart References Drawer (`/reading`):** Bảng 5 cột, client-side pagination, zero Exa calls khi mở trang, liên kết chặt chẽ với URL param `?view=references`.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Tiếp tục lắng nghe phản hồi của người dùng hoặc phát triển các tính năng tiếp theo theo lộ trình PRODUCT_NORTH_STAR.md.
