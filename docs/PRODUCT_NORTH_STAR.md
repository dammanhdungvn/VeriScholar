# VeriScholar — Product North Star & Painpoint-to-Capability Specification

> **Vai trò tài liệu:** Nguồn chân lý vĩnh viễn định nghĩa **Mục tiêu sản phẩm, Triết lý AI, Bản đồ Nỗi đau thực tế của người nghiên cứu (Giai đoạn 0 → 3) và Ranh giới 3 Trợ Lý AI**.
> **Tài liệu liên quan:** [Hiến pháp Agent](../.agents/AGENTS.md) · [Bàn giao Phiên làm việc](./HANDOFF.md) · [Cổng Tài liệu Kỹ thuật](./README.md)

---

## 1. Triết lý Cốt lõi (Core AI Philosophy)

AI trong VeriScholar **tuyệt đối không đóng vai "giám khảo đi bắt lỗi paper uy tín"** hay tự cao phê phán công trình bình duyệt hàng đầu (NeurIPS/ICML/ACL/arXiv). AI vận hành theo 3 vai trò thực chất giải phóng sức lao động:

1. **Gia sư Giải phẫu Tri thức Tới Tận Bản Chất (`/reading`):** Biến công thức, sơ đồ kiến trúc và thực nghiệm khó hiểu thành trực giác toán học, ví dụ số chạy thử, luồng tensor và code tương ứng — bảo chứng 100% bằng tọa độ 2D trên PDF gốc.
2. **Bản đồ Trí nhớ Nhân quả & Tổng hợp (`/graph`):** Chấm dứt thói quen "Tab Graveyard / đọc 40 bài quên sạch", tổ chức tri thức theo nhánh kỹ thuật, giải mã xung đột thực nghiệm và căn chỉnh ký hiệu xuyên bài báo.
3. **Kỹ sư Phụ tá Có Tay Chân Trong Sandbox (`/writing`):** Đồng hành từ khung lập luận (Storyline) đến soạn LaTeX, tạo bảng `booktabs`, quản lý BibTeX sạch, tự biên dịch/vá lỗi trong CLSI Sandbox và kiểm toán nhất quán chéo qua Diff Review do con người phê duyệt.

---

## 2. Giao Ước 3 Trợ Lý & Mô Hình Chính Thức (Strict Model & UI Covenant)

### 2.1. Danh mục Mô hình OpenAI Chính Thức Duy Nhất
Toàn bộ UI chọn mô hình, mặc định hệ thống và cấu hình Agent chỉ quảng bá và sử dụng **đúng 4 mô hình GPT-6 Flagship**:

| Model ID | Tên hiển thị | Vai trò | Mặc định / Ghi chú |
| :--- | :--- | :--- | :--- |
| `gpt-6-luna` | **GPT-6 Luna** | Nhanh, hiệu quả cho tác vụ tập trung | **Mặc định toàn hệ thống (Default)** · Dual-mode reasoning |
| `gpt-6.1-terra` | **GPT-6.1 Terra** | Lý luận thị giác (Visual), viết tự nhiên | Phù hợp Region Snipping PDF & LaTeX Co-Author |
| `gpt-6.1-sol` | **GPT-6.1 Sol** | Suy luận sâu tiệm cận Astra, tối ưu chi phí | Reasoning-first (luôn tắt `temperature`) |
| `gpt-6-astra` | **GPT-6 Astra** | Suy luận đỉnh cao cho bài toán phức tạp nhất | Reasoning-first (luôn tắt `temperature`) |

* **Cấm tuyệt đối:** Không đề xuất, mặc định hoặc bịa thêm `gpt-4o`, `gpt-4o-mini`, `Claude` hay model ngoài danh mục trên ở giao diện người dùng hoặc code Agent mặc định (một số alias nội bộ trong `resolve_openai_model` chỉ giữ cho tương thích ngược môi trường).
* **Hợp đồng OpenAI Responses API:** Mọi tool definition truyền sang `client.responses.create` **bắt buộc dùng schema phẳng**: `{"type": "function", "name": "...", "description": "...", "parameters": {...}}`. Tuyệt đối **cấm bọc lồng `"function": {...}`** kiểu Chat Completions cũ.

### 2.2. Thống Nhất Vỏ Giao Diện — Tách Biệt Kiến Trúc Nội Bộ
Ba trợ lý tại 3 không gian làm việc dùng chung một ngôn ngữ giao diện trực quan (Shared Chat Shell), nhưng **kiến trúc xử lý và toolset phía sau hoàn toàn chuyên biệt**:

