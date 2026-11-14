# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/opensource-readiness` (Spec 12 hoàn thành toàn diện, sẵn sàng review/merge vào `main`).
* **Tiến độ vừa hoàn thành (Open-Source Readiness Milestones — Tasks 1–5):**
  1. **Community Standards & Docs (Task 1):** Bổ sung `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `docs/ARCHITECTURE.md`, GitHub issue/PR templates, chuẩn hóa giấy phép MIT trong `package.json`.
  2. **OSS Hygiene & Secret Scrubbing (Task 2):** Loại bỏ email/IP/domain cá nhân khỏi cấu hình, hợp nhất `.env.example`, gia cố CD fork-safe.
  3. **Zero-API-Key Local Dev (`LLM_PROVIDER=mock`, Task 3):** Mock LLM adapter thông minh tự nâng cấp khi có BYOK/OpenAI key cho cả 3 trợ lý (`/reading`, `/graph`, `/writing`), chặn nghiêm ngặt trên production.
  4. **Unified Storage & One-Command Seed (Task 4):** Đồng bộ `CAS_STORAGE_ROOT`/`STORAGE_DIR`, hỗ trợ `make seed` và `scripts/start-project.sh --seed` với cơ chế `--if-empty`.
  5. **Full-Stack Docker Compose (`--profile full`, Task 5):** Thêm profile `full` (API + Web) vào `docker-compose.yml`, tối ưu `deploy/Dockerfile.api` với `ARG INSTALL_TEXLIVE=false`, giữ infra cô lập khi chạy `docker compose up -d`.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors, formatted).
  2. `uv run pytest` (711 tests backend & boundary PASSED).
  3. `npm --prefix apps/web run test -- --run` (79 files, 445 tests frontend PASSED).
  4. `npm --prefix apps/web run build` (Vite production build PASSED).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Flat Responses API schema, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Zero-key fallback hoạt động mượt mà qua `mock_llm.py`.
* **Pure Knowledge Graph (`/graph`):** Canvas Cytoscape, PaperDeltaDrawer, Ego-Graph spotlighting, header chuẩn `Knowledge Graph`.
* **Docker Compose Multi-Profile:** `docker compose up -d` chỉ bật postgres/redis; `docker compose --profile full up --build` khởi chạy toàn bộ 4 services kèm tự động seed data.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Mở Pull Request từ `feat/opensource-readiness` vào `main` và gắn tag release MVP đầu tiên cho cộng đồng.
