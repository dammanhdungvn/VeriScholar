"""Compiled Academic Wiki Pages & Research Gaps data definitions (Spec 05).

Provides canonical, deeply rigorous, professor-level Vietnamese academic explainer articles
for foundational AI papers, formulas, methods, and research frontiers.
Maintains international technical keywords (Attention, KV-Cache, LoRA, etc.) while
presenting profound theoretical and engineering depth in formal Vietnamese prose.
"""

from __future__ import annotations

from typing import Any

LANDMARK_WIKI_PAGES: list[dict[str, Any]] = [
    {
        "slug": "attention-is-all-you-need",
        "title": "Attention Is All You Need",
        "page_type": "paper",
        "wikilinks": [
            "transformer",
            "scaled-dot-product-attention",
            "multi-head-attention",
            "bert",
            "gpt-3",
            "lora",
        ],
        "yaml_metadata": {
            "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit"],
            "year": 2017,
            "doi": "10.48550/arXiv.1706.03762",
            "summary": (
                "Đặt nền móng cho toàn bộ kỷ nguyên Mô hình Ngôn ngữ Lớn hiện đại bằng cách loại bỏ "
                "hoàn toàn mạng hồi quy tuần tự và tích chập, thay thế bằng cơ chế Self-Attention "
                "cho phép song song hóa triệt để quá trình huấn luyện."
            ).strip(),
            "citations_count": 120000,
            "prerequisite_slugs": ["bahdanau-additive-attention"],
            "derivative_slugs": ["bert", "gpt-3", "llama", "lora"],
            "formulas": [
                {
                    "name": "Scaled Dot-Product Attention Formula",
                    "latex": r"\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V",
                },
                {
                    "name": "Multi-Head Attention Formula",
                    "latex": r"\text{MultiHead}(Q, K, V) = \text{Concat}(\text{head}_1, \ldots, \text{head}_h)W^O",
                },
            ],
            "benchmarks": [
                {
                    "dataset": "WMT 2014 English-to-German",
                    "metric": "BLEU",
                    "value": 28.4,
                    "unit": "BLEU",
                },
                {
                    "dataset": "WMT 2014 English-to-French",
                    "metric": "BLEU",
                    "value": 41.8,
                    "unit": "BLEU",
                },
            ],
        },
        "markdown_content": r"""# Attention Is All You Need (Vaswani et al., 2017)

Công trình bản lề của Vaswani và các cộng sự tại Google Brain / Research đã tạo nên cuộc cách mạng sâu sắc nhất trong lịch sử Trí tuệ Nhân tạo hiện đại. Bằng việc phế truất hoàn toàn kiến trúc mạng hồi quy tuần tự (RNN, LSTM, GRU) và mạng tích chập (CNN), bài báo xác lập một mô thức tính toán mới: kiến trúc Transformer dựa hoàn toàn trên cơ chế tự chú ý (Self-Attention).

## 1. Bối cảnh Lịch sử và Điểm nghẽn Cố hữu của Mạng Tuần tự

Trước năm 2017, các hệ thống xử lý ngôn ngữ tự nhiên hàng đầu dựa trên khung kiến trúc Seq2Seq kết hợp cơ chế chú ý cộng tính (Additive Attention của Bahdanau). Tuy nhiên, các mạng nơ-ron hồi quy mang một điểm nghẽn vật lý không thể khắc phục:
- **Rào cản tuần tự hóa (Sequential Computation Constraint):** Quá trình tính toán trạng thái ẩn $h_t$ tại bước thời gian $t$ bắt buộc phải đợi trạng thái $h_{t-1}$ hoàn tất: $h_t = f(h_{t-1}, x_t)$. Bản chất này ngăn cản triệt để việc song song hóa trên phần cứng gia tốc GPU/TPU, đẩy thời gian huấn luyện trên tập dữ liệu quy mô lớn lên ngưỡng không khả thi.
- **Suy giảm thông tin ngữ cảnh dài hạn (Vanishing Gradient & Information Bottleneck):** Mặc dù LSTM đã bổ sung các cổng kiểm soát dòng thông tin, tín hiệu gradient vẫn phải truyền qua hàng trăm bước thời gian, khiến việc nắm bắt các phụ thuộc cú pháp xa (Long-range dependencies) bị suy giảm nghiêm trọng.

## 2. Cơ chế Bản chất và Trực quan Toán học

Đột phá trung tâm của công trình là cơ chế **Scaled Dot-Product Attention**. Thay vì truyền trạng thái tuần tự, mô hình cho phép mọi vị trí token trong chuỗi tương tác trực tiếp với mọi vị trí khác chỉ trong một bước tính toán duy nhất:

$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V$$

Trong đó:
- $Q \in \mathbb{R}^{N \times d_k}$ (Query) đại diện cho yêu cầu tìm kiếm thông tin của từng token.
- $K \in \mathbb{R}^{M \times d_k}$ (Key) đại diện cho đặc trưng định danh của các token mục tiêu.
- $V \in \mathbb{R}^{M \times d_v}$ (Value) chứa nội dung thông tin thực tế được tổng hợp.
- Thừa số tỷ lệ $\frac{1}{\sqrt{d_k}}$ đóng vai trò then chốt: khi số chiều không gian $d_k$ lớn, tích vô hướng $QK^T$ có xu hướng gia tăng phương sai lên mức $d_k$, đẩy hàm Softmax vào các vùng bão hòa với gradient tiệm cận 0. Phép chia này chuẩn hóa phương sai về mức 1, giữ cho quá trình lan truyền ngược (Backpropagation) diễn ra ổn định.

Để mô hình có thể đồng thời trích xuất các mối liên kết ngữ nghĩa đa chiều (chẳng hạn vừa phân tích quan hệ ngữ pháp, vừa theo dõi vai trò tham chiếu đại từ), nhóm tác giả thiết kế cơ chế **Multi-Head Attention**:

$$\text{MultiHead}(Q, K, V) = \text{Concat}(\text{head}_1, \ldots, \text{head}_h)W^O$$

$$\text{head}_i = \text{Attention}(QW_i^Q, KW_i^K, VW_i^V)$$

## 3. Bước nhảy Kỹ thuật & Hiệu năng Thực nghiệm

- **Rút ngắn chiều dài đường dẫn tín hiệu (Path Length):** Độ dài đường dẫn tối đa giữa hai vị trí bất kỳ giảm từ $\mathcal{O}(N)$ trong RNN xuống còn hằng số $\mathcal{O}(1)$ trong Transformer, loại bỏ hoàn toàn hiện tượng quên thông tin xa.
- **Tận dụng tối đa kiến trúc phần cứng:** Phép nhân ma trận dày đặc (GEMM) trong Self-Attention khai thác tối đa năng lực tính toán của các khối Tensor Core trên kiến trúc GPU hiện đại.
- **Đột phá chuẩn so sánh:** Trên bài toán dịch máy WMT 2014 English-to-German, mô hình thiết lập đỉnh cao mới với 28.4 BLEU, vượt qua mọi mô hình lai ghép trước đó với chi phí huấn luyện chỉ bằng một phần nhỏ.

## 4. Giới hạn Thực tế & Thách thức Tiềm tàng

Mặc dù mở ra kỷ nguyên mới, thiết kế gốc của Transformer mang theo điểm nghẽn bộ nhớ bậc hai $\mathcal{O}(N^2)$ đối với chiều dài chuỗi $N$. Khi mở rộng ngữ cảnh lên hàng chục nghìn token, kích thước ma trận tương quan chú ý và chi phí lưu trữ bộ nhớ đệm KV-Cache trong quá trình suy luận tự hồi quy trở thành bài toán hóc búa nhất của ngành khoa học máy tính đương đại.
""",
    },
    {
        "slug": "transformer",
        "title": "Kiến trúc Transformer",
        "page_type": "method",
        "wikilinks": [
            "attention-is-all-you-need",
            "scaled-dot-product-attention",
            "multi-head-attention",
            "bert",
            "gpt-3",
            "llama",
        ],
        "yaml_metadata": {
            "summary": (
                "Khung kiến trúc học sâu chuẩn mực dựa trên các khối xếp chồng Encoder-Decoder, "
                "kết hợp cơ chế Self-Attention, mạng nơ-ron truyền thẳng FFN, kết nối tắt Residual "
                "và chuẩn hóa tầng Layer Normalization."
            ).strip(),
            "category": "Neural Architecture",
            "prerequisite_slugs": ["attention-is-all-you-need"],
            "derivative_slugs": ["bert", "gpt-3", "llama"],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Kiến trúc Transformer

Kiến trúc Transformer đại diện cho mô thức thiết kế mạng nơ-ron chuẩn mực chi phối toàn bộ lĩnh vực Trí tuệ Nhân tạo hiện đại, từ các mô hình hiểu ngôn ngữ (BERT), mô hình sinh tự hồi quy (GPT, LLaMA), cho đến các mô hình đa phương thức (Vision Transformer, Whisper).

## 1. Cấu trúc Khối Chuẩn mực (Block Anatomy)

Một khối Transformer hoàn chỉnh được cấu thành từ hai khối chức năng chính:
1. **Khối Chú ý Đa đầu (Multi-Head Self-Attention):** Chịu trách nhiệm trao đổi thông tin xuyên suốt không gian ngữ cảnh, cho phép mỗi vị trí token tổng hợp đặc trưng từ các vị trí liên quan.
2. **Khối Truyền thẳng Định vị Điểm (Point-wise Feed-Forward Network - FFN):** Thực hiện phép biến đổi phi tuyến độc lập tại từng vị trí token để lưu trữ và xử lý tri thức chuyên biệt:

$$\text{FFN}(x) = \max(0, xW_1 + b_1)W_2 + b_2$$

Trong các kiến trúc hiện đại, tầng FFN thường được mở rộng số chiều ẩn lên mức $4 \times d_{\text{model}}$ hoặc sử dụng các cổng kích hoạt tiên tiến như SwiGLU.

## 2. Ổn định Dòng Gradient qua Chiều sâu

Để có thể huấn luyện ổn định các mô hình có hàng chục đến hàng trăm tầng xếp chồng, Transformer tích hợp hai kỹ thuật phòng vệ gradient thiết yếu:
- **Kết nối tắt (Residual Connections):** Dòng tín hiệu đầu ra tại mỗi khối con được định nghĩa theo $x + \text{SubLayer}(x)$, tạo nên một xa lộ gradient xuyên suốt từ tầng sâu nhất về tầng đầu vào, triệt tiêu nguy cơ suy giảm gradient.
- **Chuẩn hóa tầng (Layer Normalization):** Chuẩn hóa phân phối kích hoạt theo từng mẫu dữ liệu. Trong các kiến trúc hiện đại như LLaMA, chuẩn hóa trước khối (Pre-LN) và RMSNorm đã thay thế Post-LN truyền thống để đảm bảo độ ổn định hội tụ ngay từ các bước huấn luyện đầu tiên.

## 3. Phân nhánh Kiến trúc Thực tế

Sau công trình nguyên bản năm 2017, kiến trúc Transformer đã tiến hóa thành ba nhánh ứng dụng rõ rệt:
- **Bộ mã hóa hai chiều (Encoder-only, ví dụ BERT):** Khai thác toàn bộ ngữ cảnh hai chiều để trích xuất biểu diễn ngữ nghĩa tối ưu cho phân loại văn bản và truy xuất thông tin.
- **Bộ giải mã tự hồi quy (Decoder-only, ví dụ GPT, LLaMA):** Sử dụng mặt nạ chú ý nhân quả (Causal Masking) để sinh chuỗi văn bản tự nhiên, trở thành nền tảng của các mô hình lý luận và đàm thoại.
- **Bộ mã hóa - giải mã (Encoder-Decoder, ví dụ T5):** Tối ưu cho các bài toán biến đổi chuỗi sang chuỗi (Seq2Seq) như tóm tắt văn bản và dịch máy.
""",
    },
    {
        "slug": "scaled-dot-product-attention",
        "title": "Scaled Dot-Product Attention",
        "page_type": "formula",
        "wikilinks": ["transformer", "multi-head-attention", "quadratic-memory-bottleneck"],
        "yaml_metadata": {
            "summary": (
                "Cơ chế cốt lõi tính toán trọng số chú ý thông qua tích vô hướng thu phóng "
                "theo căn bậc hai của số chiều vector đặc trưng."
            ).strip(),
            "complexity": "O(N^2)",
            "prerequisite_slugs": ["bahdanau-additive-attention"],
            "derivative_slugs": ["multi-head-attention", "lora"],
            "formulas": [
                {
                    "name": "Scaled Dot-Product Attention Formula",
                    "latex": r"\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V",
                }
            ],
            "benchmarks": [],
        },
        "markdown_content": r"""# Scaled Dot-Product Attention

Scaled Dot-Product Attention là hạt nhân toán học của toàn bộ cơ chế tự chú ý, quyết định cách thức một không gian biểu diễn truy vấn $Q$ đối chiếu với không gian khóa $K$ để tổng hợp các giá trị $V$.

## 1. Công thức Toán học và Dẫn xuất Xác suất

$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V$$

Quy trình giải tích diễn ra qua 4 bước cơ bản:
1. **Tính ma trận tương quan thô:** Nhân ma trận Query $Q \in \mathbb{R}^{N \times d_k}$ với chuyển vị của Key $K \in \mathbb{R}^{M \times d_k}$ để thu được ma trận điểm số tương quan kích thước $N \times M$.
2. **Thu phóng tỷ lệ (Scaling Factor):** Chia toàn bộ các phần tử cho $\sqrt{d_k}$.
3. **Chuẩn hóa xác suất (Softmax):** Áp dụng hàm Softmax trên từng hàng của ma trận để chuyển đổi điểm số thô thành phân phối xác suất phân đoạn $\alpha_{ij} \in [0, 1]$ với $\sum_j \alpha_{ij} = 1$.
4. **Lấy trung bình có trọng số:** Nhân phân phối xác suất với ma trận Value $V \in \mathbb{R}^{M \times d_v}$ để trích xuất đặc trưng ngữ cảnh tổng hợp.

## 2. Bản chất Toán học của Thừa số Thu phóng $\sqrt{d_k}$

Giả sử các thành phần của vector Query $q$ và Key $k$ là các biến ngẫu nhiên độc lập có kỳ vọng bằng 0 và phương sai bằng 1:

$$\mathbb{E}[q_i] = 0, \quad \text{Var}(q_i) = 1; \quad \mathbb{E}[k_i] = 0, \quad \text{Var}(k_i) = 1$$

Tích vô hướng giữa hai vector là tổng của $d_k$ biến ngẫu nhiên độc lập: $q \cdot k = \sum_{i=1}^{d_k} q_i k_i$.
Theo định lý cộng phương sai:

$$\text{Var}(q \cdot k) = \sum_{i=1}^{d_k} \text{Var}(q_i k_i) = d_k$$

Khi số chiều $d_k$ lớn (ví dụ $d_k = 64$ hoặc $128$), độ lệch chuẩn của tích vô hướng sẽ là $\sqrt{d_k} \approx 8$ đến $11.3$. Điều này khiến các giá trị tích vô hướng chênh lệch rất lớn, dẫn tới việc một vài phần tử cực đại sẽ chi phối hoàn toàn hàm Softmax, đẩy giá trị đầu ra tiệm cận 1 và các phần tử còn lại về 0. Tại vùng này, đạo hàm của hàm Softmax triệt tiêu hoàn toàn (Gradient Saturation), làm tê liệt khả năng học của mô hình qua lan truyền ngược. Phép chia cho $\sqrt{d_k}$ đưa phương sai của đại lượng $\frac{QK^T}{\sqrt{d_k}}$ trở về đúng 1, bảo toàn gradient ổn định.

## 3. Độ phức tạp Tính toán và Điểm nghẽn Phần cứng

- **Độ phức tạp thuật toán (FLOPs):** Để tính toán trên chuỗi có độ dài $N$ và chiều đặc trưng $d$, phép tính đòi hỏi $\mathcal{O}(N^2 d)$ phép nhân cộng dấu phẩy động.
- **Độ phức tạp bộ nhớ (Memory Footprint):** Ma trận trung gian $\frac{QK^T}{\sqrt{d_k}}$ đòi hỏi không gian nhớ $\mathcal{O}(N^2)$ trước khi áp dụng Softmax. Đây chính là nguồn cơn của điểm nghẽn bộ nhớ bậc hai khi mở rộng ngữ cảnh dài.
""",
    },
    {
        "slug": "bahdanau-additive-attention",
        "title": "Bahdanau Additive Attention",
        "page_type": "formula",
        "wikilinks": ["attention-is-all-you-need", "scaled-dot-product-attention"],
        "yaml_metadata": {
            "summary": "Cơ chế chú ý cộng tính (Additive Attention) đầu tiên trong mô hình Seq2Seq dịch máy nơ-ron.",
            "prerequisite_slugs": [],
            "derivative_slugs": ["scaled-dot-product-attention"],
            "formulas": [
                {
                    "name": "Bahdanau Additive Attention Formula",
                    "latex": r"e_{ij} = v_a^T \tanh(W_a s_{i-1} + U_a h_j)",
                }
            ],
            "benchmarks": [],
        },
        "markdown_content": r"""# Bahdanau Additive Attention (Bahdanau et al., 2014)

Công trình lịch sử của Dzmitry Bahdanau, Kyunghyun Cho và Yoshua Bengio (2014) là cột mốc khai sinh khái niệm "Attention" trong học sâu, giải quyết điểm nghẽn nghèo nàn thông tin của mô hình Seq2Seq truyền thống.

## 1. Điểm nghẽn của Mô hình Mã hóa Vector Cố định

Trong mô hình Seq2Seq ban đầu của Sutskever et al. (2014), toàn bộ câu đầu vào có độ dài tùy ý $T_x$ bị ép buộc phải nén thành một vector ẩn ngữ cảnh duy nhất có kích thước cố định $c$. Khi câu đầu vào vượt quá 20 từ, vector cố định này không thể lưu trữ trọn vẹn thông tin chi tiết, khiến độ chính xác dịch thuật suy giảm thảm hại.

## 2. Công thức Giải tích của Cơ chế Chú ý Cộng tính

Bahdanau và cộng sự đề xuất giải pháp cho phép bộ giải mã (Decoder) "nhìn lại" toàn bộ chuỗi trạng thái ẩn của bộ mã hóa $h_1, \ldots, h_{T_x}$ tại mỗi bước tạo từ:

$$e_{ij} = v_a^T \tanh(W_a s_{i-1} + U_a h_j)$$

$$\alpha_{ij} = \frac{\exp(e_{ij})}{\sum_{k=1}^{T_x} \exp(e_{ik})}$$

$$c_i = \sum_{j=1}^{T_x} \alpha_{ij} h_j$$

Trong đó:
- $s_{i-1}$ là trạng thái ẩn của bộ giải mã tại bước trước đó.
- $h_j$ là trạng thái ẩn thứ $j$ của bộ mã hóa hai chiều (Bidirectional RNN).
- $W_a, U_a, v_a$ là các ma trận và vector tham số có thể huấn luyện.
- $\alpha_{ij}$ thể hiện mức độ căn chỉnh mềm (Soft Alignment) giữa từ đích thứ $i$ và từ nguồn thứ $j$.
- $c_i$ là vector ngữ cảnh động được tính toán riêng biệt cho từng bước giải mã.

## 3. So sánh Đánh đổi Kỹ thuật với Tự chú ý Hiện đại

Mặc dù mang tính đột phá về mặt lý thuyết, cơ chế chú ý cộng tính đòi hỏi phải tính toán qua tầng phi tuyến $\tanh$ và phép nhân vector tham số $v_a^T$, gây tốn kém tài nguyên tính toán và rất khó tối ưu hóa ma trận song song so với phép nhân ma trận thuần túy trong Scaled Dot-Product Attention của Transformer.
""",
    },
    {
        "slug": "multi-head-attention",
        "title": "Multi-Head Attention",
        "page_type": "formula",
        "wikilinks": ["scaled-dot-product-attention", "transformer"],
        "yaml_metadata": {
            "summary": "Chiếu song song các tensor Query, Key, Value qua h không gian con độc lập để đồng thời nắm bắt các quan hệ ngữ cảnh đa chiều.",
            "prerequisite_slugs": ["scaled-dot-product-attention"],
            "derivative_slugs": ["transformer"],
            "formulas": [
                {
                    "name": "Multi-Head Attention Formula",
                    "latex": r"\text{MultiHead}(Q, K, V) = \text{Concat}(\text{head}_1, \ldots, \text{head}_h)W^O",
                }
            ],
            "benchmarks": [],
        },
        "markdown_content": r"""# Multi-Head Attention

Cơ chế Multi-Head Attention mở rộng khả năng biểu diễn của mạng nơ-ron bằng cách chia nhỏ không gian đặc trưng và thực hiện song song $h$ phép tính chú ý độc lập trên các không gian con tuyến tính khác nhau.

## 1. Công thức Toán học Chi phối

$$\text{MultiHead}(Q, K, V) = \text{Concat}(\text{head}_1, \ldots, \text{head}_h)W^O$$

$$\text{head}_i = \text{Attention}(QW_i^Q, KW_i^K, VW_i^V)$$

Trong đó:
- Các ma trận chiếu tham số: $W_i^Q \in \mathbb{R}^{d_{\text{model}} \times d_k}$, $W_i^K \in \mathbb{R}^{d_{\text{model}} \times d_k}$, $W_i^V \in \mathbb{R}^{d_{\text{model}} \times d_v}$.
- Ma trận chiếu đầu ra: $W^O \in \mathbb{R}^{h d_v \times d_{\text{model}}}$.
- Thông thường, các kích thước được thiết lập theo tỷ lệ $d_k = d_v = d_{\text{model}} / h$ để đảm bảo tổng chi phí tính toán của toàn bộ $h$ đầu chú ý tương đương với một phép tính Single-Head Attention trên toàn bộ chiều $d_{\text{model}}$.

## 2. Trực quan Học thuật: Đa dạng hóa Góc nhìn Ngữ nghĩa

Nếu chỉ sử dụng một đầu chú ý duy nhất, giá trị trung bình Softmax sẽ hòa lẫn mọi mối tương quan, khiến thông tin về các mối quan hệ ngữ pháp cụ thể bị xóa nhòa. Việc phân tách thành $h$ đầu độc lập cho phép:
- Một đầu chú ý chuyên theo dõi quan hệ cú pháp trực tiếp (ví dụ: liên kết giữa động từ và tân ngữ).
- Một đầu chú ý theo dõi liên kết đại từ thay thế (Coreference Resolution).
- Các đầu chú ý khác tập trung vào vị trí lân cận cục bộ hoặc quan hệ ngữ nghĩa rộng xuyên suốt đoạn văn.

## 3. Các Biến thể Tối ưu hóa Bộ nhớ Hiện đại

Trong kỷ nguyên Mô hình Ngôn ngữ Lớn, việc lưu trữ bộ nhớ đệm Key-Value (KV-Cache) cho $h$ đầu chú ý độc lập trên mỗi tầng trở thành điểm nghẽn bộ nhớ chính. Các biến thể hiện đại đã được phát triển nhằm giảm thiểu áp lực này:
- **Multi-Query Attention (MQA):** Tất cả $h$ đầu Query cùng chia sẻ chung duy nhất 1 đầu Key và 1 đầu Value, giảm $h$ lần dung lượng KV-Cache.
- **Grouped-Query Attention (GQA):** Giải pháp cân bằng xuất sắc được ứng dụng trong LLaMA-2/3, chia $h$ đầu Query thành các nhóm nhỏ, mỗi nhóm chia sẻ một cặp Key-Value chung.
""",
    },
    {
        "slug": "lora",
        "title": "LoRA: Low-Rank Adaptation",
        "page_type": "paper",
        "wikilinks": ["transformer", "gpt-3", "llama"],
        "yaml_metadata": {
            "authors": ["Edward J. Hu", "Yelong Shen", "Phillip Wallis"],
            "year": 2021,
            "summary": (
                "Kỹ thuật tinh chỉnh tham số hiệu quả (PEFT) bằng cách đóng băng trọng số mô hình gốc "
                "và học biến thiên cập nhật thông qua tích của hai ma trận có hạng thấp, giảm hàng nghìn "
                "lần chi phí bộ nhớ mà không gây thêm độ trễ khi suy luận."
            ).strip(),
            "prerequisite_slugs": ["scaled-dot-product-attention", "transformer"],
            "derivative_slugs": ["llama"],
            "formulas": [
                {
                    "name": "LoRA Low-Rank Adaptation Formula",
                    "latex": r"W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} B \cdot A",
                }
            ],
            "benchmarks": [
                {
                    "dataset": "GLUE",
                    "metric": "Accuracy",
                    "value": 88.5,
                    "unit": "%",
                }
            ],
        },
        "markdown_content": r"""# LoRA (Low-Rank Adaptation of Large Language Models)

Được công bố bởi Hu và cộng sự (Microsoft Research, 2021), LoRA đã giải quyết bài toán kinh tế cốt tử của việc tinh chỉnh (fine-tuning) các mô hình nền tảng khổng lồ bằng cách tái định hình quá trình tối ưu hóa trọng số thông qua phân rã ma trận hạng thấp.

## 1. Thách thức Tài nguyên của Tinh chỉnh Toàn diện (Full Fine-Tuning)

Khi tinh chỉnh toàn bộ tham số của một mô hình như GPT-3 175B, thách thức không chỉ nằm ở việc lưu trữ trọng số mà nằm ở trạng thái của bộ tối ưu hóa (Optimizer States). Thuật toán Adam yêu cầu lưu trữ:
- Bản sao trọng số (FP32 hoặc FP16): 2 đến 4 bytes/tham số.
- Đạo hàm Gradient: 2 đến 4 bytes/tham số.
- Động lượng bậc một (Momentum): 4 bytes/tham số.
- Động lượng bậc hai (Variance): 4 bytes/tham số.
Tổng chi phí bộ nhớ VRAM có thể vượt quá 1.2 Terabytes, đòi hỏi các cụm máy chủ đắt đỏ và cản trở việc triển khai cho các chuyên ngành hẹp.

## 2. Giả thuyết Hạng Nội tại Thấp và Cơ chế Biến đổi Ma trận

LoRA dựa trên giả thuyết toán học nền tảng: sự thay đổi trọng số trong quá trình thích ứng với nhiệm vụ chuyên biệt nằm trong một không gian con có số chiều nội tại thấp (Intrinsic Low-Rank Dimension).
Thay vì trực tiếp tối ưu hóa toàn bộ ma trận trọng số gốc $W_0 \in \mathbb{R}^{d \times k}$, LoRA đóng băng hoàn toàn $W_0$ và mô hình hóa lượng biến thiên $\Delta W$ thông qua tích của hai ma trận hạng thấp $r \ll \min(d, k)$:

$$W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} B \cdot A$$

Trong đó:
- $W_0$ được đóng băng hoàn toàn, không tính toán đạo hàm gradient.
- $B \in \mathbb{R}^{d \times r}$ được khởi tạo bằng giá trị 0.
- $A \in \mathbb{R}^{r \times k}$ được khởi tạo ngẫu nhiên theo phân phối chuẩn Gaussian $\mathcal{N}(0, \sigma^2)$.
- Việc khởi tạo $B=0$ đảm bảo tại bước huấn luyện đầu tiên, $\Delta W = B \cdot A = 0$, nghĩa là đầu ra của mô hình hoàn toàn trùng khớp với mô hình gốc.
- Hằng số co giãn $\frac{\alpha}{r}$ (với $\alpha$ là siêu tham số cố định) giúp giữ nguyên quy mô gradient khi thay đổi hạng $r$.

## 3. Lợi thế Thực tế Vượt trội

- **Tiết kiệm bộ nhớ vượt bậc:** Giảm hơn 10.000 lần số tham số cần cập nhật gradient và giải phóng tới 75% bộ nhớ VRAM của bộ tối ưu hóa.
- **Không phát sinh độ trễ khi suy luận (Zero Inference Latency):** Trong quá trình triển khai sản xuất, ma trận biến thiên $\frac{\alpha}{r} B \cdot A$ có thể được cộng trực tiếp vào ma trận gốc $W_0$, giữ nguyên cấu trúc mô hình gốc mà không cần thêm bất kỳ phép tính nào.
- **Dễ dàng chuyển đổi tác vụ:** Hệ thống chỉ cần lưu trữ các adapter nhỏ vài chục Megabytes cho từng bài toán chuyên biệt thay vì nhân bản toàn bộ mô hình hàng chục Gigabytes.
""",
    },
    {
        "slug": "lora-matrix-decomposition",
        "title": "LoRA Low-Rank Matrix Decomposition",
        "page_type": "formula",
        "wikilinks": ["lora", "transformer"],
        "yaml_metadata": {
            "summary": "Phép phân rã ma trận cập nhật biến thiên thành tích hai ma trận có hạng thấp B và A để tối ưu hóa quá trình học thích nghi.",
            "prerequisite_slugs": ["scaled-dot-product-attention"],
            "derivative_slugs": [],
            "formulas": [
                {
                    "name": "LoRA Low-Rank Adaptation Formula",
                    "latex": r"W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} B \cdot A",
                }
            ],
            "benchmarks": [],
        },
        "markdown_content": r"""# LoRA Low-Rank Matrix Decomposition

Phép phân rã tham số thích ứng hạng thấp cho các tầng chiếu ma trận trong kiến trúc Transformer.

## 1. Công thức Toán học Chi tiết

$$W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} B \cdot A$$

