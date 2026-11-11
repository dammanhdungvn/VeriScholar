# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành (Cognitive GraphRAG & Living Synthesis, 7 Tasks + Review Fix + Entity Resolution):**
  1. **3-Tier Metadata Extraction Pipeline:** Tự động điền `authors` và `publication_year` trên `/library` qua PyMuPDF XMP, arXiv/DOI regex lookups, và gpt-6-luna fallback.
  2. **Epistemic Graph Ontology & Semantic Edges:** Loại bỏ công thức toán rời rạc; thay bằng quan hệ nhận thức (`EXTENDS`, `CHALLENGES`, `SOLVES`, `COMPETES`) từ ngữ cảnh trích dẫn.
  3. **3-Second Technical Delta Engine:** Drawer 3-giây trích xuất 3 thẻ nhận thức (Inherited Foundation, Breakthrough Delta, Unsolved Bottleneck) cùng 1-hop lineage; không còn tự động redirect sang `/reading` khi click canvas node.
  4. **Living Synthesis Dossier:** Hợp nhất Wiki Graph vào hồ sơ tổng hợp cụm đề tài sống động (literature review Markdown/KaTeX + trade-off matrix + open frontiers).
  5. **Ego-Graph Spotlight Canvas:** Đổi màu ánh sáng trực quan (Blue = Ancestor/Outbound, Teal = Descendant/Inbound, 15% opacity dimming cho node ngoại vi); gọt bỏ hoàn toàn nút Formulas & Benchmarks thừa.
  6. **Graph Entity Resolution & Edge Remapping:** Tự động hợp nhất duplicate paper nodes (từ reference extraction vs upload/seed) về 1 Primary Node duy nhất và re-map toàn bộ citation edges.
* **4 Cổng Xác Minh Bắt Buộc Đều XANH 100%:**
  1. `uv run ruff check . && uv run ruff format --check .` (0 errors, 315 files formatted).
  2. `uv run pytest` (703/703 backend & boundary tests PASSED in 55s).
  3. `npm --prefix apps/web run test` (80/80 files, 443/443 frontend tests PASSED in 23s).
  4. `npm --prefix apps/web run build` (tsc -b && vite build PASSED in 1.71s).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** OpenAI Responses API schema phẳng, 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ vào UI hay default.
* **Bảo vệ Bản thảo Người dùng:** Không bao giờ ghi đè nội dung draft bằng template mặc định khi reload hoặc chuyển đổi chế độ.
* **Ranh giới Kiến trúc:** Cô lập Hexagonal `packages/core`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Khi người dùng bật VPS (hoặc muốn deploy lên VPS), chạy `bash scripts/deploy_to_vps.sh` để cập nhật bản build mới nhất lên `https://verischolar.duckdns.org`.
