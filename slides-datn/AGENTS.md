# SLIDES-DATN AGENT CONSTITUTION & PRESENTATION RULES

> **Phạm vi:** Mọi tác vụ chỉnh sửa kịch bản thuyết trình, slide HTML/CSS/SVG/JS, sơ đồ Archify và file PowerPoint trong `slides-datn/`.
> **Nguồn thẩm quyền:** Quy định & Rubric chấm điểm bảo vệ ĐATN Khoa CNTT — Trường Đại học Mỏ - Địa chất (HUMG) kết hợp phản hồi trực tiếp của tác giả.

---

## 1. Thông Tin Đề Tài Bất Biến (Verbatim Identity)
- **Tên đề tài chuẩn xác từng chữ (BẮT BUỘC có chữ "tại VinUni"):**
  *"Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"*
- **Sinh viên thực hiện:** Đàm Mạnh Dũng · **MSSV:** `2221050359` · **Lớp:** `DCCTCT67_09B` · **Chuyên ngành:** Hệ thống thông tin.
- **Giảng viên hướng dẫn:** ThS. Vũ Lan Phương · **Đơn vị:** Khoa Công nghệ Thông tin — Trường Đại học Mỏ - Địa chất (HUMG).
- **4 Mô hình GPT-6 chính thức DUY NHẤT:** `gpt-6-luna` (Default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. **Cấm** nhắc `gpt-4o` hay `Claude`.

---

## 2. Quy Chuẩn Bắt Buộc Khoa CNTT HUMG & Rubric Hội Đồng
1. **Cấu trúc 6 phần bắt buộc (khớp 1-1 giữa Mục lục Slide 2 và badge từng slide):** (1) Giới thiệu đề tài → (2) Lý do & Mục tiêu nghiên cứu *(tách rõ 2 slide đầy đủ chiều sâu: Slide 3 = 4 vấn đề thực tế học thuật khớp `1_2_tinh_cap_thiet.tex`; Slide 4 = Mục tiêu tổng quát + 4 mục tiêu kỹ thuật định lượng khớp `1_3_muc_tieu.tex` gồm `IoU ≥ 0.85`, GraphRAG ACID, ReAct LaTeX `> 90%`, CAS & BYOK — **cấm** nhét Mục tiêu vào 1 dòng sơ sài ở đáy slide)* → (3) Cơ sở lý thuyết *(trọng tâm sơ đồ kiến trúc chuẩn, lung linh, có STT `Hình 1..N`)* → (4) Công nghệ triển khai *(đủ Frontend, Backend/AI, DB/Cache, Sandbox/Observability/Cloud: React 19, FastAPI, LangGraph, PostgreSQL+pgvector, Redis, E2B, Langfuse, Docker, Azure)* → (5) Demo & Kết quả thực nghiệm *(có `Hình`/`Bảng`)* → (6) Kết luận & Hướng phát triển *(tách rõ Slide 13 = Hạn chế thực tế của phát triển độc lập: thiếu đội QC độc lập dễ sót lỗi khi go-live, chi phí server/API/Sandbox khó tự duy trì, phụ thuộc dịch vụ đám mây, giới hạn OCR & chia sẻ chỉ mục; Slide 14 = Kết luận & Hướng phát triển **Mã nguồn mở (Open-Source)** thực tế bám sát trực tiếp các hạn chế trên — **cấm** viết khẩu hiệu viển vông như "hệ sinh thái plugin cộng đồng" hay lặp lại tính năng đã hoàn thành như Docker/BYOK)*.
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
3. **Mạch Xâu chuỗi Lý thuyết Bắt buộc (Mỗi kiến trúc 1 slide riêng — Cấm gộp chung):**
   - `4 Painpoints (Giai đoạn 0→3) & Mục tiêu VeriScholar` → `Naive RAG Architecture` *(mổ xẻ Chunking, Embedding đổi chữ thành số, Vector DB)* → `Advanced RAG Architecture` *(thêm gì cho quy mô ít bài)* → `GraphRAG Architecture` *(mở rộng lên cả thư viện bài báo)* → `Agentic RAG Architecture` *(tái sử dụng kho tri thức viết bài không ảo giác)* → `ReAct Pattern` *(quy trình `Thought → Action → Observation`)* → `Ngăn xếp công nghệ` → `Demo & Thực nghiệm` → `Kết luận`.
   - **Cấm** liệt kê kỹ thuật rời rạc cụt ngủn (`Hybrid Search`, `RRF`) tách khỏi ngữ cảnh bài toán; **cấm** sinh thêm các slide kiến trúc dư thừa lặp lại.

---

## 4. Quy Chuẩn Kiến Trúc Sơ Đồ (SVG Chuẩn Lý thuyết + Screenshot QA Bắt buộc)
1. **Sơ đồ Lý thuyết phải 100% THUẦN KỸ THUẬT CHUẨN (Cấm rò rỉ chi tiết dự án):**
   - 5 sơ đồ lý thuyết (`02-naive-rag.svg`, `03-advanced-rag.svg`, `04-graph-rag.svg`, `05-agentic-rag.svg`, `06-react-pattern.svg`) phải dùng thuật ngữ kiến trúc chuẩn phổ quát; **TUYỆT ĐỐI CẤM** nhét `LaTeX`, `PostgreSQL 16`, `100 arXiv PDFs`, `VeriScholar` hay nhãn lỗi dài kiểu `"Chưa đạt (Thiếu nguồn / Lỗi LaTeX)"` vào sơ đồ lý thuyết.
   - Tách riêng từng slide: **Naive RAG** (đủ 2 tầng Indexing: `Documents → Chunking → Embedding Model → Vector Database` và Query: `User → Query → Embedding Model → Similarity Search → Top-K Context → LLM → Answer`), **Advanced RAG** (gắn nhãn `+ ADDED` rõ ràng cho `Overlap`, `Hybrid Search BM25 + RRF`, `Reranker`), **GraphRAG** (`Entity & Relation Extraction → Knowledge Graph → Community Detection → Global Summaries`), **Agentic RAG** (`ReAct Agent + Planning + Memory → Tools [Search, Knowledge Graph, Execution Sandbox] → Observation / Self-Correction`), **ReAct Pattern** (`Thought → Action → Observation` + vòng lặp).
2. **Phong cách & Hiệu ứng Flow Sơ đồ (`build_clean_svgs.mjs`):**
   - Phong cách Google/OpenAI Docs: nền trắng sạch, vùng pastel dịu (`#EBF5FF`, `#F3EEFF`, `#ECFDF5`, `#FFFBEB`), thẻ bo tròn icon nét mảnh.
   - **Cấm** dùng `<animateMotion>` đường thẳng cắt ngang xuyên qua hộp/chữ; **phải** chạy hiệu ứng `stroke-dashoffset` **chỉ trên từng đoạn đường nối `<path>` bên ngoài hộp**.
   - **Cấm** nhúng trực tiếp iframe Archify nền tối lên slide nội dung nền trắng; giữ Archify interactive (`archify-interactive/*.html`) trong ngăn **Q&A Backup (`B`)** để zoom khi hỏi đáp. Ẩn hoàn toàn `.deck-controls` khi Fullscreen.

---

## 5. Quy Trình Làm Việc & Cổng Xác Minh Bắt Buộc
1. **Script-First → Slide-Second:** Luôn chốt kịch bản nói tại [`KICH_BAN_THUYET_TRINH_DATN.md`](./KICH_BAN_THUYET_TRINH_DATN.md) khớp 100% với cấu trúc slide.
2. **Kiểm định Tự động + Chụp ảnh kiểm tra Trực quan (Bắt buộc 100% trước khi bàn giao):**
   - Chạy `node slides-datn/scripts/verify_slides.mjs --html slides-datn/index.html` (exit code 0).
   - **Bắt buộc tự chụp ảnh PNG `1920×1080` toàn bộ các slide bằng Headless Chrome và kiểm định trực quan từng slide** (kiểm tra logo, mũi tên/hộp/chữ không chồng lấn, footer sạch chỉ còn số trang) trước khi báo hoàn thành.
   - Nếu đồng bộ bản PowerPoint, chạy thêm `node slides-datn/scripts/render_svgs_to_png.mjs` và `uv run --with python-pptx --with pillow python slides-datn/scripts/build_pptx.py`.
