---
name: agent-maintenance
description: Use when maintaining the VeriScholar Agent Harness, updating rules after architecture changes, or executing the /learn mistake-learning protocol after user feedback to guarantee zero recurrence.
---

# Agent Harness Maintenance, Anti-Rot & `/learn` Zero-Recurrence Protocol

Tài liệu này quy định cách bảo trì bộ công cụ Agent Harness, giữ quy tắc đồng bộ với mã nguồn thực tế và thực thi vòng lặp **Học Từ Lỗi & Chống Tái Phạm Tuyệt Đối (`/learn`)** cho VeriScholar.

---

## 1. Quy Tắc Cam Kết Cùng Vị Trí (Co-Location Commit Rule)
Mọi tác nhân khi phát triển dự án phải tuân thủ nguyên tắc:
1. **Thêm Endpoint mới:** Viết code + test $\rightarrow$ Bổ sung quy chuẩn vào `verischolar-backend/SKILL.md` trong cùng commit.
2. **Sửa đổi CSDL:** Tạo migration $\rightarrow$ Cập nhật `verischolar-backend/SKILL.md` và `scripts/dev/seed.py` trong cùng commit.
3. **Xóa một tính năng:** Xóa mã nguồn + test $\rightarrow$ Xóa bỏ hướng dẫn tương ứng trong `.agents/skills/` và bổ sung tên class/từ khóa vào blacklist cấm của `test_architecture_boundary.py`.

---

## 2. Tháp Thẩm Quyền Phân Xử Mâu Thuẫn (Authority Hierarchy)
Khi phát hiện sự sai lệch giữa tài liệu và mã nguồn, Agent bắt buộc giải quyết theo thứ tự ưu tiên:
$$\mathbf{Code\ Thực\ Tế\ \&\ Tests\ Đang\ Pass} > \mathbf{Tài\ Liệu\ Specs\ (docs/specs/)} > \mathbf{Tài\ Liệu\ Skills\ (.agents/skills/)}$$

Nếu một quy tắc trong Skill mâu thuẫn với bài test đang PASS, Agent phải coi Skill là lỗi thời và tiến hành cập nhật lại Skill theo bài test.

---

## 3. Giao Thức Tự Học Lỗi & Đồng Bộ Tài Liệu Tự Động (Zero-Tag Auto-Learn Protocol)

Khi User phản hồi AI làm sai, review kỹ thuật, nhắc quên mục tiêu/painpoint, hoặc kích hoạt `/learn`, TUYỆT ĐỐI KHÔNG chỉ xin lỗi và sửa tạm thời, và **không chờ người dùng tag skill mới sửa tài liệu**. Hệ thống hook (`.agents/hooks.json`: `SessionStart`, `PreInvocation`, `PostToolUse`, `Stop`) ép buộc tự động vòng lặp 4 bước sau:

1. **Bước 1 — Cô lập nguyên nhân & Lời biện minh (Root Cause Isolation):**
   Xác định chính xác: (a) Hành vi sai là gì, (b) Tại sao AI lại chọn hành vi đó (quên ngữ cảnh session cũ, skill lỗi thời chứa thông tin cũ, hay thiếu cổng kiểm tra), và (c) Phân loại nơi cần cập nhật.
2. **Bước 2 — Sửa ngay & Đồng bộ Theo Nguyên Tắc "Supersede, Don't Append":**
   * *Quy tắc lặp lại / lệnh cấm kỹ thuật:* Cập nhật 1 dòng `Cấm X -> Phải Y` vào `.agents/AGENTS.md` (hoặc `apps/api/AGENTS.md` / `apps/web/AGENTS.md`), **xóa bỏ dòng cũ sai/mâu thuẫn**. Giữ `.agents/AGENTS.md` `< 200` dòng (`< 24 KB`).
   * *Thay đổi painpoint / luồng sản phẩm:* Sửa đè mục tương ứng trong `docs/PRODUCT_NORTH_STAR.md` hoặc `docs/specs/`.
   * *Tài liệu kỹ năng mâu thuẫn (`Tháp thẩm quyền`):* Quét và sửa ngay skill sai (ví dụ xóa chỉ dẫn model lỗi thời).
   * *Trạng thái bàn giao phiên:* Cập nhật `docs/HANDOFF.md`.
   * *(Chỉ dừng xin xác nhận trước bằng `learning_proposal.md` nếu thay đổi mang tính phá hủy dữ liệu/kiến trúc lớn hoặc chưa rõ ý đồ sản phẩm; với review/lỗi kỹ thuật rõ ràng thì tự động thực hiện và báo lại 2 dòng cuối lượt.)*
