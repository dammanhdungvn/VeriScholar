<div align="center">

# VeriScholar

**Nền Tảng Mã Nguồn Mở Hỗ Trợ Nghiên Cứu Khoa Học, Đồ Thị Tri Thức & Đồng Soạn Thảo LaTeX**  
*Kiến trúc Agentic RAG 2 Pha với Trích Dẫn Tọa Độ 2D BBox, GraphRAG 4 Thực Thể và Biên Dịch LaTeX Tự Phục Hồi*

**[🇬🇧 English](README.md)** • **🇻🇳 Tiếng Việt**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async%20%2B%20SSE-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL 18 + pgvector](https://img.shields.io/badge/PostgreSQL-18%20%2B%20pgvector-336791.svg?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Redis 7](https://img.shields.io/badge/Redis-7-DC382D.svg?logo=redis&logoColor=white)](https://redis.io)
[![React 19](https://img.shields.io/badge/React-19%20%2B%20TypeScript-61DAFB.svg?logo=react&logoColor=black)](https://react.dev)
[![Docker Compose](https://img.shields.io/badge/Docker-Multi--Mode-2496ED.svg?logo=docker&logoColor=white)](docker-compose.yml)
[![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg?logo=ruff&logoColor=white)](https://github.com/astral-sh/ruff)

[Demo Sản Phẩm](#-demo-sản-phẩm) •
[Không Gian Làm Việc](#-các-không-gian-nghiên-cứu-hợp-nhất) •
[Kiến Trúc](#-kiến-trúc-hệ-thống) •
[Chạy Nhanh](#-hướng-dẫn-chạy-nhanh) •
[Cấu Hình](#-cấu-hình-môi-trường) •
[4 Cổng Kiểm Định](#-4-cổng-xác-minh-chất-lượng) •
[Tài Liệu](#-tài-liệu-kỹ-thuật) •
[Đóng Góp](CONTRIBUTING.md)

</div>

---

## Tổng Quan

**VeriScholar** là nền tảng trợ lý nghiên cứu khoa học mã nguồn mở dành cho học giả, nghiên cứu sinh, sinh viên và kỹ sư AI. Thay vì các chatbot phổ thông dễ ảo giác trích dẫn hoặc làm vỡ cấu trúc bài báo PDF 2 cột, VeriScholar hợp nhất toàn bộ quy trình **khám phá tài liệu, đọc sâu đối soát, xây dựng Knowledge Graph liên bài báo, ghi chú học thuật và soạn thảo LaTeX tự động** trên một kho tri thức duy nhất có thể kiểm chứng.

Mọi luận điểm, dẫn xuất công thức toán học và bảng so sánh thực nghiệm do AI tổng hợp đều gắn trực tiếp với **tọa độ khung viền 2D (`[Cite:...]`)** trên trang PDF gốc, kèm luồng suy luận thời gian thực (Reasoning Trace) và giám sát Langfuse.

### Các Vấn Đề Cốt Lõi Được Giải Quyết
- **Mất cấu trúc bố cục PDF 2 cột:** Các bộ tách văn bản thông thường làm hỏng cột đọc, bảng biểu và công thức toán học. VeriScholar bảo toàn thứ tự đọc 2 cột cùng tọa độ hộp viền 2D chuẩn hóa cho từng đoạn tri thức.
- **Ảo giác trích dẫn học thuật:** LLM phổ thông thường tự bịa nguồn hoặc nhầm lẫn chỉ số thí nghiệm. VeriScholar áp dụng truy xuất lai Hybrid RAG (`pgvector` HNSW 1536 chiều + PostgreSQL `tsvector` BM25 + RRF) đi qua cổng kiểm định CRAG trước khi sinh câu trả lời gắn tọa độ gốc.
- **Phân mảnh quy trình nghiên cứu:** Tìm bài, đọc PDF, tổng hợp liên hệ giữa hàng chục công trình và viết bản thảo LaTeX thường rời rạc trên nhiều công cụ. VeriScholar đồng bộ toàn bộ trên một cơ sở dữ liệu PostgreSQL + `pgvector` chuẩn ACID.
- **Lỗi biên dịch LaTeX liên hoàn:** Mã LaTeX do AI sinh thường thiếu gói hoặc lệch cú pháp. `LatexCoauthorAgent` vận hành theo vòng lặp ReAct cùng trình biên dịch `CLSILatexCompiler` / E2B MicroVM để tự đọc log lỗi, tự vá nhiều vòng và trình bày Diff Review cho tác giả duyệt.

---

## 🎬 Demo Sản Phẩm

> **Chạy thử toàn bộ hệ thống cục bộ chỉ bằng 1 lệnh (không cần API key):**
> ```bash
> git clone https://github.com/dammanhdungvn/VeriScholar.git && cd VeriScholar
> docker compose up --build
> ```
> Mở trình duyệt tại **http://localhost:5173** và đăng nhập bằng tài khoản demo đã được seed sẵn:  
> **Email:** `dev@verischolar.edu.vn` • **Mật khẩu:** `ScholarDev@123456`  
> *(Tự động khởi tạo 12 bài báo kinh điển, đồ thị tri thức 4 thực thể sẵn sàng trên `/graph`, hỗ trợ biên dịch LaTeX tiếng Anh & tiếng Việt offline không cần E2B, và chạy chế độ `mock` không tốn phí API — điền khóa OpenAI/Azure vào `.env` hoặc mục BYOK trên web bất cứ lúc nào để chuyển sang suy luận thực.)*

### Trải Nghiệm Giao Diện Thực Tế Theo Quy Trình Nghiên Cứu

#### Đọc Sâu & Kiểm Chứng Tọa Độ 2D BBox (`/reading`)
![Đọc Sâu kèm Kiểm Chứng Tọa Độ 2D BBox](docs/assets/deep-reading.png)
*Trình đọc PDF 2 khung kèm vùng đánh dấu tọa độ 2D trực tiếp trên trang gốc, trợ lý Socratic giải phẫu 5 tầng, pill trích dẫn tương tác, gợi ý câu hỏi nối tiếp và bộ chọn mô hình `GPT-6 Luna`.*

| Bảng Điều Khiển Nghiên Cứu (Dashboard) | Khám Phá Bài Báo Đa Nguồn (`/search`) |
| :---: | :---: |
| ![Workspace Dashboard](docs/assets/dashboard.png) | ![Paper Discovery](docs/assets/paper-discovery.png) |
| *Không gian khởi chạy tối giản với chế độ Paper Search / Research tức thì và gợi ý chủ đề nhanh.* | *Tìm kiếm song song arXiv, Semantic Scholar, CrossRef và Exa kèm bộ lọc Open Access & Peer-Reviewed.* |

| Đồ Thị Tri Thức 4 Thực Thể (`/graph`) | Không Gian Ghi Chú & Học Tập (`/notes`) |
| :---: | :---: |
| ![Knowledge Graph](docs/assets/knowledge-graph.png) | ![Study Studio](docs/assets/study-notes.png) |
| *Bản đồ tri thức 7 lĩnh vực liên kết `Paper`, `Method`, `Dataset`, `MetricResult` qua 62 cụm Louvain cùng `GraphAgent`.* | *Tổng hợp highlight xuyên bài báo, bài học 80/20, ma trận so sánh phương pháp và bộ câu hỏi phản biện.* |

| Thư Viện Học Thuật & Phân Cấp Thư Mục (`/library`) | Không Gian Soạn Thảo LaTeX Tự Trị (`/writing`) |
| :---: | :---: |
| ![My Library](docs/assets/my-library.png) | ![Writing Studio](docs/assets/writing-studio.png) |
| *Hơn 100 bài báo arXiv phân loại theo thư mục lĩnh vực, lưu trữ CAS SHA-256 chống trùng lặp và mở nhanh sang Graph Hub.* | *Môi trường LaTeX 4 khung gồm cây tệp, trình soạn thảo CodeMirror, bản xem trước PDF biên dịch trực tiếp và `AI Academic Co-Author`.* |

| Két Khóa Cá Nhân BYOK | Giám Sát Truy Vết AI Qua Langfuse |
| :---: | :---: |
| ![BYOK Settings](docs/assets/byok-settings.png) | ![Langfuse Tracing](docs/assets/langfuse-tracing.png) |
| *Lưu trữ khóa API cá nhân được mã hóa để học giả chủ động kết nối OpenAI hoặc Azure AI Foundry an toàn.* | *Theo dõi chi tiết token, cache và cây thực thi đa bước của từng trợ lý AI trên Langfuse.* |

---

## Các Không Gian Nghiên Cứu Hợp Nhất

| Tuyến Đường | Trợ Lý / Động Cơ | Năng Lực Cốt Lõi |
| :--- | :--- | :--- |
| **`/reading`** | `SocraticAssistant` | Bộ đọc PDF đa tab, giải phẫu bài báo 5 tầng (Trực giác → Toán học → Kiến trúc → Thực nghiệm → Giới hạn), Hybrid RAG + CRAG và khung chiếu tọa độ 2D `[Cite:...]`. |
| **`/graph`** | `GraphAgent` | Đồ thị tri thức 4 thực thể (`Paper`, `Method`, `Dataset`, `MetricResult`) lưu thuần trên PostgreSQL + `pgvector`, tóm tắt cụm Louvain, Ego-Graph Spotlight và `PaperDeltaDrawer`. |
| **`/notes`** | Study & Synthesis Studio | Ghi chú nghiên cứu có cấu trúc, bài học tổng hợp tương tác và hợp nhất tri thức xuyên phiên đọc. |
| **`/writing`** | `LatexCoauthorAgent` | Môi trường soạn thảo ReAct với `CLSILatexCompiler` (hỗ trợ `pdflatex` & `xelatex` offline) hoặc E2B MicroVM sandbox, tự động đọc log vá lỗi biên dịch, dọn BibTeX và duyệt Diff 1 chạm. |
| **`/library` & `/search`** | Discovery & CAS Shelf | Tìm kiếm bài báo đa nguồn đồng thời (arXiv, Semantic Scholar, CrossRef, Exa), chống trùng lặp PDF theo mã băm SHA-256 và lọc ngữ cảnh theo thư mục. |

---

## Kiến Trúc Hệ Thống

### 1. Kiến Trúc Agentic RAG Hai Pha (Tham Khảo Từ Slide Kiến Trúc)

VeriScholar hợp nhất **Advanced Hybrid RAG**, **GraphRAG 4 thực thể**, **vòng lặp suy luận ReAct trên LangGraph** và **cổng kiểm định CRAG** trên cùng một kho tri thức duy nhất:

```mermaid
flowchart TB
    subgraph INDEXING ["Pha 1 — Indexing Pipeline"]
        PDF["Bài Báo PDF Khoa Học"] --> Layout["Phân Tách Bố Cục 2 Cột và Trích Xuất Tọa Độ 2D BBox"]
        Layout --> Chunks["Phân Đoạn Tri Thức Kèm Tọa Độ Chuẩn Hóa"]
        Chunks --> Store[("Kho Tri Thức Hợp Nhất: PostgreSQL 18 + pgvector HNSW 1536d + tsvector BM25 + Đồ Thị 4 Thực Thể + Tóm Tắt Louvain")]
    end

    subgraph QUERY ["Pha 2 — Agentic RAG Query Pipeline"]
        User["Câu Hỏi Học Giả"] --> Thought["ReAct Thought: Lập Kế Hoạch và Định Tuyến"]
        Thought --> Action["ReAct Action: Gọi Công Cụ Chuyên Biệt"]
        Action --> HybridRAG["Advanced Hybrid RAG: Dense + BM25 + RRF + Reranker"]
        Action --> GraphRAG["GraphRAG: Duyệt Thực Thể Local, Global và Hybrid"]
        Action --> ExecTools["Tìm Kiếm Ngoài arXiv và Sandbox Biên Dịch LaTeX"]
        HybridRAG --> Obs["Observation: Bằng Chứng và Phản Hồi Công Cụ"]
        GraphRAG --> Obs
        ExecTools --> Obs
        Store --> HybridRAG
        Store --> GraphRAG
        Obs --> CRAG{"Cổng Kiểm Định CRAG"}
        CRAG -->|Thiếu Ngữ Cảnh Hoặc Lỗi Biên Dịch| Thought
        CRAG -->|Đủ Bằng Chứng Xác Thực| Synth["Tổng Hợp Qua OpenAI Responses API"]
        Synth --> Answer["Câu Trả Lời Gắn Tọa Độ 2D BBox và SSE Reasoning Trace"]
    end
```

### 2. Ngăn Xếp Công Nghệ 4 Tầng Chuẩn Hexagonal

VeriScholar tuân thủ nghiêm ngặt **Kiến trúc Lục giác (Hexagonal / Ports & Adapters)**: lõi nghiệp vụ tại `packages/core` chỉ phụ thuộc Python Standard Library và `pydantic`, hoàn toàn cô lập khỏi Web Framework, ORM và I/O.

```mermaid
flowchart LR
    subgraph L1 ["Tầng 1: Presentation và Streaming"]
        React["React 19"]
        TS["TypeScript"]
        SSE["Giao Thức SSE Streaming"]
    end

    subgraph L2 ["Tầng 2: Application và Agent Runtime"]
        Py["Python 3.12"]
        FastAPI["FastAPI Async Gateway"]
        LangGraph["LangGraph ReAct Orchestrator"]
        GPT6["OpenAI GPT-6 Flagship Models"]
    end

    subgraph L3 ["Tầng 3: Kho Dữ Liệu và Bộ Đệm Hợp Nhất"]
        PG[("PostgreSQL 18 ACID")]
        PGV[("pgvector HNSW 1536d")]
        Redis[("Redis 7 Cache và Phiên")]
    end

    subgraph L4 ["Tầng 4: Hạ Tầng và LLMOps"]
        E2B["CLSI TeXLive và E2B Sandbox"]
        Langfuse["Giám Sát Langfuse"]
        Docker["Docker Đa Chế Độ và Nginx"]
    end

    L1 --> L2
    L2 --> L3
    L2 --> L4
```

*4 mô hình chính thức qua OpenAI Responses API: `gpt-6-luna` (mặc định), `gpt-6.1-terra`, `gpt-6.1-sol` và `gpt-6-astra`.*

Xem chi tiết hợp đồng phân tầng và kiểm thử biên kiến trúc tại [Hướng Dẫn Kiến Trúc](docs/ARCHITECTURE.md) và [Sơ Đồ CSDL (ERD)](docs/DATABASE_ERD.md).

---

## Hướng Dẫn Chạy Nhanh

Chọn 1 trong 3 cách chạy phù hợp nhất với máy của bạn:

### Cách 1: Chạy 1 Lệnh Bằng Docker (Khuyến Nghị Để Dùng Thử Ngay)

Không cần cài Python, Node.js, TeXLive hay tạo `.env` thủ công trên máy:

```bash
git clone https://github.com/dammanhdungvn/VeriScholar.git
cd VeriScholar
docker compose up --build
```

- **Giao diện Web:** http://localhost:5173
- **Tài liệu OpenAPI:** http://localhost:8000/docs
- **Tài khoản demo seed sẵn:** `dev@verischolar.edu.vn` / `ScholarDev@123456`
- **Hỗ trợ biên dịch LaTeX offline:** Mặc định bật TeXLive + XeTeX (`INSTALL_TEXLIVE=true`) để biên dịch mượt cả bản thảo tiếng Anh lẫn tiếng Việt ngay trong `/writing`. Nếu bạn dùng E2B Cloud và muốn build image gọn nhẹ hơn, chạy `INSTALL_TEXLIVE=false docker compose up --build`.
- **Chuyển sang AI thật:** Chép `.env.example` thành `.env`, đặt `LLM_PROVIDER=openai` (hoặc `azure`) kèm khóa API rồi khởi động lại `docker compose up -d` — hoặc nhập trực tiếp khóa tại mục **BYOK Settings** trên giao diện web.

### Cách 2: Chạy Ảnh Docker Dựng Sẵn Từ GHCR (Nhanh Nhất — Không Cần Build)

Tải thẳng container image đã đóng gói sẵn trên GitHub Container Registry:

```bash
docker compose -f docker-compose.prebuilt.yml up
# hoặc: make docker-prebuilt
```

### Cách 3: Dành Cho Lập Trình Viên Phát Triển Tiếp

#### A. Docker Dev Hot-Reload (Không Cần Cài Python/Node Trên Máy Host)
Mount trực tiếp mã nguồn `./apps/api/src`, `./packages/core/src` và `./apps/web` với `uvicorn --reload` và Vite HMR:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
# hoặc: make docker-dev
```

#### B. Phát Triển Native Trên Máy Cục Bộ (`uv` + `pnpm`)
**Yêu cầu:** Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, [pnpm](https://pnpm.io/), Docker (chạy PostgreSQL + Redis).

```bash
git clone https://github.com/dammanhdungvn/VeriScholar.git
cd VeriScholar
cp .env.example .env

make infra-up    # Khởi chạy PostgreSQL 18 (pgvector) + Redis 7
make setup       # Cài phụ thuộc Python (uv) & Web (pnpm) và khởi tạo CSDL
make seed        # Nạp 12 bài báo mẫu, Knowledge Graph & tài khoản demo
make dev         # Khởi chạy FastAPI (:8000) và Vite (:5173)
```

---

## Cấu Hình Môi Trường

Chép `.env.example` thành `.env` để tùy biến nhà cung cấp AI và dịch vụ tích hợp (Docker Compose tự động nạp `.env` nếu có, đồng thời tự ghi đè `DATABASE_URL` và `REDIS_URL` nội bộ mạng container):

| Biến Môi Trường | Mặc Định | Mô Tả |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `mock` | `mock` (demo không tốn phí), `openai`, `azure`, `gemini`, hoặc `ollama`. |
| `OPENAI_API_KEY` | *(trống)* | Khóa API OpenAI cho Responses API và embedding 1536 chiều. |
| `OPENAI_MODEL` | `gpt-6-luna` | Mô hình mặc định (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`). |
| `AZURE_OPENAI_API_KEY` | *(trống)* | Khóa Azure AI Foundry / Azure OpenAI tùy chọn (`LLM_PROVIDER=azure`). |
| `EXA_API_KEY` | *(trống)* | Tích hợp tìm kiếm ngữ nghĩa Exa song song với arXiv & Semantic Scholar. |
| `E2B_API_KEY` | *(trống)* | Sandbox đám mây E2B MicroVM cho biên dịch LaTeX (tự dự phòng bằng TeXLive nội bộ). |
| `LANGFUSE_ENABLED` | `false` | Đặt `true` kèm `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` để bật giám sát Langfuse. |
| `AUTO_SEED_DEV_DATA` | `true` | Tự động seed bài báo mẫu & Knowledge Graph khi khởi chạy Docker với CSDL trống. |
| `INSTALL_TEXLIVE` | `true` *(compose)* | Bật/tắt cài đặt TeXLive + XeTeX bên trong Docker image API. |

---

## Cấu Trúc Dự Án

```text
VeriScholar/
├── packages/core/             # Lõi miền nghiệp vụ Hexagonal thuần khiết (models, ports, RRF)
├── apps/
│   ├── api/                   # Backend FastAPI REST/SSE, LangGraph agents, SQLAlchemy 2.0, evals
│   └── web/                   # Frontend React 19 + TypeScript + Vite + Tailwind + PDF.js + Cytoscape
├── deploy/                    # Dockerfile.api, Dockerfile.web, entrypoint.sh, cấu hình Nginx SSE
├── infra/postgres/            # Kịch bản khởi tạo tiện ích mở rộng pgvector cho PostgreSQL
├── data/papers/               # Dữ liệu bài báo khoa học mẫu phục vụ seeding
├── docs/                      # Tài liệu sống (ARCHITECTURE, DATABASE_ERD, PRODUCT_NORTH_STAR, assets)
├── scripts/                   # Kịch bản cài đặt, seed dữ liệu, kiểm định và triển khai
├── docker-compose.yml         # Chế độ mặc định 1 lệnh chạy trọn bộ
├── docker-compose.dev.yml     # Chế độ Docker Dev Hot-Reload
├── docker-compose.infra.yml   # Chế độ chỉ chạy Postgres + Redis cho dev native
└── docker-compose.prebuilt.yml # Chế độ kéo ảnh dựng sẵn từ GHCR
```

---

## 4 Cổng Xác Minh Chất Lượng

Mọi thay đổi trước khi mở Pull Request đều phải vượt qua đủ 4 cổng kiểm định với mã thoát 0 (`make verify`):

```bash
# Cổng 1: Kiểm tra cú pháp & định dạng Python (Ruff)
uv run ruff check . && uv run ruff format --check .

# Cổng 2: Kiểm thử Backend, Biên kiến trúc Hexagonal & Chuẩn OSS (Pytest)
uv run pytest

# Cổng 3: Kiểm thử giao diện Frontend (Vitest)
npm --prefix apps/web run test -- --run

# Cổng 4: Kiểm tra kiểu TypeScript & Build Production (Vite)
npm --prefix apps/web run build
```

---

## Tài Liệu Kỹ Thuật

- **[Cổng Tài Liệu](docs/README.md)** — Chỉ mục trung tâm các tài liệu kỹ thuật đang duy trì
- **[Hướng Dẫn Kiến Trúc](docs/ARCHITECTURE.md)** — Kiến trúc Agentic RAG 2 pha, biên Hexagonal và luồng SSE
- **[Sơ Đồ CSDL (ERD)](docs/DATABASE_ERD.md)** — Lược đồ bảng PostgreSQL 18 + `pgvector`
- **[Kim Chỉ Nam Sản Phẩm](docs/PRODUCT_NORTH_STAR.md)** — Triết lý trợ lý AI, mô hình chuẩn và luồng trải nghiệm
- **[Hướng Dẫn API](apps/api/README.md)** & **[Hướng Dẫn Web](apps/web/README.md)** — Tài liệu phát triển theo gói
- **[Lịch Sử Phiên Bản](CHANGELOG.md)** — Các cột mốc phát triển dự án

---

## Đóng Góp & Giấy Phép

Mọi đóng góp từ cộng đồng đều được hoan nghênh! Vui lòng tham khảo:
1. [Hướng Dẫn Đóng Góp](CONTRIBUTING.md) — Quy trình cài đặt, Docker dev, đặt tên nhánh và Conventional Commits
2. [Quy Tắc Ứng Xử](CODE_OF_CONDUCT.md)
3. [Chính Sách Bảo Mật](SECURITY.md)

Dự án được phát hành theo giấy phép **[MIT License](LICENSE)**.
