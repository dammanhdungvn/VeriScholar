# Kịch Bản Thuyết Trình Bảo Vệ Đồ Án Tốt Nghiệp (Lời Nói Tự Nhiên)

> **Đề tài:** *Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn*  
> **Sinh viên thực hiện:** Đàm Mạnh Dũng (MSSV: 2221050359 · Lớp: DCCTCT67_09B)  
> **Giảng viên hướng dẫn:** ThS. Vũ Lan Phương · **Đơn vị:** Khoa CNTT — Trường Đại học Mỏ - Địa chất (HUMG)  
> **Thời lượng:** ~13 – 14 phút (nhịp nói tự nhiên, câu ngắn gọn, không đọc kiểu văn viết)

---

## 1. Mở đầu & Giới thiệu đề tài *(~45 giây)*

Kính thưa Chủ tịch Hội đồng và Quý Thầy Cô trong Hội đồng chấm Đồ án Tốt nghiệp.

Em là **Đàm Mạnh Dũng**, sinh viên lớp DCCTCT67_09B, chuyên ngành Hệ thống thông tin. Hôm nay em xin phép trình bày Đồ án Tốt nghiệp của mình với đề tài:

> **"Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"** — gọi tắt là **VeriScholar**.

Trong khoảng 14 phút tới, em sẽ đi qua 6 nội dung chính: lý do làm đề tài và mục tiêu, nền tảng lý thuyết theo mạch rất dễ theo dõi, kiến trúc và lý do chọn công nghệ, phần demo trực tiếp sản phẩm, kết quả thực nghiệm, và cuối cùng là kết luận cùng hướng phát triển.

---

## 2. Thực trạng, Giải pháp & Mục tiêu *(~1 phút 45 giây)*

Thưa Quý Thầy Cô, khi quan sát thực tế việc nghiên cứu và viết bài báo quốc tế tại các trường đại học nghiên cứu như VinUni, em thấy người làm khoa học đang khá vất vả ở bốn khâu nối tiếp nhau.

Đầu tiên là khâu **tìm và lọc bài báo** trên arXiv — bài mới ra hàng nghìn bài mỗi tuần, tìm sai từ khóa là mất cả buổi đọc nhầm. Tiếp đến là **đọc sâu file PDF hai cột** dày đặc công thức. Nhiều bạn thử ném PDF vào ChatGPT hay ChatPDF hỏi cho nhanh, nhưng rất dễ gặp cảnh AI bịa số liệu hoặc trả lời xong không biết câu đó nằm ở đâu trên bài gốc để kiểm tra lại. Đến lúc cần tổng hợp hàng chục bài báo viết mục *Related Work*, mọi thứ lại bị phân mảnh trên hàng chục tab rời rạc. Và cuối cùng, sang **Overleaf viết LaTeX** thì lại mất thời gian gỡ lỗi biên dịch và chỉnh BibTeX thủ công.

Nói ngắn gọn, các công cụ hiện nay như ChatPDF hay NotebookLM chỉ hỗ trợ hỏi đáp đơn lẻ từng bài, còn Overleaf chỉ giúp gõ LaTeX — chưa có nền tảng nào nối liền cả chu trình này.

Vì vậy, mục tiêu của em khi xây dựng **VeriScholar** là gộp trọn **ba không gian** vào một hệ thống duy nhất: **Đọc sâu PDF** có đối chiếu tọa độ gốc, **Đồ thị Tri thức** để tổng hợp cả thư viện bài báo, và **Soạn thảo LaTeX** có AI tự tra nguồn và tự sửa lỗi biên dịch. Em cũng đặt ra 5 chỉ tiêu định lượng rõ ràng: không lưu trùng file PDF bằng mã băm CAS SHA-256, tô sáng đúng khung tọa độ gốc trên PDF với độ chồng khớp $\text{IoU} \ge 0{,}85$, lưu đồng bộ dữ liệu theo chuẩn ACID, tự sửa lỗi LaTeX trên 90%, và mã hóa khóa API người dùng tự cấp theo chuẩn BYOK AES-256-GCM.

---

## 3. Cơ sở lý thuyết: Tiến hóa từ Naive RAG đến Agentic RAG *(~3 phút)*

