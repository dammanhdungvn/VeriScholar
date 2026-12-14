# SLIDES-DATN AGENT CONSTITUTION & PRESENTATION RULES

> **Phạm vi:** Mọi tác vụ chỉnh sửa kịch bản thuyết trình, slide HTML/CSS/SVG/JS, sơ đồ Archify và file PowerPoint trong `slides-datn/`.
> **Nguồn thẩm quyền:** Quy định & Rubric chấm điểm bảo vệ ĐATN Khoa CNTT — Trường Đại học Mỏ - Địa chất (HUMG) kết hợp phản hồi trực tiếp của tác giả.

---

## 1. Thông Tin Đề Tài Bất Biến (Verbatim Identity)
- **Tên đề tài chuẩn xác từng chữ (BẮT BUỘC có chữ "tại VinUni"):**
  *"Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"*
- **Sinh viên thực hiện:** Đàm Mạnh Dũng · **MSSV:** `2221050359` · **Lớp:** `DCCTCT67_09B`.
- **Phân biệt BẮT BUỘC (Cấm nhầm lẫn):**
  - **Ngành đào tạo:** `Công nghệ thông tin`
  - **Chuyên ngành:** `Hệ thống thông tin` *(KHÔNG viết "Chuyên ngành Hệ thống thông tin và Tri thức")*
  - **Bộ môn quản lý chuyên ngành:** `Bộ môn Hệ thống thông tin và Tri thức` *(KHÔNG viết "Bộ môn Hệ thống thông tin")*
  - **Khoa / Trường:** `Khoa Công nghệ Thông tin` — `Trường Đại học Mỏ - Địa chất` *(bỏ chữ `(HUMG)` trên tiêu đề slide bìa/cảm ơn)*.