| Tuyến đường | Trợ lý Backend | Khối kiến trúc & Công cụ riêng biệt | Quy chuẩn Vỏ UI Thống nhất |
| :--- | :--- | :--- | :--- |
| `/reading` | `SocraticAssistant` (`SocraticAgent`) | Hybrid pgvector RRF RAG + Visual Page Inspection + 2D Bbox Grounding (`[Cite:...]`) + Reasoning Trace 4 bước | Header chuẩn + Nút `✕` thu gọn/nút nổi FAB + `ModelSelectorPopover` (4 model GPT-6, default Luna) + `ReasoningPopover` + `AcademicMarkdownRenderer` |
| `/graph` | `GraphAgent` (Pure Knowledge Graph Workspace) | 3 chế độ truy vấn PostgreSQL (`local`, `global`, `hybrid`), `search_knowledge_graph`, `spotlight_canvas_subgraph`, `add_knowledge_node`, `PaperDeltaDrawer` (3-Second Technical Delta Engine: Foundation, Breakthrough Delta, Bottleneck) | Đồng bộ Header + `✕` thu gọn thành FAB bóng chat + cùng Popover 4 model GPT-6 + hiển thị công thức KaTeX & trạng thái bền vững theo phiên |
| `/writing` | `LatexCoauthorAgent` | ReAct Sandbox (`SandboxWorkspace` filesystem actuators) + CLSI LaTeX self-healing loop + Modular Academic Skills (`booktabs`, typography, template safety) + OCC Snapshot Undo | Đồng bộ Header + `ModelSelectorPopover` không bị cắt mép trái (`align`) + Diff Review thêm–bớt + giữ bền vững lịch sử chat theo bản thảo |

---

## 3. Bản Đồ Đầy Đủ Painpoint Thực Tế & Năng Lực AI Bắt Buộc (Giai đoạn 0 → 3)

### GIAI ĐOẠN 0: Tìm bài & Nối với Thực tế *(Trước khi đọc sâu)*

| # | Painpoint thực tế ai cũng gặp | Năng lực AI VeriScholar phải giải quyết | Đặc tả kỹ thuật liên quan |
| :--- | :--- | :--- | :--- |
| **P0.1** | **Lệch từ khóa học thuật (Query-to-Jargon Gap):** Mô tả bài toán nôm na (*"cho chatbot nhớ hội thoại tháng trước"*) không biết tên chuyên ngành (*Episodic Memory*, *KV-Cache Eviction*) ➔ tìm toàn bài lệch hướng. | **Dịch ý định ➔ Thuật ngữ chuẩn:** Tự chuyển mô tả đời thường thành bộ từ khóa học thuật đa hướng để truy vấn Exa/arXiv chính xác. | [Spec 02](./specs/02-discovery-and-documents-spec.md) |
| **P0.2** | **Bội thực phiên bản & Thật–giả (`v1/v2/v3`):** Không phân biệt được bản nháp arXiv mới đẩy tuần trước vs bản workshop 4 trang vs bản hội nghị/tạp chí đã bình duyệt uy tín. | **Xếp hạng chất lượng đa tầng:** Ưu tiên bản `Peer-Reviewed` kèm Open Access PDF, hiển thị nhãn trạng thái xuất bản minh bạch. | [Spec 02](./specs/02-discovery-and-documents-spec.md) |
| **P0.3** | **Đọc nhầm bài mất cả tiếng (Triage Paralysis):** Đọc tới trang 6 mới vỡ lẽ bài đòi cụm 64 GPU, dữ liệu đóng kín hoặc giả định khác bài toán của mình. | **Hộ chiếu Sàng lọc 60 giây (Paper Triage Card):** Tóm gọn ngay 4 điểm sống còn: *(1) Bài toán & giả định; (2) Điểm mới cốt lõi; (3) Chi phí GPU/dữ liệu tối thiểu; (4) Kiến thức nền bắt buộc*. | [Spec 03](./specs/03-sessions-and-deep-reading-spec.md) |
| **P0.4** | **Đứt gãy Paper PDF ⇄ Mã nguồn GitHub:** Đọc công thức/hình trên PDF xong mở repo chính thức thấy tên class/hàm đặt khác hoàn toàn. | **Cầu nối Paper ⇄ Code:** Ánh xạ khái niệm, phương trình và khối kiến trúc sang đúng module/file/luồng thực thi trong mã nguồn công khai khi người dùng cung cấp/liên kết repo. | [Spec 03](./specs/03-sessions-and-deep-reading-spec.md) |