Thưa Hội đồng, hiện nay nhắc đến AI nghiên cứu, mọi người hay nghe rất nhiều tên gọi như *Naive RAG*, *Advanced RAG*, *GraphRAG* hay *Agentic RAG*, nghe qua khá rối. Nhưng thực ra, tất cả đều đi từ **một kiến trúc gốc duy nhất là Naive RAG**. Mỗi phiên bản sau chỉ thêm đúng một mảnh ghép để giải quyết một bài toán lớn hơn.

```mermaid
flowchart LR
    N["1. Naive RAG\n(Kiến trúc gốc)"] -->|"+ Overlap, BM25,\nRRF & Rerank"| A["2. Advanced RAG\n(Đọc sâu ít bài)"]
    A -->|"+ Knowledge Graph\n4 Thực thể & Wiki"| G["3. GraphRAG\n(Cả thư viện bài)"]
    G -->|"+ Planning, Tools\n& ReAct Loop"| AG["4. Agentic RAG\n(Viết bài không ảo giác)"]
```

Em xin bắt đầu từ một nguyên lý rất quen thuộc trong Hệ thống thông tin: tách lớp lưu trữ và truy vấn dữ liệu. Với các mô hình ngôn ngữ lớn hiện nay như ChatGPT, mô hình rất mạnh về ngôn ngữ nhưng chỉ trả lời dựa trên kiến thức đã học từ trước — khi hỏi về bài báo mới hoặc bảng số liệu trong PDF riêng, nó không có dữ liệu nên dễ tự suy diễn.

**Naive RAG** giải quyết bằng đúng tư duy truy vấn CSDL trước khi tổng hợp. Ở pha **Indexing**, vì bài báo khoa học dài hàng chục trang, bộ *Document Loader and Text Splitter* tách tài liệu thành từng đoạn nhỏ gọi là **Text Chunks**. Sau đó, thay vì chỉ lưu văn bản để tìm kiếm chuỗi cứng như lệnh `LIKE`, mô hình **Embedding** đổi mỗi đoạn chữ thành một vector 1536 con số đại diện cho ngữ nghĩa, rồi lưu vào **Vector Database**. Sang pha **Retrieval and Generation**, câu hỏi (*Query*) cũng được đổi thành *Query Embedding* để **Vector Database** tính độ tương đồng (*Similarity Search*), lấy *Top-k* đoạn gần nghĩa nhất gửi kèm câu hỏi gốc cho **LLM** tổng hợp câu trả lời có căn cứ.

```mermaid
flowchart TB
    subgraph IDX["Pha 1 · Indexing (Lập chỉ mục tài liệu)"]
        direction LR
        PDF["PDF Document"] --> SPLIT["Document Loader\nand Text Splitter"]
        SPLIT --> C1["Text Chunk 1"]
        SPLIT --> C2["Text Chunk 2"]
        SPLIT --> C3["Text Chunk 3"]
        C1 --> EMB1["Embedding\nGeneration Model"]
        C2 --> EMB1
        C3 --> EMB1
        EMB1 -->|"Embeddings"| VDB1[("Vector Database")]
    end

    subgraph RET["Pha 2 · Retrieval and Generation (Truy xuất & Sinh phản hồi)"]
        direction LR
        USR["User"] --> Q(["Query"])
        Q --> EMB2["Embedding\nGeneration Model"]
        EMB2 --> QEMB["Query Embedding"]
        QEMB -->|"Similarity Search"| VDB2[("Vector Database")]
        VDB2 -->|"Top-k matches"| LLM["LLM"]
        Q --> LLM
        LLM --> ANS["Answer"]
        ANS --> USR
    end

    VDB1 -.->|"Cùng kho dữ liệu Vector"| VDB2
```

