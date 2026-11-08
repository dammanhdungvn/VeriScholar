# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Tiến độ vừa hoàn thành:**
  * **Backend OpenAI Responses API 400 Fixed:** Cả 3 trợ lý (`SocraticAgent`, `GraphAgent`, `LatexCoauthorAgent`) và `sandbox_tools.py` đều dùng tool schema phẳng (`{"type": "function", "name": ..., "description": ..., "parameters": ...}`), kèm fallback nested schema cho Chat Completions.
  * **Deps Client Injection Fixed:** `get_draft_service()` inject trực tiếp `AsyncOpenAI` client chuẩn Responses API thay vì adapter cũ.
  * **Model & Reasoning Normalization:** Chuẩn hóa toàn bộ model fallback về `resolve_openai_model` (`gpt-6-luna` mặc định), normalize `reasoning_effort` ("low", "medium", "high" hoặc bỏ qua khi "off"/"none").
  * **Đồng bộ Vỏ UI 3 Trợ Lý:**
    * `WritingAssistantPane.tsx`: `align="left"` chống tràn sang trái; lưu bền vững hội thoại `localStorage` (`verischolar_writing_chat_${draftId}`).
    * `GraphAssistantPane.tsx`: Bỏ `<select>`, tích hợp `<ModelSelectorPopover>` (4 canonical GPT-6) + `<ReasoningPopover>` + `<AcademicMarkdownRenderer>` + lưu bền vững hội thoại `localStorage` (`verischolar_graph_chat_${folderId || "root"}`).
    * `WikiGraphWorkspaceView.tsx`: Thêm floating FAB button (`data-testid="graph-assistant-fab"`) mở lại trợ lý khi thu gọn.
* **4 Cổng Kiểm Thử Đều XANH 100%:**
  1. `uv run ruff check .agents/hooks . && uv run ruff format --check .agents/hooks .` (PASSED).
  2. `uv run pytest` (618/618 PASSED).
  3. `npm --prefix apps/web run test` (64 files / 309 tests PASSED).
  4. `npm --prefix apps/web run build` (PASSED).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **3 Trợ lý AI (`/reading`, `/graph`, `/writing`):** Tuyệt đối tuân thủ OpenAI Responses API schema phẳng, chỉ dùng 4 canonical models: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Không đưa model cũ (`gpt-4o`, `claude-3-5-sonnet`) vào UI hay default.
* **Ranh giới Kiến trúc (`apps/api/tests/test_architecture_boundary.py`):** Cô lập Hexagonal `packages/core`, cấm `aiosqlite/sqlite3/neo4j`, cấm URL `file:///` trong Markdown, các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp
* Tiếp tục hoàn thiện các tính năng mở rộng theo bản đồ 23 Painpoints trong [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) (GraphWiki multi-hop synthesis, LaTeX diff preview & compile logs refinement).
