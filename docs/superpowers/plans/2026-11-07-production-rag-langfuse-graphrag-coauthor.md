# Production RAG, Langfuse Tracing, GraphRAG & ReAct Co-Author Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Triển khai nâng cấp toàn diện chất lượng RAG học thuật (Production-Grade Deep Research RAG), chuẩn hóa cây vết Langfuse phân cấp 16 trường siêu dữ liệu, phục hồi và tự động hóa GraphRAG (đủ 5 chế độ), và sửa toàn bộ lỗi backend/frontend của ReAct Co-Author Agent viết bài báo khoa học.

**Architecture:** Tách biệt logic theo Kiến trúc Lục giác (Hexagonal Architecture) và mô hình Modular Skill Subgraph. Chuẩn hóa `knowledge_base.ragflow` thành contract 16 trường. Bổ sung `SemanticRerankerService` (FlashRank ONNX) vào luồng chính, tự động kích hoạt ingestion đồ thị khi tải tài liệu, sửa lỗi xác thực `SecretStr` và hoàn thiện vòng lặp ReAct Agent đa công cụ với bộ nhớ ngữ cảnh và đồng bộ OCC frontend.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0 Async, PostgreSQL 16 + pgvector, Langfuse Python SDK, FlashRank, React 19, TypeScript, Vite, Tailwind CSS, Zustand.

**Spec:** [`docs/specs/10-production-rag-langfuse-graphrag-coauthor-spec.md`](../../specs/10-production-rag-langfuse-graphrag-coauthor-spec.md)

## Global Constraints