Nhưng khi đem Naive RAG vào đọc bài báo khoa học, tìm theo ngữ nghĩa gần đúng lại hay bỏ sót tên mô hình viết tắt và ký hiệu toán học chính xác như `RRF k=60` hay `Recall@5`. Giải pháp ở đây rất giống tư duy **chỉ mục kép (Dual Index)** trong CSDL: em thêm ba mảnh ghép vào lõi cũ — cắt đoạn gối lên nhau (*Overlap*) để không đứt công thức, chạy song song tìm kiếm từ khóa chính xác (**Full-Text BM25**) rồi gộp thứ hạng bằng **RRF**, và thêm bước lọc xếp hạng lại (**Rerank**). Đó chính là **Advanced RAG**, cực kỳ chính xác khi đọc sâu một vài bài báo.

```mermaid
flowchart TB
    subgraph A_IDX["Pha 1 · Dual Indexing (Lập chỉ mục kép)"]
        direction LR
        APDF["PDF Document"] --> ASPLIT["Loader & Splitter\n(Chunking Overlap)"]
        ASPLIT --> ACH["Text Chunks\n(Giữ nguyên công thức)"]
        ACH --> AEMB["Embedding Model\n(Dense 1536d)"]
        ACH --> ABM["BM25 Tokenizer\n(Sparse Keywords)"]
        AEMB --> HDB1[("Hybrid Store\n(pgvector + BM25)")]
        ABM --> HDB1
    end

    subgraph A_RET["Pha 2 · Hybrid Retrieval, RRF & Reranking"]
        direction LR
        AQ(["User Query"]) --> AQ1["Dense Vector Search"]
        AQ --> AQ2["Sparse BM25 Search"]
        AQ1 --> HDB2[("Hybrid Store")]
        AQ2 --> HDB2
        HDB2 --> RRF["RRF Fusion (k=60)"]
        RRF --> RERANK["Cross-Encoder Reranker"]
        RERANK -->|"Top-k Verified Context"| ALLM["LLM (GPT-6)"]
        AQ --> ALLM
        ALLM --> AANS["Grounded Answer + [Cite:N]"]
    end

    HDB1 -.->|"Cùng kho chỉ mục kép"| HDB2
```

Đến đây lại nảy sinh bài toán quy mô lớn hơn: Advanced RAG rất mạnh với vài bài, nhưng nếu người dùng có **cả một thư viện hàng trăm bài báo** và muốn so sánh tổng quan thì sao? Nhặt vài đoạn văn rời rạc không thể cho thấy bức tranh chung. Áp dụng đúng tư duy **Mô hình Thực thể – Liên kết (ERD)** trong thiết kế CSDL, em bổ sung thêm lớp **Đồ thị Tri thức**, gọi là **GraphRAG**. Hệ thống tự động trích xuất và nối kết bốn thực thể cốt lõi là *Bài báo – Phương pháp – Bộ dữ liệu – Kết quả*, phân cụm cộng đồng rồi tổng hợp thành các trang **Graph Wiki** để truy vấn xuyên suốt cả thư viện.

```mermaid
flowchart LR
    LIB["Thư viện 100 PDF"] --> EXT["Entity & Relation\nExtractor"]
    subgraph KG["Đồ thị Tri thức 4 Thực thể (PostgreSQL 16 ACID)"]
        direction LR
        P["Paper"] -->|"PROPOSES"| M["Method"]
        M -->|"EVALUATES_ON"| D["Dataset"]
        D -->|"REPORTS"| R["MetricResult"]
    end
    EXT --> P
    KG --> LOU["Louvain\nClustering"]
    LOU --> WIKI["Graph Wiki\n(Tóm tắt cộng đồng)"]
    WIKI --> SYN["Trả lời tổng hợp\ntoàn thư viện"]
```

Và cuối cùng, khi đã có kho tri thức rất giàu có gồm cả Vector lẫn Đồ thị rồi, làm cách nào tận dụng nó để AI hỗ trợ viết bài báo mà không bịa ra những con số không có thật? Câu trả lời chính là **Agentic RAG**. Về bản chất kỹ thuật, nó hoạt động tương tự một **máy trạng thái quy trình nghiệp vụ (Workflow State Machine)** có vòng lặp kiểm soát: mô hình LLM đóng vai trò bộ điều phối, tự lập kế hoạch và chủ động gọi ba nhóm công cụ — **Search** (*HybridSearch* kho nội bộ, *ArXivSearch* tìm bài mới), **Knowledge Graph** và **LaTeX Sandbox** — sau đó tự kiểm tra kết quả đạt chuẩn trước khi xuất bản thảo LaTeX hoàn chỉnh.