---

### GIAI ĐOẠN 1: Đọc sâu Paper — Tại `/reading` (`SocraticAssistant`)

#### Nhóm 1A: Toán học & Công thức *(Đi tới tận bản chất)*
| # | Painpoint thực tế | Năng lực AI phải giải quyết |
| :--- | :--- | :--- |
| **P1.1** | **Ký hiệu trôi dạt xuyên trang & Rừng chỉ số:** Biến $x_t^{(l)}$ ở trang 5 được định nghĩa ở tận trang 2; lẫn chữ đậm/hoa/nghiêng, chỉ số trên dưới, hoặc dùng chung chữ $t$ ở hai ngữ cảnh khác nhau. | **Truy vết Ký hiệu Xuyên trang (Cross-Page Symbol Legend):** Tự kéo định nghĩa của từng biến từ các trang trước gắn thành bảng chú thích ngay cạnh công thức đang hỏi. |
| **P1.2** | **Tác giả "nhảy cóc" biến đổi & Đẩy chứng minh xuống Appendix:** Gặp *"Từ (2) dễ dàng suy ra (3)..."* bị kẹt cứng; không rõ Theorem/Lemma cuối bài đang bảo chứng cho giả định nào. | **Bung Bước Biến Đổi Trung Gian (Hidden Derivation) & Gắn Appendix:** Điền lại đầy đủ 3–4 bước đại số/đạo hàm bị lược và chỉ rõ mối liên hệ với Định lý/Chứng minh tương ứng ở Appendix. |
| **P1.3** | **Thấy $\sum \log$ mà mù bản chất & Gãy copy công thức trên PDF:** Quét chuột PDF làm gãy phân số/ma trận; đọc chữ ví von mà vẫn không hiểu *bản chất hình học/xác suất/tối ưu hóa* và cách viết code. | **Khoanh vùng Thị giác (Region Snipping) + Giải phẫu Toán 5 Tầng:** <br>1. *Ký hiệu xuyên trang*; <br>2. *Bản chất Toán học* (góc hai vector, phân phối xác suất, kéo–đẩy gradient) + *Trực giác đời thường*; <br>3. *Bung bước biến đổi trung gian* + **Chạy thử Ví dụ Số Thực Tế $2 \times 2$** qua từng phép tính; <br>4. *Luồng Tensor Shape* ⇄ **5 dòng Code/Pseudo-code** tương ứng; <br>5. *Mục đích thiết kế kỹ thuật* (ví dụ: chia $\sqrt{d_k}$ tránh bão hòa Softmax). |

#### Nhóm 1B: Kiến trúc Mô hình & Thuật toán
| # | Painpoint thực tế | Năng lực AI phải giải quyết |
| :--- | :--- | :--- |
| **P1.4** | **Hình vẽ Kiến trúc (Figure 1) nén đặc — Khối cũ lẫn Khối mới — Train lẫn Inference:** Không phân biệt được 8 khối Backbone đi mượn vs 2 khối đóng góp mới; lẫn luồng lúc *Train* (song song, Teacher Forcing, loss phụ) vs *Inference* (tuần tự, KV-Cache); lý do đặt *Pre-LN/Residual* lại trốn xuống bảng *Ablation Study* trang 8; hộp `Algorithm 1` viết cô đặc. | **Giải phẫu Kiến trúc 4 Chiều:** <br>• Tách bạch **Backbone có sẵn vs Đóng góp mới** trong sơ đồ.<br>• Phân tách rõ **Luồng Training vs Luồng Inference**.<br>• Kéo bằng chứng từ **Ablation Study** giải thích trực tiếp tại sao mỗi khối được thiết kế/đặt ở vị trí đó.<br>• Mô phỏng từng vòng lặp `Algorithm 1` với trạng thái dữ liệu cụ thể. |