- Lập trình hướng kiểm thử (TDD bắt buộc): Viết test đỏ trước $\rightarrow$ Viết code xanh tối thiểu $\rightarrow$ Refactor.
- Không import web framework hay ORM vào `packages/core/`.
- Mọi liên kết Markdown nội bộ phải dùng đường dẫn tương đối (Relative Markdown Links Only), tuyệt đối cấm URL `file://...`.
- Tối giản 80/20, loại bỏ văn mẫu, thuật ngữ kỹ thuật rườm rà (#hex, AES, HMAC) trên giao diện.
- Sau mỗi bước `git commit` thành công, bắt buộc chạy `bash scripts/deploy_to_vps.sh --fast` (In-Plan VPS Sync Protocol).
- Trước khi hoàn tất, đảm bảo vượt qua 4 Cổng Xác Minh Bắt Buộc (ruff check & format, pytest, npm test, npm build).

## Review Focus

1. **Reranker bypass on hybrid search:** Khi PostgreSQL trả về chunk, `SemanticRerankerService` phải được chạy trực tiếp trên Top-20 ứng viên thay vì bị rơi vào nhánh `else`.
2. **Equation multiline truncation:** Khi truy vấn công thức toán học, không được gán cứng `max_cosine_sim = 1.0`, phải giữ độ tương đồng thực tế và luôn mở rộng cửa sổ `[i-1, i+1]` cho các phương trình nhiều dòng.
3. **Ghost Transformer fallback on CRAG abstention:** Khi `crag_abstain = True`, phản hồi từ chối phải tham chiếu tên bài báo đang mở trong phiên, tuyệt đối không trả về thông số $N=6, d_{\text{model}}=512$ của bài Vaswani 2017.
4. **SecretStr Bearer token leak/auth error:** `settings.OPENAI_API_KEY.get_secret_value()` phải được dùng trong `deps.py` để không gửi header `Authorization: Bearer **********`.
5. **OCC version conflict & duplicate tokens on writing stream:** Frontend không được cộng dồn token khi nhận sự kiện `done`, và phải cập nhật `draft.version`, `previous_snapshot` và làm mới blob preview PDF ngay khi AI sửa xong bài.

---

### Task 1: Chuẩn Hóa Cấu Trúc Payload Langfuse 16 Trường & Traced HTTP Helper

**Files:**
- Modify: `apps/api/src/api/services/ai_tracing_service.py`
- Test: `apps/api/tests/unit/test_ai_tracing_ragflow_schema.py`

**Interfaces:**
- Produces: `format_ragflow_chunks(chunks: list[dict]) -> list[dict]`: Chuẩn hóa 16 trường siêu dữ liệu cho mỗi chunk (`chunk_id`, `doc_id`, `docnm_kwd`, `page_citation`, `positions`, `content_ltks`, `content_with_weight`, `similarity`, `term_similarity`, `vector_similarity`, v.v.).
- Produces: `traced_post(client, url, headers, json_payload, span)`: Wrapper gọi HTTP POST có ghi nhận status code, latency và usage thật từ phản hồi.

- [ ] **Step 1: Write the failing unit test for 16-field RAGFlow chunk schema formatter**

```python
# apps/api/tests/unit/test_ai_tracing_ragflow_schema.py
import pytest
from api.services.ai_tracing_service import format_ragflow_chunks

def test_format_ragflow_chunks_contains_all_16_fields():
    raw_chunks = [{
        "chunk_id": "c1",
        "document_id": "d1",
        "document_title": "Paper A",
        "page_number": 3,
        "content": "Scaled Dot-Product Attention",
        "bounding_boxes": [[0.1, 0.2, 0.8, 0.4, 3]],
        "cosine_sim": 0.85,
        "fts_score": 0.60,
        "rerank_score": 0.90,
    }]
    formatted = format_ragflow_chunks(raw_chunks, kb_id="sess_1", kb_name="Transformer Session")
    assert len(formatted) == 1
    item = formatted[0]
    expected_fields = [
        "chunk_id", "doc_id", "doc_type_kwd", "docnm_kwd", "image_id",
        "important_kwd", "kb_id", "kb_name", "mom_id", "page_citation",
        "positions", "content_ltks", "content_with_weight", "similarity",
        "term_similarity", "vector_similarity"
    ]
    for field in expected_fields:
        assert field in item, f"Missing field: {field}"
    assert item["chunk_id"] == "c1"
    assert item["page_citation"] == [3]
    assert item["similarity"] == 0.90
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_ai_tracing_ragflow_schema.py -v`  
Expected: FAIL with `ImportError: cannot import name 'format_ragflow_chunks'`

- [ ] **Step 3: Implement `format_ragflow_chunks` in `ai_tracing_service.py`**

Triển khai hàm chuẩn hóa dữ liệu 16 trường, tự động trích xuất từ khóa cho `content_ltks`, định dạng `content_with_weight` kèm tiêu đề tài liệu, và chuẩn hóa các điểm số tương đồng.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_ai_tracing_ragflow_schema.py -v`  
Expected: PASS

- [ ] **Step 5: Commit and Sync VPS**

```bash
git add apps/api/src/api/services/ai_tracing_service.py apps/api/tests/unit/test_ai_tracing_ragflow_schema.py
git commit -m "feat(tracing): add 16-field ragflow observation formatter"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 2: Khắc Phục Lỗi RAG Retrieval Luồng Chính & Semantic Reranking

**Files:**
- Modify: `apps/api/src/api/services/session_chat_service.py:1760-2035`
- Test: `apps/api/tests/test_session_hybrid_rag_chat.py`

**Interfaces:**
- Consumes: `SemanticRerankerService.rerank(query, candidates, top_k)`
- Modifies: `SessionChatService.retrieve_and_prepare_context()`: Chạy Reranker trực tiếp trên kết quả PostgreSQL RRF, không gán cứng `max_cosine_sim = 1.0` cho công thức toán, hỗ trợ FTS Tiếng Anh/Tiếng Việt, và tính điểm CRAG chuẩn xác.

- [ ] **Step 1: Write the failing test for mandatory reranking on hybrid results and multiline equation window expansion**

```python
# In apps/api/tests/test_session_hybrid_rag_chat.py
@pytest.mark.asyncio
async def test_retrieve_and_prepare_context_executes_reranker_and_expands_equation(mock_db, mock_reranker):
    # Setup candidate chunks containing an equation formula query
    # Verify that mock_reranker.rerank was called and adjacent chunks [i-1, i+1] are retained
    pass
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/test_session_hybrid_rag_chat.py -k test_retrieve_and_prepare_context_executes_reranker -v`  
Expected: FAIL

- [ ] **Step 3: Implement reranking and multiline formula expansion in `session_chat_service.py`**

- Đưa lời gọi `self.reranker_service.rerank()` lên trước khối cắt tỉa Top-K trong `retrieve_and_prepare_context()`.
- Bỏ lệnh gán `max_cosine_sim = 1.0` ở các nhánh `_detect_formula_query` và `_detect_target_section`.
- Đảm bảo các truy vấn công thức toán luôn được mở rộng chunk liền kề qua `_fetch_adjacent_chunks`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_session_hybrid_rag_chat.py -k test_retrieve_and_prepare_context_executes_reranker -v`  
Expected: PASS

- [ ] **Step 5: Commit and Sync VPS**

```bash
git add apps/api/src/api/services/session_chat_service.py apps/api/tests/test_session_hybrid_rag_chat.py
git commit -m "fix(rag): enforce semantic reranking on hybrid search and prevent formula truncation"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 3: Tái Cấu Trúc Cây Node Langfuse Trong Deep Research RAG (`session_chat`)

**Files:**
- Modify: `apps/api/src/api/services/session_chat_service.py:2700-3300`
- Test: `apps/api/tests/test_session_chat_langfuse_hierarchy.py`

**Interfaces:**
- Consumes: `format_ragflow_chunks` từ `AITracingService`
- Modifies: `SessionChatService._stream_chat_generator()`: Triển khai cây node phân cấp `admit_turn` $\rightarrow$ `task_decomposer` $\rightarrow$ `tool_discoverer` $\rightarrow$ `plan_trigger` $\rightarrow$ `capability:<skill>` $\rightarrow$ `subgraph:<skill>` $\rightarrow$ `turn.closing`. Bổ sung `"stream_options": {"include_usage": True}` để trích xuất token thật. Loại bỏ văn mẫu Transformer khi `crag_abstain = True`.

- [ ] **Step 1: Write the failing test verifying full hierarchical trace tree on session chat**

```python
# apps/api/tests/test_session_chat_langfuse_hierarchy.py
import pytest
from unittest.mock import MagicMock

@pytest.mark.asyncio
async def test_session_chat_emits_full_trace_hierarchy():
    # Verify span creation for admit_turn, task_decomposer, tool_discoverer, plan_trigger,
    # capability:<skill>, knowledge_base.ragflow (with 16 fields), and synthesize
    pass
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/test_session_chat_langfuse_hierarchy.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement hierarchical tracing & skill routing in `session_chat_service.py`**

- Tổ chức luồng stream theo đúng các span/chain: `admit_turn` (guardrail + anchor memory loader), `task_decomposer` (query condenser, sub_query_planner, goal_review_merge, category_merge, finalize), `tool_discoverer` (skills_discovery, skill_router), `plan_trigger` (capability, subgraph, retrieve -> knowledge_base.ragflow, synthesize -> chat model -> POST), và `turn.closing` (bridge_hint_resolver, output_grounding_guardrail, persist_session_turn).
- Truyền `format_ragflow_chunks` vào observation metadata của `knowledge_base.ragflow`.
- Sửa hàm fallback khi abstain để trả về câu từ chối chuẩn xác theo tên tài liệu trong phiên, không leak số liệu Transformer.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_session_chat_langfuse_hierarchy.py -v`  
Expected: PASS

- [ ] **Step 5: Commit and Sync VPS**

```bash
git add apps/api/src/api/services/session_chat_service.py apps/api/tests/test_session_chat_langfuse_hierarchy.py
git commit -m "feat(rag): implement production hierarchical langfuse trace tree for session chat"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 4: Phục Hồi & Tự Động Hóa GraphRAG Ingestion & Đầy Đủ 5 Chế Độ Truy Vấn

**Files:**
- Modify: `apps/api/src/api/v1/endpoints/documents.py:219-684`
- Modify: `apps/api/src/api/services/document_service.py:1450-1480`
- Modify: `apps/api/src/api/services/graph_rag_service.py:300-720`
- Modify: `apps/api/src/api/services/graph_rag_router.py:80-140`
- Test: `apps/api/tests/test_graph_rag_query.py`
- Test: `apps/api/tests/test_graph_ingestion_background.py`

**Interfaces:**
- Consumes: `GraphExtractionService.extract_paper_entities()`, `ingest_paper_graph()`
- Modifies: `POST /documents/upload`, `POST /documents/{id}:star`, `POST /documents/{id}:toggle-star`: Luôn kích hoạt `run_graph_extraction_background`.
- Modifies: `GraphRAGService.query_graph()`: Sửa lỗi SQL `OR`, hỗ trợ 2-hop CTE, lưu `folder_community_summaries`, và tích hợp 5 mode (`local`, `global`, `hybrid`, `bibliometrics`, `wiki`).

- [ ] **Step 1: Write the failing tests for background graph extraction on upload/star and 5-mode GraphRAG router**

```python
# apps/api/tests/test_graph_ingestion_background.py
@pytest.mark.asyncio
async def test_star_document_triggers_graph_extraction_background(mock_client):
    # Verify that calling POST /documents/{id}:star adds run_graph_extraction_background to background tasks
    pass

# In apps/api/tests/test_graph_rag_query.py
@pytest.mark.asyncio
async def test_graph_router_handles_bibliometrics_and_wiki_modes():
    pass
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest apps/api/tests/test_graph_ingestion_background.py apps/api/tests/test_graph_rag_query.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement background graph extraction and 5-mode GraphRAG router**

- Gắn `run_graph_extraction_background` vào `documents.py` cho cả 3 endpoint upload, star và toggle-star.
- Trong `DocumentService.star_document()`, set `doc.is_starred = True` bên cạnh `is_persistent = True`.
- Trong `graph_rag_service.py`, sửa ngoặc đơn SQL lọc `folder_id` và bổ sung logic gán `community_id` vào từng node kết quả.
- Trong `graph_rag_router.py`, ánh xạ đầy đủ 5 chế độ: `graph_local`, `graph_global`, `graph_hybrid`, `graph_bibliometrics`, và `graph_wiki`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest apps/api/tests/test_graph_ingestion_background.py apps/api/tests/test_graph_rag_query.py -v`  
Expected: PASS

- [ ] **Step 5: Commit and Sync VPS**

```bash
git add apps/api/src/api/v1/endpoints/documents.py apps/api/src/api/services/document_service.py apps/api/src/api/services/graph_rag_service.py apps/api/src/api/services/graph_rag_router.py apps/api/tests/test_graph_rag_query.py apps/api/tests/test_graph_ingestion_background.py
git commit -m "fix(graphrag): auto-trigger background graph extraction and restore 5-mode query routing"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 5: Sửa Lỗi Backend ReAct Co-Author Agent (SecretStr, Context Memory, Multi-Tool Loop)

**Files:**
- Modify: `apps/api/src/api/deps.py:185-205`
- Modify: `apps/api/src/api/services/draft_service.py:930-970, 1100-1180`
- Modify: `apps/api/src/api/agents/latex_agent.py:530-970`
- Test: `apps/api/tests/test_latex_coauthor_agent_fix.py`

**Interfaces:**
- Modifies: `deps.py`: Lấy chuỗi thực qua `settings.OPENAI_API_KEY.get_secret_value()` cho `OpenAIChatCompletionsAdapter`, tiêm `graph_rag_service` vào `DraftService`.
- Modifies: `latex_agent.py`: `reason_and_plan` nạp đầy đủ `main_tex`, `bib_content` và `steps` vào prompt. Bỏ chặn chuyển tiếp cứng sau `edit_latex_files` và `query_library_graph_rag`, cho phép chỉnh sửa cả 2 tệp `.tex` và `.bib` trước khi biên dịch. Thêm bước `citation_grounding_verifier`.
- Modifies: `draft_service.py`: Chuyển `assist_draft` sang gọi LLM thật với Langfuse trace.

- [ ] **Step 1: Write the failing test for LatexCoauthorAgent memory context, multi-tool chaining, and API key auth**

```python
# apps/api/tests/test_latex_coauthor_agent_fix.py
import pytest
from unittest.mock import AsyncMock

@pytest.mark.asyncio
async def test_latex_coauthor_agent_receives_main_tex_and_bib_context():
    # Verify prompt_messages in reason_and_plan includes main_tex content and step history
    pass

@pytest.mark.asyncio
async def test_latex_coauthor_chains_rag_query_then_edits_both_tex_and_bib():
    # Verify agent can call query_library_graph_rag -> edit main.tex -> edit references.bib -> compile
    pass
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/test_latex_coauthor_agent_fix.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement fixes in `deps.py`, `draft_service.py`, and `latex_agent.py`**

- Trích xuất `get_secret_value()` trong `deps.py:196`.
- Bổ sung `graph_rag_service` vào `DraftService.__init__` và khởi tạo `LatexCoauthorAgent(compiler, graph_rag_service, openai_client)`.
- Cập nhật `reason_and_plan` trong `latex_agent.py` để format ngữ cảnh mã nguồn hiện tại và lịch sử thực thi vào tin nhắn.
- Tinh chỉnh `healing_router` để cho phép Agent quay lại lập kế hoạch sửa tệp tiếp theo thay vì ép buộc nhảy ngay sang biên dịch.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_latex_coauthor_agent_fix.py -v`  
Expected: PASS

- [ ] **Step 5: Commit and Sync VPS**

```bash
git add apps/api/src/api/deps.py apps/api/src/api/services/draft_service.py apps/api/src/api/agents/latex_agent.py apps/api/tests/test_latex_coauthor_agent_fix.py
git commit -m "fix(writing): repair latex agent openai auth, context memory, and multi-tool chaining"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 6: Sửa Lỗi Giao Diện Frontend (Duplicate Token, OCC Conflict, Undo Button, Library Star/Count)

**Files:**
- Modify: `apps/api/src/api/schemas/document.py` (thêm `folder_id` và `starred_at` vào `DocumentListItem`)
- Modify: `apps/api/src/api/services/document_service.py` (gán `folder_id` và `starred_at` khi list documents)
- Modify: `apps/web/src/features/writing/api/draftsApi.ts:318-335`
- Modify: `apps/web/src/features/writing/components/WritingAssistantPane.tsx:150-175`
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx:100-160, 610-730`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx:470-510`
- Test: `apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`
- Test: `apps/web/src/features/library/__tests__/LibraryWorkspaceViewFix.test.tsx`

**Interfaces:**
- Frontend: `draftsApi.streamDraftChat`: Không gọi `onToken(answer)` trong sự kiện `done`.
- Frontend: `WritingAssistantPane.onComplete`: Nhận `version` mới và `previous_snapshot` từ backend, cập nhật Zustand store, đặt `isDirty = false`, và gọi `getPreviewPdfBlob()` để làm mới khung PDF Preview.
- Frontend: `LibraryWorkspaceView`: Hiển thị đúng màu ngôi sao theo `doc.starred_at`, đếm chính xác số bài trong folder theo `doc.folder_id`, và bấm ngôi sao gọi `toggleStar`.

- [ ] **Step 1: Write the failing frontend tests for duplicate token elimination, OCC version sync, and library star toggle**

```tsx
// apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx
import { render, screen } from "@testing-library/react";

test("does not duplicate assistant response tokens on done event", () => {
  // Test SSE event handling logic
});

test("updates draft version and enables undo button on complete", () => {
  // Test Zustand store update onComplete
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test -- WritingAssistantPaneFix.test.tsx`  
Expected: FAIL

- [ ] **Step 3: Implement frontend fixes & document list schema enrichment**

- Bổ sung `folder_id: UUID | None` và `starred_at: datetime | None` vào schema `DocumentListItem` của backend và gán giá trị tương ứng.
- Trong `draftsApi.ts`, bỏ dòng `callbacks.onToken?.(answer)` tại sự kiện `done`.
- Trong `WritingAssistantPane.tsx`, cập nhật `version` và `previous_snapshot` trong store sau khi stream kết thúc thành công, làm mới PDF preview.
- Trong `LibraryWorkspaceView.tsx`, sửa logic bấm nút ngôi sao thành gọi `toggleStarDocument` và lọc chính xác bài theo `doc.folder_id`.
- Trong `WikiGraphWorkspaceView.tsx`, đưa nút "Biên soạn Wiki từ Thư viện" ra thanh công cụ cố định thay vì ẩn khi đã có trang mẫu.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test -- WritingAssistantPaneFix.test.tsx LibraryWorkspaceViewFix.test.tsx`  
Expected: PASS

- [ ] **Step 5: Commit and Sync VPS**

```bash
git add apps/api/src/api/schemas/document.py apps/api/src/api/services/document_service.py apps/web/src/features/writing/api/draftsApi.ts apps/web/src/features/writing/components/WritingAssistantPane.tsx apps/web/src/features/library/components/LibraryWorkspaceView.tsx apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx apps/web/src/features/library/__tests__/LibraryWorkspaceViewFix.test.tsx
git commit -m "fix(frontend): eliminate duplicate chat tokens, sync draft OCC version, and fix library star"
bash scripts/deploy_to_vps.sh --fast
```

---

### Task 7: Xác Minh Toàn Diện 4 Cổng (The 4 Verification Gates) & End-to-End Test

**Files:**
- Test: `tests/test_e2e_production_pipeline.py`

**Interfaces:**
- Chạy toàn bộ 4 Cổng Xác Minh Bắt Buộc theo `AGENTS.md`.

- [ ] **Step 1: Write End-to-End integration test covering the complete unified flow**

```python
# tests/test_e2e_production_pipeline.py
import pytest

@pytest.mark.asyncio
async def test_end_to_end_research_session_to_graph_and_draft(test_client):
    # 1. Ingest/upload document -> verify background graph extraction runs
    # 2. Query session chat -> verify full Langfuse trace tree & 16-field ragflow payload
    # 3. Query GraphRAG -> verify 5 modes and non-leaking folder scoping
    # 4. Stream LaTeX Co-Author assist -> verify valid auth, memory context, and successful compilation
    pass
```

- [ ] **Step 2: Run Cổng 1 (Ruff Linter & Formatter)**

Run: `uv run ruff check . && uv run ruff format --check .`  
Expected: Exit code 0

- [ ] **Step 3: Run Cổng 2 (Backend & Boundary Tests)**

Run: `uv run pytest`  
Expected: Exit code 0 (100% test pass)

- [ ] **Step 4: Run Cổng 3 (Frontend Unit Tests)**

Run: `npm --prefix apps/web run test`  
Expected: Exit code 0

- [ ] **Step 5: Run Cổng 4 (Production Build Giao Diện)**

Run: `npm --prefix apps/web run build`  
Expected: Exit code 0 (Build thành công thư mục `dist`)

- [ ] **Step 6: Final Commit and Deploy to VPS**

```bash
git add tests/test_e2e_production_pipeline.py
git commit -m "test(e2e): verify complete production RAG, GraphRAG, and LaTeX Coauthor pipeline"
bash scripts/deploy_to_vps.sh --fast
```