```mermaid
flowchart LR
    TASK["Tác vụ viết bài LaTeX\n(Không bịa số liệu)"] --> AGENT["ReAct Agent (GPT-6)\nMemory + Planning"]
    AGENT --> T1["Search\n(HybridSearch, ArXivSearch)"]
    AGENT --> T2["Knowledge Graph\n(GraphRAG & Wiki)"]
    AGENT --> T3["LaTeX Sandbox\n(Biên dịch & Sửa lỗi)"]
    T1 --> OBS{"Observation\nĐủ nguồn & Biên dịch OK?"}
    T2 --> OBS
    T3 --> OBS
    OBS -->|"Chưa đạt (Lặp lại)"| AGENT
    OBS -->|"Đạt chuẩn"| OUT["Bản thảo chuẩn\n[Cite:N] · Đúng số liệu gốc"]
```

---

## 4. Kiến trúc hệ thống & Lý do chọn công nghệ *(~2 phút 30 giây)*

Ghép toàn bộ phần lý thuyết vừa rồi vào sản phẩm thực tế, **VeriScholar** chạy theo hai pha rất gọn. Ở Pha 1, mỗi file PDF tải lên được chống trùng bằng CAS SHA-256, tách đoạn có lưu kèm tọa độ khung hai chiều trên trang gốc, rồi đổ đồng thời vào kho tìm kiếm lai và Đồ thị Tri thức. Ở Pha 2, mọi yêu cầu của người dùng đi qua tác nhân **LangGraph ReAct** dùng nhóm mô hình **GPT-6** (mặc định là `gpt-6-luna`). Điểm em tâm đắc nhất là cổng **Self-Reflection**: trước khi trả lời, hệ thống tự kiểm tra xem bằng chứng đã đủ tin cậy chưa — thiếu thì tự đi tìm thêm trên arXiv, đủ rồi mới trả lời kèm thẻ trích dẫn `[Cite:N]` gắn thẳng về vị trí gốc trên PDF.

```mermaid
flowchart TD
    subgraph P1["PHA 1 · OFFLINE INDEXING & GRAPH (ACID)"]
        A1["PDF gốc (CAS SHA-256)"] --> A2["Loader & Splitter\n(Overlap + 2D Bbox)"]
        A2 --> A3["Text Chunks (1..N)"]
        A3 --> A4["Dual Encoder\n(1536d Vector + BM25)"]
        A3 --> A5["KG & Wiki Extractor\n(4 Thực thể + Louvain)"]
        A4 --> DB1[("PostgreSQL 16 + pgvector\nVector + BM25 Index")]
        A5 --> DB2[("PostgreSQL 16\nKnowledge Graph + Wiki")]
    end

    subgraph P2["PHA 2 · ONLINE AGENTIC RAG & SELF-REFLECTION"]
        B1["User Query\n(Đọc sâu · Đồ thị · Soạn thảo)"] --> B2["Agentic Orchestrator\n(LangGraph ReAct)"]
        B2 --> B3["Search\n(HybridSearch · ArXivSearch)"]
        B2 --> B4["Knowledge Graph\n(GraphRAG · Wiki)"]
        B2 --> B5["LaTeX Sandbox\n(E2B MicroVM Self-Heal)"]
        B3 <--> DB1
        B4 <--> DB2
        B3 --> SR{"Self-Reflection Gate\nĐủ bằng chứng?"}
        B4 --> SR
        B5 --> SR
        SR -->|"Fail: Viết lại / Tìm thêm"| B2
        SR -->|"Pass"| GEN["GPT-6 Synthesis"]
        GEN --> FINAL["Cited Answer [Cite:N]\n+ Tô sáng 2D Bbox PDF"]
    end
```

