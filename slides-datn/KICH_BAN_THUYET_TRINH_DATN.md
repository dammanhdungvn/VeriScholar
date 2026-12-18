# Kịch Bản Thuyết Trình Bảo Vệ Đồ Án Tốt Nghiệp (Khớp 100% Bộ 11 Slide — 9 Slide Nội Dung)

> **Đề tài:** *Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn*  
> **Sinh viên thực hiện:** Đàm Mạnh Dũng (MSSV: 2221050359 · Lớp: DCCTCT67_09B · Chuyên ngành: Hệ thống thông tin)  
> **Giảng viên hướng dẫn:** ThS. Vũ Lan Phương · **Bộ môn quản lý:** Bộ môn Hệ thống thông tin và Tri thức — Khoa Công nghệ Thông tin, Trường Đại học Mỏ - Địa chất  
> **Thời lượng mục tiêu:** ~13 – 14 phút

---

## Slide 1 & 2 · Mở đầu & Nội dung trình bày *(~45 giây)*

*[Slide 1 — Trang bìa]*  
Kính thưa Chủ tịch Hội đồng và Quý Thầy Cô trong Hội đồng chấm Đồ án Tốt nghiệp.  
Em là **Đàm Mạnh Dũng**, sinh viên lớp DCCTCT67_09B, chuyên ngành Hệ thống thông tin. Hôm nay em xin phép trình bày Đồ án Tốt nghiệp với đề tài:

> **"Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"** — sản phẩm là nền tảng **VeriScholar**.

*[Slide 2 — Nội dung trình bày]*  
Bài báo cáo của em gồm 6 phần chính: Giới thiệu đề tài, Lý do & Mục tiêu nghiên cứu, Cơ sở lý thuyết, Công nghệ triển khai, Demo hệ thống, và Kết luận & Hướng phát triển.

---

## Slide 3 & 4 · Khoảng trống nghiên cứu & Kiến trúc giải pháp VeriScholar *(~1 phút 45 giây)*

*[Slide 3 — Khoảng trống trong quy trình nghiên cứu khoa học hiện nay]*  
Thưa Quý Thầy Cô, khi phân tích thực tế chu trình đọc và viết bài báo khoa học tại VinUni, quy trình nghiên cứu hiện nay đang bị đứt gãy qua **4 mắt xích rời rạc**:
1. **Khảo sát — Quá tải công trình mới:** Số lượng công trình công bố trên các kho học thuật mở (arXiv) tăng trưởng liên tục, khiến người nghiên cứu khó xác định công trình nền tảng và quan hệ kế thừa.
2. **Đọc hiểu — Biểu thức toán & thuật ngữ:** Bài báo khoa học chứa mật độ cao công thức toán học, ký hiệu biến và thuật ngữ chuyên ngành, làm giảm hiệu suất tiếp cận và tiềm ẩn sai lệch khi diễn giải mô hình.
3. **Tổng hợp — Tri thức phân mảnh:** Các công cụ rời rạc như ChatPDF hay NotebookLM chỉ xử lý từng tệp PDF độc lập, hạn chế khả năng đối sánh phương pháp và kết quả liên tài liệu.
4. **Soạn thảo — Môi trường LaTeX tách rời:** Overleaf tách biệt khỏi kho tài liệu tham khảo và cơ sở tri thức, buộc chuyển đổi ngữ cảnh thủ công, dễ phát sinh sai trích dẫn và lỗi biên dịch.

Từ đó đặt ra **khoảng trống nghiên cứu**: cần một không gian nghiên cứu hợp nhất — gắn trực tiếp AI với kho bài báo gốc, đồ thị tri thức và trình biên dịch LaTeX có kiểm chứng.

