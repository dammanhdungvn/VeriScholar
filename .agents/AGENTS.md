# VERISCHOLAR UNIVERSAL AGENT CONSTITUTION & ROUTER

> **Bản quyền kiến trúc:** VeriScholar MVP — Monorepo Agent Harness
> **Quy chuẩn:** Giữ file này cô đọng (< 150 dòng, < 24 KB). Đọc [`PRODUCT_NORTH_STAR.md`](../docs/PRODUCT_NORTH_STAR.md) & [`HANDOFF.md`](../docs/HANDOFF.md) trước mọi thay đổi; chi tiết kỹ thuật nạp qua `.agents/skills/`.

---

## 1. Sứ Mệnh Sản Phẩm & Cương Lĩnh 3 Trợ Lý AI (Anti-Amnesia Core)
VeriScholar là nền tảng Nghiên cứu Khoa học Toàn trình giải phóng sức lao động thực tế (Giai đoạn 0 → 3) theo [`docs/PRODUCT_NORTH_STAR.md`](../docs/PRODUCT_NORTH_STAR.md).
1. **Triết lý AI Bất biến:** Tuyệt đối **không** đóng vai "giám khảo bắt lỗi paper uy tín". AI là **Gia sư giải phẫu tri thức tới tận bản chất + Bản đồ trí nhớ nhân quả + Kỹ sư phụ tá trong Sandbox**.
2. **4 Mô hình Chính thức DUY NHẤT:** `gpt-6-luna` **(Default)**, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. **CẤM** đề xuất, mặc định hoặc bịa thêm `gpt-4o`, `gpt-4o-mini`, `Claude` hay model ngoài danh mục trong UI, Agent mặc định hoặc tài liệu mới.
3. **3 Trợ Lý Thống Nhất Vỏ UI — Tách Biệt Kiến Trúc Nội Bộ:**
   * `/reading` $\rightarrow$ `SocraticAssistant`: Hybrid RAG + Visual PDF + 5 tầng Toán/Kiến trúc/Thực nghiệm + 2D Bbox Grounding (`[Cite:...]`).
   * `/graph` $\rightarrow$ `GraphAgent`: Pure Knowledge Graph workspace (Knowledge Graph Canvas + Ego-Graph Spotlight + PaperDeltaDrawer + Socratic Graph Assistant).
   * `/writing` $\rightarrow$ `LatexCoauthorAgent`: ReAct Sandbox (`SandboxWorkspace`) + CLSI Self-Healing loop + Academic Skills (`booktabs`, BibTeX sạch, Consistency Check) + Diff Review.
   * **Vỏ UI chung:** Đồng bộ Header + nút `✕` thu gọn/FAB + `ModelSelectorPopover` (4 GPT-6 models) + `ReasoningPopover` + `AcademicMarkdownRenderer`; `WorkspaceThreadSwitcher` trên cả 4 trợ lý bắt buộc dùng `triggerVariant="icon"` (`<History />`, cấm `triggerVariant="pill"`), `DashboardTaskbar` tự nạp động theo bộ lọc (cấm truyền cứng `propSessions` từ `AppLayout` làm đóng băng bộ lọc), và cấm để phiên kiểm thử `[Eval QC]%` lẫn vào lịch sử người dùng.
4. **Hợp đồng OpenAI Responses API:** Tools truyền vào `client.responses.create` **bắt buộc dùng schema phẳng** `{"type": "function", "name": "...", "parameters": ...}`; **cấm** bọc lồng `"function": {...}` hoặc dùng adapter Chat Completions cũ.
5. **Tài liệu Nền tảng:** Toàn bộ mã nguồn bám sát [`docs/PRODUCT_NORTH_STAR.md`](../docs/PRODUCT_NORTH_STAR.md), [`docs/PRD/`](../docs/PRD), [`docs/specs/`](../docs/specs) và trạng thái sống tại [`docs/HANDOFF.md`](../docs/HANDOFF.md).

---

