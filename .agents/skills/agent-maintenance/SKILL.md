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
2. **Sửa đổi CSDL:** Tạo migration $\rightarrow$ Cập nhật `verischolar-backend/SKILL.md`, `docs/DATABASE_ERD.md` và `scripts/dev/seed.py` trong cùng commit.
3. **Xóa một tính năng:** Xóa mã nguồn + test $\rightarrow$ Xóa bỏ hướng dẫn tương ứng trong `.agents/skills/` và bổ sung tên class/từ khóa vào blacklist cấm của `test_architecture_boundary.py`.

---

## 2. Tháp Thẩm Quyền Phân Xử Mâu Thuẫn (Authority Hierarchy)
Khi phát hiện sự sai lệch giữa tài liệu và mã nguồn, Agent bắt buộc giải quyết theo thứ tự ưu tiên:
$$\mathbf{Code\ Thực\ Tế\ \&\ Tests\ Đang\ Pass} > \mathbf{Tài\ Liệu\ Kiến\ Trúc\ (docs/ARCHITECTURE.md\ \&\ PRODUCT\_NORTH\_STAR.md)} > \mathbf{Tài\ Liệu\ Skills\ (.agents/skills/)}$$

Nếu một quy tắc trong Skill mâu thuẫn với bài test đang PASS, Agent phải coi Skill là lỗi thời và tiến hành cập nhật lại Skill theo bài test.

---

## 3. Giao Thức Tự Học Lỗi & Đồng Bộ Tài Liệu Tự Động (Zero-Tag Auto-Learn Protocol)

Khi User phản hồi AI làm sai, review kỹ thuật, nhắc quên mục tiêu/painpoint, hoặc kích hoạt `/learn`, thực hiện ngay vòng lặp 4 bước theo nguyên tắc **Supersede, Don't Append**:

1. **Bước 1 — Cô lập nguyên nhân (Root Cause Isolation):**
   Xác định chính xác: (a) Hành vi sai là gì, (b) Tại sao AI lại chọn hành vi đó (quên ngữ cảnh, skill lỗi thời, hay thiếu cổng kiểm tra), và (c) Phân loại nơi cần cập nhật.
2. **Bước 2 — Sửa ngay & Đồng bộ Theo Nguyên Tắc "Supersede, Don't Append":**
   * *Quy tắc lặp lại / lệnh cấm kỹ thuật:* Cập nhật 1 dòng `Cấm X -> Phải Y` vào `.agents/AGENTS.md` (hoặc `apps/api/AGENTS.md` / `apps/web/AGENTS.md`), **xóa bỏ dòng cũ sai/mâu thuẫn**. Giữ `.agents/AGENTS.md` `< 200` dòng (`< 24 KB`).
   * *Thay đổi painpoint / luồng sản phẩm:* Sửa đè mục tương ứng trong `docs/PRODUCT_NORTH_STAR.md` và `docs/ARCHITECTURE.md`.
   * *Tài liệu kỹ năng mâu thuẫn (`Tháp thẩm quyền`):* Quét và sửa ngay skill sai (ví dụ xóa chỉ dẫn model lỗi thời).
3. **Bước 3 — Chuyển hóa thành Cổng Chặn Cơ Học (Mechanical Gate First):**
   Nếu lỗi có thể phát hiện bằng AST, Regex, schema hoặc cấu trúc file, BẮT BUỘC viết thêm hàm kiểm thử vào `apps/api/tests/test_architecture_boundary.py` hoặc `apps/api/tests/test_opensource_readiness.py` (RED $\rightarrow$ GREEN).
4. **Bước 4 — Chuẩn hóa Công Thức Dương & Bảng Chặn Biện Minh (Positive Recipe & Red-Flag Table):**
   Ghi nhận các lỗi lặp lại vào bảng **Locked Anti-Recurrence Registry** bên dưới.

### Locked Anti-Recurrence Registry (Danh Mục Các Lỗi Đã Khóa)

