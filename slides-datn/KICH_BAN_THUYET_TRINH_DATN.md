# Kịch Bản Thuyết Trình Bảo Vệ Đồ Án Tốt Nghiệp (Khớp 16 Slide)

> **Đề tài:** *Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn*  
> **Sinh viên thực hiện:** Đàm Mạnh Dũng (MSSV: 2221050359 · Lớp: DCCTCT67_09B)  
> **Giảng viên hướng dẫn:** ThS. Vũ Lan Phương · **Đơn vị:** Khoa Công nghệ Thông tin — Trường Đại học Mỏ - Địa chất  
> **Thời lượng:** ~13 – 14 phút (nhịp nói tự nhiên, câu ngắn gọn, giải thích theo bản chất để hội đồng dễ theo dõi)

---

## Slide 1 & 2 · Mở đầu & Cấu trúc bài báo cáo *(~45 giây)*

*[Slide 1 — Trang bìa]*  
Kính thưa Chủ tịch Hội đồng và Quý Thầy Cô trong Hội đồng chấm Đồ án Tốt nghiệp.

Em là **Đàm Mạnh Dũng**, sinh viên lớp DCCTCT67_09B, chuyên ngành Hệ thống thông tin. Hôm nay em xin phép trình bày Đồ án Tốt nghiệp với đề tài:

> **"Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"** — tên sản phẩm là **VeriScholar**.

*[Slide 2 — Cấu trúc bài báo cáo]*  
Bài trình bày của em gồm 6 phần chính: đầu tiên là lý do và mục tiêu nghiên cứu; tiếp theo là phần cơ sở lý thuyết giải thích mạch tiến hóa các kiến trúc RAG; thứ ba là ngăn xếp công nghệ triển khai; thứ tư là phần demo trực tiếp và kết quả đánh giá thực nghiệm; và cuối cùng là hạn chế hiện tại, kết luận cùng hướng phát triển mã nguồn mở.

---

## Slide 3 & 4 · Lý do & Mục tiêu nghiên cứu *(~1 phút 45 giây)*

*[Slide 3 — Lý do nghiên cứu: 4 rào cản cốt lõi]*  
Thưa Quý Thầy Cô, khi trực tiếp tìm hiểu quy trình đọc tài liệu và viết bài báo khoa học tại môi trường nghiên cứu như VinUni, em nhận thấy người làm khoa học đang vướng ở **bốn rào cản rất thực tế**, cũng chính là lý do ra đời bốn phân hệ của hệ thống:

- **Thứ nhất, ở khâu đọc và học bài báo chuyên sâu:** bài báo khoa học dày đặc công thức và kiến trúc phức tạp; nếu đưa sang các công cụ AI phổ thông bên ngoài thì mô hình rất dễ suy diễn sai và đặc biệt là không chỉ ra được câu trả lời lấy từ dòng nào trên file PDF gốc để đối chiếu.
- **Thứ hai, ở khâu tổng hợp kho tài liệu:** khi đọc hàng chục bài báo rời rạc, rất khó nhìn thấy mạch kế thừa giữa các phương pháp và so sánh thực nghiệm liên bài.
- **Thứ ba, ở khâu tích lũy kiến thức:** các ghi chú, công thức và ý tưởng thường bị ghi phân tán ra ngoài, tách rời khỏi tài liệu gốc nên rất dễ quên và khó tái sử dụng khi viết bài.
- **Thứ tư, ở khâu biên soạn bản thảo LaTeX:** công cụ phổ biến nhất hiện nay là Overleaf lại không có AI gắn trực tiếp với kho tri thức mà người nghiên cứu vừa đọc, khiến người viết vừa phải tự tra nguồn thủ công, vừa tốn nhiều giờ sửa lỗi biên dịch LaTeX và BibTeX.

*[Slide 4 — Mục tiêu nghiên cứu: 4 phân hệ khép kín]*  
Từ bốn rào cản đó, mục tiêu tổng quát của em là xây dựng nền tảng **VeriScholar** hợp nhất **bốn phân hệ khép kín** trên cùng một kho tri thức có kiểm chứng:

1. **Đọc sâu & Học tập:** giải phẫu bài báo đến tận bản chất công thức, kèm đối chiếu thẳng về đúng vị trí trên PDF gốc.
2. **Đồ thị Tri thức:** tổ chức toàn bộ kho bài báo thành đồ thị thực thể để so sánh và tổng hợp liên bài.
3. **Sổ tay Ghi chú:** lưu giữ ghi chú gắn liền nguồn gốc tài liệu để ôn tập và tái dùng ngay khi viết.
4. **Soạn thảo LaTeX:** đồng tác giả AI kế thừa trực tiếp kho tri thức đã đọc để viết bài có căn cứ và tự sửa lỗi biên dịch trong môi trường cô lập.

---

## Slide 5 – 10 · Cơ sở lý thuyết: Tiến hóa từ Naive RAG đến Agentic RAG & ReAct *(~3 phút 45 giây)*

Thưa Hội đồng, trong thực tế khi nhắc tới AI nghiên cứu, có rất nhiều tên gọi nghe qua khá phức tạp như *Naive RAG*, *Advanced RAG*, *CRAG*, *GraphRAG* hay *Agentic RAG*. Nhưng nếu nhìn đúng bản chất, tất cả đều đi từ **một kiến trúc gốc là Naive RAG** — mỗi kiến trúc phía sau chỉ bổ sung đúng một thành phần để giải quyết một giới hạn của kiến trúc trước.

```mermaid
flowchart LR
    N["1. Naive RAG\n(Kiến trúc gốc)"] -->|"+ Hybrid Search\nRRF & Reranker"| A["2. Advanced RAG\n(Tìm sâu chính xác)"]
    A -->|"+ Retrieval Evaluator\n(3 nhánh xử lý)"| C["3. Corrective RAG\n(Kiểm định nguồn)"]
    C -->|"+ Knowledge Graph\n& Louvain Clusters"| G["4. GraphRAG\n(Tổng hợp cả thư viện)"]
    G -->|"+ Planning, Tools\n& ReAct Loop"| AG["5. Agentic RAG\n+ ReAct Pattern"]
```

### Slide 5 · Naive RAG Architecture *(Hình 1)*
Bắt đầu từ bản chất của ChatGPT: các mô hình ngôn ngữ lớn (LLM) rất giỏi suy luận và diễn đạt, nhưng chỉ trả lời dựa trên kiến thức đã học sẵn từ trước. Khi hỏi về một bài báo PDF riêng hoặc bảng số liệu mới, nó không có dữ liệu nên dễ bịa.

**Naive RAG** giải quyết việc này bằng hai pha giống tư duy lập chỉ mục và truy vấn cơ sở dữ liệu:
- Ở pha **Indexing**, vì bài báo dài nhiều trang nên hệ thống cắt tài liệu thành từng đoạn nhỏ gọi là **Chunks**. Vì máy tính không hiểu ý nghĩa câu chữ trực tiếp mà chỉ tính toán được trên con số, mô hình **Embedding** biến mỗi đoạn chữ thành một vector số đại diện cho ngữ nghĩa rồi lưu vào **Vector Database**.
- Ở pha **Query**, câu hỏi của người dùng cũng được đổi thành vector để tìm **Top-k** đoạn gần nghĩa nhất, ghép kèm câu hỏi gốc đưa cho **LLM** tổng hợp câu trả lời.

### Slide 6 · Advanced RAG Architecture *(Hình 2)*
Tuy nhiên, với bài báo khoa học chứa nhiều ký hiệu toán học và tên mô hình viết tắt như `RRF k=60` hay `Recall@5`, tìm theo ngữ nghĩa gần đúng dễ bỏ sót cụm từ chính xác.

Vì vậy, **Advanced RAG** bổ sung đúng ba mảnh ghép vào lõi cũ: chạy song song **hai nhánh truy xuất** — tìm theo ngữ nghĩa (**Semantic Search**) và tìm khớp từ khóa chính xác (**Keyword / BM25**) — sau đó gộp thứ hạng bằng thuật toán **RRF Fusion** và dùng **Reranker** chọn lọc lại các đoạn sát nhất trước khi đưa cho LLM. Đây là nền tảng cho phân hệ **Đọc sâu PDF** trong VeriScholar.