Về mặt công nghệ, em đều cân nhắc kỹ so với các lựa chọn khác trước khi quyết định. Với cơ sở dữ liệu, em chọn gộp tất cả vào **PostgreSQL 16 kèm `pgvector`** thay vì tách riêng Pinecone và Neo4j, vì gộp chung giúp bảo đảm giao dịch ACID, không lo lệch dữ liệu khi người dùng xóa hay cập nhật bài báo. Với Backend, em chọn **FastAPI bất đồng bộ** kết hợp **Kiến trúc Lục giác** thay vì Django truyền thống để xử lý mượt các luồng SSE streaming thời gian thực và tách sạch lõi nghiệp vụ giúp kiểm thử dễ dàng. Với điều phối AI, em dùng **LangGraph** thay vì chuỗi xử lý một chiều để hỗ trợ vòng lặp tự kiểm tra và tự sửa lỗi. Còn phần biên dịch LaTeX, em chạy cô lập trong **E2B MicroVM Sandbox** thay vì cài `pdflatex` trực tiếp trên máy chủ để đảm bảo an toàn bảo mật.

Em cũng xin nói rõ phạm vi tự làm của mình: toàn bộ Kiến trúc Lục giác 4 tầng, thiết kế 20 bảng CSDL, thuật toán RRF và đối soát tọa độ 2D Bbox, mô hình đồ thị 4 thực thể, giao diện React 19 và bộ 580 bài test đều do em tự thiết kế và viết mã; còn các mô hình GPT-6 và thư viện nền tảng là phần kế thừa. Hầu hết công nghệ cốt lõi như FastAPI Async, `pgvector` HNSW, LangGraph, E2B MicroVM hay Langfuse đều là phần em tự tìm hiểu thêm ngoài chương trình học trên lớp.

---

## 5. Demo trực tiếp & Kết quả thực nghiệm *(~4 phút 30 giây)*

### 5.1. Demo trực tiếp sản phẩm *(~2 phút 45 giây)*

Thưa Quý Thầy Cô, hiện tại VeriScholar đã hoàn thiện và đang chạy thực tế trên **100 bài báo arXiv thật** thuộc 7 lĩnh vực, với hơn **22.400 đoạn văn bản** và **2.652 thực thể đồ thị**. Em xin demo nhanh ba kịch bản liên hoàn đúng như cách một người nghiên cứu dùng hàng ngày.

```mermaid
flowchart LR
    D1["Kịch bản 1 · Đọc sâu PDF\nHỏi chi tiết bài báo\n→ Bấm [Cite:N] tô sáng 2D Bbox"] --> D2["Kịch bản 2 · Đồ thị Tri thức\nSo sánh cả thư viện qua Graph Wiki\n→ Thiếu nguồn tự gọi ArXivSearch"]
    D2 --> D3["Kịch bản 3 · Soạn thảo LaTeX\nViết Related Work từ kho tri thức\n→ E2B Sandbox tự sửa lỗi biên dịch"]
```

*[Kịch bản 1 — Mở phân hệ Đọc sâu PDF]*  
Trước tiên, em mở một bài báo trong thư viện — bên trái là file PDF hai cột, bên phải là trợ lý Socratic AI. Em hỏi một câu khá chi tiết về cơ chế và số liệu thực nghiệm của bài báo. Quý Thầy Cô có thể thấy hệ thống hiện rõ từng bước nó đang tìm gì và đọc đoạn nào. Khi câu trả lời hiện ra kèm các thẻ `[Cite:1]`, `[Cite:2]`, em bấm thẳng vào thẻ trích dẫn — lập tức bên trái cuộn đúng trang và **tô sáng chính xác khung chứa câu gốc**. Người đọc kiểm chứng được ngay trong một giây, không còn sợ AI bịa số liệu.

*[Kịch bản 2 — Chuyển sang phân hệ Đồ thị Tri thức]*  
Tiếp theo, khi cần nhìn tổng thể cả thư mục bài báo, em mở sang phần Đồ thị Tri thức. Trên màn hình là mạng liên kết các bài báo, phương pháp, bộ dữ liệu và kết quả. Em hỏi so sánh các hướng cải tiến trong thư mục thì trợ lý dùng ngay các trang tổng hợp Graph Wiki để trả lời rất mạch lạc. Sau đó, em cố tình hỏi một chủ đề mới chưa hề có trong thư viện: hệ thống tự nhận ra kho nội bộ không đủ bằng chứng và tự động gọi **ArXivSearch** tìm nguồn mới bên ngoài rồi mới trả lời.

