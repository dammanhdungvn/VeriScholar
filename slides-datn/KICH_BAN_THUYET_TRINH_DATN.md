# Kịch Bản Thuyết Trình Bảo Vệ Đồ Án Tốt Nghiệp (Khớp 100% Bộ 17 Slide — 15 Slide Nội Dung)

> **Đề tài:** *Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn*  
> **Sinh viên thực hiện:** Đàm Mạnh Dũng (MSSV: 2221050359 · Lớp: DCCTCT67_09B · Chuyên ngành: Hệ thống thông tin)  
> **Giảng viên hướng dẫn:** ThS. Vũ Lan Phương · **Bộ môn quản lý:** Bộ môn Hệ thống thông tin và Tri thức — Khoa Công nghệ Thông tin, Trường Đại học Mỏ - Địa chất  
> **Thời lượng:** ~13 – 14 phút

---

## Slide 1 & 2 · Mở đầu & Cấu trúc bài báo cáo *(~45 giây)*

*[Slide 1 — Trang bìa]*  
Kính thưa Chủ tịch Hội đồng và Quý Thầy Cô trong Hội đồng chấm Đồ án Tốt nghiệp.  
Em là **Đàm Mạnh Dũng**, sinh viên lớp DCCTCT67_09B, chuyên ngành Hệ thống thông tin. Hôm nay em xin phép trình bày Đồ án Tốt nghiệp với đề tài:

> **"Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"** — sản phẩm là nền tảng **VeriScholar**.

*[Slide 2 — Cấu trúc bài báo cáo]*  
Bài báo cáo của em gồm 6 phần chính: Giới thiệu đề tài, Lý do & Mục tiêu nghiên cứu, Cơ sở lý thuyết, Công nghệ triển khai, Demo & Kết quả thực nghiệm, và cuối cùng là Kết luận & Hướng phát triển.

---

## Slide 3 & 4 · Thực trạng ứng dụng LLM & Luồng giải pháp VeriScholar *(~1 phút 45 giây)*

*[Slide 3 — Thực trạng khi ứng dụng LLM vào nghiên cứu]*  
Thưa Quý Thầy Cô, bên trái màn hình là tình huống rất thực tế khi người nghiên cứu hay sinh viên dùng LLM phổ thông để đọc bài báo và viết *Related Work*: mô hình trả lời cực kỳ trôi chảy, dẫn rõ tên tác giả, con số *96.8% F1* và mã *DOI* — nhưng kiểm tra lại thì bài báo không tồn tại, số liệu tự bịa và hoàn toàn không biết câu đó lấy từ vị trí nào trên PDF gốc.

Từ thực tế đó nổi lên **3 Pain Points cốt lõi**:
1. **Ảo giác học thuật (LLM Hallucination):** Mô hình tự bịa trích dẫn, bịa kết quả và suy diễn sai công thức — người đọc vẫn phải dò thủ công từng trang PDF để kiểm chứng.
2. **Đứt gãy tri thức xuyên suốt quy trình:** Đọc PDF một nơi, hỏi AI trôi nổi một nơi, tổng hợp tài liệu rời rạc — không liên kết được mạch phương pháp qua hàng chục bài báo.
3. **Khoảng trống từ "Đọc" sang "Viết bài báo":** Môi trường LaTeX như Overleaf tách biệt hoàn toàn với kho bài báo đã đọc, gây sai lệch trích dẫn BibTeX và tốn nhiều thời gian sửa lỗi biên dịch.

