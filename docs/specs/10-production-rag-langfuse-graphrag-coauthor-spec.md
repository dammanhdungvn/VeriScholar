# ĐẶC TẢ THIẾT KẾ KIẾN TRÚC: CHUẨN HÓA DEEP RESEARCH RAG, LANGFUSE TRACING HIERARCHY, GRAPHRAG VÀ REACT CO-AUTHOR AGENT

> **Tài liệu đặc tả kỹ thuật:** `docs/specs/10-production-rag-langfuse-graphrag-coauthor-spec.md`  
> **Trạng thái:** Approved Design Spec  
> **Mục tiêu:** Tái cấu trúc và nâng cấp toàn diện chất lượng truy xuất RAG, khôi phục GraphRAG và Agent viết bài báo khoa học, đồng thời chuẩn hóa cây vết giám sát Langfuse đạt chuẩn production (Full Task Decomposition & Structured Observation Payloads).

---

## 1. Bối Cảnh & Mục Tiêu Kỹ Thuật (Context & Goals)

### 1.1. Hiện Trạng Hệ Thống & Vấn Đề Cốt Lõi
Qua đánh giá thực nghiệm và phân tích dữ liệu trên Langfuse:
1. **Chất lượng RAG yếu (Weak RAG Retrieval):**
   - Bộ xếp hạng lại ngữ nghĩa Cross-Encoder ([`SemanticRerankerService`](../../apps/api/src/api/services/semantic_reranker_service.py)) bị bỏ qua 100% trên luồng chính khi PostgreSQL RRF trả về kết quả.
   - Nhánh xử lý công thức toán học và tiêu đề mục gán cứng `max_cosine_sim = 1.0`, vô hiệu hóa cơ chế mở rộng cửa sổ ngữ cảnh CRAG (`[i-1, i+1]`), làm cắt đứt các công thức nhiều dòng hoặc bảng biểu.
   - Cơ chế Full-Text Search (FTS) xóa toàn bộ ký tự có dấu Tiếng Việt và gán điểm `cosine_sim = 0.0` cho chunk chỉ tìm thấy qua từ khóa, dẫn đến việc kích hoạt từ chối trả lời oan (`crag_abstain = True`).
   - Khi `crag_abstain = True`, hệ thống rơi vào hàm fallback trả về văn mẫu hardcode của bài báo Transformer ("Attention Is All You Need") thay vì phản hồi trung thực theo tài liệu của người dùng.
2. **Langfuse Tracing Không Đạt Chuẩn Production:**
   - Chỉ tạo 4 span phẳng cơ bản (`guardrail_check`, `retrieval`, `context_assembly`, `llm_generation`), làm mù toàn bộ quy trình phân rã tác vụ, định tuyến kỹ năng và truy vấn con.
   - Thiếu cấu trúc payload chuẩn của bước retrieval (`knowledge_base.ragflow` đủ 16 trường siêu dữ liệu/chunk như `content_with_weight`, `positions`, `page_citation`, `similarity`, `term_similarity`, `vector_similarity`).
   - Token usage bị tính nhẩm bằng số lượng từ thay vì trích xuất từ phản hồi của nhà cung cấp LLM.
3. **GraphRAG & AI Viết Paper Không Hoạt Động (Not Working):**
   - **GraphRAG:** Bấm Star hoặc Upload PDF không tự động kích hoạt bóc tách đồ thị tri thức; bảng `folder_community_summaries` luôn rỗng; câu truy vấn SQL bị lỗi logic toán tử `OR` làm rò rỉ node giữa các thư mục; thiếu 2 chế độ `graph_bibliometrics` và `graph_wiki`.
   - **AI Viết Paper (`LatexCoauthorAgent`):** `OPENAI_API_KEY` bị truyền dưới dạng `SecretStr` gây lỗi xác thực HTTP 401; `GraphRAGService` không được truyền vào Agent; LLM không được cung cấp ngữ cảnh bài viết `main.tex` và lịch sử công cụ; đứt gãy vòng lặp đa công cụ; frontend nhân đôi token và lỗi xung đột phiên bản OCC (HTTP 412).