#### Nhóm 1C: Ngữ cảnh Lịch sử, Bảng biểu & Quy trình Đọc
| # | Painpoint thực tế | Năng lực AI phải giải quyết |
| :--- | :--- | :--- |
| **P1.5** | **Mất gốc Lịch sử & Hổng Khái niệm nền giữa chừng:** Không hiểu vì sao phải bỏ RNN/Bahdanau để làm Transformer; đang đọc vấp *KL Divergence* hay *Jacobian* là tắc. | **Contextual Lineage Breadcrumbs** ngay đầu bài (`Bahdanau 2014 ➔ Vaswani 2017 ➔ GPT-1`) + **Thẻ Kiến thức nền 30 giây tại chỗ** (không đẩy người đọc nhảy sang PDF khác). |
| **P1.6** | **Ngợp `Table 1/2`, Rừng viết tắt tự đặt, Giả định ẩn & Khả năng tái lập:** Bảng 40 dòng × 12 cột không rõ chỉ số `↑/↓`; quên tên module viết tắt trang 2; không thấy kịch bản *Thắng/Thua*, giả định ngầm và tham số tái lập ở Appendix. | Chú thích tự động hướng tối ưu `↑/↓` & tra cứu từ viết tắt tại chỗ; xuất **Thẻ Thực tế (Thắng khi nào / Đánh đổi gì / Giả định ẩn / Chạy nổi trên 1 GPU/Colab không)** + **Reproducibility Sheet** gom `lr, batch size, seed` từ Appendix. |
| **P1.7** | **Hố thỏ trích dẫn `[17]`, Đọc tuần tự kiệt sức, Câu 6 dòng, Quên bài dài, Tưởng đã hiểu & Sợ AI bịa:** Mở `[17]` nở ra 15 tab; đọc trang 1→15 kiệt sức; dịch máy hỏng thuật ngữ; đọc lướt xong không tóm lại được. | **Xem nhanh Trích dẫn 2 câu tại chỗ**; **Hướng dẫn Đọc theo Vòng xoáy** theo đúng mục tiêu; **Diễn giải Song ngữ Giữ nguyên Thuật ngữ gốc**; **Kiểm tra Hiểu Nhanh 1–2 câu (Active Recall)**; và mọi câu trả lời đều khóa bằng **Bảo chứng Tọa độ 2D `[x0,y0,x1,y1]` + Reasoning Trace 4 bước**. |

---

### GIAI ĐOẠN 2: Kho Paper Khổng Lồ — Tại `/graph` (`GraphAgent`: Pure Knowledge Graph Workspace)

| # | Painpoint thực tế | Năng lực AI phải giải quyết | Đặc tả liên quan |
| :--- | :--- | :--- | :--- |
| **P2.1** | **Tab Graveyard (`2305.12345v2.pdf`), Nhớ ý niệm mơ hồ & Mạng nhện Hairball:** Hàng chục file PDF vô danh; nhớ mang máng *"bài giảm Attention xuống tuyến tính / tính trên SRAM"* nhưng quên tên bài; đồ thị hàng trăm nút rối mù. | Định danh gọn thư viện + **Chiếu đèn Ý niệm (Semantic Graph Spotlight)**: làm mờ 85% đồ thị nền, rực sáng + đánh số lộ trình tiến hóa cụm đích và tự lia/zoom camera canvas vào vùng đang bàn. | [Spec 05](./specs/05-favorite-library-and-graphrag-spec.md) |
| **P2.2** | **Không phân nhánh theo Mảnh ghép Kỹ thuật & Lạc đường khi học mới (Cold-Start):** Gom tất cả vào 1 đám mà không tách theo *nhánh phần cứng IO (FlashAttention)* vs *nhánh toán học (Linear Attention)* vs *KV-Cache (MQA/GQA)*; kho mới chỉ 2–5 bài bị đứt mạch; tải 100 bài không biết đọc bài `#1` nào trước. | **Phân nhánh Theo Thành phần (Component-Level Taxonomy)** + **Cầu nối Hai bài (Conceptual Bridges)** + **Lộ trình Đọc từ Bài gốc & Cold-Start ArXiv Seeding** (tự gợi ý và nạp 1-click bài nền tảng uy tín nối mạch). | [Spec 05](./specs/05-favorite-library-and-graphrag-spec.md) |
| **P2.3** | **Lệch Tên & Ký hiệu Xuyên bài + Hai bài Kết luận Trái ngược + Bảng Benchmark Khập khiễng:** *InfoNCE* vs *NT-Xent* ($\tau$ vs $1/\beta$) trông như khác nhau; bài A bảo *Synthetic Data* giúp mạnh lên còn bài B bảo gây *Model Collapse*; bảng so sánh thiếu điều kiện công bằng. | **Chuẩn hóa Ký hiệu/Thuật ngữ Xuyên bài**; **Giải mã Xung đột Thực nghiệm** (chỉ rõ hai bài khác nhau ở tỷ lệ/quy mô nào); và **So sánh Đối chiếu Tri thức Công bằng** qua Epistemic Edges (`EXTENDS`, `CHALLENGES`, `SOLVES`, `COMPETES`) và **Technical Delta Engine** (**bắt buộc kèm kích thước model, tập test, phiên bản metric, phần cứng**). | [Spec 05](./specs/05-favorite-library-and-graphrag-spec.md) |
| **P2.4** | **Đọc 30 bài vẫn bí lựa chọn cho đề tài riêng, Ghi chú rời rạc & Gấp trước giờ họp Lab:** Có ràng buộc cứng (*5.000 mẫu, 1 GPU 24GB, <200ms*) mà không biết chọn phương pháp nào; ghi chú rải trên PDF/chat; cần tóm tắt nhanh trước buổi báo cáo. | **Ma trận Ra quyết định Theo Ràng buộc** + **Gom Ghi chú Cá nhân hóa (Personal Study Synthesis)** thành sổ tay theo chủ đề + **Xuất Dàn ý Báo cáo Lab 3 phút**. | [Spec 05](./specs/05-favorite-library-and-graphrag-spec.md) |

