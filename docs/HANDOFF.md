# VeriScholar — Session State Handoff

> **Quy tắc:** Tối đa ~60 dòng. Luôn đọc cùng [`.agents/AGENTS.md`](../.agents/AGENTS.md) và [`PRODUCT_NORTH_STAR.md`](./PRODUCT_NORTH_STAR.md) trước khi sửa code. Cập nhật đè mỗi khi hoàn thành task hoặc trước khi đổi model/session.

## 1. Trạng thái & Điểm neo Hiện tại
* **Nhánh Git:** `feat/production-rag-langfuse-graphrag-coauthor`
* **Cơ sở trước đợt nâng cấp Anti-Amnesia:** Đã trang bị hệ thống Hiến pháp `AGENTS.md`, `PRODUCT_NORTH_STAR.md`, `HANDOFF.md`, cập nhật kỹ năng sạch mô hình cũ, và `.agents/hooks.json` (`SessionStart`, `PreInvocation`, `PostToolUse`, `Stop`).
* **Máy chủ Dev Local (nếu chạy):** Backend FastAPI `:8000` (`uv run --package api api`) · Frontend Vite `:5173` (`npm run dev`).

## 2. Hệ thống Đang Ổn Định — Cấm Làm Hỏng (Protected Invariants)
* **`SocraticAgent` (`/reading`):** Chạy chuẩn OpenAI Responses API với tool schema phẳng, `ModelSelectorPopover` 4 model GPT-6 (`gpt-6-luna` mặc định), `ReasoningPopover` và `AcademicMarkdownRenderer`.
* **Ranh giới Kiến trúc (`apps/api/tests/test_architecture_boundary.py`):** Cô lập Hexagonal `packages/core`, cấm `aiosqlite/sqlite3/neo4j`, cấm URL `file:///` trong Markdown, và các cổng kiểm tra Agent Harness.

## 3. Việc Kế Tiếp Ngay Bây Giờ (Verified Bugfixes & UI Alignment)
Sau khi xác nhận toàn bộ 4 Cổng Kiểm Thử xanh, ưu tiên thực hiện đúng 3 hạng mục đã xác minh nguyên nhân gốc trên mã nguồn:

1. **Sửa lỗi OpenAI Responses API 400 ở `/graph` (`apps/api/src/api/agents/graph_agent.py`):**
   * *Nguyên nhân:* `get_openai_tool_definitions()` đang trả schema lồng kiểu Chat Completions (`{"type": "function", "function": {"name": ...}}`), gây lỗi `Error code: 400 - Missing required parameter: 'tools[0].name'` khi gọi `client.responses.create`.
   * *Yêu cầu:* Chuyển về Responses API tool schema phẳng (`{"type": "function", "name": ..., "description": ..., "parameters": ...}`) + giữ sạch logic tool execution + test phủ đầy đủ.
2. **Sửa lỗi 400 ở `/writing` (`apps/api/src/api/deps.py`, `latex_coauthor_agent.py`, `sandbox_tools.py`):**
   * *Nguyên nhân:* `deps.py` đang inject legacy `OpenAIChatCompletionsAdapter` thay vì `AsyncOpenAI` client chuẩn Responses API; cần kiểm tra lại tool schema phẳng + model/reasoning normalization.
   * *Yêu cầu:* Dùng `AsyncOpenAI` cho `LatexCoauthorAgent`, chuẩn hóa tool schema phẳng, đảm bảo fallback/SSE/OCC hoạt động thông suốt.
3. **Đồng bộ Vỏ UI 3 Trợ Lý (`/graph` & `/writing` khớp chuẩn `/reading`):**
   * `GraphAssistantPane.tsx`: Bổ sung Header đồng bộ + nút `✕` thu gọn/hiện bóng chat FAB + `ModelSelectorPopover` đúng 4 model GPT-6 (`gpt-6-luna` default) + `ReasoningPopover` + `AcademicMarkdownRenderer` + lưu bền vững hội thoại.
   * `WritingAssistantPane.tsx`: Sửa lỗi `ModelSelectorPopover` bị cắt mép trái (`align`) + giữ bền vững lịch sử chat khi chuyển route/bản thảo.
   * Kiểm chứng E2E thực tế trên UI đang chạy kết hợp 4 Cổng Kiểm Thử.