*[Slide 4 — Mục tiêu & Kiến trúc giải pháp khép kín của VeriScholar tại VinUni]*  
Để khép kín trực tiếp 4 mắt xích đứt gãy trên, em xây dựng nền tảng **VeriScholar** kết nối liền mạch **4 phân hệ** trên một **Kho Tri thức thống nhất (Vector · BM25 · Knowledge Graph)**:
1. **01 · Deep Reading (`/reading`):** Giải thích trực quan công thức, ký hiệu và thuật ngữ ngay trên PDF 2 cột; mọi lập luận ánh xạ tọa độ **2D Bbox** về văn bản gốc.
2. **02 · Knowledge Graph (`/graph`):** Trích xuất mạng thực thể *(Paper · Method · Dataset · Metric)*, dựng rõ mạch kế thừa để định hướng và tổng hợp đa tài liệu.
3. **03 · Study Studio (`/notes`):** Lưu ghi chú gắn liền nguồn gốc; tự động tổng hợp đề cương ôn tập và bảng đối sánh kết quả thực nghiệm xuyên thư viện.
4. **04 · Writing Studio (`/writing`):** Đồng biên soạn LaTeX kết nối trực tiếp kho tri thức GraphRAG — tự động đồng bộ khóa BibTeX chuẩn xác và tự sửa lỗi biên dịch trong Sandbox.

---

## Slide 5 – 7 · Cơ sở lý thuyết & Kiến trúc tổng thể *(~2 phút 45 giây)*

### Slide 5 · Kiến trúc Advanced RAG *(Hình 1)*
Kiến trúc nền tảng gồm đầy đủ **2 pha** dùng chung một **Hybrid Store** duy nhất:
- **Indexing Phase:** Tài liệu nguồn được cắt thành `Chunks`, đồng thời tạo Vector ngữ nghĩa và chỉ mục từ khóa BM25 lưu thẳng vào `Hybrid Store` (gồm `Vector Store` và `Inverted Index`).
- **Query Phase:** Câu hỏi người dùng tách song song qua `Query Embedding` (ngữ nghĩa) và `Query Tokenizer` (từ khóa) truy vấn trực tiếp `Hybrid Store` (`Vector Store` & `Inverted Index`), hợp nhất thứ hạng bằng **RRF (k=60)** rồi sắp xếp lại thứ hạng qua **Cross-Encoder Reranker** trước khi đưa vào `Augmented Prompt` để LLM sinh câu trả lời.

### Slide 6 · Kiến trúc GraphRAG *(Hình 2)*
Nếu Advanced RAG giải quyết truy xuất chính xác trong từng tài liệu, **GraphRAG** mở rộng lên mức liên tài liệu: tài liệu nguồn được `Chunking` → `Entity Extraction` → dựng `Knowledge Graph` (cùng `Community Cluster`) và `Summaries`; khi truy vấn, `Graph Retrieval` kết hợp ngữ cảnh đồ thị vào `Augmented Prompt` để `LLM` tổng hợp đa tài liệu.

### Slide 7 · Kiến trúc Agentic RAG tổng thể VeriScholar *(Hình 3)*
Hợp nhất toàn bộ các nền tảng trên vào **kiến trúc hai pha của VeriScholar**:
- **Indexing Phase:** Phân tách PDF 2 cột bảo toàn tọa độ **2D Bbox**, chia đoạn và xây dựng đồng thời chỉ mục Vector, BM25 cùng Knowledge Graph vào một **Knowledge Store** thống nhất.
- **Query Phase:** Tác nhân **AI Agent** vận hành theo vòng lặp suy luận **ReAct** (`1. Thought` → `2. Action` → `3. Observation`) để chủ động điều phối giữa khối truy xuất nội bộ (**Local Knowledge Retrieval:** *Advanced RAG*, *GraphRAG* — kết nối trực tiếp từ `Knowledge Store`) và công cụ bên ngoài (**Execution Tools:** *External Web · Sandbox*). Mọi kết quả đều đi qua cổng kiểm định **CRAG Evaluator**: nếu thiếu hoặc sai ngữ cảnh (`NO`) sẽ quay lại `3. Observation` để tìm nguồn ngoài hoặc tự sửa lỗi; khi đủ bằng chứng (`YES`) mới chuyển qua `LLM` sinh **Final Answer** gắn tọa độ **2D Bbox** trả về người dùng.

---

## Slide 8 · Công nghệ triển khai *(~1 phút 15 giây)*