Xét một tầng chiếu tuyến tính nhận vector đầu vào $x \in \mathbb{R}^{1 \times d}$:
Đầu ra sau phép biến đổi được biểu diễn dưới dạng:

$$h = x W^T = x W_0^T + \frac{\alpha}{r} x A^T B^T$$

Toàn bộ quá trình tính toán biến thiên bao gồm hai bước:
1. Chiếu vector đầu vào $x$ từ không gian $d$ chiều xuống không gian nén có số chiều nhỏ $r$ thông qua $A^T$.
2. Chiếu ngược biểu diễn nén từ $r$ chiều lên không gian đích $k$ chiều thông qua $B^T$.

## 2. Phân tích Lý thuyết Phổ Giá trị Kỳ dị (SVD Analysis)

Nghiên cứu thực nghiệm chứng minh rằng ma trận biến thiên $\Delta W$ có phổ giá trị kỳ dị (Singular Values) suy giảm rất nhanh. Hầu hết các thành phần thông tin quan trọng nhất phục vụ tác vụ chuyên biệt đều tập trung ở một số ít các hướng kỳ dị hàng đầu. Việc hạn chế hạng ma trận ở mức $r \in [4, 16]$ đóng vai trò như một bộ lọc điều hòa (Regularization), ngăn chặn hiện tượng quá khớp (Overfitting) khi tinh chỉnh trên các tập dữ liệu nhỏ.
""",
    },
    {
        "slug": "react",
        "title": "ReAct: Synergizing Reasoning and Acting",
        "page_type": "method",
        "wikilinks": ["chain-of-thought", "toolformer", "credit-assignment-tool-agents"],
        "yaml_metadata": {
            "authors": ["Shunyu Yao", "Jeffrey Zhao", "Dian Yu", "Nan Du", "Izhak Shafran"],
            "year": 2022,
            "summary": (
                "Mô hình tương tác đan xen tuần tự giữa lập luận suy diễn từng bước và hành động "
                "kết nối công cụ ngoại sinh, giúp Agent tự trị tương tác hiệu quả với thế giới thực."
            ).strip(),
            "prerequisite_slugs": ["chain-of-thought"],
            "derivative_slugs": ["toolformer"],
            "formulas": [],
            "benchmarks": [
                {
                    "dataset": "HotpotQA",
                    "metric": "Success Rate",
                    "value": 34.0,
                    "unit": "%",
                }
            ],
        },
        "markdown_content": r"""# ReAct: Synergizing Reasoning and Acting in Language Models