### 1.2. Mục Tiêu Thiết Kế (Goals)
- Xây dựng cây vết Langfuse phân cấp chuẩn mực: `admit_turn` $\rightarrow$ `task_decomposer` $\rightarrow$ `tool_discoverer` $\rightarrow$ `skill_router` $\rightarrow$ `plan_trigger` $\rightarrow$ `capability:<skill>` $\rightarrow$ `subgraph:<skill>` $\rightarrow$ `turn.closing`.
- Đảm bảo bước `knowledge_base.ragflow` ghi nhận đầy đủ 16 trường dữ liệu cho mỗi chunk.
- Nâng cấp chất lượng Deep Research RAG lên chuẩn Production-Grade với FlashRank Cross-Encoder trên luồng chính, nạp Tier-1 Document Anchor Memory, hỗ trợ đa ngữ FTS, và mở rộng cửa sổ công thức toán học.
- Khôi phục hoàn toàn GraphRAG (đủ 5 chế độ) và tự động kích hoạt ingestion đồ thị khi tải tài liệu.
- Tái cấu trúc `LatexCoauthorAgent` thành ReAct loop hoàn chỉnh với bộ nhớ ngữ cảnh và đồng bộ OCC frontend.

---

## 2. Chuẩn Khung Dữ Liệu Langfuse `knowledge_base.ragflow` (16 Trường)

Mọi bước truy xuất tài liệu trong hệ thống đều phải chuẩn hóa đầu ra của observation `knowledge_base.ragflow` theo cấu trúc 16 trường siêu dữ liệu:

```json
{
  "chunk_id": "01a19fad4e03700db101a50ddf009e48_f7ed1ddeeb65c466",
  "doc_id": "01a19fad4e9e0737ba400bd7acbcdece",
  "doc_type_kwd": "academic_paper",
  "docnm_kwd": "Attention_Is_All_You_Need.pdf",
  "image_id": "",
  "important_kwd": ["Multi-Head Attention", "Scaled Dot-Product", "Positional Encoding"],
  "kb_id": "session_8a391512-4217-48f1-a1b7-d1fa18600d89",
  "kb_name": "Nghiên cứu Kiến trúc Transformer",
  "mom_id": "sec_01a19fad4e03700db101a50ddf009e48",
  "page_citation": [3, 4],
  "positions": [[0.12, 0.25, 0.88, 0.45, 3], [0.12, 0.10, 0.88, 0.30, 4]],
  "content_ltks": "attention scaled dot product multi head mechanism query key value",
  "content_with_weight": "Title: Attention Is All You Need\n# 3. Model Architecture\n## 3.2 Attention\n\nAn attention function can be described as mapping a query and a set of key-value pairs to an output...",
  "vector_similarity": 0.842,
  "term_similarity": 0.650,
  "similarity": 0.895
}
```

---

## 3. Kiến Trúc Chi Tiết 3 Phân Hệ (Subsystem Architecture)

### 3.1. Phân Hệ 1: Deep Research RAG (`session_chat`)