*[Kịch bản 3 — Chuyển sang phân hệ Soạn thảo LaTeX]*  
Cuối cùng, em sang phần Soạn thảo LaTeX và nhờ trợ lý viết một đoạn *Related Work* kèm bảng so sánh lấy số liệu từ chính các bài báo vừa đọc. Trợ lý tự lấy đúng trích dẫn BibTeX và gửi vào **E2B Sandbox** biên dịch ra PDF. Nếu em cố tình gõ sai cú pháp LaTeX làm lỗi biên dịch, tác nhân sẽ tự đọc log lỗi, khoanh đúng dòng sai, đưa ra bản sửa để em duyệt và biên dịch lại thành công.

### 5.2. Kết quả thực nghiệm *(~1 phút 45 giây)*

Bên cạnh phần demo, em cũng đo đạc định lượng trên bộ **36 truy vấn học thuật chuẩn** để chứng minh hiệu quả bằng con số cụ thể.

Nếu chỉ tìm theo vector ngữ nghĩa, độ thu hồi `Recall@5` chỉ đạt **80,56%**. Nếu chỉ tìm theo từ khóa BM25, con số này là **83,33%**. Khi kết hợp cả hai qua RRF và tái xếp hạng trong VeriScholar, `Recall@5` tăng vọt lên **94,44%**, `MRR@10` và `nDCG@10` đều đạt **0,9444**, trong khi độ trễ trung vị chỉ gần **94 mili-giây**.

Các chỉ số còn lại đều vượt mục tiêu ban đầu: độ bám sát bằng chứng đạt **97,75%**, độ chính xác khoanh vùng tọa độ PDF hai cột đạt trung bình **$\text{IoU} = 0{,}88$** so với mục tiêu 0,85, tỷ lệ tự sửa lỗi biên dịch LaTeX đạt **96%** với 24 trên 25 ca lỗi thực tế, và toàn bộ **580 bài kiểm thử tự động** cả Backend lẫn Frontend đều vượt qua 100% trong khoảng 13 giây.

---

## 6. Kết luận, Hạn chế & Hướng phát triển *(~1 phút 30 giây)*

Thưa Quý Thầy Cô, tóm lại đồ án đã hoàn thành toàn bộ mục tiêu đề ra: xây dựng được nền tảng VeriScholar theo Kiến trúc Lục giác chuẩn ACID, giải quyết liền mạch từ đọc sâu PDF có đối soát tọa độ, tổng hợp liên bài qua GraphRAG, đến soạn thảo LaTeX tự sửa lỗi và bảo vệ khóa API theo chuẩn BYOK.

Em cũng nhìn nhận thẳng thắn bốn hạn chế thực tế của một đồ án do một người phát triển độc lập: không có đội ngũ QC kiểm thử độc lập nên nhiều lỗi biên chỉ bộc lộ khi sản phẩm go-live với đông người dùng; rào cản chi phí server, API LLM và Sandbox khiến cá nhân khó tự duy trì vận hành diện rộng; hệ thống còn phụ thuộc hạ tầng và hạn mức API đám mây bên thứ ba; và hiện chưa hỗ trợ OCR cho PDF bản quét mờ cũng như chưa dùng chung chỉ mục vector giữa nhiều người dùng.

Trong thời gian tới, để giải quyết trực tiếp ba hạn chế trên, em định hướng phát hành VeriScholar thành dự án **Mã nguồn mở (Open-Source)**: tích hợp thêm **Local LLM** và **TeX Live nội bộ** để các nhóm nghiên cứu tự triển khai không phụ thuộc dịch vụ đám mây bên thứ ba; đồng thời bổ sung **OCR cho tài liệu PDF bản quét** và nâng cấp cơ chế **chia sẻ chỉ mục dùng chung** trong cùng nhóm Lab.

Trên đây là toàn bộ phần trình bày của em. Em xin chân thành cảm ơn Chủ tịch Hội đồng và Quý Thầy Cô đã lắng nghe, và rất mong nhận được các câu hỏi góp ý từ Quý Thầy Cô ạ!