Công trình của Yao và cộng sự (Princeton University & Google Research, 2022) đã khai sinh mô thức xây dựng Agent thông minh tương tác bằng cách dung hòa hai năng lực căn bản của trí tuệ: lập luận suy luận (Reasoning) và hành động tương tác (Acting).

## 1. Giới hạn Phân mảnh của Suy luận Đơn lẻ và Hành động Mù quáng

Trước ReAct, hai trường phái tiếp cận mô hình ngôn ngữ lớn hoạt động hoàn toàn tách biệt:
- **Suy luận nội tại (Chain-of-Thought):** Mô hình sinh ra chuỗi suy nghĩ trung gian để giải toán hoặc suy luận logic. Tuy nhiên, nó bị giam cầm trong giả định thế giới đóng (Closed-world assumption), hoàn toàn không thể tiếp cận tri thức ngoại sinh thời gian thực và dễ rơi vào bẫy ảo giác tri thức.
- **Hành động không suy luận (Action-only):** Mô hình chuyển đổi trực tiếp câu hỏi thành lời gọi API công cụ. Cách tiếp cận này thiếu tầm nhìn chiến lược, không thể phân tích kết quả nhận về để điều chỉnh kế hoạch khi gặp lỗi hoặc dữ liệu ngoài dự kiến.