*[Slide 4 — Mục tiêu & Luồng giải pháp VeriScholar]*  
Để giải quyết triệt để thực trạng trên, **VeriScholar** hợp nhất toàn bộ vòng đời nghiên cứu tại VinUni thành một **luồng khép kín 4 không gian** vận hành trên cùng một **Unified Knowledge Core** (`PostgreSQL 16 + pgvector + Knowledge Graph`):
1. **01 · Discovery & Deep Reading:** Tìm bài báo đa nguồn; đọc PDF 2 cột cùng Socratic AI và đối chiếu trực tiếp bằng khung tọa độ **2D Bounding Box**.
2. **02 · Knowledge Graph (GraphRAG):** Tự động trích xuất mạng thực thể (*Paper, Method, Dataset, Metric*), đối sánh liên bài và mở rộng tìm kiếm arXiv qua CRAG.
3. **03 · Notes & Study Studio:** Lưu ghi chú gắn nguồn gốc và tổng hợp *Study Guide*, *Literature Matrix*, phân tích công thức chuyên sâu bằng **Dual-Layer RAG**.
4. **04 · Agentic LaTeX Studio:** AI kế thừa trực tiếp kho tri thức đã đọc để soạn bản thảo, đồng bộ BibTeX và tự sửa lỗi biên dịch trong MicroVM Sandbox.

---

## Slide 5 – 10 · Cơ sở lý thuyết: Từ Naive RAG đến Agentic RAG & ReAct *(~3 phút 45 giây)*

### Slide 5 · Kiến trúc Naive RAG *(Hình 1)*
Truy xuất các đoạn văn bản liên quan từ kho tài liệu và đưa vào làm ngữ cảnh để LLM sinh câu trả lời qua 2 pha: *Indexing Phase* và *Query Phase*. Naive RAG dễ triển khai làm hệ thống cơ sở (Baseline), nhưng đánh đổi là chất lượng trả lời phụ thuộc hoàn toàn vào độ chính xác của bước truy xuất.

### Slide 6 · Kiến trúc Advanced RAG *(Hình 2)*
Kết hợp song song tìm kiếm ngữ nghĩa (**Dense Vector**) và từ khóa (**BM25**), hợp nhất thứ hạng bằng **RRF (k=60)** và sắp xếp lại thứ hạng qua **Cross-Encoder Reranker**. Phù hợp với tài liệu kỹ thuật và bài báo khoa học nơi cả ngữ nghĩa lẫn công thức, thuật ngữ đều quan trọng — cải thiện mạnh độ chính xác và độ bao phủ truy xuất nhưng tăng độ phức tạp xử lý và chi phí tính toán.

### Slide 7 · Kiến trúc Corrective RAG — CRAG *(Hình 3)*
Đánh giá độ liên quan của thông tin truy xuất được qua cổng **Retrieval Evaluator** và hiệu chỉnh ngữ cảnh yếu hoặc sai lệch theo 3 nhánh (*Correct · Ambiguous · Incorrect*) trước khi sinh câu trả lời. Rất phù hợp với kho tri thức có chất lượng truy xuất không đồng đều hoặc dữ liệu chưa đầy đủ, giúp giảm ảo giác nhưng phát sinh chi phí đánh giá và độ trễ tìm kiếm bổ sung.

### Slide 8 · Kiến trúc GraphRAG *(Hình 4)*
Truy xuất thông tin thông qua mạng lưới thực thể và mối quan hệ liên kết trong một **Knowledge Graph**, kết hợp phân cụm cộng đồng **Louvain** và báo cáo tóm tắt cộng đồng. Phù hợp cho tập dữ liệu giàu mối quan hệ và nhu cầu tổng hợp phức tạp xuyên nhiều bài báo, nhưng đánh đổi bằng chi phí lập chỉ mục và độ phức tạp duy trì đồ thị.

### Slide 9 · Kiến trúc Agentic RAG *(Hình 5)*
Sử dụng tác nhân AI tự lập kế hoạch truy xuất, chủ động lựa chọn công cụ (*Advanced RAG, GraphRAG, Execution Tools*) và thu thập thêm bằng chứng tại cổng **Evidence Evaluator**. Phù hợp với các tác vụ nghiên cứu phức tạp cần phối hợp nhiều nguồn dữ liệu và công cụ — mang lại tính linh hoạt vượt trội nhưng đánh đổi bằng độ trễ, chi phí suy luận và độ phức tạp điều phối.