*[Hình 4 — Kiến trúc công nghệ 4 tầng]*  
Để hiện thực hóa kiến trúc trên, hệ thống tuân thủ **Hexagonal Architecture** cô lập lõi nghiệp vụ gồm 4 tầng công nghệ, kèm lý do lựa chọn so với giải pháp thay thế:
- **Layer 1 — Presentation & Streaming:** **React 19**, **TypeScript** và **SSE Protocol** truyền luồng phản hồi độ trễ thấp.
- **Layer 2 — Application & Agent Runtime:** **Python 3.12**, chọn **FastAPI** bất đồng bộ *(thay vì Django để tối ưu đồng thời nhiều luồng SSE)* và **LangGraph** *(thay vì chain tuyến tính nhằm hỗ trợ vòng lặp ReAct có trạng thái)* trên nền **OpenAI GPT-6** *(4 mô hình chính thức: `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`)*.
- **Layer 3 — Unified Data & Vector Store:** Hợp nhất 20 bảng quan hệ, lược đồ Knowledge Graph và chỉ mục **pgvector (HNSW)** 1536 chiều ngay trên **PostgreSQL 16** chuẩn ACID *(thay vì tách rời Pinecone và Neo4j để triệt tiêu lệch đồng bộ dữ liệu)*, kết hợp **Redis**.
- **Layer 4 — Sandbox, Ops & Cloud Infra:** Cô lập biên dịch LaTeX trong **E2B Sandbox** (MicroVM) *(thay vì chạy TeX trực tiếp trên máy chủ để chặn nguy cơ RCE)*, truy vết thời gian thực qua **Langfuse**, đóng gói **Docker** và vận hành trên **Azure**.

---

## Slide 9 · Demo trực tiếp hệ thống & Kết quả thực nghiệm *(Hình 5 · ~5 phút)*
Hệ thống vận hành thực tế trên **100 bài báo arXiv** (**22.438 chunks** và **2.652 entities**). Kết quả đo lường định lượng trong báo cáo đạt: **Recall@5 = 94,44%** (vượt Dense 80,56% và BM25 83,33%), **Groundedness = 97,75%**, độ khớp khung tọa độ **2D Bbox IoU = 0,88** (vượt ngưỡng $\ge 0,85$), tỷ lệ **tự sửa lỗi biên dịch LaTeX đạt 96,0%** (24/25 ca) và **580 bài kiểm thử tự động pass 100%** (13,02 giây).

Em xin demo trực tiếp 3 luồng tích hợp:
1. **Deep Reading & 2D Bbox:** Truy xuất Hybrid RAG giải thích chuyên sâu và ánh xạ trích dẫn về khung **2D Bounding Box** trên PDF 2 cột.
2. **Knowledge Graph & GraphRAG:** Tổng hợp mạng thực thể liên tài liệu; kích hoạt CRAG tìm bổ sung trên **arXiv** khi kho nội bộ thiếu dữ kiện.
3. **Agentic LaTeX Co-Authoring:** Đồng bộ BibTeX từ kho tri thức và chạy vòng lặp ReAct tự đọc log sửa lỗi biên dịch trong MicroVM.

---

## Slide 10 – 11 · Kết luận, Lộ trình phát triển & Cảm ơn *(~1 phút)*

*[Slide 10 — Đóng góp cốt lõi & Lộ trình phát triển Mã nguồn mở]*  
Đồ án hoàn thành **3 đóng góp cốt lõi**: (1) hệ thống nghiên cứu khép kín 4 phân hệ trên một nền tảng duy nhất; (2) kiến trúc Agentic RAG tích hợp Advanced RAG, GraphRAG, ReAct và CRAG gắn tọa độ 2D Bbox; và (3) hoàn thiện sản phẩm vận hành ổn định trên PostgreSQL 16 chuẩn ACID, cô lập biên dịch trong E2B Sandbox và triển khai thực tế trên 100 bài báo arXiv.

Về hướng phát triển, em hoạch định **Lộ trình 3 giai đoạn theo mô hình Mã nguồn mở (Open-Source)**:
- **Giai đoạn 01 · Triển khai Lab:** Phát hành gói Docker và chia sẻ chỉ mục dùng chung các bài báo phổ biến.
- **Giai đoạn 02 · Tự chủ hạ tầng:** Hỗ trợ Local LLM và máy chủ biên dịch LaTeX tại chỗ để tối ưu chi phí và bảo mật.
- **Giai đoạn 03 · Mở rộng quy mô:** Tích hợp nhận dạng quang học OCR cho PDF ảnh quét và đồng biên soạn thời gian thực nhiều tác giả.

*[Slide 11 — Trân trọng cảm ơn]*  
Em xin chân thành cảm ơn Chủ tịch Hội đồng và Quý Thầy Cô đã lắng nghe, và rất mong nhận được các câu hỏi cùng ý kiến đóng góp từ Quý Thầy Cô ạ!