#### Cây Node Giám Sát Langfuse (Trace Tree)
```text
session_chat (root trace - chain)
├── admit_turn (guardrail)
│   ├── input_guardrail_scan (guardrail: kiểm tra prompt injection & ranh giới học thuật)
│   └── anchor_memory_loader (span: nạp Tier-1 Document Anchor Memory & kiểm tra abstract_only)
├── task_decomposer (chain)
│   ├── query_condenser (generation -> POST: giải quyết đại từ/ngữ cảnh 5 lượt gần nhất)
│   ├── sub_query_planner (generation -> POST: phân rã đa ý, sinh truy vấn FTS Tiếng Anh & HyDE)
│   ├── goal_review_merge (span: hợp nhất mục tiêu tìm kiếm)
│   ├── category_merge (span: phân loại Intent & Ambiguity)
│   └── finalize (span: xuất DecomposedTaskPlan)
├── tool_discoverer (chain)
│   └── skills_discovery (span: quét kỹ năng hệ thống)
│       └── skill_router (span: định tuyến vào đúng 1 trong 6 Capability Node)
├── plan_trigger (chain)
│   └── capability:<skill_name> (chain)
│       │   [Nhánh A - Phi truy xuất chunk]:
│       │   • capability:socratic_roadmap_elicitation (Xuất Micro-Quiz interactive_options SSE)
│       │   [Nhánh B - 5 Kỹ năng Truy xuất & Tổng hợp sâu]:
│       │   • capability:paper_fact_qa          (Hỏi đáp chi tiết / kiểm chứng số liệu thực nghiệm)
│       │   • capability:equation_grounding     (Giải phẫu công thức toán học & ký hiệu KaTeX)
│       │   • capability:section_deep_dive      (Đọc sâu trọn vẹn mục Abstract/Intro/Method/Result)
│       │   • capability:cross_paper_compare    (Đối chiếu đa bài báo trong phiên)
│       │   • capability:socratic_critic        (Phản biện tiền đề sai & Lộ trình 5 chặng neo trang)
│       └── subgraph:<skill_name> (chain)
│           ├── <skill_name>:retrieve (retriever)
│           │   ├── embedding_encode (span -> POST: nhúng vector Query + HyDE 1536d)
│           │   ├── knowledge_base.ragflow (retriever: Hybrid Vector + FTS + Section/Formula Boost)
│           │   │   └── POST (span: trả về Top-20 ứng viên kèm 16 trường chuẩn/chunk)
│           │   ├── semantic_reranker (span -> POST: FlashRank ONNX / Cohere Cross-Encoder)
│           │   └── crag_confidence_gate (span: kiểm định ngưỡng tin cậy tau)
│           │       ├── window_expander (span: nối chunk [i-1, i+1] cho công thức/bảng lấp lửng)
│           │       └── crag_abstention_responder (span: từ chối chuẩn xác theo tài liệu hiện tại)
│           └── synthesize (chain)
│               └── <SkillSynthesizer>.run (chain: nạp System Prompt + Anchor Memory + Chunks)
│                   └── chat <provider>/<model_name> (generation: stream_options.include_usage=True)
│                       └── POST (span: streaming token thực tế)
└── turn.closing (chain)
    ├── bridge_hint_resolver (span: phân giải thẻ <bridge_hint> từ bảng reference_items)
    ├── output_grounding_guardrail (guardrail: kiểm chứng citation markers)
    └── persist_session_turn (span: lưu DB & đóng luồng SSE)
```

#### Quy Chuẩn Khắc Phục Lỗi Truy Xuất & RAG Quality
1. **Semantic Reranking Bắt Buộc:** Top-20 ứng viên từ PostgreSQL CTE bắt buộc đi qua `SemanticRerankerService.rerank()` để gán `rerank_score` trước khi áp dụng bộ lọc và cắt Top-K.
2. **Không Gán Cứng Cosine Similarity:** Tuyệt đối không gán `"max_cosine_sim": 1.0` ở nhánh bắt công thức toán và tiêu đề mục. Giữ nguyên giá trị tương đồng thực tế từ vector/reranker và chủ động kích hoạt `window_expander` khi phát hiện công thức nhiều dòng.
3. **FTS Đa Ngữ & Giữ Dấu Tiếng Việt:** Sử dụng đồng thời `websearch_to_tsquery('simple', :query)` và từ khóa Tiếng Anh trích xuất từ `sub_query_planner` cho từ điển `'english'`. Khi chunk chỉ khớp qua FTS, tính điểm tương đồng chuẩn hóa thay vì gán `0.0`.
4. **Loại Bỏ Văn Mẫu Mặc Định:** Khi `crag_abstain = True`, phản hồi từ chối phải dựa trực tiếp trên tiêu đề bài báo đang mở trong phiên, tuyệt đối không trả về thông số của Transformer nếu tài liệu không liên quan.
5. **Token Usage Chuẩn Xác:** Bổ sung `"stream_options": {"include_usage": True}` vào payload OpenAI streaming và trích xuất số lượng token từ chunk cuối cùng để ghi nhận vào Langfuse.

---

### 3.2. Phân Hệ 2: Library GraphRAG, Folder Synthesis & LLM Wiki

