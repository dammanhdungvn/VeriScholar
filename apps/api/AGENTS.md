# VeriScholar Backend Agent Rules (`apps/api`)

> Áp dụng cho mọi tác vụ trong `apps/api/`. Đọc kèm [`PRODUCT_NORTH_STAR.md`](../../docs/PRODUCT_NORTH_STAR.md) & [`ARCHITECTURE.md`](../../docs/ARCHITECTURE.md).

## Ràng buộc Bất biến Backend
1. **4 Mô hình Chính thức Duy nhất:** Mặc định `gpt-6-luna`; chỉ hỗ trợ UI/Agent các model `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. Khi `resolve_openai_model` chuẩn hóa fallback cho biến môi trường/legacy input, tuyệt đối không quảng bá hay mặc định model cũ (`gpt-4o`, `gpt-4o-mini`).
2. **OpenAI Responses API Schema Phẳng:** Tool definition truyền cho `client.responses.create` **bắt buộc dùng cấu trúc phẳng** `{"type": "function", "name": "...", "description": "...", "parameters": {...}}`. Cấm bọc lồng `"function": {...}` (gây `400 Missing required parameter: 'tools[0].name'`).
3. **AsyncOpenAI Client Chuẩn cho 3 Trợ Lý:** `SocraticAgent`, `GraphAgent`, `LatexCoauthorAgent` phải dùng `AsyncOpenAI` chuẩn (không inject legacy Chat Completions adapter vào luồng Responses API mới) và chuẩn hóa `get_openai_dispatch_params` (reasoning-first `gpt-6-astra`, `gpt-6.1-sol` luôn bỏ `temperature`; dual-mode `gpt-6-luna`, `gpt-6.1-terra` bỏ `temperature` khi bật `reasoning_effort` hoặc dùng `temperature=1.0` khi tắt).
4. **Tách Biệt Kiến Trúc 3 Trợ Lý:**
   * `SocraticAgent` (`/reading`): Hybrid pgvector RRF + Visual PDF + 5 tầng Toán/Kiến trúc + 2D Bbox `[x0,y0,x1,y1]`.
   * `GraphAgent` (`/graph`): PostgreSQL `graph_nodes`/`graph_edges` + Spotlight canvas + Component Taxonomy + `GraphWiki` đồng bộ hai chiều.
   * `LatexCoauthorAgent` (`/writing`): ReAct `SandboxWorkspace` + CLSI self-healing + OCC snapshot undo.
5. **Hexagonal & Multi-Tenant:** Cấm `apps.api` import ngược vào `packages/core/`; mọi query nghiệp vụ phải lọc `user_id = current_user.id` và trả `404` thay vì `403`.
6. **Tách Biệt Bookmark (`is_starred`) và Sở Hữu Thư Viện (`is_persistent`):** Cấm gán `doc.is_persistent = False` hoặc xóa thư mục/cắt tỉa đồ thị khi unstar (bỏ yêu thích) -> Star chỉ đại diện cho trạng thái `is_starred` (bookmark yêu thích). Tài liệu trong `/library` được duy trì bởi `is_persistent = True` và chỉ bị xóa khỏi thư viện khi người dùng thực hiện xóa tường minh (Trash/Delete).
7. **Hợp Đồng Langfuse Production (Observability Contract):** Cấm khởi tạo trực tiếp `Langfuse(...)` ngoài `ai_tracing_service.py`; cấm khởi tạo `AsyncOpenAI(...)` / `OpenAI(...)` ngoài `openai_client_factory.py`; cấm viết 0ms theater span (`with ai_tracing.span(...): pass`); chỉ `ai_tracing.trace()` được giữ quyền root (`is_root=True`); mọi LLM/Embedding call phải chuẩn hóa usage qua `extract_openai_usage()` (gồm `cached_tokens` & `reasoning_tokens`) và gắn `level="ERROR"|"WARNING"` + `fallback_triggered=True` khi rơi vào fallback.
8. **Không Giới Hạn `max_output_tokens` Trên 4 Workspace AI:** Cấm truyền `max_output_tokens` vào các lời gọi OpenAI Responses API trong luồng `/reading`, `/notes`, `/writing`, `/graph` (kể cả follow-up suggestions, query rewrite, memory compaction và auto-title) -> Phải để model trả lời trọn vẹn, tránh cắt cụt câu trả lời hoặc JSON UTF-8 tiếng Việt giữa chừng.