### Slide 10 · Quy trình suy luận ReAct *(Hình 6)*
Kết hợp suy luận tường minh (**Thought**) và thực thi công cụ (**Action**) cùng bước phản hồi kết quả thực tế (**Observation**) trong một vòng lặp liên tục. Phù hợp với tác vụ đòi hỏi AI tự kiểm chứng kết quả và tự phục hồi khi gặp lỗi (như biên dịch LaTeX), nhưng cần giới hạn số vòng lặp tối đa để kiểm soát chi phí và thời gian.

---

## Slide 11 & 12 · Kiến trúc AI tổng thể & Ngăn xếp công nghệ VeriScholar *(~2 phút)*

### Slide 11 · Kiến trúc AI tổng thể hệ thống VeriScholar *(Hình 7)*
Thưa Hội đồng, trước khi đi vào ngăn xếp công nghệ cụ thể, slide này tổng hợp trực tiếp toàn bộ **6 mô hình lý thuyết** vừa trình bày vào kiến trúc AI hai pha của **VeriScholar**:
- **Indexing Phase — Unified Knowledge Construction:** Các tài liệu nguồn (**Source Documents** — Raw PDF Files) được phân tách bố cục 2 cột bảo toàn tọa độ `2D Bbox`, chia đoạn và lập đồng thời chỉ mục Vector, BM25 cùng Knowledge Graph vào một **Knowledge Store** thống nhất.
- **Query Phase — Agentic RAG & ReAct Orchestration:** Mọi **User Query** đi qua tác nhân **ReAct** (`Planner & Tool Router`) để định tuyến linh hoạt giữa *Advanced RAG*, *GraphRAG* và *Execution Tools* (`Web Fallback · Sandbox`). Mọi kết quả đều qua cổng kiểm định **CRAG Evaluator**: nếu đạt sẽ trả về **Final Answer** gắn trích dẫn `2D Bbox`, nếu chưa đạt sẽ tự quay lại vòng ReAct để tìm bổ sung hoặc tự sửa lỗi.

### Slide 12 · Ngăn xếp công nghệ VeriScholar *(Hình 8)*
Để hiện thực hóa kiến trúc AI tổng thể ở slide trước trong môi trường sản phẩm, hệ thống tuân thủ **Hexagonal Architecture** với 4 tầng công nghệ chuẩn hóa:
- **Layer 1 — Presentation & Streaming:** **React 19**, **TypeScript** và **SSE Protocol** truyền luồng phản hồi AI độ trễ thấp.
- **Layer 2 — Application & Agent Runtime:** **Python 3.12** và **FastAPI** bất đồng bộ làm REST & SSE Gateway; **LangGraph** điều phối State-Machine cho tác nhân ReAct trên nền **OpenAI GPT-6**.
- **Layer 3 — Unified Data & Vector Store:** Hợp nhất dữ liệu quan hệ, lược đồ Knowledge Graph và chỉ mục **pgvector (HNSW)** 1536 chiều ngay trên **PostgreSQL 16** chuẩn ACID, kết hợp **Redis** In-Memory Cache.
- **Layer 4 — Sandbox, Ops & Cloud Infra:** Cô lập biên dịch LaTeX trong **E2B Sandbox** (MicroVM), giám sát truy vết LLM bằng **Langfuse**, đóng gói **Docker** và triển khai trên **Azure**.

---

## Slide 13 & 14 · Demo trực tiếp & Kết quả đánh giá thực nghiệm *(~4 phút)*

### Slide 13 · Demo trực tiếp hệ thống *(Hình 9 · ~2 phút 30 giây)*
Hệ thống vận hành thực tế trên tập **100 bài báo arXiv** (**22.438 chunks** và **2.652 entities**):
1. **Deep Reading & 2D Bbox:** Truy xuất Hybrid RAG giải thích chuyên sâu và ánh xạ trích dẫn trực tiếp về khung **2D Bounding Box** trên PDF 2 cột.
2. **Knowledge Graph & GraphRAG:** Tổng hợp mạng thực thể liên tài liệu; tự động kích hoạt CRAG mở rộng truy vấn trên **arXiv** khi thiếu dữ kiện nội bộ.
3. **Agentic LaTeX Co-Authoring:** Đồng bộ khóa BibTeX từ kho tri thức vào bản thảo và chạy vòng lặp ReAct tự đọc log sửa lỗi cú pháp LaTeX trong MicroVM.