#### Cây Node Giám Sát Langfuse (Trace Tree)
```text
A. Truy Vấn Đồ Thị Tri Thức (`library_graph_rag` - POST /api/v1/library/graph:query)
├── admit_turn (guardrail: kiểm tra độ dài & tính hợp lệ của câu hỏi)
├── task_decomposer (chain: entity_and_topic_extractor -> goal_review_merge -> category_merge -> finalize)
├── tool_discoverer -> skills_discovery -> skill_router (định tuyến 5 chế độ)
├── plan_trigger -> capability:graph_<mode> (local | global | hybrid | bibliometrics | wiki)
│   └── subgraph:graph_<mode>
│       ├── graph_<mode>:retrieve (retriever)
│       │   ├── embedding_encode (span -> POST: nhúng truy vấn)
│       │   ├── knowledge_base.graph_cte (retriever -> POST: 2-Hop Recursive CTE)
│       │   ├── knowledge_base.community_scan (retriever -> POST: đọc folder_community_summaries)
│       │   └── knowledge_base.ragflow (retriever -> POST: lấy evidence_chunks đủ 16 trường + rerank)
│       └── synthesize -> Graph<Mode>Synthesizer.run -> chat <provider>/<model_name> -> POST
└── turn.closing (chain: đính kèm community_id cho từng node & đóng gói subgraph)

B. Pipeline Nền Khi Upload / Star Tài Liệu (`library_graph_and_wiki_ingestion`)
├── document_chunk_and_embed (span -> POST: bóc tách chunk & tạo vector nhúng)
├── graph_entity_extraction (chain -> chat <model> -> POST: trích xuất Paper/Method/Dataset/MetricResult)
├── graph_disambiguation_ingest (span: lưu graph_nodes, graph_edges & cập nhật folder_community_summaries)
└── wiki_page_compiler (chain -> chat <model> -> POST: biên soạn trang LLM Wiki cá nhân)

C. Tổng Hợp Thư Mục & Khoảng Trống Nghiên Cứu (`folder_hierarchical_rag` & `library_research_gaps`)
└── task_decomposer -> skill_router -> plan_trigger -> capability:<synthesis_mode>
    ├── retrieve (tier1_notes_retriever + sufficiency_gate + knowledge_base.ragflow 16 trường)
    └── synthesize -> LibrarySynthesizer.run -> chat <provider>/<model_name> -> POST
```

#### Quy Chuẩn Khắc Phục Lỗi GraphRAG & Thư Viện
1. **Kích Hoạt Tự Động Graph Ingestion:** Cả 3 endpoint `POST /documents/upload`, `POST /documents/{id}:star` và `POST /documents/{id}:toggle-star` đều phải đưa `run_graph_extraction_background` vào `BackgroundTasks`.
2. **Sửa Lỗi SQL Folder Scoping:** Đặt toàn bộ biểu thức lọc theo thư mục vào trong ngoặc đơn để ngăn rò rỉ node `Method` và `Dataset` giữa các thư mục:
   ```sql
   AND (
       (CAST(:folder_id AS uuid) IS NULL)
       OR (d.folder_id = CAST(:folder_id AS uuid))
       OR (n.document_id IN (SELECT id FROM documents WHERE folder_id = CAST(:folder_id AS uuid)))
   )
   ```
3. **Lưu Trữ Tóm Tắt Cụm Thư Mục:** Khi phân cụm Louvain trong `GraphCommunityService`, tiến hành lưu kết quả tóm tắt vào bảng `folder_community_summaries` kèm vector nhúng để phục vụ `graph_global`.
4. **Bổ Sung Thuộc Tính Phản Hồi:** Bổ sung `folder_id` và `starred_at` vào `DocumentListItemSchema` để giao diện hiển thị đúng trạng thái ngôi sao và số lượng bài báo trong từng thư mục.

---

### 3.3. Phân Hệ 3: ReAct Agents — AI Viết Paper (`latex_coauthor`)

