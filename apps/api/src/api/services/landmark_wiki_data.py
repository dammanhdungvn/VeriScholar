"""Compiled Academic Wiki Pages & Research Gaps data definitions (Spec 05)."""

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
                "Đặt nền móng cho kiến trúc Transformer dựa trên cơ chế Attention. "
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

Bài báo kinh điển giới thiệu kiến trúc [[transformer]], một mô hình biến đổi chuỗi dựa hoàn toàn trên cơ chế self-attention, loại bỏ hoàn toàn các cấu trúc hồi quy (RNN/LSTM) và tích chập (CNN).

## 1. Đóng góp cốt lõi
- Đề xuất cơ chế [[scaled-dot-product-attention]] với công thức chuẩn hóa phân tán:

$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V$$

- Thiết kế [[multi-head-attention]] cho phép mô hình đồng thời khai thác thông tin từ các không gian biểu diễn khác nhau.
- Giảm thiểu độ trễ tính toán song song so với mạng nơ-ron hồi quy truyền thống.

## 2. Liên kết học thuật
- Phát triển nền tảng cho [[bert]], [[gpt-3]] và [[llama]].
- Cơ sở cho các kỹ thuật tinh chỉnh tham số hiệu quả như [[lora]].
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
                "Mô hình học sâu dạng Encoder-Decoder dựa hoàn toàn trên self- attention. "
            ).strip(),
            "category": "Neural Architecture",
            "prerequisite_slugs": ["attention-is-all-you-need"],
            "derivative_slugs": ["bert", "gpt-3", "llama"],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Kiến trúc Transformer

Transformer là kiến trúc học sâu dạng bộ mã hóa - giải mã (Encoder-Decoder) dựa hoàn toàn trên [[attention-is-all-you-need|cơ chế tự chú ý]], thiết lập nền móng cho toàn bộ kỷ nguyên Mô hình Ngôn ngữ Lớn (LLM).

## 1. Cấu trúc khối (Block Architecture)
Mỗi khối gồm 2 tầng con chính:
1. **[[multi-head-attention]]**: Nắm bắt tương quan ngữ nghĩa toàn cục giữa mọi cặp vị trí.
2. **Feed-Forward Network (FFN)**: Biến đổi phi tuyến độc lập tại từng vị trí:

$$\text{FFN}(x) = \max(0, xW_1 + b_1)W_2 + b_2$$

Đi kèm kết nối tắt (Residual Connection) và Chuẩn hóa tầng (Layer Normalization).