## 2. Vòng lặp Hiệp đồng ReAct

ReAct thiết lập một chu trình tương tác đan xen chặt chẽ:

$$\text{Thought} \rightarrow \text{Action} \rightarrow \text{Observation} \rightarrow \text{Thought} \ldots$$

- **Thought (Lập luận):** Agent phân tích bối cảnh hiện tại, lập kế hoạch nhiệm vụ con, tự đánh giá trạng thái và quyết định công cụ nào cần kích hoạt tiếp theo.
- **Action (Hành động):** Kích hoạt một lệnh tương tác cụ thể với môi trường bên ngoài (ví dụ: tìm kiếm tri thức trên Wikipedia, thực thi mã Python, truy vấn Vector Database).
- **Observation (Quan sát):** Phản hồi thực tế từ môi trường sau hành động được đưa ngược trở lại vào ngữ cảnh của Agent.

## 3. Đánh đổi và Điểm nghẽn Mở

Vòng lặp ReAct giúp giảm thiểu tối đa hiện tượng ảo giác và cho phép Agent xử lý các bài toán tìm kiếm thông tin đa chặng phức tạp. Tuy nhiên, điểm nghẽn lớn nhất nằm ở việc phân bổ trách nhiệm khi gặp lỗi: nếu một bước trung gian đưa ra kết quả sai lệch, chuỗi hành động tiếp theo sẽ bị chệch hướng hoàn toàn do thiếu cơ chế tự động quay lui (Backtracking).
""",
    },
    {
        "slug": "retrieval-augmented-generation",
        "title": "Retrieval-Augmented Generation (RAG)",
        "page_type": "paper",
        "wikilinks": ["graphrag", "ragas", "llama", "hallucination-in-rag"],
        "yaml_metadata": {
            "authors": ["Patrick Lewis", "Ethan Perez", "Aleksandra Piktus", "Fabio Petroni"],
            "year": 2020,
            "summary": (
                "Kiến trúc kết hợp giữa mô hình truy xuất tài liệu phi tham số và mô hình sinh ngôn ngữ tham số, "
                "cho phép hệ thống AI liên tục cập nhật tri thức mới mà không cần huấn luyện lại."
            ).strip(),
            "prerequisite_slugs": ["bert"],
            "derivative_slugs": ["graphrag"],
            "formulas": [
                {
                    "name": "RAG Marginalized Sequence Loss",
                    "latex": (
                        r"p_{\text{RAG-Seq}}(y|x) = \sum_{z \in \text{top-}k(p(\cdot|x))} "
                        r"p_\eta(z|x) \prod_{i=1}^N p_\theta(y_i|x, z, y_{1:i-1})"
                    ),
                }
            ],
            "benchmarks": [
                {
                    "dataset": "Natural Questions",
                    "metric": "Exact Match",
                    "value": 44.5,
                    "unit": "%",
                }
            ],
        },
        "markdown_content": r"""# Retrieval-Augmented Generation (RAG)