3. **Bước 3 — Chuyển hóa thành Cổng Chặn Cơ Học (Mechanical Gate First):**
   Nếu lỗi có thể phát hiện bằng AST, Regex, schema hoặc cấu trúc file, BẮT BUỘC viết thêm hàm kiểm thử vào `apps/api/tests/test_architecture_boundary.py` (RED $\rightarrow$ GREEN).
4. **Bước 4 — Chuẩn hóa Công Thức Dương & Bảng Chặn Biện Minh (Positive Recipe & Red-Flag Table):**
   Với các quy tắc về văn phong/nghiệp vụ, ghi nhận vào bảng **Locked Anti-Recurrence Registry** bên dưới dưới dạng **Positive Recipe** kèm **Red-Flag Rationalizations**.

### Locked Anti-Recurrence Registry (Danh Mục Các Lỗi Đã Khóa)

| Mã lỗi | Hành vi sai đã từng xảy ra | Lời biện minh bị cấm (Red Flags) | Cơ chế khóa chống tái phạm (Defense Layer) |
| :--- | :--- | :--- | :--- |
| **ERR-01: Absolute URL Leak** | Dùng URL tuyệt đối máy chủ (`file://...`) hoặc liên kết tương đối bị đứt trong các file `.md` của repo (`docs/`, `.agents/`, `README.md`). | *"System prompt yêu cầu dùng file:// cho link"* (Nhầm giữa câu trả lời chat và tài liệu lưu trữ trong Git). | **Mechanical Gate:** `test_no_absolute_file_urls_in_markdown()` và `test_no_broken_relative_links_in_markdown()` trong `test_architecture_boundary.py`. |
| **ERR-02: PRD Scope Creep & Bloat ("Mớ bòng bong")** | Tự bịa thêm tính năng ngoài kiến trúc trong Luồng ngoại lệ (offline sync, giấy A0/A1, nhập tay Graph, Draft Mode) hoặc viết văn xuôi dài dòng. | *"Thêm tính năng phụ để xử lý ngoại lệ trông chuyên nghiệp hơn"* | **Positive Recipe + Gate:** `test_prd_conciseness_and_structure_invariants()` ép mỗi file `docs/PRD/*.md` giữ trong khoảng `120–210` dòng, đủ 4 mục chuẩn; Luồng ngoại lệ chỉ trả mã lỗi/thông báo hoặc điều hướng về tính năng có sẵn trong Specs. |
| **ERR-03: Plan Code Placeholders** | Để lại `...` hoặc `# TODO` bên trong khối code kiểm thử/triển khai của `docs/superpowers/plans/*.md`. | *"Viết `...` cho ngắn gọn vì Subagent tự hiểu được"* | **Mechanical Gate:** `test_no_code_placeholders_in_superpowers_plans()` trong `test_architecture_boundary.py`. |
| **ERR-04: Coder-Cluttered Mermaid Diagrams** | Nhồi tên file code (`.tsx`, `.py`), thẻ HTML (`<b>`, `<br/>`) hoặc danh sách tên hàm unit test vào trong các ô sơ đồ Mermaid khiến ảnh xuất ra báo cáo bị rối và bé li ti. | *"Viết tên file code và danh sách test vào sơ đồ cho chi tiết"* (Sơ đồ là để con người/Hội đồng nhìn luồng khái niệm & giao thức; tên file code và danh sách test phải đặt ở Bảng Markdown bên dưới). | **Mechanical Gate:** `test_mermaid_diagrams_are_human_centric_paper_grade()` trong `test_architecture_boundary.py`. |
| **ERR-05: Engineering-Centric & Verbose UI Copy** | Đưa tên thuật toán (AES-256, HMAC), chuẩn ISO 32000-1, chính sách Zero-Retention, mã màu (#hex), danh xưng rườm rà ("Nhà nghiên cứu Khoa học", "Học giả đã xác thực") lên giao diện. | *"Khoe công nghệ để trông uy tín, giải thích dài dòng cho rõ"* (Người dùng chỉ cần trải nghiệm tối giản 80/20 như Apple, Stripe, Linear; tích xanh nhỏ thay thế badge). | **Mechanical Gate:** `test_no_engineering_brag_or_forbidden_copy_in_frontend()` trong `test_architecture_boundary.py`. |
| **ERR-06: Raw LaTeX Command Leakage in Previews** | Để nguyên mã lệnh thô LaTeX (`\cite{cockburn2005}. T`, `\ref{...}`) trong các bản dự thảo Markdown gửi người dùng duyệt. | *"Để sẵn mã LaTeX để sau khi người dùng duyệt chỉ việc copy sang file .tex cho nhanh"* | **Positive Recipe:** Mọi bản thảo gửi người dùng duyệt phải hiển thị trích dẫn học thuật tự nhiên `[1]`, `[2]` hoặc `(Tác giả, Năm)`. Tuyệt đối cấm thẻ `\cite` thô trong văn bản Markdown. |
| **ERR-07: Implementation Leakage in Theoretical Foundations** | Đưa đường dẫn file repo (`packages/core/`, `apps/api/`) hoặc tên interface code (`IAcademicSearchResolverPort`) vào Chương 2. | *"Muốn chỉ ra file code cụ thể để chứng minh hệ thống đã làm thật"* | **Mechanical Gate:** `test_thesis_chapter2_academic_purity()` trong `tests/test_thesis_rules.py` quét toàn bộ `report-datn/chapters/ch2/*.tex`, fail ngay nếu có đường dẫn code hoặc interface nội bộ. |
| **ERR-08: Machine-Centric Software Diagram in Academic Thesis** | Vẽ sơ đồ hệ thống theo kiểu tài liệu code cho máy đọc (class diagram vụn vặt, getter/setter, endpoint REST, đường dẫn file, thao tác CRUD) thay vì sơ đồ kiến trúc chuẩn paper khoa học cho người đọc. | *"Vẽ chi tiết class diagram và endpoint để chứng minh hệ thống có nhiều chức năng phần mềm"* | **Positive Recipe:** Mọi sơ đồ hệ thống phải tuân thủ chuẩn Paper Quốc Tế (như Attention Transformer, RAG, GraphRAG): mô hình hóa dòng chảy tri thức (Dataflow), khối xử lý toán học/thuật toán, trừu tượng hóa cao độ, tôn vinh tính mới và đóng góp khoa học của đề tài. |
| **ERR-09: Over-Bloated Bibliography in Thesis Report** | Thêm quá nhiều tài liệu tham khảo (> 20 tài liệu) hoặc đưa vào các trích dẫn mang tính lấp chỗ trống làm loãng chất lượng học thuật. | *"Nghĩ rằng càng nhiều tài liệu tham khảo thì đồ án trông càng uy tín"* | **Mechanical Gate:** `test_thesis_reference_count_within_cap()` trong `tests/test_thesis_rules.py` đếm số lượng `\bibitem`, fail ngay lập tức nếu $N_{\text{refs}} > 20$ hoặc $N_{\text{refs}} == 0$. |
| **ERR-10: Session Amnesia, Stale Model Hallucination & Unsynced Docs** | Sang session mới hoặc đổi model là quên vai trò 3 trợ lý, đề xuất `gpt-4o`/`gpt-4o-mini` do đọc nhầm skill cũ, hoặc sửa lỗi xong không cập nhật `AGENTS.md` / `docs/`. | *"Người dùng chưa gõ `/learn` nên chưa sửa tài liệu", hoặc "Chép theo mục cũ trong SKILL.md mà không đối chiếu code"* | **Lifecycle Hooks + Gate:** `.agents/hooks.json` (`SessionStart`, `PreInvocation`, `PostToolUse`, `Stop`) ép bơm `PRODUCT_NORTH_STAR.md` + `HANDOFF.md` và chặn dừng nếu chưa đồng bộ tài liệu sau review; `test_agent_harness_integrity()` kiểm tra skill sạch model cũ. |
| **ERR-11: Nested Chat-Completions Tool Schema on Responses API** | Khai báo `tools` dạng `{"type": "function", "function": {"name": ...}}` hoặc inject `OpenAIChatCompletionsAdapter` cho `client.responses.create`, gây `400 Missing required parameter: 'tools[0].name'`. | *"Chat Completions trước đây bọc trong `function` nên Responses API chắc cũng vậy"* | **Mechanical / Spec Gate:** Schema `tools` cho Responses API bắt buộc đặt phẳng `{"type": "function", "name": ..., "parameters": ...}` và phải tra OpenAI Docs MCP trước khi viết adapter. |

---

## 4. Rà Soát Định Kỳ Với Bài Test Ranh Giới Kiến Trúc
Chạy bài test kiểm tra ranh giới kiến trúc để phát hiện vi phạm:
```bash
uv run pytest apps/api/tests/test_architecture_boundary.py -v
```
Bài test sẽ tự động kiểm tra:
* Không vi phạm Kiến trúc Lục giác trong `packages/core/`.
* Không có chuỗi ký tự di sản cấm (`aiosqlite`, `sqlite3`, `neo4j`, `ComparisonMatrix`, `DeBERTa`).
* File `AGENTS.md` không bị phình to quá 200 dòng.
* Không có URL tuyệt đối `file:///` hoặc liên kết tương đối bị đứt trong toàn bộ tài liệu Markdown.
* Toàn bộ PRD giữ đúng cấu trúc BA tinh gọn (`120–210` dòng) và các bản kế hoạch (`docs/superpowers/plans/`) không chứa placeholder `...`.