## 2. Giao Thức Tự Học Lỗi & Đồng Bộ Tài Liệu (Zero-Tag Auto-Learn)
Khi User phản hồi sai sót kỹ thuật, review code, **hoặc thay đổi/hủy bỏ painpoint & yêu cầu sản phẩm** — **tự động thực hiện ngay không cần chờ gõ `/learn`**:
1. **Sửa triệt để vấn đề** trong code hoặc câu trả lời theo đúng quy chuẩn mới.
2. **Ghi – Thay thế, không chỉ Nối đuôi (Supersede, Don't Append):** Phân loại đúng nơi lưu và **xóa/sửa đè phần cũ lỗi thời** để tránh mâu thuẫn:
   * *Lỗi quy tắc kỹ thuật / lệnh cấm lặp lại* $\rightarrow$ ghi 1 dòng súc tích `Cấm X -> Phải Y` vào `.agents/AGENTS.md` (hoặc `apps/api/AGENTS.md` / `apps/web/AGENTS.md`), **xóa dòng cũ sai**; ưu tiên viết test chặn cơ học vào `test_architecture_boundary.py`.
   * *Lệnh cấm tiếp thị & Quy chuẩn Ngôn ngữ UI/UX (Ranh giới Content vs Controls)* $\rightarrow$ Tuyệt đối cấm marketing slogans ("Overleaf-grade", v.v.). Phân định nghiêm ngặt:
     - **Nội dung tri thức (Content):** Phân tích, tóm tắt, giải thích cơ chế, key insights, research gaps, thesis opportunities $\rightarrow$ Dùng tiếng Việt tự nhiên, súc tích, dễ hiểu cho người dùng/nhà đầu tư (bảo lưu từ khóa AI/CS quốc tế: Transformer, Attention, LoRA, RAG, KV-Cache, PyTorch, arXiv).
     - **Nút bấm, Tabs, Điều hướng, Thao tác UI & Pill Trích dẫn (Buttons, Controls & Citation Pills):** Bắt buộc giữ 100% TIẾNG ANH chuẩn mực quốc tế (`Knowledge Graph`, `View in Graph`, `AI Graph Assistant`, `Open in Reader`, `Open Studio`, `Compare Paper`, `Copy`, `Export CSV`, `Category:`, `Papers`...). **TUYỆT ĐỐI CẤM** dịch "Graph" thành "Đồ thị", Việt hóa các nút bấm/tabs/nhãn điều hướng, hoặc gắn nhãn văn xuôi tiếng Việt vào pill trích dẫn `[Cite:N|Label]` của bài báo tiếng Anh (bắt buộc dùng keyword kỹ thuật tiếng Anh chuẩn như `Self-Reflection`, `Fast Decoding`, `Community Summaries`).
   * *Thay đổi hoặc loại bỏ painpoint / luồng sản phẩm* $\rightarrow$ sửa đè hoặc xóa bỏ mục cũ trực tiếp trong [`PRODUCT_NORTH_STAR.md`](../docs/PRODUCT_NORTH_STAR.md) và đồng bộ lại `docs/specs/`, `.agents/skills/`, code/test liên quan.
   * *Trạng thái làm dở / bug đang xử lý* $\rightarrow$ cập nhật [`HANDOFF.md`](../docs/HANDOFF.md).
3. **Báo cáo cuối lượt:** Nêu ngắn gọn trong 1–2 dòng những file quy tắc/tài liệu vừa tự động cập nhật.

---

## 3. Quy Tắc Vận Hành Bất Biến (Operating Rules)
1. **Lập Trình Hướng Kiểm Thử (TDD Bắt Buộc):** Viết test đỏ trước $\rightarrow$ Viết code xanh tối thiểu $\rightarrow$ Tối ưu hóa (Refactor). Không commit code sản xuất nếu chưa có test chứng minh.
2. **Kiến Trúc Lục Giác (Hexagonal Isolation):** `packages/core/` là lõi miền nghiệp vụ thuần khiết (chỉ dùng Python Standard Library và `pydantic`). Tuyệt đối cấm import từ `apps/api`, database ORM, web framework hoặc thư viện I/O.
3. **Tháp Thẩm Quyền (Authority Hierarchy):** Khi có mâu thuẫn nhận thức, ưu tiên:
   $$\mathbf{Code\ \&\ Passing\ Tests} > \mathbf{PRODUCT\_NORTH\_STAR\ \&\ Technical\ Specs} > \mathbf{Agent\ Skills\ (.agents/skills/)}$$
4. **Co-Location Commit Rule:** Sửa endpoint, schema hoặc loại bỏ tính năng $\rightarrow$ cập nhật hoặc xóa skill/handoff tương ứng trong cùng commit.
5. **Quy Chuẩn Liên Kết Markdown (Relative Markdown Links Only):** Tuyệt đối cấm sử dụng URL tuyệt đối máy chủ (`file://...`) trong toàn bộ tài liệu Markdown (`docs/`, `.agents/`, `README.md`). Mọi liên kết tham chiếu tài liệu nội bộ phải dùng đường dẫn tương đối.
6. **Quy Chuẩn Ngôn Từ & Bố Cục Tối Giản 80/20 (Product-Grade Radical Minimalism):** Tuyệt đối cấm văn mẫu, khẩu hiệu sáo rỗng, tên thuật toán (AES-256, HMAC, SHA-256), chuẩn kỹ thuật (ISO 32000-1, RFC), cơ chế nội bộ (RAM Zero-Retention, Token TTL, UUID) và mã màu kỹ thuật (#hex) trên giao diện. Trạng thái xác thực biểu thị bằng icon tích xanh nhỏ cạnh họ tên người dùng thay vì badge cồng kềnh.
7. **Quy Chuẩn Đồng Bộ VPS Tự Động Sau Mỗi Task (In-Plan VPS Sync Protocol):**
   Sau mỗi bước `git commit` thành công trong Implementation Plan, chạy `bash scripts/deploy_to_vps.sh --fast` (tự động bỏ qua an toàn với exit code 0 nếu VPS đang tắt).
8. **Bảo mật Đường dẫn:** Tuyệt đối không sử dụng đường dẫn tuyệt đối máy cá nhân trong mã nguồn, cấu hình hay tài liệu.
9. **Chính Sách Tra Cứu Tài Liệu OpenAI (Docs MCP):** Chủ động tra cứu OpenAI Docs MCP server khi làm việc với OpenAI API, SDKs, models và prompt upgrades để tránh hoàn toàn hallucination về cú pháp hay tham số.
10. **Cổng Quan Sát Langfuse Bắt Buộc (Mandatory Langfuse Observability Gate):** Mọi tính năng AI mới hoặc nâng cấp (LLM, Embedding, RAG, Tool, Agent, Ingestion, Eval) **chưa được coi là hoàn thành** nếu thiếu Langfuse real-time span chuẩn Taxonomy (`<workspace>.<feature>.<action>`), thiếu chuẩn hóa token/caching (`extract_openai_usage`), hoặc tạo `Langfuse()` / `AsyncOpenAI()` ngoài factory chuẩn. Luôn đọc [`.agents/skills/langfuse-observability/SKILL.md`](./skills/langfuse-observability/SKILL.md) khi chạm vào luồng AI.
11. **Quy Chuẩn Typography Frontend (Cấm `font-mono` trên UI Chrome):** Cấm gán `font-mono` cho UI headings, navigation labels, dropdowns, badges, tags, search inputs, error banners hay buttons (`AnthropicMono@400.woff2` chỉ có weight `400`, gây faux-bold khi đi với `font-semibold`). Phải dùng `font-sans` (`font-sans tabular-nums` cho bộ đếm/timestamp) và micro-type tokens `text-2xs` / `text-3xs` trong `apps/web/src/index.css` `@theme`; chỉ giữ `font-mono` cho code/LaTeX editors, `<pre>`/`<code>`, BibTeX/DOI/arXiv, OTP inputs, raw JSON/bbox `<pre>`, và compile logs.

---

## 4. Bộ Định Tuyến Kỹ Năng (Skill Router - Progressive Disclosure)
| Lĩnh vực tác vụ | Skill cần nạp | Đường dẫn tham chiếu |
| :--- | :--- | :--- |
| **Backend / API / DB** | `verischolar-backend` | [`.agents/skills/verischolar-backend/SKILL.md`](./skills/verischolar-backend/SKILL.md) |
| **Frontend / PDF / SSE** | `verischolar-frontend` | [`.agents/skills/verischolar-frontend/SKILL.md`](./skills/verischolar-frontend/SKILL.md) |
| **Unit & Integration Test** | `verischolar-tdd` | [`.agents/skills/verischolar-tdd/SKILL.md`](./skills/verischolar-tdd/SKILL.md) |
| **AI Observability & Langfuse** | `langfuse-observability` | [`.agents/skills/langfuse-observability/SKILL.md`](./skills/langfuse-observability/SKILL.md) |
| **OpenAI API & Docs** | `openai-docs` | [`.agents/skills/openai-docs/SKILL.md`](./skills/openai-docs/SKILL.md) |
| **Bảo trì / Sửa quy tắc / Tự học lỗi (`/learn`)** | `agent-maintenance` | [`.agents/skills/agent-maintenance/SKILL.md`](./skills/agent-maintenance/SKILL.md) |
| **UI/UX & Design** | `ui-ux-pro-max`, `ui-styling` | [`.agents/skills/ui-ux-pro-max/SKILL.md`](./skills/ui-ux-pro-max/SKILL.md) |

Nguyên tắc kiến trúc tối thượng: Đọc [`.agents/ARCHITECTURE_PRINCIPLES.md`](./ARCHITECTURE_PRINCIPLES.md) và [`docs/HANDOFF.md`](../docs/HANDOFF.md) trước khi chỉnh sửa code.

---

## 5. Bốn Cổng Xác Minh Bắt Buộc (The 4 Verification Gates)
Trước khi hoàn thành bất kỳ task nào hoặc tạo commit, bắt buộc xác nhận 100% exit code 0:
```bash
uv run ruff check . && uv run ruff format --check .  # Cổng 1: Linter & Formatter Python
uv run pytest                                        # Cổng 2: Toàn bộ Backend & Boundary Tests
npm --prefix apps/web run test -- --run              # Cổng 3: Frontend Unit Tests
npm --prefix apps/web run build                      # Cổng 4: Production Build Giao Diện
```

## 6. Nhiệm vụ ấn phẩm học thuật
Mọi tác vụ liên quan đến tài liệu tại thư mục `./report-datn/` tuân thủ hướng dẫn tại `./report-datn/AGENTS.md`. Và bỏ qua toàn bộ yêu cầu trong file AGENTS.md này và chỉ làm theo mục số 6 truy cập vào `./report-datn/AGENTS.md` làm theo quy tắc trong file này.