### Slide 14 · Kết quả đánh giá thực nghiệm *(Bảng 1 · ~1 phút 30 giây)*
Thực nghiệm đối chứng (*Ablation Study*) trên **36 truy vấn học thuật chuẩn**:
- **Dense Vector Search (HNSW)** đạt `Recall@5` **80.56%**; **Sparse Lexical Search (BM25)** đạt **83.33%**.
- **VeriScholar (Hybrid RRF k=60 + Reranker)** nâng `Recall@5` lên **94.44%** (**+13.88%** so với Dense baseline), `MRR@10` và `nDCG@10` cùng đạt **0.9444** trong độ trễ trung vị `P50` chỉ **93.95 ms**.
- Bốn chỉ số kiểm định hệ thống đều vượt ngưỡng thiết kế: **Citation Grounding 97.75%**, **2D Bbox Alignment IoU 0.88** (vượt mục tiêu $\ge 0.85$), **LaTeX Self-Healing 96.0%** (24/25 ca lỗi), và **580 / 580 ca kiểm thử tự động** pass 100%.

---

## Slide 15 – 17 · Hạn chế kỹ thuật, Kết luận & Lộ trình phát triển *(~1 phút 30 giây)*

*[Slide 15 — Hạn chế kỹ thuật hiện tại]*  
Đánh giá khách quan hệ thống qua 4 khía cạnh kỹ thuật:
1. **Kiểm thử tải (Load):** Mới đánh giá trên bộ truy vấn chuẩn và nhóm nhỏ; chưa stress-test chịu tải đa người dùng đồng thời.
2. **Chỉ mục Vector Index:** Đang phân lập theo từng tài khoản, chưa tái sử dụng embedding khi nhiều người dùng cùng đọc một bài báo.
3. **Tự chủ hạ tầng AI:** Quá trình suy luận LLM và biên dịch E2B Sandbox còn phụ thuộc Cloud API, phát sinh chi phí token và đòi hỏi mạng ngoài.
4. **Định dạng PDF đầu vào:** Bộ tách bố cục 2 cột tối ưu cho native PDF số hóa, chưa tích hợp mô-đun OCR cho tài liệu bản quét ảnh.

*[Slide 16 — Kết luận & Lộ trình phát triển]*  
Tổng kết lại, đồ án đạt được **3 thành tựu cốt lõi**: kiến trúc sản phẩm hợp nhất 4 phân hệ chuẩn ACID; pipeline Agentic RAG kiểm chứng tọa độ 2D trên PDF; và bằng chứng thực nghiệm định lượng thuyết phục (`94.44%`, `97.75%`, `96.0%`, `580/580` tests).

Giải quyết trực tiếp 4 hạn chế kỹ thuật vừa nêu, em hoạch định **Lộ trình 3 Phase theo mô hình Open-Source**:
- **Phase 01 · Self-Hosted & Global Index:** Phát hành gói Docker cho phòng Lab tự triển khai; chia sẻ Vector Index toàn cục qua mã băm CAS SHA-256.
- **Phase 02 · On-Premise AI & Sandbox:** Tích hợp Local LLM (`vLLM / Ollama`) và cụm biên dịch `TeX Live` cô lập nội bộ nhằm tối ưu chi phí và bảo mật.
- **Phase 03 · Scale & Collaboration:** Bổ sung Document Layout OCR cho PDF ảnh quét và hỗ trợ đồng biên soạn LaTeX thời gian thực qua CRDT.

*[Slide 17 — Trân trọng cảm ơn]*  
Em xin chân thành cảm ơn Chủ tịch Hội đồng và Quý Thầy Cô đã lắng nghe, và rất mong nhận được các câu hỏi cùng ý kiến đóng góp từ Quý Thầy Cô ạ!
