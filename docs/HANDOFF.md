# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành (Pillar A & Pillar B - Toàn bộ 9 Yêu Cầu Nâng Cấp):**
  * **Trụ cột A (Unified Assistant UI & Omnichannel Sessions):**
    * Đồng bộ vỏ UI chatbot sang `/writing` và `/graph`: Popover căn phải chống tràn, KaTeX, trace "Suy luận", chip gợi ý, thread switcher.
    * Multi-thread chat persistence lưu PostgreSQL qua `ResearchSessionModel` (`workspace_type IN ('reading', 'writing', 'graph')`, `draft_id`, `folder_id`).
    * Sửa triệt để layout sidebar cabinet 3 vùng flex (`DashboardTaskbar.tsx`): Avatar / Profile bar không bao giờ bị che/tràn, kèm bộ lọc `Recents` Perplexity-style.
    * Trang `/sessions` quản lý session kiểu Claude: tìm kiếm, tab workspace, chọn hàng loạt (Select/Deselect all), batch archive/delete.
  * **Trụ cột B (Provenance Formula Graph, Strict Subgraph & Creative Wiki):**
    * Mở rộng bản thể luận tri thức: node types (`Formula`, `Concept`), edges (`REQUIRES`, `DERIVES_FROM`, `SOLVES_BOTTLENECK`, `DEFINED_IN`), và wiki pages (`paper`, `formula`).
    * Trích xuất & Seeder Formula DAG cho landmark papers (`Bahdanau` -> `Transformer` -> `LoRA` / `FlashAttention`, `RLHF` -> `DPO`).
    * Khóa rò rỉ thư mục `/library`: thư mục rỗng trả 0 đỉnh, BFS đệ quy thư mục con, xóa bỏ hoàn toàn fallback title `"Paper <uuid>"`.
    * Bộ lọc subgraph triệt để (`subgraphBuilder.ts`): loại bỏ hoàn toàn các node mờ đen/mất kết nối khỏi physics simulation D3, tự động tổng hợp cạnh cầu nối ảo (`BRIDGE`) nét đứt.
    * Ngăn kéo `PaperInspectionDrawer`: công thức KaTeX và bảng kết quả thực nghiệm (`Dataset | Metric | Score`).
    * Top-left Folder Scope Pill trên `/graph` (`?folder=<id>`) và shortcut `"Xem Graph ↗"` từ thẻ thư mục `/library`.
    * Creative Wiki: 4 tab (`Tất cả`, `Papers`, `Công thức & Khái niệm`, `Khoảng trống NC`), `PaperLineageDossier` (Evolution Ribbon, KaTeX Formula Stepper, `MiniEgoGraph` 1-hop), `FormulaDerivationView`, `PaperComparisonModal` so sánh đối chiếu, 1-click kích hoạt Trợ lý AI.
  * **Tách biệt Star (Yêu thích) & Persistence (Thư viện) trong `/library`:**
    * Bỏ hoàn toàn logic gán `is_persistent = False` khi unstar tài liệu; tài liệu lưu trong thư viện giữ nguyên trạng thái và thư mục, chỉ đổi icon sao.
    * Bổ sung tab ribbon `Starred` (`All Papers` | `Starred` | `Folders`) lọc nhanh các tài liệu đã đánh dấu yêu thích.
* **4 Cổng Kiểm Thử Đều XANH 100%:**
  1. `uv run ruff check apps/api packages/core && uv run ruff format --check apps/api packages/core` (PASSED).
  2. `uv run pytest` (647/647 PASSED).
  3. `npm --prefix apps/web run test` (73 files / 386 tests PASSED).
  4. `npm --prefix apps/web run build` (PASSED trong 1.72s).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Tuyệt đối tuân thủ OpenAI Responses API schema phẳng, chỉ dùng 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Ranh giới Kiến trúc (`apps/api/tests/test_architecture_boundary.py`):** Cô lập Hexagonal `packages/core`, cấm `aiosqlite/sqlite3/neo4j`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.
* **Quy tắc cô lập thư mục Graph & Wiki:** Mọi truy vấn theo folder bắt buộc phải đi qua cycle-safe BFS `get_descendant_folder_ids` và loại trừ tuyệt đối tài liệu ngoài phạm vi.

## 3. Việc Kế Tiếp
* Triển khai gói nâng cấp 8 điểm:
  1. Loại bỏ dropdown `Cuộc hội thoại` trong header chatbot `/graph` và `/writing` (quản lý tập trung qua Taskbar `Recents`).
  2. Khắc phục đè nút FAB trên `/graph` và bổ sung thanh kéo chiều rộng (Resizable Drawer) cho chatbot đồ thị.
  3. Tinh giản tối đa `ModelSelectorPopover` (Tên model, keyword tag, one-liner công năng, dấu tích `✓`).
  4. Chuyển ngữ 100% tiếng Anh học thuật trên toàn bộ giao diện người dùng frontend.
  5. Loại bỏ văn phong kể lể dài dòng, tuân thủ nghiêm ngặt chuẩn 80/20 & keyword chuyên nghiệp.
  6. Tối ưu bố cục studio sáng tạo cho `/graph` (Spotlight Canvas) và `/writing` (Focus / Typeset / Omni Studio).
  7. Xây dựng Paper Projects Shelf cho `/writing` kiểu Overleaf; cấm ghi đè code template mẫu làm mất bản thảo cũ.
  8. Chuẩn hóa typography UI sang Sans-serif hiện đại, cấm dùng font mono cho các nhãn điều hướng và tiêu đề dropdown.