### Slide 7 · Corrective RAG — CRAG *(Hình 3)*
Kể cả đã tìm kiếm lai, vẫn có tình huống câu hỏi vượt ra ngoài kho tài liệu hiện có nên các đoạn tìm về không đủ liên quan; nếu cứ ép LLM trả lời thì vẫn xảy ra ảo giác.

**Corrective RAG (CRAG)** bổ sung một nút gác cổng đánh giá chất lượng nguồn là **Retrieval Evaluator** để phân loại kết quả thành ba nhánh: nếu **Đúng và đủ (Correct)** thì đi thẳng sang sinh câu trả lời; nếu **Mơ hồ (Ambiguous)** thì tinh lọc và bổ sung nguồn; còn nếu **Không liên quan (Incorrect)** thì tự động mở rộng tìm kiếm bên ngoài — trong VeriScholar chính là tự gọi tìm bài mới trên **arXiv**.

### Slide 8 · GraphRAG Architecture *(Hình 4)*
Ba kiến trúc trên xử lý rất tốt khi làm việc với một vài bài báo, nhưng khi người dùng có **cả một thư viện hàng trăm bài** và muốn hỏi tổng quan hay so sánh mạch kế thừa phương pháp thì nhặt từng đoạn văn rời rạc không đủ bức tranh toàn cảnh.

**GraphRAG** mở rộng bằng cách trích xuất tri thức thành **Đồ thị thực thể – quan hệ** (*Bài báo – Phương pháp – Bộ dữ liệu – Chỉ số đo*), sau đó phân cụm cộng đồng (**Louvain Community Clusters**) và tóm tắt theo chủ đề. Nhờ đó, hệ thống trả lời được các câu hỏi tổng hợp xuyên suốt cả thư viện cho phân hệ **Đồ thị Tri thức**.

### Slide 9 · Agentic RAG Architecture *(Hình 5)*
Khi đã có sẵn kho tri thức chất lượng gồm cả Vector lẫn Đồ thị, câu hỏi tiếp theo là: làm sao tận dụng nguồn tri thức đó để AI tự chủ hỗ trợ viết bài báo mà không bịa số liệu?

Ở đây, Quý Thầy Cô có thể hình dung rất đơn giản: **LLM giống như một bộ não biết suy luận; khi được trang bị thêm các công cụ hành động** như tìm kiếm nội bộ, tra cứu arXiv, đọc Đồ thị Tri thức hay chạy trình biên dịch LaTeX, **nó trở thành Agentic RAG**. Tác nhân tự lên kế hoạch, gọi công cụ phù hợp, rồi qua bước kiểm định **Evaluate Evidence**: nếu bằng chứng chưa đủ hoặc biên dịch còn lỗi thì quay lại lặp tiếp, đạt chuẩn mới xuất kết quả cuối cùng.

### Slide 10 · ReAct Pattern *(Hình 6)*
Và để tác nhân Agentic không hành động tùy tiện mà tuân theo một quy trình có kiểm soát, hệ thống áp dụng mẫu thiết kế **ReAct Pattern** (*Reason + Act*). Mọi bước đều xoay quanh bốn chặng rõ ràng: **Suy luận (Thought)** để quyết định bước làm tiếp theo $\rightarrow$ **Hành động (Action)** gọi công cụ cụ thể $\rightarrow$ **Quan sát (Observation)** đọc kết quả thật trả về từ công cụ $\rightarrow$ và đánh giá điều kiện dừng. Nếu phát hiện thiếu nguồn hoặc biên dịch LaTeX báo lỗi, vòng lặp tự động chạy lại cho tới khi đạt mục tiêu.

---

## Slide 11 · Ngăn xếp công nghệ triển khai *(~1 phút 30 giây)*

*[Slide 11 — Hình 7: Ngăn xếp công nghệ VeriScholar]*  
Đưa toàn bộ nền tảng lý thuyết trên vào hệ thống thực tế, em tổ chức **VeriScholar** thành bốn tầng công nghệ tinh gọn:

- **Tầng 1 — Giao diện (Frontend):** xây dựng trên **React 19 & TypeScript**; dùng **PDF.js & KaTeX** để hiển thị bài báo hai cột, tô sáng khung tọa độ 2D Bbox và công thức toán học; kết hợp **D3-Force & SSE** cho đồ thị tri thức tương tác và truyền phản hồi AI thời gian thực.
- **Tầng 2 — Backend & Điều phối AI:** sử dụng **FastAPI (Python)** bất đồng bộ theo **Kiến trúc Lục giác** để tách sạch lõi nghiệp vụ khỏi hạ tầng; điều phối luồng tác nhân và vòng lặp tự sửa lỗi bằng **LangGraph** trên nền mô hình **OpenAI GPT-6** (mặc định là `gpt-6-luna`).
- **Tầng 3 — Lưu trữ & Truy xuất:** em hợp nhất toàn bộ dữ liệu quan hệ, chỉ mục vector (`pgvector HNSW`), tìm kiếm từ khóa và Đồ thị Tri thức vào cùng một hệ quản trị **PostgreSQL 16** để đảm bảo giao dịch **ACID** thay vì tách rời nhiều cơ sở dữ liệu dễ lệch trạng thái; kết hợp **Redis** làm bộ nhớ đệm tăng tốc.
- **Tầng 4 — Hạ tầng, Giám sát & Cloud:** cô lập hoàn toàn quá trình biên dịch LaTeX trong **E2B MicroVM Sandbox** để bảo mật máy chủ; theo dõi luồng gọi AI, token và chất lượng phản hồi thời gian thực bằng **Langfuse**; đóng gói đồng nhất qua **Docker** và triển khai trên **Azure**.

---

## Slide 12 & 13 · Demo trực tiếp & Kết quả đánh giá thực nghiệm *(~4 phút)*

### Slide 12 · Demo trực tiếp sản phẩm *(Hình 8 · ~2 phút 30 giây)*
Thưa Quý Thầy Cô, hiện tại hệ thống đang vận hành trên kho dữ liệu thực tế gồm **100 bài báo arXiv** thuộc 7 lĩnh vực với hơn **22.400 phân đoạn văn bản** và **2.652 thực thể đồ thị**. Em xin demo nhanh ba phân hệ chính theo đúng mạch làm việc của một nhà nghiên cứu:

1. **Đọc sâu PDF (2D Bbox):** Em mở một bài báo hai cột và đặt câu hỏi chi tiết về cơ chế và bảng số liệu. Khi trợ lý trả lời kèm thẻ trích dẫn `[Cite:1]`, `[Cite:2]`, em bấm trực tiếp vào thẻ — khung PDF bên trái lập tức cuộn tới đúng trang và **tô sáng chính xác đoạn chứa câu gốc** để kiểm chứng ngay trong một giây.
2. **Đồ thị Tri thức (GraphRAG):** Sang không gian Đồ thị Tri thức, em hỏi so sánh các hướng phương pháp trong cả thư viện — trợ lý tổng hợp mạch lạc từ các cụm cộng đồng. Khi em cố tình hỏi một chủ đề mới chưa có trong kho, hệ thống tự nhận diện thiếu bằng chứng và chủ động gọi tìm kiếm trên **arXiv** để bổ sung nguồn trước khi trả lời.
3. **Soạn thảo LaTeX (Self-Heal):** Cuối cùng, tại không gian soạn thảo, em yêu cầu trợ lý viết đoạn *Related Work* dựa trên đúng các bài báo vừa đọc, tự gắn trích dẫn BibTeX và gửi vào **E2B Sandbox** biên dịch ra PDF. Khi cố tình tạo lỗi cú pháp LaTeX, tác nhân tự đọc log lỗi biên dịch, khoanh đúng dòng sai, đề xuất bản sửa và biên dịch lại thành công.