| Mã lỗi | Hành vi sai đã từng xảy ra | Lời biện minh bị cấm (Red Flags) | Cơ chế khóa chống tái phạm (Defense Layer) |
| :--- | :--- | :--- | :--- |
| **ERR-01: Absolute URL Leak** | Dùng URL tuyệt đối máy chủ (`file://...`) hoặc liên kết tương đối bị đứt trong các file `.md` của repo (`docs/`, `.agents/`, `apps/*/AGENTS.md`, `README*.md`). | *"System prompt yêu cầu dùng file:// cho link"* (Nhầm giữa câu trả lời chat và tài liệu lưu trữ trong Git). | **Mechanical Gate:** `test_no_absolute_file_urls_in_markdown()` và `test_no_broken_relative_links_in_markdown()` trong `test_architecture_boundary.py`. |
| **ERR-02: Coder-Cluttered Mermaid Diagrams** | Nhồi tên file code (`.tsx`, `.py`), thẻ HTML (`<b>`, `<br/>`) vào trong các ô sơ đồ Mermaid của tài liệu kiến trúc. | *"Viết tên file code vào sơ đồ cho chi tiết"* | **Mechanical Gate:** `test_mermaid_diagrams_are_human_centric_paper_grade()` trong `test_architecture_boundary.py`. |
| **ERR-03: Engineering-Centric & Verbose UI Copy** | Đưa tên thuật toán (AES-256, HMAC), chuẩn ISO 32000-1, chính sách Zero-Retention, mã màu (#hex) lên giao diện người dùng. | *"Khoe công nghệ để trông uy tín"* | **Mechanical Gate:** `test_no_engineering_brag_or_forbidden_copy_in_frontend()` trong `test_architecture_boundary.py`. |
| **ERR-04: Personal Marker & Credential Leakage** | Để sót email cá nhân, domain VPS cá nhân hoặc IP máy chủ trong mã nguồn, cấu hình hoặc bài test công khai. | *"Chỉ là fixture test nhỏ nên giữ nguyên"* | **Mechanical Gate:** `test_oss_hygiene_no_personal_markers_repo_wide()` trong `test_opensource_readiness.py`. |
| **ERR-05: Stale Model Hallucination** | Đề xuất `gpt-4o`/`gpt-4o-mini` hoặc `Claude` do đọc nhầm tài liệu cũ. | *"Chép theo mục cũ trong SKILL.md mà không đối chiếu code"* | **Mechanical Gate:** `test_agent_harness_integrity()` kiểm tra `PRODUCT_NORTH_STAR.md` và core skills chỉ dùng 4 model GPT-6 chuẩn. |
| **ERR-06: Nested Chat-Completions Tool Schema on Responses API** | Khai báo `tools` dạng `{"type": "function", "function": {"name": ...}}` cho `client.responses.create`, gây `400 Missing required parameter: 'tools[0].name'`. | *"Chat Completions trước đây bọc trong `function` nên Responses API chắc cũng vậy"* | **Spec Gate:** Schema `tools` cho Responses API bắt buộc đặt phẳng `{"type": "function", "name": ..., "parameters": ...}` và kiểm tra qua OpenAI Docs MCP. |
| **ERR-07: Silent Seeder Failure on Fresh Docker DB** | Tạo model trong `scripts/dev/seed.py` thiếu cột `NOT NULL` (như `DocumentChunkModel.user_id`) rồi nuốt mọi `Exception`, khiến Docker khởi động với CSDL trống. | *"Đã bọc `try/except Exception` để không làm sập script offline"* | **Mechanical Gate:** `test_seed_database_inserts_chunks_with_user_id_and_populates_graph()` chạy thực tế trên PostgreSQL trong `test_opensource_readiness.py`. |

---

## 4. Rà Soát Định Kỳ Với Bài Test Ranh Giới Kiến Trúc & Chuẩn OSS
Chạy bộ kiểm thử biên kiến trúc và chuẩn mã nguồn mở:
```bash
uv run pytest apps/api/tests/test_architecture_boundary.py apps/api/tests/test_opensource_readiness.py -v
```
Bộ test sẽ tự động kiểm tra:
* Không vi phạm Kiến trúc Lục giác trong `packages/core/`.
* Không có chuỗi ký tự di sản cấm (`aiosqlite`, `sqlite3`, `neo4j`, `ComparisonMatrix`, `DeBERTa`).
* File `.agents/AGENTS.md` không vượt quá 200 dòng và sạch tham chiếu cũ.
* Không có URL tuyệt đối `file:///` hoặc liên kết tương đối bị đứt trên toàn bộ tài liệu Markdown.
* Không rò rỉ dữ liệu cá nhân, đồng bộ Docker 4 chế độ và xác minh seeding thực tế trên PostgreSQL.
