# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `main`
* **Tiến độ vừa hoàn thành (Clean Repository Refactoring Milestones):**
  1. **Superpowers Isolation & Clutter Purge (Task 1):** Cô lập `docs/superpowers/` cục bộ qua `.gitignore` (untracked khỏi git index, lưu toàn bộ trên đĩa) và dọn sạch 18 log rác tại root.
  2. **Frontend Graph Realignment (Task 2):** Di chuyển `apps/web/src/features/wiki` sang `apps/web/src/features/graph`, đổi tên `KnowledgeGraphPage`, `KnowledgeGraphWorkspaceView`, `useKnowledgeGraphStore`, cập nhật route `/graph` và toàn bộ 78 test files Vitest.
  3. **Backend Test & Dead Code Cleanup (Task 3):** Đổi tên `test_folder_scoped_graph.py`, xóa bỏ `test_latex_coauthor_agent_legacy.py`, gỡ bỏ hoàn toàn dead tool `open_wiki_section` trong `GraphAgent` và cập nhật backend test suite.
  4. **Master README & Living Architecture Sync (Task 4):** Đại tu `README.md` chuẩn VeriScholar 2.0 (4 Core Spaces, Clean Architecture, 4 Verification Gates, zero `file:///` URLs), đồng bộ hóa `.agents/AGENTS.md` và `docs/HANDOFF.md`.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors).
  2. `uv run pytest` (684+ tests backend & architecture boundary PASSED).
  3. `npm --prefix apps/web run test -- --run` (78 files, 431+ tests frontend PASSED).
  4. `npm --prefix apps/web run build` (Vite production build PASSED).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Pure Knowledge Graph (`/graph`):** Canvas Cytoscape tương tác cao, PaperDeltaDrawer 3 giây (Foundation, Delta, Bottleneck), Ego-Graph spotlighting, không redirect sang `/reading` khi click canvas node.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp (Task 5)
* Chạy toàn bộ 4 Verification Gates xác thực cuối cùng, push lên `origin/main` và chạy `bash scripts/deploy_to_vps.sh --fast`.