- **Giảng viên hướng dẫn:** ThS. Vũ Lan Phương.
- **4 Mô hình GPT-6 chính thức DUY NHẤT:** `gpt-6-luna` (Default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. **Cấm** nhắc `gpt-4o` hay `Claude`.

---

## 2. Quy Chuẩn Bắt Buộc Khoa CNTT HUMG & Rubric Hội Đồng
1. **Cấu trúc 6 phần bắt buộc (khớp 1-1 giữa Mục lục Slide 2 và badge từng slide) — Văn phong Senior BA & Technical Architect:** (1) Giới thiệu đề tài *(bỏ `(HUMG)` trên `TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT`)* → (2) Lý do & Mục tiêu nghiên cứu *(Slide 3 = 4 bài toán nghiệp vụ theo chuẩn Business Analysis gắn trực tiếp 4 phân hệ; Slide 4 = Mục tiêu tổng quát & phạm vi 4 phân hệ — cấm viết văn đời thường kiểu `"công thức khó"`, `"AI ngoài dễ sai"`, `"kho đã xây"`)* → (3) Cơ sở lý thuyết *(6 sơ đồ khoa học chuẩn `Hình 1..6` + thanh `Khi nào dùng | Đánh đổi`)* → (4) Công nghệ triển khai *(chỉ giữ các **thành phần kiến trúc mức hệ thống / System-Level Pillars** đứng tách bạch từng thẻ: `React 19`, `TypeScript`, `SSE`, `Python 3.12`, `FastAPI`, `LangGraph`, `OpenAI GPT-6`, `PostgreSQL 16`, `pgvector`, `Redis`, `E2B Sandbox`, `Langfuse`, `Docker`, `Azure` với nhãn vai trò ngắn gọn chuẩn kỹ thuật như `LLM Monitoring`, `Isolated MicroVM`, `Containerization`, `Cloud Infrastructure` — **cấm** đưa CSS/UI/JS/Python micro-libraries mức cài đặt như `Tailwind`, `Vite`, `Zustand`, `PDF.js`, `KaTeX`, `D3-Force`, `PyMuPDF`, `FlashRank`, `SQLAlchemy`, `NetworkX`)* → (5) Demo & Kết quả thực nghiệm *(có `Hình`/`Bảng` chuẩn IR Evaluation kèm bảng chú thích `Recall@5`, `MRR@10`, `nDCG@10`, `P50 Latency`, `IoU` và 4 KPI chuẩn kỹ thuật)* → (6) Kết luận & Hướng phát triển *(Slide 14 = 4 hạn chế kỹ thuật/vận hành; Slide 15 = 3 nhóm Kết quả đạt được + 3 giai đoạn lộ trình **Open-Source** chuẩn BA/Architect)*.
2. **Slide Number, Logo đồng nhất 100% & Footer tối giản (`Cấm chữ thừa`):**
   - Hiển thị **Slide Number (`X / Tổng`)** góc dưới phải trên **TẤT CẢ các slide** (kể cả Cover và Thank You).
   - **Cấm** ghi `ĐATN...`, `VeriScholar` ở footer; **cấm** ghi số phút (`15 phút`, `1 phút`, `2 phút`...) trên slide hay thanh điều khiển.
   - **2 Logo (`logo_humg.png`, `logo_khoa_cntt.png`):** Phải giữ **CÙNG MỘT KÍCH THƯỚC VÀ VỊ TRÍ ĐỒNG NHẤT 100% XUYÊN SUỐT TẤT CẢ CÁC SLIDE** theo chuẩn Slide 13 (`112×112px` box, `108×108px` img, HUMG góc trên trái, Khoa CNTT góc trên phải, `mix-blend-mode: multiply` hòa nền) — **cấm** làm logo slide nội dung nhỏ hơn slide bìa/cảm ơn hoặc đặt 2 logo sát nhau.
3. **Thông số kỹ thuật Slide:**
   - Tối đa **15 slide nội dung** (không kể slide bìa và slide cảm ơn).
   - Cỡ chữ tối thiểu **`28pt`** (level 1), **`24pt`** (level 2); tối đa **`9 dòng/slide`** (không kể tiêu đề).
   - **Chuẩn điểm tối đa Rubric 1.1 (`0.75/0.75`) & Thiết kế Doanh nghiệp:** Ít chữ nhất có thể, bố cục thoáng sạch (light editorial cover & content slides), **chữ trên slide chủ yếu là keywords ngắn gọn**, cấm nhồi đoạn văn dài hoặc ríu rít (gây lỗi đọc slide — `0 điểm` Rubric 1.2).
4. **Thời lượng & Tỷ trọng (trình bày thực tế + Hỏi – Đáp):**
   - **Không sa đà quá lâu vào lý thuyết**; dành tỷ trọng lớn cho **Demo trực tiếp sản phẩm & Kết quả thực nghiệm**.
5. **4 Tiêu chí Ăn điểm Tối đa trong Rubric (Bắt buộc có trong Kịch bản & Slide):**
   - **So sánh Lựa chọn Công nghệ (Rubric 3 — `1.0đ`):** Cấm chỉ liệt kê công nghệ → Phải giải thích **lý do chọn & so sánh với giải pháp thay thế** (VD: PostgreSQL 16 + `pgvector` ACID vs tách Pinecone/Neo4j; FastAPI Async vs Django; E2B MicroVM vs chạy TeX trực tiếp; LangGraph vs chain tuyến tính; Langfuse + Docker + Azure).
   - **So sánh Giải pháp & Liên kết Logic (Rubric 4.1 & 4.3 — `1.5đ`):** So sánh VeriScholar với công cụ rời rạc (ChatPDF, NotebookLM, Overleaf) và có câu dẫn dắt logic giữa các phần/slide.
   - **Tính mới & Phân định tự làm (Rubric 5.2 & Phản biện — `2.0đ`):** Nêu rõ khác biệt >50% so với đồ án thông thường; phân định rõ phần tự thiết kế/lập trình và phần tham khảo.
   - **2 Mục Điểm Thưởng Bonus (`+1.0đ`):** Nêu rõ **công nghệ ngoài CTĐT** (`FastAPI Async`, `pgvector HNSW`, `LangGraph`, `E2B MicroVM`, `Langfuse`, `Hexagonal Architecture` — `+0.5đ` mục 5.5) và **đánh giá định lượng bằng chuẩn & testing** (`Recall@5 94.44%`, `Groundedness 97.75%`, `IoU = 0.88`, `LaTeX 96%`, `580 tests pass` — `+0.5đ` mục 5.6).

---

## 3. Quy Chuẩn Văn Phong, Kính Ngữ & Mạch Xâu Chuỗi (Assertion-Evidence)
1. **Kính ngữ chuẩn mực:** Mở đầu *"Kính thưa Chủ tịch Hội đồng và Quý Thầy Cô trong Hội đồng chấm Đồ án Tốt nghiệp..."*; xưng **`em`**, gọi **`Quý Thầy Cô`** / **`Hội đồng`** nhất quán.
2. **Tách bạch Chữ trên Slide/Tiêu đề vs Lời Thuyết Trình:**
   - **Trên Slide & Tiêu đề mục:** Tiêu đề và chú thích hình **ngắn gọn, súc tích** (VD: `Naive RAG Architecture` + `Hình 1: Kiến trúc Naive RAG`; **cấm** tiêu đề dài dòng kiểu `"RAG & Advanced RAG: Truy xuất chính xác cho phân hệ Đọc sâu"` hoặc caption ngoặc đơn dài). Cấm đưa `"ChatGPT"` vào tiêu đề, cấm lộ URL route `/reading`, `/graph`, `/writing`, cấm ví von suồng sã lên thẳng slide, và **cấm tuyệt đối dùng cụm từ `"liêm chính"` / `"liêm chính học thuật"` trên slide → phải dùng ngôn từ chuyên nghiệp chuẩn kỹ thuật (`Độ tin cậy trích dẫn`, `Tính xác thực dữ liệu`)** (đã khóa kiểm tra tự động trong `verify_slides.mjs`).
   - **Trong Lời nói (`KICH_BAN_THUYET_TRINH_DATN.md` & Speaker Notes):** Văn nói tự nhiên, mạch lạc theo **Hướng A — Bắc cầu HTTT → AI mới** (*CSDL → Naive RAG*, *Chỉ mục kép → Advanced RAG*, *ERD → GraphRAG*, *Workflow State Machine → Agentic RAG & ReAct*).
3. **Mạch Xâu chuỗi Lý thuyết Khoa học Bắt buộc (Mỗi kiến trúc 1 slide riêng + Thanh 2 cột `Khi nào dùng | Đánh đổi` — Cấm gộp chung):**
   - `Lý do: 4 bài toán nghiệp vụ` → `Mục tiêu & Phạm vi 4 phân hệ` → `Naive RAG Architecture` *(2 mũi tên 1 chiều song song Query Vector / Top-K Matches)* → `Advanced RAG Architecture` *(2 nhánh song song Semantic Search vs BM25 Keyword hội tụ vào RRF → Reranker)* → `Corrective RAG (CRAG)` *(cổng chấm điểm 3 nhánh Correct / Ambiguous / Incorrect)* → `GraphRAG Architecture` *(đồ thị thực thể mini nút tròn–cạnh có nhãn + Louvain Community)* → `Agentic RAG Architecture` *(hình thoi quyết định chuẩn Flowchart YES/NO)* → `ReAct Pattern` *(quy trình vận hành bắt buộc `Thought → Action → Observation`)* → `Ngăn xếp công nghệ 4×3` → `Demo & Thực nghiệm` → `Hạn chế hiện tại` → `Kết luận & Định hướng Open-Source`.
   - **Cấm** nhồi thêm các biến thể RAG không phải trọng tâm dự án (`Multi-Query`, `Self-RAG`, `Multi-Hop`) hay liệt kê kỹ thuật rời rạc tách khỏi ngữ cảnh bài toán.

---

## 4. Quy Chuẩn Kiến Trúc Sơ Đồ (SVG Chuẩn Lý thuyết + Screenshot QA Bắt buộc)
1. **Sơ đồ Lý thuyết phải 100% THUẦN KỸ THUẬT CHUẨN (Cấm rò rỉ chi tiết dự án):**
   - 6 sơ đồ lý thuyết (`02-naive-rag.svg`, `03-advanced-rag.svg`, `04-corrective-rag.svg`, `05-graph-rag.svg`, `06-agentic-rag.svg`, `07-react-pattern.svg`) phải dùng thuật ngữ kiến trúc chuẩn phổ quát; **TUYỆT ĐỐI CẤM** nhét `LaTeX`, `PostgreSQL 16`, `100 arXiv PDFs`, `VeriScholar` hay nhãn lỗi dài kiểu `"Chưa đạt (Thiếu nguồn / Lỗi LaTeX)"` vào sơ đồ lý thuyết.
   - Tách riêng từng slide: **Naive RAG** (đủ 2 tầng Indexing + Query với 2 mũi tên song song một chiều rõ ràng), **Advanced RAG** (2 nhánh song song `SEMANTIC SEARCH` và `KEYWORD SEARCH` hội tụ `RRF Fusion → Reranker`), **Corrective RAG / CRAG** (`Retrieval Evaluator` 3 nhánh `✓ CORRECT` / `⚠ AMBIGUOUS` / `✕ INCORRECT`), **GraphRAG** (đồ thị thực thể thật dạng `<circle>` + cạnh có nhãn + cụm `Louvain Community Cluster`), **Agentic RAG** (thoi quyết định `◇ Evaluate Evidence / Sufficient?` với nhánh `YES` / `NO`), **ReAct Pattern** (`Thought → Action → Observation` + vòng lặp).
2. **Phong cách & Hiệu ứng Flow Sơ đồ (`build_clean_svgs.mjs`):**
   - Phong cách Google/OpenAI Docs: nền trắng sạch, vùng pastel dịu (`#EBF5FF`, `#F3EEFF`, `#ECFDF5`, `#FFFBEB`), thẻ bo tròn icon nét mảnh; mỗi slide kiến trúc có đúng 1 dòng `.arch-essence` ở trên và 1 dòng `.tradeoff-strip` (`Khi nào dùng | Đánh đổi`) ở dưới.
   - **Cấm** dùng `<animateMotion>` đường thẳng cắt ngang xuyên qua hộp/chữ; **phải** chạy hiệu ứng `stroke-dashoffset` **chỉ trên từng đoạn đường nối `<path>` bên ngoài hộp**.
   - **Hiệu ứng dòng chảy Fiber-Optic Comet 60fps + Phase Spotlight (`build_clean_svgs.mjs` + `arch_flow.js`):** 6 sơ đồ Slides 5–10 chạy theo **đúng 100% thứ tự nhân quả từng chặng** (hỗ trợ `<rect>`, `<circle>`, `<polygon>`; có vòng lặp thật 1 lần retry rồi mới `Goal Met` trên `Agentic RAG` / `ReAct Pattern`; **cấm** bắn nhiều nhánh xung đột cùng lúc). Hiển thị sao chổi đa hạt (`getPointAtLength`), gợn sóng lan nhẹ khi chạm Node, làm nổi pha đang chạy (`Phase Spotlight`), đồng bộ bảng màu gốc từng Node và **luôn reset về Node 1** khi Next/Prev vào slide.
   - **Cấm** nhúng trực tiếp iframe Archify nền tối lên slide nội dung nền trắng; giữ Archify interactive (`archify-interactive/*.html`) trong ngăn **Q&A Backup (`B`)** để zoom khi hỏi đáp. Ẩn hoàn toàn `.deck-controls` khi Fullscreen.

---

## 5. Quy Trình Làm Việc & Cổng Xác Minh Bắt Buộc
1. **Script-First → Slide-Second:** Luôn chốt kịch bản nói tại [`KICH_BAN_THUYET_TRINH_DATN.md`](./KICH_BAN_THUYET_TRINH_DATN.md) khớp 100% với cấu trúc slide.
2. **Kiểm định Tự động + Chụp ảnh kiểm tra Trực quan (Bắt buộc 100% trước khi bàn giao):**
   - Chạy `node slides-datn/scripts/verify_slides.mjs --html slides-datn/index.html` (exit code 0).
   - **Bắt buộc tự chụp ảnh PNG `1920×1080` toàn bộ các slide bằng Headless Chrome và kiểm định trực quan từng slide** (kiểm tra logo, mũi tên/hộp/chữ không chồng lấn, footer sạch chỉ còn số trang) trước khi báo hoàn thành.
   - Nếu đồng bộ bản PowerPoint, chạy thêm `node slides-datn/scripts/render_svgs_to_png.mjs` và `uv run --with python-pptx --with pillow python slides-datn/scripts/build_pptx.py`.
