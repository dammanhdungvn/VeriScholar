# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `main`
* **Tiến độ vừa hoàn thành (Purge Wiki, Cluster Synthesis & Bibliometrics — Streamline Pure Knowledge Graph):**
  1. **Purge Bibliometrics:** Loại bỏ hoàn toàn modal và router `bibliometrics` trên cả frontend (`/library`) và backend API.
  2. **Purge Cluster Synthesis & Living Dossier:** Loại bỏ toàn bộ workspace, drawer, tab và router liên quan đến Cluster Synthesis.
  3. **Purge Graph Wiki & Streamline Pure Knowledge Graph:** Xóa bỏ chế độ Wiki Graph, các view/tabs liên quan; chuẩn hóa `/graph` thành không gian đồ thị thực thể thuần khiết (Knowledge Graph Canvas + Ego-Graph Spotlight + PaperDeltaDrawer + Socratic Graph Assistant).
  4. **Purge Wiki Backend Endpoints & Services:** Dọn sạch router `wiki.py`, services, schemas, migrations/tests liên quan trên backend API; chuẩn hóa GraphRAG về 3 chế độ (`local`, `global`, `hybrid`).
  5. **Architectural & Document Consistency:** Đồng bộ North Star, Handoff và Agent Rules; đảm bảo 100% liên kết tương đối và các quy tắc vận hành bất biến.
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