Công trình tiên phong của Lewis và cộng sự (Facebook AI Research, 2020) đã thiết lập tiêu chuẩn công nghiệp cho các hệ thống hỏi đáp tri thức mở bằng cách kết hợp trí nhớ ngoại sinh phi tham số với mô hình sinh ngôn ngữ tham số.

## 1. Bài toán Tri thức Tham số Tĩnh và Hiện tượng Ảo giác

Các mô hình ngôn ngữ lớn lưu trữ toàn bộ tri thức thế giới bên trong các ma trận trọng số được học trong quá trình tiền huấn luyện (Parametric Memory). Cách lưu trữ này bộc lộ ba nhược điểm chí mạng:
1. **Chi phí cập nhật đắt đỏ:** Không thể cập nhật thông tin mới hoặc sửa chữa thông tin sai lệch nếu không thực hiện tái tiền huấn luyện hoặc tinh chỉnh tốn kém.
2. **Hiện tượng ảo giác (Hallucination):** Khi được hỏi về các sự kiện hiếm hoặc chuyên sâu, mô hình có xu hướng tự bịa đặt các dữ kiện nghe có vẻ hợp lý.
3. **Thiếu khả năng trích dẫn:** Không thể chứng minh nguồn gốc tài liệu đã sinh ra câu trả lời.

## 2. Khung Toán học Chi phối của RAG-Sequence

RAG giải quyết triệt để vấn đề này bằng cách bổ sung một bộ truy xuất dày đặc (Dense Passage Retriever - DPR) $p_\eta(z|x)$ và tích phân biên trên tập $k$ tài liệu liên quan nhất $z$:

$$p_{\text{RAG-Seq}}(y|x) = \sum_{z \in \text{top-}k(p(\cdot|x))} p_\eta(z|x) \prod_{i=1}^N p_\theta(y_i|x, z, y_{1:i-1})$$

Trong đó:
- $p_\eta(z|x)$ là xác suất tài liệu $z$ liên quan tới câu hỏi $x$, được tính bằng tích vô hướng giữa vector nhúng của câu hỏi và tài liệu.
- $p_\theta(y_i|x, z, y_{1:i-1})$ là xác suất sinh token thứ $i$ của mô hình ngôn ngữ khi được cấp ngữ cảnh tài liệu $z$ và các token trước đó.

## 3. Đánh đổi Kỹ thuật và Giới hạn

RAG truyền thống phụ thuộc nặng nề vào chất lượng của bộ nhúng văn bản và kích thước phân mảnh (Chunking strategy). Khi các câu hỏi đòi hỏi sự tổng hợp thông tin đa chặng xuyên suốt nhiều tài liệu độc lập, Vector RAG thường thất bại do không nắm bắt được mối liên kết cấu trúc giữa các thực thể.
""",
    },
    {
        "slug": "graphrag",
        "title": "Graph RAG",
        "page_type": "method",
        "wikilinks": ["retrieval-augmented-generation", "transformer"],
        "yaml_metadata": {
            "summary": (
                "Phương pháp truy xuất tăng cường thế hệ mới kết hợp trích xuất đồ thị tri thức, "
                "phân cụm cộng đồng Leiden và tổng hợp ngữ cảnh phân cấp để trả lời các câu hỏi toàn cục."
            ).strip(),
            "prerequisite_slugs": ["retrieval-augmented-generation"],
            "derivative_slugs": [],
            "formulas": [],
            "benchmarks": [
                {
                    "dataset": "MultiHop-RAG Benchmark",
                    "metric": "Win Rate",
                    "value": 72.0,
                    "unit": "%",
                }
            ],
        },
        "markdown_content": r"""# Graph RAG (Graph Retrieval-Augmented Generation)

Graph RAG đại diện cho bước chuyển mình từ việc truy xuất các đoạn văn bản rời rạc dựa trên độ tương đồng vector (Semantic Vector Similarity) sang việc truy xuất có cấu trúc dựa trên đồ thị tri thức và phân cụm cộng đồng phân cấp.

## 1. Sự Thất bại của Vector RAG Trước Câu hỏi Tổng thể Toàn cục

Trong các hệ thống Vector RAG thông thường, hệ thống chỉ có thể tìm kiếm các phân mảnh văn bản (chunks) có khoảng cách cosine gần nhất với truy vấn. Khi người dùng đặt ra các câu hỏi đòi hỏi sự khái quát hóa toàn diện như: *"Những chủ đề nghiên cứu chính trong kho tài liệu này là gì?"* hoặc *"Các tác giả có những bất đồng lý thuyết nào?"*, Vector RAG hoàn toàn tê liệt vì không một phân mảnh văn bản đơn lẻ nào chứa đựng câu trả lời toàn cục.

## 2. Kiến trúc Xây dựng Đồ thị và Phân cấp Cộng đồng

Graph RAG vận hành qua 3 giai đoạn kiến trúc chuẩn mực:
1. **Trích xuất Thực thể và Quan hệ (Entity-Relation Extraction):** Sử dụng LLM để phân tích từng tài liệu và chuyển đổi văn bản phi cấu trúc thành các bộ ba tri thức (Subject, Predicate, Object).
2. **Phát hiện Cộng đồng Đồ thị (Community Detection via Leiden Algorithm):** Áp dụng giải thuật phân cụm đồ thị Leiden để nhóm các thực thể có mối liên kết chặt chẽ vào các cộng đồng phân cấp từ mức độ vĩ mô đến vi mô.
3. **Sinh Bản Tổng hợp Cộng đồng (Community Summarization):** LLM tạo ra các bản tóm tắt học thuật cho từng cộng đồng, cô đọng các luận điểm và tranh luận cốt lõi.

## 3. Chiến lược Suy luận Toàn cục (Global Search)

Khi có câu hỏi mang tính khái quát, hệ thống không tìm kiếm các đoạn văn thô mà duyệt qua các bản tóm tắt cộng đồng theo thứ bậc, cho phép tổng hợp tri thức với độ phủ toàn diện và độ chính xác vượt trội.
""",
    },
    {
        "slug": "chain-of-thought",
        "title": "Chain-of-Thought (CoT) Prompting",
        "page_type": "method",
        "wikilinks": ["gpt-3", "react"],
        "yaml_metadata": {
            "authors": ["Jason Wei", "Xuezhi Wang", "Dale Schuurmans"],
            "year": 2022,
            "summary": (
                "Kỹ thuật khơi gợi chuỗi suy luận logic trung gian trước khi đưa ra câu trả lời, "
                "mở khóa năng lực suy luận phức tạp trong các mô hình ngôn ngữ lớn."
            ).strip(),
            "prerequisite_slugs": ["gpt-3"],
            "derivative_slugs": ["react"],
            "formulas": [],
            "benchmarks": [
                {
                    "dataset": "GSM8K",
                    "metric": "Accuracy",
                    "value": 60.1,
                    "unit": "%",
                }
            ],
        },
        "markdown_content": r"""# Chain-of-Thought (CoT) Prompting

Công trình của Jason Wei và nhóm nghiên cứu Google Brain (2022) đã chứng minh rằng việc cho phép mô hình ngôn ngữ lớn sinh ra các bước suy luận trung gian (Intermediate Reasoning Steps) có thể giải quyết các bài toán toán học và logic mà trước đó các mô hình quy mô lớn đều thất bại.

## 1. Bản chất Xác suất của Chuỗi Suy luận

Xét bài toán ánh xạ trực tiếp từ câu hỏi $x$ sang câu trả lời cuối cùng $y$:

$$P(y \mid x)$$

Khi bài toán đòi hỏi nhiều bước tính toán phức tạp (Multi-step Reasoning), việc dự đoán ngay câu trả lời $y$ trong một bước suy luận đòi hỏi mạng nơ-ron phải thực hiện phép biến đổi phi tuyến quá sâu trong một lượt truyền thẳng. Bằng việc đưa vào chuỗi suy luận trung gian $z = (z_1, z_2, \ldots, z_m)$, bài toán trở thành:

$$P(y \mid x) = \sum_{z} P(z \mid x) P(y \mid x, z)$$

Mỗi bước suy luận $z_i$ hoạt động như một điểm tựa tính toán, cho phép mô hình dành thêm tài nguyên FLOPs để suy nghĩ và phân giải bài toán thành các phân đoạn nhỏ dễ xử lý.

## 2. Hiện tượng Năng lực Mới nổi (Emergent Ability)