## 2. Các biến thể tiếp nối
- [[bert]]: Bộ mã hóa hai chiều (Bidirectional Encoder).
- [[gpt-3]]: Mô hình tự hồi quy chỉ giải mã (Decoder-only Autoregressive).
- [[llama]]: Kiến trúc mã nguồn mở chuẩn mực với RMSNorm và RoPE.
""",
    },
    {
        "slug": "scaled-dot-product-attention",
        "title": "Scaled Dot-Product Attention",
        "page_type": "formula",
        "wikilinks": ["transformer", "multi-head-attention", "quadratic-memory-bottleneck"],
        "yaml_metadata": {
            "summary": (
                "Cơ chế chú ý tính tích vô hướng thu phóng theo căn bậc hai của d_k. "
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

Cơ chế tính toán trọng số tương quan giữa vector Query ($Q$) và Key ($K$), sau đó dùng phân phối xác suất Softmax để lấy trung bình có trọng số của các vector Value ($V$).

## 1. Công thức toán học

$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V$$

Trong đó thừa số $\frac{1}{\sqrt{d_k}}$ đóng vai trò rất quan trọng: khi $d_k$ lớn, tích vô hướng $QK^T$ có giá trị tuyệt đối lớn, đẩy hàm softmax vào vùng gradient tiệm cận 0. Việc chia cho $\sqrt{d_k}$ ổn định quá trình lan truyền ngược.

## 2. Điểm nghẽn lý thuyết
- Xem phân tích chi tiết tại: [[quadratic-memory-bottleneck]].
""",
    },
    {
        "slug": "bahdanau-additive-attention",
        "title": "Bahdanau Additive Attention",
        "page_type": "formula",
        "wikilinks": ["attention-is-all-you-need", "scaled-dot-product-attention"],
        "yaml_metadata": {
            "summary": "Cơ chế chú ý cộng tính (Additive Attention) trong mô hình Seq2Seq.",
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

Cơ chế chú ý cộng tính đầu tiên giải quyết điểm nghẽn biểu diễn vector có độ dài cố định trong mạng Seq2Seq hồi quy.

## 1. Công thức tính điểm tương quan

$$e_{ij} = v_a^T \tanh(W_a s_{i-1} + U_a h_j)$$

$$\alpha_{ij} = \frac{\exp(e_{ij})}{\sum_{k=1}^{T_x} \exp(e_{ik})}$$

$$c_i = \sum_{j=1}^{T_x} \alpha_{ij} h_j$$

## 2. Dẫn xuất tiếp nối
- Đặt nền tảng cho cơ chế [[scaled-dot-product-attention]] trong [[attention-is-all-you-need]].
""",
    },
    {
        "slug": "multi-head-attention",
        "title": "Multi-Head Attention",
        "page_type": "formula",
        "wikilinks": ["scaled-dot-product-attention", "transformer"],
        "yaml_metadata": {
            "summary": "Chiếu song song Q, K, V qua h không gian con độc lập.",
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

Thay vì thực hiện một phép tính attention đơn lẻ với số chiều $d_{\text{model}}$, Multi-Head Attention chiếu $Q, K, V$ qua $h$ không gian con tuyến tính độc lập:

$$\text{MultiHead}(Q, K, V) = \text{Concat}(\text{head}_1, \ldots, \text{head}_h)W^O$$

$$\text{head}_i = \text{Attention}(QW_i^Q, KW_i^K, VW_i^V)$$

Giúp mô hình đồng thời nắm bắt quan hệ cú pháp và ngữ nghĩa ở các vị trí khác nhau trong kiến trúc [[transformer]].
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
                "Kỹ thuật tinh chỉnh tham số hiệu quả (PEFT) bằng phân rã hạng thấp. "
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
        "markdown_content": r"""# LoRA (Low-Rank Adaptation)

Kỹ thuật tinh chỉnh tham số hiệu quả (PEFT) đề xuất bởi Hu et al. (2021) cho [[transformer]].

## 1. Cơ chế biến đổi ma trận
Đóng băng ma trận trọng số gốc $W_0 \in \mathbb{R}^{d \times k}$ và phân rã phần biến thiên cập nhật trọng số $\Delta W$ thành tích hai ma trận có hạng thấp $r$:

$$W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} B \cdot A$$

trong đó $B \in \mathbb{R}^{d \times r}$ khởi tạo bằng 0, $A \in \mathbb{R}^{r \times k}$ khởi tạo phân phối chuẩn Gaussian.

## 2. Lợi ích
- Giảm 10,000 lần số tham số cần huấn luyện trên [[gpt-3]] và [[llama]].
- Không gây thêm bất kỳ độ trễ suy luận nào khi hòa trộn trọng số vào mô hình gốc.
""",
    },
    {
        "slug": "lora-matrix-decomposition",
        "title": "LoRA Low-Rank Matrix Decomposition",
        "page_type": "formula",
        "wikilinks": ["lora", "transformer"],
        "yaml_metadata": {
            "summary": "Phân rã ma trận cập nhật biến thiên thành tích hai ma trận có hạng thấp B va A.",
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

Phép phân rã tham số thích ứng hạng thấp cho các tầng chiếu Attention trong [[transformer]].

## 1. Công thức phân rã ma trận

$$W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} B \cdot A$$

Trong đó:
- $W_0 \in \mathbb{R}^{d \times k}$ là trọng số gốc được đóng băng.
- $B \in \mathbb{R}^{d \times r}$ khởi tạo bằng 0.
- $A \in \mathbb{R}^{r \times k}$ khởi tạo theo phân phối chuẩn Gaussian.
- $r \ll \min(d, k)$ là số chiều hạng thấp ẩn.

## 2. Liên kết học thuật
- Bắt nguồn từ [[scaled-dot-product-attention]] và được trình bày trong [[lora]].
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
                "Mô hình tương tác đan xen giữa suy luận từng bước và gọi công cụ. "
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
        "markdown_content": r"""# ReAct (Reasoning + Acting)

Mô hình tương tác đan xen giữa suy luận từng bước ([[chain-of-thought]]) và hành động tương tác với môi trường bên ngoài ([[toolformer]]).

## 1. Vòng lặp ReAct

$$\text{Thought} \rightarrow \text{Action} \rightarrow \text{Observation} \rightarrow \text{Thought} \ldots$$

- **Thought**: Giúp agent phân tích kế hoạch và xử lý ngoại lệ.
- **Action**: Kích hoạt công cụ truy xuất tri thức, máy tính hoặc API môi trường.
- **Observation**: Dữ liệu hồi đáp thực tế từ môi trường để điều chỉnh lập luận.

## 2. Rào cản mở
- Xem chi tiết tại: [[credit-assignment-tool-agents]].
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
                "Kiến trúc kết hợp giữa truy xuất văn bản ngoại sinh và sinh văn bản. "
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

Khung kiến trúc kết hợp giữa mô hình truy xuất thông tin phi tham số (Dense Vector Index / [[graphrag]]) và mô hình sinh tham số ([[llama]], [[gpt-3]]) để giải quyết vấn đề ảo giác và tri thức lỗi thời.

## 1. Đánh giá chất lượng
Sử dụng khung đánh giá [[ragas]] đo lường độ trung thực (Faithfulness) và mức độ liên quan câu trả lời (Answer Relevance).

## 2. Điểm nghẽn
- Xem chi tiết tại: [[hallucination-in-rag]].
""",
    },
    {
        "slug": "graphrag",
        "title": "Graph RAG",
        "page_type": "method",
        "wikilinks": ["retrieval-augmented-generation", "transformer"],
        "yaml_metadata": {
            "summary": (
                "Phương pháp RAG nâng cao kết hợp đồ thị tri thức với phân cụm Leiden. "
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

Phương pháp tiếp cận RAG nâng cao kết hợp đồ thị tri thức với phân cụm đồ thị (Leiden Community Detection) để trả lời các câu hỏi tóm tắt toàn cục.

## 1. So sánh với RAG truyền thống
- **Vector RAG**: Tìm kiếm điểm tương đồng cục bộ giữa vector truy vấn và văn bản.
- **Graph RAG**: Tổng hợp tri thức xuyên suốt toàn bộ tập tài liệu thông qua đồ thị.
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
                "Kỹ thuật khơi gợi chuỗi suy luận trung gian trước khi đưa ra câu trả lời. "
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

Kỹ thuật khơi gợi chuỗi suy luận logic trung gian trước khi đưa ra câu trả lời cuối cùng trên các mô hình ngôn ngữ lớn như [[gpt-3]] và [[llama]].

Phát triển nền tảng cho các hệ thống Agent tự trị như [[react]].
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
                "Căn chỉnh mô hình ngôn ngữ theo sở thích con người bằng hàm tối ưu đóng. "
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

Phương pháp căn chỉnh mô hình ngôn ngữ theo sở thích con người mà không cần huấn luyện mô hình phần thưởng độc lập (Reward Model) hay lấy mẫu phức tạp như RLHF PPO.

## 1. Hàm mục tiêu tối ưu

$$\mathcal{L}_{\text{DPO}}(\pi_\theta; \pi_{\text{ref}}) = -\mathbb{E}_{(x, y_w, y_l)} \left[ \log \sigma \left( \beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - \beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)} \right) \right]$$
""",
    },
    {
        "slug": "rlhf-ppo-objective",
        "title": "RLHF Proximal Policy Optimization Objective",
        "page_type": "formula",
        "wikilinks": ["direct-preference-optimization"],
        "yaml_metadata": {
            "summary": (
                "Hàm mục tiêu tối ưu hóa chính sách PPO kết hợp phạt phân kỳ KL theo mô hình phần thưởng."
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

Hàm tối ưu hóa căn chỉnh mô hình ngôn ngữ dựa trên học tăng cường với phản hồi con người (RLHF).

## 1. Công thức toán học

$$\max_\theta \mathbb{E}_{(x, y) \sim \mathcal{D}} \left[ r_\psi(x, y) - \beta D_{\text{KL}}(\pi_\theta(y|x) \parallel \pi_{\text{ref}}(y|x)) \right]$$

## 2. Điểm nghẽn thực nghiệm
- Huấn luyện mô hình phần thưởng riêng biệt dễ dẫn tới hiện tượng Reward Hacking và không ổn định khi lấy mẫu trực tuyến.
- Được giải quyết triệt để bởi [[direct-preference-optimization|DPO]].
""",
    },
    {
        "slug": "dpo-implicit-loss",
        "title": "DPO Implicit Reward Loss Function",
        "page_type": "formula",
        "wikilinks": ["direct-preference-optimization", "rlhf-ppo-objective"],
        "yaml_metadata": {
            "summary": "Hàm tổn thất DPO tích hợp trực tiếp mô hình phần thưởng vào chính sách hồi quy.",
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
        "markdown_content": r"""# DPO Implicit Reward Loss

Hàm tổn thất dạng đóng cho phép tối ưu hóa trực tiếp chính sách $\pi_\theta$ dựa trên dữ liệu so sánh cặp $(y_w, y_l)$.

## 1. Công thức giải tích

$$\mathcal{L}_{\text{DPO}}(\pi_\theta; \pi_{\text{ref}}) = -\mathbb{E}_{(x, y_w, y_l)} \left[ \log \sigma \left( \beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - \beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)} \right) \right]$$

## 2. Quan hệ phái sinh
- Dẫn xuất trực tiếp từ mô hình Bradley-Terry và [[rlhf-ppo-objective]].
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
                "Mô hình tiền huấn luyện ngôn ngữ hai chiều sâu dựa trên Transformer Encoder. "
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

Mô hình tiền huấn luyện hai chiều dựa trên [[transformer]] với mục tiêu Masked Language Model (MLM) và Next Sentence Prediction (NSP).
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
                "Bộ sưu tập các mô hình ngôn ngữ nền tảng mã nguồn mở hiệu năng cao. "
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
        "markdown_content": r"""# LLaMA Foundation Models

Dòng mô hình ngôn ngữ nền tảng mã nguồn mở hiệu năng cao huấn luyện hoàn toàn trên dữ liệu công khai, làm nền tảng cho tinh chỉnh với [[lora]] và căn chỉnh với [[direct-preference-optimization]].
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
                "Độ phức tạp tính toán và bộ nhớ O(N^2) của ma trận tích vô hướng "
                "QK^T khi tăng kích thước ngữ cảnh. "
            ).strip(),
            "acknowledged_by": ["Vaswani et al. (2017)", "Touvron et al. (2023)"],
            "potential_solution": (
                "FlashAttention-2 với tối ưu hóa phần cứng SRAM, hoặc State Space Models (Mamba). "
            ).strip(),
            "summary": (
                "Rào cản tính toán cốt tử khi mở rộng chiều dài chuỗi token trong Attention. "
            ).strip(),
            "prerequisite_slugs": ["scaled-dot-product-attention"],
            "derivative_slugs": [],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Điểm nghẽn độ phức tạp bậc hai O(N^2) trong Self-Attention

Cơ chế [[scaled-dot-product-attention]] trong [[transformer]] có độ phức tạp tính toán và bộ nhớ tỷ lệ với bình phương độ dài chuỗi $O(N^2)$, gây cản trở nghiêm trọng khi mở rộng ngữ cảnh văn bản lên hàng triệu token.

## 1. Tài liệu ghi nhận
- [[attention-is-all-you-need]] (Vaswani et al., 2017)
- [[llama]] (Touvron et al., 2023)

## 2. Hướng nghiên cứu tiềm năng
- Cấu trúc không gian trạng thái tuyến tính (State Space Models / Mamba)
- Kỹ thuật tính toán tối ưu hóa bộ nhớ đệm SRAM (FlashAttention-2/3)
- Cơ chế chú ý thưa (Sparse & Sliding Window Attention)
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
                "Mâu thuẫn ngữ nghĩa giữa tri thức tiền huấn luyện trong trọng số "
                "tham số và ngữ cảnh ngoại sinh dẫn tới hiện tượng hallucination. "
            ).strip(),
            "acknowledged_by": ["Lewis et al. (2020)", "Es et al. (2023)"],
            "potential_solution": (
                "GraphRAG kết hợp kiểm chứng đa chặng và chỉ số RAGAS Faithfulness. "
            ).strip(),
            "summary": (
                "Hiện tượng mô hình tạo lập thông tin sai lệch khi đối chiếu tài liệu. "
            ).strip(),
            "prerequisite_slugs": ["retrieval-augmented-generation"],
            "derivative_slugs": [],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Xung đột tri thức và hiện tượng ảo giác trong Retrieval-Augmented Generation

Dù [[retrieval-augmented-generation|RAG]] giúp bổ sung tri thức ngoại sinh, mô hình vẫn thường xuyên gặp hiện tượng ảo giác (hallucination) khi ngữ cảnh truy xuất chứa thông tin mâu thuẫn hoặc không đầy đủ.

## 1. Tài liệu ghi nhận
- Lewis et al. (2020) - [[retrieval-augmented-generation]]
- Es et al. (2023) - [[ragas]]

## 2. Hướng giải quyết
- Ứng dụng [[graphrag]] để kiểm chứng chéo quan hệ thực thể.
- Tự động đánh giá độ trung thực (Faithfulness) với [[ragas]].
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
                "Sai lệch tích lũy qua chuỗi gọi công cụ liên tiếp mà không có khả "
                "năng tự quay lui (backtracking) để phục hồi trạng thái đúng. "
            ).strip(),
            "acknowledged_by": ["Yao et al. (2022)", "Schick et al. (2023)"],
            "potential_solution": (
                "Lập kế hoạch dạng cây (Tree of Thoughts) kết hợp vòng tự đánh giá (Critic Loop). "
            ).strip(),
            "summary": (
                "Thách thức phân bổ lỗi khi Agent thực hiện chuỗi quyết định phức tạp. "
            ).strip(),
            "prerequisite_slugs": ["react"],
            "derivative_slugs": [],
            "formulas": [],
            "benchmarks": [],
        },
        "markdown_content": r"""# Rào cản phân bổ trách nhiệm (Credit Assignment) trong ReAct và Toolformer

Khi Agent thực hiện chuỗi hành động đa bước qua [[react]] hoặc gọi công cụ qua [[toolformer]], một lỗi sai ở bước trung gian sẽ lan truyền dây chuyền sang các bước tiếp theo mà mô hình không thể tự nhận thức và quay lui (backtracking).

## 1. Tài liệu ghi nhận
- Yao et al. (2022) - [[react]]
- Schick et al. (2023) - [[toolformer]]

## 2. Hướng giải quyết
- Tích hợp tìm kiếm cây học thuật (Tree of Thoughts / Monte Carlo Tree Search).
- Cơ chế phản hồi tự phê bình (Self-Refine & Critic Loops).
""",
    },
]