### Slide 13 · Kết quả đánh giá thực nghiệm *(Bảng 1 · ~1 phút 30 giây)*
Bên cạnh phần demo, em đánh giá định lượng đối chứng (*Ablation Study*) trên bộ **36 truy vấn học thuật chuẩn**. Trên slide em có chú thích ngắn gọn ý nghĩa các chỉ số để Hội đồng tiện theo dõi:
- **`Recall@5`** đo tỷ lệ câu hỏi tìm đúng được đoạn nguồn gốc ngay trong 5 kết quả đầu tiên.
- **`MRR@10`** và **`nDCG@10`** đo mức độ đưa đúng đoạn quan trọng lên vị trí đầu bảng xếp hạng.
- **`Độ trễ P50`** là thời gian truy xuất trung vị, còn **`IoU`** là độ chồng khớp giữa khung tô sáng và đoạn văn bản thực trên trang PDF.

Kết quả cho thấy: nếu chỉ dùng tìm kiếm ngữ nghĩa Vector, `Recall@5` đạt **80,56%**; nếu chỉ dùng từ khóa BM25 đạt **83,33%**. Khi kết hợp tìm kiếm lai cùng RRF và tái xếp hạng trong **VeriScholar**, `Recall@5` tăng vọt lên **94,44%**, `MRR@10` và `nDCG@10` cùng đạt **0,9444** trong độ trễ trung vị chỉ **93,95 mili-giây**.

Các chỉ tiêu vận hành khác đều đạt và vượt mục tiêu: độ bám sát bằng chứng gốc đạt **97,75%**, độ khớp tọa độ PDF đạt trung bình **$\text{IoU} = 0{,}88$** (vượt ngưỡng 0,85), tỷ lệ tự sửa lỗi biên dịch LaTeX đạt **96%** (24/25 ca lỗi thực tế), và toàn bộ **580 bài kiểm thử tự động** của cả Backend lẫn Frontend đều vượt qua 100%.

---

## Slide 14 – 16 · Hạn chế, Kết luận & Hướng phát triển *(~1 phút 30 giây)*

*[Slide 14 — Hạn chế hiện tại của hệ thống]*  
Bên cạnh các kết quả đạt được, em nhìn nhận thẳng thắn bốn hạn chế hiện tại của đồ án:
1. **Phạm vi kiểm thử:** hệ thống mới được đánh giá qua kiểm thử tự động và quy mô sử dụng nhỏ, chưa trải qua kiểm thử tải lớn với nhiều người dùng đồng thời.
2. **Chi phí hạ tầng:** chi phí duy trì máy chủ, API mô hình ngôn ngữ và môi trường Sandbox còn cao khi mở rộng quy mô.
3. **Phụ thuộc hạ tầng bên ngoài:** luồng suy luận AI và biên dịch vẫn phụ thuộc vào dịch vụ đám mây bên thứ ba.
4. **Định dạng tài liệu:** quy trình bóc tách hiện tối ưu cho PDF số hóa chuẩn, chưa hỗ trợ OCR cho các tài liệu ảnh quét mờ.

*[Slide 15 — Kết luận & Hướng phát triển]*  
Tổng kết lại, đồ án đã hoàn thiện nền tảng **VeriScholar** khép kín bốn phân hệ nghiên cứu, vận dụng đồng bộ *Advanced RAG*, *CRAG*, *GraphRAG* và *Agentic RAG*, đồng thời được kiểm chứng rõ ràng bằng thực nghiệm định lượng.

Từ chính bốn hạn chế trên, em xác định hướng phát triển thực tế theo mô hình **Mã nguồn mở (Open-Source)**:
- Công bố mã nguồn kèm hướng dẫn triển khai bằng Docker để các nhóm nghiên cứu và phòng Lab có thể tự vận hành nội bộ.
- Tích hợp hỗ trợ **Local LLM và TeX Live nội bộ** nhằm giảm phụ thuộc và tiết kiệm chi phí dịch vụ đám mây.
- Bổ sung **OCR cho tài liệu PDF bản quét** và mở rộng tính năng cộng tác soạn thảo đa tác giả.

*[Slide 16 — Trân trọng cảm ơn]*  
Trên đây là toàn bộ phần trình bày Đồ án Tốt nghiệp của em. Em xin chân thành cảm ơn Chủ tịch Hội đồng và Quý Thầy Cô đã lắng nghe, và rất mong nhận được các câu hỏi cùng ý kiến đóng góp từ Quý Thầy Cô ạ!