Thực nghiệm cho thấy Chain-of-Thought không mang lại nhiều giá trị trên các mô hình dưới 10 tỷ tham số, nhưng tạo nên bước nhảy vọt về độ chính xác trên các mô hình có quy mô trên 100 tỷ tham số. Đây là minh chứng điển hình cho hiện tượng "năng lực mới nổi" của các hệ thống phức tạp.
""",
    },
    {
        "slug": "direct-preference-optimization",
        "title": "Direct Preference Optimization (DPO)",
        "page_type": "paper",
        "wikilinks": ["llama", "gpt-3"],
        "yaml_metadata": {
            "authors": ["Rafael Rafailov", "Archit Sharma", "Eric Mitchell"],
            "year": 2023,
            "summary": (
                "Đột phá căn chỉnh mô hình ngôn ngữ theo sở thích con người bằng nghiệm dạng đóng giải tích, "
                "loại bỏ hoàn toàn sự phức tạp và bất ổn định của việc huấn luyện mô hình phần thưởng độc lập."
            ).strip(),
            "prerequisite_slugs": ["rlhf-ppo-objective"],
            "derivative_slugs": [],
            "formulas": [
                {
                    "name": "DPO Implicit Reward Loss",
                    "latex": (
                        r"\mathcal{L}_{\text{DPO}}(\pi_\theta; \pi_{\text{ref}}) = "
                        r"-\mathbb{E}_{(x, y_w, y_l)} \left[ \log \sigma \left( "
                        r"\beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - "
                        r"\beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)} \right) \right]"
                    ),
                }
            ],
            "benchmarks": [
                {
                    "dataset": "Anthropic HH-RLHF",
                    "metric": "Win Rate",
                    "value": 61.2,
                    "unit": "%",
                }
            ],
        },
        "markdown_content": r"""# Direct Preference Optimization (DPO)

Được đề xuất bởi Rafailov và các cộng sự tại Stanford University (2023), DPO đã tái định hình toàn bộ quy trình căn chỉnh mô hình ngôn ngữ theo sở thích con người (Alignment) bằng cách chứng minh rằng hàm mục tiêu học tăng cường có thể được tối ưu hóa trực tiếp thông qua một hàm mất mát phân loại đơn giản.

## 1. Điểm nghẽn Cố hữu của RLHF Truyền thống

Quy trình Căn chỉnh thông qua Học tăng cường từ phản hồi con người (RLHF với PPO) vốn rất phức tạp và bất ổn định:
1. Đòi hỏi phải huấn luyện riêng một mô hình phần thưởng (Reward Model) để chấm điểm câu trả lời.
2. Quá trình tối ưu hóa chính sách PPO đòi hỏi phải duy trì đồng thời 4 mô hình lớn trong bộ nhớ VRAM: mô hình chính sách đang học $\pi_\theta$, mô hình tham chiếu đóng băng $\pi_{\text{ref}}$, mô hình phần thưởng $r_\psi$ và mô hình giá trị (Critic).
3. PPO rất nhạy cảm với siêu tham số và dễ gặp hiện tượng sụp đổ chính sách hoặc gian lận điểm thưởng (Reward Hacking).

## 2. Biến đổi Giải tích Dạng đóng của DPO

Nhóm tác giả DPO đã chỉ ra một sự tương đương toán học sâu sắc: nghiệm tối ưu của bài toán RLHF có hình phạt phân kỳ KL có thể biểu diễn tường minh hàm phần thưởng $r(x, y)$ dưới dạng tỷ số xác suất giữa mô hình chính sách $\pi_\theta$ và mô hình tham chiếu $\pi_{\text{ref}}$:

$$r(x, y) = \beta \log \frac{\pi_\theta(y|x)}{\pi_{\text{ref}}(y|x)} + \beta \log Z(x)$$

Bằng cách thay thế biểu thức phần thưởng ẩn này vào mô hình xác suất lựa chọn Bradley-Terry, hàm tổn thất DPO được thiết lập dưới dạng giải tích khép kín:

$$\mathcal{L}_{\text{DPO}}(\pi_\theta; \pi_{\text{ref}}) = -\mathbb{E}_{(x, y_w, y_l)} \left[ \log \sigma \left( \beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - \beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)} \right) \right]$$

Trong đó:
- $y_w$ là câu trả lời được con người ưa thích hơn (winning response).
- $y_l$ là câu trả lời bị từ chối (losing response).
- $\beta$ là hệ số kiểm soát mức độ trôi dạt của chính sách so với mô hình tham chiếu ban đầu $\pi_{\text{ref}}$.
- $\sigma$ là hàm kích hoạt sigmoid chuẩn.

## 3. Lợi ích Thực tiễn

DPO biến bài toán học tăng cường trực tuyến đầy rủi ro thành bài toán học có giám sát trên các cặp dữ liệu tĩnh, giúp việc căn chỉnh mô hình trở nên ổn định, dễ tái lập và tiết kiệm đáng kể tài nguyên phần cứng.
""",
    },
    {
        "slug": "rlhf-ppo-objective",
        "title": "RLHF Proximal Policy Optimization Objective",
        "page_type": "formula",
        "wikilinks": ["direct-preference-optimization"],
        "yaml_metadata": {
            "summary": (
                "Hàm mục tiêu tối ưu hóa chính sách PPO kết hợp phạt phân kỳ KL theo mô hình phần thưởng "
                "để căn chỉnh mô hình ngôn ngữ lớn theo sở thích con người."
            ),
            "prerequisite_slugs": [],
            "derivative_slugs": ["dpo-implicit-loss"],
            "formulas": [
                {
                    "name": "RLHF PPO Objective",
                    "latex": (
                        r"\max_\theta \mathbb{E}_{(x, y)} [r_\psi(x, y) - "
                        r"\beta D_{\text{KL}}(\pi_\theta(y|x) \parallel \pi_{\text{ref}}(y|x))]"
                    ),
                }
            ],
            "benchmarks": [],
        },
        "markdown_content": r"""# RLHF PPO Objective

Hàm mục tiêu tối ưu hóa trong quá trình căn chỉnh mô hình ngôn ngữ dựa trên học tăng cường với phản hồi từ con người (Reinforcement Learning from Human Feedback - RLHF).

## 1. Công thức Toán học Chi phối

$$\max_\theta \mathbb{E}_{(x, y) \sim \mathcal{D}} \left[ r_\psi(x, y) - \beta D_{\text{KL}}(\pi_\theta(y|x) \parallel \pi_{\text{ref}}(y|x)) \right]$$

Mục tiêu tối ưu hóa này bao gồm hai thành phần mang tính đối kháng:
1. **Tối đa hóa điểm thưởng $\mathbb{E}[r_\psi(x, y)]:$** Khuyến khích mô hình sinh ra các phản hồi đáp ứng tốt nhất sở thích và tiêu chí của con người (hữu ích, trung thực, an toàn).
2. **Hình phạt phân kỳ Kullback-Leibler $D_{\text{KL}}:$** Ngăn cản phân phối chính sách $\pi_\theta$ trôi dạt quá xa khỏi mô hình tiền huấn luyện ban đầu $\pi_{\text{ref}}$, tránh hiện tượng suy giảm khả năng tổng quát hóa ngôn ngữ tự nhiên.

## 2. Thách thức Huấn luyện Thực tế

Việc ước lượng gradient của hàm mục tiêu này thông qua thuật toán cắt ngưỡng PPO (Proximal Policy Optimization) đòi hỏi cơ chế lấy mẫu trực tuyến liên tục, tạo ra áp lực tính toán khổng lồ và độ bất ổn định huấn luyện cao.
""",
    },
    {
        "slug": "dpo-implicit-loss",
        "title": "DPO Implicit Reward Loss Function",
        "page_type": "formula",
        "wikilinks": ["direct-preference-optimization", "rlhf-ppo-objective"],
        "yaml_metadata": {
            "summary": "Hàm tổn thất DPO tích hợp trực tiếp mô hình phần thưởng vào chính sách hồi quy mà không cần huấn luyện mạng nơ-ron phần thưởng độc lập.",
            "prerequisite_slugs": ["rlhf-ppo-objective"],
            "derivative_slugs": [],
            "formulas": [
                {
                    "name": "DPO Implicit Reward Loss",
                    "latex": (
                        r"\mathcal{L}_{\text{DPO}}(\pi_\theta; \pi_{\text{ref}}) = "
                        r"-\mathbb{E}_{(x, y_w, y_l)} \left[ \log \sigma \left( "
                        r"\beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - "
                        r"\beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)} \right) \right]"
                    ),
                }
            ],
            "benchmarks": [],
        },
        "markdown_content": r"""# DPO Implicit Reward Loss Function

Hàm tổn thất dạng đóng cho phép tối ưu hóa trực tiếp mô hình ngôn ngữ dựa trên các cặp dữ liệu so sánh sở thích con người $(y_w, y_l)$.

## 1. Công thức Giải tích

$$\mathcal{L}_{\text{DPO}}(\pi_\theta; \pi_{\text{ref}}) = -\mathbb{E}_{(x, y_w, y_l)} \left[ \log \sigma \left( \beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - \beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)} \right) \right]$$

## 2. Cơ chế Tự động Điều hòa Trọng số Gradient

Đạo hàm của hàm tổn thất DPO đối với vector tham số $\theta$ mang một tính chất toán học trực quan rất đẹp:

$$\nabla_\theta \mathcal{L}_{\text{DPO}} = -\beta \, \sigma\left(\hat{r}_\theta(x, y_l) - \hat{r}_\theta(x, y_w)\right) \left[ \nabla_\theta \log \pi_\theta(y_w|x) - \nabla_\theta \log \pi_\theta(y_l|x) \right]$$