---

### GIAI ĐOẠN 3: Overleaf & Viết Báo cáo Khoa học — Tại `/writing` (`LatexCoauthorAgent`)

| # | Painpoint thực tế | Năng lực AI phải giải quyết | Đặc tả liên quan |
| :--- | :--- | :--- | :--- |
| **P3.1** | **Trang giấy trắng & Bí lời trước Bảng số liệu thô (Results-to-Insights Gap):** Không biết dựng xương sống *Hook ➔ Gap ➔ Contributions*; nhìn 20 con số thí nghiệm chỉ viết được *"A cao hơn B"*. | **Xưởng Dựng Mạch Lập Luận (Storyline Blueprint)** + **Results-to-Insights Synthesizer** phân tích xu hướng, lý do cơ chế và đánh đổi kỹ thuật từ log/bảng thô. | [Spec 06](./specs/06-agentic-overleaf-writing-spec.md) |
| **P3.2** | **Đứt mạch 5 Tab song song, BibTeX rác & Related Work liệt kê tẻ nhạt:** Nhảy qua PDF/Dịch/GPT/Scholar/Overleaf; BibTeX dính bản nháp arXiv dù bài đã đăng hội nghị hoặc mất viết hoa `{BERT}`. | **Không gian Hợp nhất + Gõ `@` Trích dẫn Thật từ Kho đã đọc** + **Bộ dọn BibTeX thông minh** (ưu tiên venue chính thức, bảo toàn `{Acronym}`, chống trùng key) + **Viết Related Work theo mạch tiến hóa nhân quả**. | [Spec 06](./specs/06-agentic-overleaf-writing-spec.md) |
| **P3.3** | **Lỗi biên dịch giết cảm xúc, Bảng CSV tràn lề, Hình nhảy vị trí, Đổi Template & Tiếng Việt:** Mất hàng giờ tìm dấu `{}`, `Missing $`, tràn lề `Overfull \hbox`, ảnh mờ hoặc file rác trong `figures/`, vỡ font tiếng Việt. | **ReAct Sandbox + CLSI Self-Healing Loop + Modular Academic Skills:** Chuyển CSV thành bảng `booktabs` chuẩn lề, dựng TikZ/hình sắc nét, dọn `figures/` thừa, giữ tương thích tiếng Việt/template, **tự đọc log lỗi và lặp tự vá** tới khi biên dịch sạch PDF. | [Spec 06](./specs/06-agentic-overleaf-writing-spec.md) |
| **P3.4** | **Rối ký hiệu toàn bài ($x$ vs $X$), Trượt nhất quán chéo, Ép trang (Page Budget), Sửa theo Comment GVHD & Sợ AI tự ý ghi đè:** Sửa Bảng 2 quên sửa Abstract; dư 10 dòng sang trang 9; chục góp ý Reviewer không biết sửa đồng bộ chỗ nào; AI tự viết quá khẳng định (*proves* thay vì *suggests*). | **Kiểm toán Nhất quán Chéo (Draft Consistency Checker)** + **Page-Budget Squeeze** + **Revision Sync & Rebuttal Draft** theo comment GVHD/Reviewer + **Human-in-the-Loop Diff Review** (Chấp nhận / Từ chối / Hoàn tác tức thì 1 click). | [Spec 06](./specs/06-agentic-overleaf-writing-spec.md) |