#### Cây Node Giám Sát Langfuse (Trace Tree)
```text
latex_coauthor (root trace - chain)
├── admit_turn (span: kiểm tra RBAC, OCC version, lưu Undo Snapshot & nạp main.tex + references.bib)
├── task_decomposer (chain: manuscript_intent_analyzer -> goal_review_merge -> finalize)
├── tool_discoverer -> skills_discovery -> skill_router
│   • capability:latex_literature_writer  (Tra cứu GraphRAG/Session -> viết Related Work + cập nhật .bib)
│   • capability:latex_direct_editor      (Chỉnh sửa trực tiếp mã nguồn LaTeX, công thức, bảng biểu)
│   • capability:latex_inline_assist      (Gợi ý văn phong học thuật inline tại /drafts/{id}/assist)
│   • capability:latex_compiler_healer    (Biên dịch & tự động sửa lỗi cú pháp LaTeX)
├── plan_trigger -> capability:<coauthor_skill> -> subgraph:<coauthor_skill>
│   ├── react_step_<k>:reason_and_plan (chain: truyền đủ main.tex, references.bib & lịch sử steps)
│   │   └── chat <provider>/<model_name> (generation -> POST: lựa chọn tool call)
│   ├── <coauthor_skill>:retrieve (retriever - khi gọi query_library_graph_rag)
│   │   ├── knowledge_base.graph_cte (retriever -> POST: truy vấn GraphRAGService thật)
│   │   └── knowledge_base.ragflow (retriever -> POST: lấy 16 trường chunk + BibTeX entry)
│   ├── synthesize (chain: sinh nội dung LaTeX học thuật mới)
│   │   └── LatexCoauthorSynthesizer.run -> chat <provider>/<model_name> -> POST
│   ├── tool:edit_latex_files (tool: cho phép sửa cả main.tex và references.bib trước khi biên dịch)
│   ├── citation_grounding_verifier (guardrail: kiểm tra khóa \cite{} có trong references.bib)
│   ├── tool:compile_latex_e2b (tool -> POST: biên dịch qua CLSI / TeXLive)
│   └── self_healing_loop (chain - tối đa 3 vòng tự vá lỗi cú pháp + Anti-Oscillation SHA-256)
│       └── heal_attempt_<m> -> LatexHealerSynthesizer.run -> chat <model> -> POST -> edit -> compile
└── turn.closing (chain: lưu DB, trả về new_version + previous_snapshot để Frontend đồng bộ OCC)
```

#### Quy Chuẩn Khắc Phục Lỗi AI Viết Paper
1. **Sửa Lỗi SecretStr Authentication:** Trích xuất giá trị thực qua `settings.OPENAI_API_KEY.get_secret_value()` trong [`deps.py`](../../apps/api/src/api/deps.py) trước khi khởi tạo `OpenAIChatCompletionsAdapter`.
2. **Truyền Đầy Đủ Service Phụ Thuộc:** Tiêm `GraphRAGService` và `AITracingService` vào `DraftService` và truyền tiếp vào `LatexCoauthorAgent`.
3. **Cung Cấp Ngữ Cảnh Đầy Đủ Cho LLM:** Trong `reason_and_plan`, nạp toàn bộ nội dung `main.tex`, `references.bib`, danh sách file trong dự án và lịch sử các bước đã thực hiện (`steps`) vào danh sách tin nhắn gửi tới LLM.
4. **Vòng Lặp Đa Công Cụ Linh Hoạt:** Cho phép Agent thực hiện chuỗi hành động: `read_file` $\rightarrow$ `query_library_graph_rag` $\rightarrow$ `edit_latex_files` (chỉnh sửa cả `main.tex` và `references.bib`) $\rightarrow$ `citation_grounding_verifier` $\rightarrow$ `compile_latex_e2b`.
5. **Đồng Bộ Giao Diện & OCC:**
   - Loại bỏ việc gọi `callbacks.onToken(answer)` trong sự kiện `done` tại frontend để chấm dứt lỗi nhân đôi văn bản.
   - Khi hoàn thành biên dịch thành công, cập nhật `draft.version`, `draft.previous_snapshot`, đặt `isDirty = false` và tự động tải lại blob xem trước PDF.
   - Chuyển đổi endpoint `POST /api/v1/drafts/{id}/assist` từ mock sang gọi LLM thực tế có bọc Langfuse trace.

---

## 4. Chiến Lược Kiểm Thử & Tiêu Chí Nghiệm Thu (Verification Gates)

Toàn bộ quá trình triển khai phải vượt qua 4 cổng xác minh nghiêm ngặt theo quy định tại `AGENTS.md`:

```bash
# Cổng 1: Linter & Formatter Python
uv run ruff check . && uv run ruff format --check .

# Cổng 2: Toàn bộ Backend & Boundary Tests
uv run pytest tests/ apps/api/tests/ packages/core/tests/

# Cổng 3: Frontend Unit Tests
npm --prefix apps/web run test

# Cổng 4: Production Build Giao Diện
npm --prefix apps/web run build
```

---

## 5. Kết Luận & Bước Tiếp Theo

Bản thiết kế này hợp nhất toàn bộ yêu cầu về chất lượng truy xuất RAG, giám sát phân cấp Langfuse, đồ thị tri thức GraphRAG và trợ lý viết bài báo khoa học vào một kiến trúc module nhất quán. Bước tiếp theo là kích hoạt kỹ năng `writing-plans` để lập kế hoạch triển khai từng bước chi tiết.