Hệ số co giãn $\sigma(\hat{r}_\theta(x, y_l) - \hat{r}_\theta(x, y_w))$ tự động gán trọng số gradient cao cho các cặp dữ liệu mà mô hình hiện tại đang dự đoán sai (tức là khi điểm số của phản hồi tồi $y_l$ cao hơn phản hồi tốt $y_w$), và tự động giảm thiểu ảnh hưởng của các mẫu mà mô hình đã nắm bắt vững chắc.
""",
    },
    {
        "slug": "bert",
        "title": "BERT: Bidirectional Transformers",
        "page_type": "paper",
        "wikilinks": ["transformer", "attention-is-all-you-need"],
        "yaml_metadata": {
            "authors": ["Jacob Devlin", "Ming-Wei Chang", "Kenton Lee", "Kristina Toutanova"],
            "year": 2018,
            "summary": (
                "Mô hình tiền huấn luyện ngôn ngữ hai chiều sâu sắc dựa trên Transformer Encoder, "
                "khai mở kỷ nguyên chuyển giao học tập (Transfer Learning) trong xử lý ngôn ngữ tự nhiên."
            ).strip(),
            "prerequisite_slugs": ["transformer"],
            "derivative_slugs": ["retrieval-augmented-generation"],
            "formulas": [],
            "benchmarks": [
                {
                    "dataset": "GLUE",
                    "metric": "Average Score",
                    "value": 80.5,
                    "unit": "Score",
                }
            ],
        },
        "markdown_content": r"""# BERT (Bidirectional Encoder Representations from Transformers)

Được công bố bởi Devlin và cộng sự tại Google AI (2018), BERT đã đánh dấu bước chuyển mình mang tính quyết định của toàn ngành NLP sang mô thức "Tiền huấn luyện và Tinh chỉnh" (Pre-train and Fine-tune).

## 1. Giới hạn Một chiều của Mô hình Ngôn ngữ Truyền thống

Trước BERT, các mô hình ngôn ngữ tự hồi quy chuẩn như OpenAI GPT-1 sử dụng mặt nạ nhân quả từ trái sang phải để dự đoán token tiếp theo: $P(w_t \mid w_1, \ldots, w_{t-1})$.
Mô thức này không cho phép token tại vị trí $t$ nhìn thấy ngữ cảnh tương lai $w_{t+1}, \ldots, w_n$. Điều này gây tổn thất nặng nề cho các tác vụ hiểu ngôn ngữ ở cấp độ câu hoặc phân loại thực thể, nơi mà ý nghĩa của một từ phụ thuộc chặt chẽ vào cả hai phía trước và sau nó.

## 2. Hai Mục tiêu Tiền huấn luyện Đột phá

BERT áp dụng kiến trúc Transformer Encoder thuần túy với hai cơ chế học tự giám sát:
1. **Mô hình Ngôn ngữ có Mặt nạ (Masked Language Model - MLM):** Ngẫu nhiên che khuất 15% số token trong câu bằng ký hiệu đặc biệt `[MASK]`, và buộc mô hình phải tái tạo lại các từ gốc dựa trên toàn bộ ngữ cảnh hai chiều xung quanh:

$$\mathcal{L}_{\text{MLM}}(\theta) = -\sum_{i \in \mathcal{M}} \log P_\theta(x_i \mid \mathbf{\tilde{x}})$$

2. **Dự đoán Câu Kế tiếp (Next Sentence Prediction - NSP):** Giúp mô hình nắm bắt mối quan hệ logic xuyên suốt giữa hai phân đoạn câu liên tiếp.

## 3. Di sản và Tầm ảnh hưởng

Biểu diễn vector dày đặc do BERT sinh ra đã trở thành chuẩn mực cốt lõi cho các hệ thống tìm kiếm thông tin hiện đại, công cụ xếp hạng tài liệu và bộ truy xuất Dense Retrieval trong các kiến trúc RAG ngày nay.
""",
    },
    {
        "slug": "llama",
        "title": "LLaMA Foundation Models",
        "page_type": "paper",
        "wikilinks": ["transformer", "lora", "direct-preference-optimization"],
        "yaml_metadata": {
            "authors": ["Hugo Touvron", "Thibaut Lavril", "Gautier Izacard"],
            "year": 2023,
            "summary": (
                "Dòng mô hình ngôn ngữ nền tảng mã nguồn mở hiệu năng cao, chứng minh rằng mô hình "
                "kích thước vừa phải được huấn luyện trên khối lượng token khổng lồ có thể vượt trội "
                "các mô hình siêu tham số."
            ).strip(),
            "prerequisite_slugs": ["transformer", "lora"],
            "derivative_slugs": ["direct-preference-optimization"],
            "formulas": [],
            "benchmarks": [
                {
                    "dataset": "MMLU",
                    "metric": "Accuracy",
                    "value": 63.4,
                    "unit": "%",
                }
            ],
        },
        "markdown_content": r"""# LLaMA Foundation Models (Meta AI)

Công trình LLaMA của Touvron và cộng sự (Meta AI, 2023) đã châm ngòi cho làn sóng bùng nổ của các mô hình ngôn ngữ mã nguồn mở bằng việc thay đổi triết lý tối ưu hóa định luật mở rộng quy mô (Scaling Laws).

## 1. Triết lý Tối ưu hóa Ngân sách Suy luận (Inference-Optimal Scaling)

Theo định luật Chinchilla của Hoffmann et al. (2022), đối với một ngân sách tính toán huấn luyện nhất định, số lượng tham số và số lượng token huấn luyện cần được mở rộng theo tỷ lệ đồng đều. Tuy nhiên, Touvron và cộng sự đã chỉ ra rằng trong triển khai thực tế, chi phí quan trọng nhất là chi phí suy luận (Inference Budget).
Một mô hình nhỏ hơn (ví dụ 7B hoặc 13B tham số) được huấn luyện trên lượng token vượt chuẩn (hơn 1.4 nghìn tỷ token) sẽ cho hiệu năng vượt trội so với các mô hình 70B tham số bị thiếu dữ liệu, trong khi chi phí bộ nhớ VRAM và độ trễ suy luận trên mỗi token được giảm xuống mức tối thiểu.

## 2. Bộ Ba Cải tiến Kiến trúc Chuẩn mực

LLaMA hoàn thiện cấu trúc Transformer Decoder bằng ba cải tiến kỹ thuật đã trở thành quy chuẩn cho toàn bộ ngành công nghiệp:
1. **Pre-normalization với RMSNorm:** Thay thế LayerNorm truyền thống bằng Root Mean Square Normalization, loại bỏ việc tính toán trung bình mẫu để tăng tốc tính toán và ổn định gradient.
2. **Hàm kích hoạt SwiGLU:** Thay thế ReLU bằng biến thể kích hoạt Swish kết hợp cơ chế cổng (Gated Linear Units).
3. **Mã hóa Vị trí Quay (Rotary Position Embedding - RoPE):** Mã hóa vị trí tương đối thông qua phép quay vector trong không gian phức, giúp bảo toàn tính tương đối và dễ dàng mở rộng chiều dài ngữ cảnh.
""",
    },
    {
        "slug": "quadratic-memory-bottleneck",
        "title": "Độ phức tạp tính toán bậc hai O(N^2) trong Self-Attention",
        "page_type": "research_gap",
        "wikilinks": ["scaled-dot-product-attention", "transformer", "attention-is-all-you-need"],
        "yaml_metadata": {
            "domain": "Efficiency & Long-Context Scalability",
            "bottleneck": (
                "Độ phức tạp tính toán và chi phí bộ nhớ bậc hai O(N^2) của ma trận tích vô hướng "
                "QK^T khi mở rộng chiều dài ngữ cảnh vượt ngưỡng hàng chục nghìn token."
            ).strip(),
            "acknowledged_by": ["Vaswani et al. (2017)", "Touvron et al. (2023)"],
            "potential_solution": (
                "FlashAttention tối ưu hóa phân cấp bộ nhớ phần cứng SRAM, hoặc State Space Models (Mamba) với độ phức tạp tuyến tính O(N)."
            ).strip(),
            "summary": (
                "Rào cản tính toán và bộ nhớ cốt tử khi mở rộng chiều dài ngữ cảnh trong kiến trúc Transformer."
            ).strip(),
            "prerequisite_slugs": ["scaled-dot-product-attention"],
            "derivative_slugs": [],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Điểm nghẽn Độ phức tạp Bậc hai O(N^2) trong Self-Attention

Điểm nghẽn độ phức tạp bậc hai $\mathcal{O}(N^2)$ của cơ chế tự chú ý là bức tường lớn nhất ngăn cản việc mở rộng ngữ cảnh của các Mô hình Ngôn ngữ Lớn lên hàng triệu token.

## 1. Bản chất Toán học và Căn nguyên Vật lý Phần cứng

Khi chuỗi đầu vào có độ dài $N$ token, ma trận tương quan chú ý giữa mọi cặp vị trí có kích thước $N \times N$:

$$S = \frac{QK^T}{\sqrt{d_k}} \in \mathbb{R}^{N \times N}$$

Xét trường hợp ngữ cảnh mở rộng lên $N = 128{,}000$ token:
- Ma trận $S$ cho một đầu chú ý duy nhất chứa $128{,}000 \times 128{,}000 \approx 1.63 \times 10^{10}$ phần tử dấu phẩy động (FP16: 2 bytes/phần tử), đòi hỏi xấp xỉ **32 Gigabytes bộ nhớ VRAM** chỉ để lưu ma trận chú ý thô của một đầu duy nhất.
- Với mô hình có 32 đầu chú ý và 32 tầng, việc lưu trữ ma trận chú ý trung gian này trong quá trình huấn luyện là hoàn toàn bất khả thi đối với bất kỳ hệ thống phần cứng nào hiện có.

Hơn thế nữa, bài toán còn bị chi phối bởi quy luật **Nghẽn băng thông bộ nhớ (Memory-bound Bottleneck):** Tốc độ tính toán của các khối xử lý Tensor Core trên GPU nhanh hơn hàng chục lần so với tốc độ truyền dữ liệu từ bộ nhớ chính (HBM) vào bộ nhớ đệm cực nhanh của chip (SRAM). Việc liên tục đọc/ghi ma trận $N \times N$ khổng lồ này khiến GPU phần lớn thời gian phải "chờ" dữ liệu thay vì tính toán.

## 2. Các Đột phá Công nghệ Đang Tháo gỡ Điểm nghẽn

Ngành khoa học máy tính đã phát triển ba hướng tiếp cận chủ đạo để vượt qua rào cản này:
1. **Tối ưu hóa Phân cấp Bộ nhớ (IO-Aware Attention / FlashAttention):** Đột phá của Tri Dao et al. không thay đổi bản chất toán học của Softmax mà chia nhỏ ma trận thành các khối (tiling) vừa vặn với bộ nhớ SRAM cực nhanh, tính toán Softmax trực tuyến mà không bao giờ phải lưu ma trận $N \times N$ ra HBM.
2. **Kiến trúc Không gian Trạng thái Tuyến tính (State Space Models - SSM):** Các kiến trúc như Mamba và S4 thay thế hoàn toàn cơ chế Attention bằng phương trình trạng thái liên tục có độ phức tạp tính toán và bộ nhớ $\mathcal{O}(N)$ tuyến tính.
3. **Cơ chế Chú ý Phân mảnh và Thưa (Sparse & Sliding Window Attention):** Giới hạn tầm nhìn của từng token trong một cửa sổ cục bộ kết hợp với các token neo toàn cục, giảm chi phí về mức $\mathcal{O}(N \times W)$.
""",
    },
    {
        "slug": "hallucination-in-rag",
        "title": "Xung đột tri thức và hiện tượng ảo giác trong RAG",
        "page_type": "research_gap",
        "wikilinks": ["retrieval-augmented-generation", "graphrag", "ragas"],
        "yaml_metadata": {
            "domain": "Robustness & Trustworthiness",
            "bottleneck": (
                "Mâu thuẫn ngữ nghĩa giữa tri thức tiền huấn luyện trong trọng số tham số "
                "và ngữ cảnh ngoại sinh dẫn tới hiện tượng mô hình sinh thông tin ảo tưởng."
            ).strip(),
            "acknowledged_by": ["Lewis et al. (2020)", "Es et al. (2023)"],
            "potential_solution": (
                "GraphRAG kết hợp kiểm chứng chéo đa chặng và đánh giá độ trung thực tự động với khung RAGAS."
            ).strip(),
            "summary": (
                "Hiện tượng mô hình tạo lập thông tin sai lệch khi đối chiếu giữa tri thức nội sinh và ngoại sinh."
            ).strip(),
            "prerequisite_slugs": ["retrieval-augmented-generation"],
            "derivative_slugs": [],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Xung đột Tri thức và Hiện tượng Ảo giác trong Retrieval-Augmented Generation

Mặc dù kiến trúc RAG được thiết kế để hạn chế ảo giác bằng cách bổ sung tri thức ngoại sinh, trong thực tế hệ thống vẫn thường xuyên gặp phải hiện tượng ảo giác tinh vi do xung đột ngữ nghĩa.

## 1. Căn nguyên Học thuật của Hiện tượng Xung đột Tri thức

Hiện tượng ảo giác trong RAG xuất phát từ ba nguồn gốc căn bản:
- **Xung đột Nội suy - Ngoại suy (Parametric vs Non-parametric Conflict):** Khi tài liệu truy xuất chứa thông tin mâu thuẫn với các dữ kiện mô hình đã học sâu trong quá trình tiền huấn luyện, mô hình thường có xu hướng bỏ qua tài liệu để tin vào "định kiến nội tại" của trọng số tham số.
- **Hiện tượng Mất phương hướng ở giữa văn bản (Lost in the Middle):** Các nghiên cứu thực nghiệm chứng minh rằng mô hình ngôn ngữ lớn chú ý rất tốt vào phần đầu và phần cuối của đoạn ngữ cảnh đưa vào prompt, nhưng độ nhạy giảm sút nghiêm trọng ở phần thân giữa. Các thông tin quan trọng nằm ở giữa các tài liệu truy xuất thường bị bỏ qua hoặc tổng hợp sai lệch.
- **Nhiễu truy xuất (Retrieval Noise Amplification):** Khi bộ truy xuất mang về các đoạn văn bản có vẻ liên quan về mặt từ vựng nhưng sai lệch về mặt bản chất, mô hình dễ bị dẫn dắt và sinh ra các suy diễn sai lệch một cách đầy tự tin.

## 2. Hướng Đi Đột phá của Giới Học thuật

- **Kiểm chứng Cấu trúc Thực thể bằng GraphRAG:** Chuyển đổi văn bản phi cấu trúc thành đồ thị quan hệ để kiểm chứng chéo tính xác thực trước khi tổng hợp câu trả lời.
- **Tự động Đo lường Độ trung thực (RAGAS Faithfulness):** Ứng dụng các quy trình trích xuất mệnh đề (Claim Extraction) và đối chiếu suy luận tự động để đo lường mức độ trung thực của từng câu được sinh ra.
""",
    },
    {
        "slug": "credit-assignment-tool-agents",
        "title": "Phân bổ trách nhiệm lỗi trong Agent tự trị đa chặng",
        "page_type": "research_gap",
        "wikilinks": ["react", "toolformer", "chain-of-thought"],
        "yaml_metadata": {
            "domain": "Agentic Reasoning & Multi-Step Planning",
            "bottleneck": (
                "Sai lệch tích lũy qua chuỗi gọi công cụ liên tiếp mà không có khả năng "
                "tự quay lui (backtracking) để phục hồi trạng thái đúng."
            ).strip(),
            "acknowledged_by": ["Yao et al. (2022)", "Schick et al. (2023)"],
            "potential_solution": (
                "Lập kế hoạch dạng cây (Tree of Thoughts) kết hợp vòng phản biện tự phê bình (Critic Loop)."
            ).strip(),
            "summary": (
                "Thách thức cốt tử khi Agent tự trị thực hiện chuỗi quyết định phức tạp trên môi trường động."
            ).strip(),
            "prerequisite_slugs": ["react"],
            "derivative_slugs": [],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Rào cản Phân bổ Trách nhiệm Lỗi (Credit Assignment) trong Hệ thống Agent Tự trị

Trong các hệ thống Agent tự trị thực thi nhiệm vụ phức tạp, việc phân bổ trách nhiệm và cô lập bước sai sót trong chuỗi hành động đa bước là một trong những thách thức mở nan giải nhất.

## 1. Hiện tượng Sai lệch Tích lũy Dây chuyền (Cascading Error Accumulation)

Xét một nhiệm vụ yêu cầu Agent thực hiện chuỗi $T$ hành động liên tiếp qua môi trường:

$$s_0 \xrightarrow{a_1} s_1 \xrightarrow{a_2} s_2 \ldots \xrightarrow{a_T} s_T$$

Nếu tại bước $t_k$, Agent đưa ra một phán đoán sai hoặc gọi API công cụ với tham số không tối ưu:
- Do bản chất sinh văn bản tự hồi quy (Autoregressive Generation) mang tính đơn điệu xuôi chiều, các bước suy luận sau đó $t_{k+1}, \ldots, t_T$ sẽ xem kết quả sai của bước trước là sự thật hiển nhiên.
- Toàn bộ chuỗi lập luận tiếp theo bị chệch hướng hoàn toàn (Drift), dẫn tới việc Agent bị kẹt trong các vòng lặp vô tận hoặc đưa ra kết luận hoàn toàn sai lệch mà bản thân Agent không thể nhận biết.

## 2. Thiếu hụt Cơ chế Tự quay lui (Backtracking Bottleneck)

Khác với các thuật toán tìm kiếm cổ điển trong khoa học máy tính (như A* hay Minimax), các LLM Agent thông thường không có khả năng tự hoàn tác (undo/rollback) trạng thái thế giới thực khi phát hiện hành động đã thực hiện không đem lại hiệu quả.

## 3. Các Phương thức Giải quyết Tiềm năng

- **Lập kế hoạch Dạng cây (Tree of Thoughts & MCTS):** Khám phá đồng thời nhiều nhánh hành động tiềm năng và đánh giá giá trị trạng thái trước khi quyết định thực thi.
- **Vòng phản hồi Tự phê bình (Self-Refine & Critic Loops):** Tách biệt Agent thực thi và Agent giám sát phản biện để liên tục kiểm tra tính logic của từng bước chuyển trạng thái.
""",
    },
]
