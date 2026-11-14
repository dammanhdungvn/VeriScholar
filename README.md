<div align="center">

# 🎓 VeriScholar

**Open-Source, Production-Grade Academic Research & Writing Assistant**  
*Powered by Advanced Hybrid RAG with Strict Multimodal Grounding & Zero-Hallucination Guarantees*

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![uv: workspace](https://img.shields.io/badge/uv-workspace-purple.svg?logo=astral&logoColor=white)](https://github.com/astral-sh/uv)
[![FastAPI: 0.115+](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL: 18 + pgvector](https://img.shields.io/badge/PostgreSQL-18%20%2B%20pgvector-336791.svg?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Docker: Compose](https://img.shields.io/badge/Docker-Compose-2496ED.svg?logo=docker&logoColor=white)](https://www.docker.com/)
[![React: 19](https://img.shields.io/badge/React-19-61DAFB.svg?logo=react&logoColor=black)](https://react.dev)
[![TypeScript: 6.0](https://img.shields.io/badge/TypeScript-6.0-3178C6.svg?logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![Vite: 8.2+](https://img.shields.io/badge/Vite-8.2%2B-646CFF.svg?logo=vite&logoColor=white)](https://vitejs.dev)
[![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg?logo=ruff&logoColor=white)](https://github.com/astral-sh/ruff)

[Overview](#-overview) •
[The 4 Core Spaces](#-the-4-core-spaces) •
[Architecture](docs/ARCHITECTURE.md) •
[Monorepo Packages](#-monorepo-packages) •
[Quickstart](#-quickstart) •
[Verification Gates](#-the-4-verification-gates) •
[Documentation](#-documentation--specifications) •
[Contributing](CONTRIBUTING.md) •
[Security](SECURITY.md) •
[License](#-license)

</div>

---

## 📖 Overview

**VeriScholar** is an open-source, production-grade academic intelligence platform engineered for researchers, scientists, and students. Unlike generic conversational AI tools that suffer from subtle hallucinations, vague attributions, and severed document context, VeriScholar enforces **verifiable, citation-grounded synthesis**. Every claim, mathematical derivation, and empirical statistic synthesized by the platform is visually linked to exact coordinates (`BoundingBox`) on the source PDF pages.

### The Core Problem Solved
Traditional academic tools and standard RAG pipelines suffer from major systemic breakdowns:
- **Spatial Blindness & Layout Loss:** Truncating academic PDFs into unstructured text chunks destroys two-column layout flow, tables, figures, and mathematical formulas. VeriScholar treats papers as structured multimodal artifacts with 2D bounding boxes normalized on the document canvas.
- **Hallucinated Literature Citations:** Generic LLMs frequently invent citations or misattribute empirical findings. VeriScholar enforces strict evidence gating: if evidence is absent in the indexed papers, the system explicitly abstains rather than synthesizing unsubstantiated claims.
- **Siloed Cognitive Stages:** Reading papers, mapping cross-citation networks, managing personal literature collections, and authoring LaTeX publications are conventionally fragmented across separate tools. VeriScholar unifies this entire scholarly workflow into 4 synchronized spaces.
- **Broken Agent Compilation Loops:** AI writing assistants frequently produce LaTeX code that fails to compile due to missing packages, mismatched delimiters, or corrupted BibTeX keys. VeriScholar embeds an agentic ReAct sandbox with iterative compiler diagnostics and automated self-healing.

---

## 🌌 The 4 Core Spaces

VeriScholar 2.0 organizes the researcher's cognitive journey into 4 specialized, synchronized spaces:

### 1. Deep Reading (`/reading`)
An immersive dual-pane reading environment that pairs an interactive PDF canvas with a rigorous pedagogical assistant:
- **Socratic Assistant (`SocraticAssistant`):** Conducts 5-layer pedagogical inquiry dissecting papers across (1) Intuitive Analogy, (2) Mathematical Formalism, (3) Architectural Breakdown, (4) Empirical Rigor, and (5) Critical Frontiers & Limitations.
- **Hybrid RAG with Visual PDF Grounding:** Combines dense semantic vector search (`BGE-M3` 1024-dim with HNSW indexing in PostgreSQL via `pgvector`) and sparse lexical search (`tsvector` BM25) fused via Reciprocal Rank Fusion (RRF), followed by deterministic cross-encoder reranking (`FlashRank`).
- **2D Bounding Box Citations (`[Cite:...]`):** In-text citations link to normalized coordinates `[x0, y0, x1, y1, page]` (1-indexed, top-left origin) rendered directly as interactive highlight overlays on the React 19 + PDF.js canvas.

### 2. Knowledge Graph (`/graph`)
A force-directed conceptual universe that visualizes semantic relationships and causal connections across your literature:
- **Interactive Force-Directed Canvas:** High-performance Cytoscape & D3 canvas rendering papers, methods, datasets, and metric nodes with galaxy physics and bounding force simulation preventing node drift.
- **Celestial Twinkle Pulse:** Ambient idle twinkle animations that illuminate foundational hubs, high-impact citations, and active research clusters.
- **Ego-Graph Spotlight:** Focused 1-hop and 2-hop subgraph isolation around focal papers or concepts, pruning visual noise for targeted literature exploration.
- **Socratic Graph Assistant (`GraphAgent`):** Dedicated graph co-pilot equipped with academic web search (arXiv) to analyze methodology lineages and surface unexplored research gaps.
- **PaperDeltaDrawer:** 3-second rapid comparison drawer dissecting Foundation, Technical Delta, and Empirical Bottlenecks across connected papers without leaving the canvas.

### 3. Paper Projects & Writing Sandbox (`/writing`)
An agentic authoring workspace bridging literature synthesis directly into LaTeX publication:
- **Academic Co-Author Agent (`LatexCoauthorAgent`):** An intelligent writing partner supporting inline drafting, methodology formulation, theorem structuring, and abstract synthesis.
- **ReAct Sandbox with CLSI Self-Healing Loop:** Local / cloud sandbox compilation environment that captures compilation logs, parses TeX errors, and executes up to 3 iterative automated self-healing repair cycles (`SandboxWorkspace`).
- **BibTeX Integrity & Academic Formatting:** Automated citation deduplication, orphaned citation prevention, `booktabs` table styling, and cross-reference validation.
- **Interactive Diff Review:** Side-by-side visual diff comparison between agent revisions and user drafts, featuring 1-click accept/revert and optimistic concurrency control (OCC).

### 4. My Library (`/library`)
A centralized academic shelf providing structured collection management:
- **Academic Paper Shelf:** Unified document repository with multi-attribute filtering, persistent library ownership (`is_persistent`), and fast metadata search.
- **Hierarchical Folder Scoping:** Topic-focused research folders with dynamic badge counts, enabling fine-grained scoping of both reading sessions and knowledge graph queries.
- **Academic Metadata Tagging:** Automated extraction of authors, venues, publication years, abstracts, and taxonomy categories.
- **Terracotta Badge Indicator:** Clear visual indicators distinguishing starred bookmarks (`is_starred`) from persistent library items, with 1-click launch into Deep Reading or Knowledge Graph exploration.

---

## 🏛 Architecture

VeriScholar adheres strictly to **Clean Architecture / Ports & Adapters (Hexagonal)** principles:

```mermaid
flowchart TD
    subgraph CLIENT ["Client Layer (apps/web)"]
        UI["React 19 + TypeScript + Vite"]
        Viewer["PDF.js Grounding Canvas Overlay"]
        GraphCanvas["Cytoscape Ego-Graph Canvas"]
        Sandbox["Writing & LaTeX Sandbox Workspace"]
    end

    subgraph TRANSPORT ["Delivery & Observability (apps/api)"]
        ASGI["Pure ASGI Tracing Middleware"]
        Router["FastAPI HTTP & SSE Streaming Endpoints"]
        LogEngine["Structlog + PII Masking Engine"]
        Agents["SocraticAssistant | GraphAgent | LatexCoauthorAgent"]
    end

    subgraph DOMAIN ["Pure Domain Core (packages/core)"]
        Ports["DocumentParserPort | VectorStorePort | LLMGatewayPort"]
        Models["DocumentChunk | BoundingBox | GroundingCitation"]
        Engine["Hybrid Search (RRF) + FlashRank Reranker Pipeline"]
    end

    subgraph INFRA ["Infrastructure & Adapters"]
        PDF["PyMuPDF / Docling Layout Parsers"]
        PG[("PostgreSQL 18 + pgvector (HNSW) + tsvector")]
        Redis[("Redis 7 Session & Cache")]
        LLMGateway["OpenAI Responses API (GPT-6 Luna, Terra, Sol, Astra)"]
    end

    UI -->|HTTP / SSE Stream| ASGI
    Viewer -.->|Render BBox Overlay| UI
    GraphCanvas -.->|Ego-Graph Spotlight| UI
    Sandbox -.->|CLSI Compilation| UI
    ASGI --> Router
    Router --> LogEngine
    Router --> Agents
    Agents --> Ports
    Ports --> Models
    Engine --> Ports
    Ports --> PDF
    Ports --> PG
    Ports --> Redis
    Ports --> LLMGateway
```

### Architectural Highlights
- **Hexagonal Isolation:** The business domain in `packages/core` relies only on Python standard libraries and `pydantic`. It contains zero dependencies on databases, web frameworks, or transport protocols.
- **Pure ASGI Observability:** `PureASGITracingMiddleware` intercepts raw ASGI events (`http.response.start`) to measure exact Time-To-First-Byte (TTFB) and total latency without buffering streaming responses in memory.
- **Defensive PII Sanitization:** In-memory redaction filters mask OpenAI project keys (`sk-proj-...`), JWT authorization headers, and confidential tokens across all structured logs.
- **Canonical Model Alignment:** Built natively for OpenAI Responses API with flat schema definitions and canonical flagship models (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`).
- **In-Depth Guide:** For complete architectural diagrams, layer boundaries, and mechanical boundary testing invariants, see the [Contributor Architecture Guide (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md).

---

## 📦 Monorepo Packages

| Package | Location | Role | Documentation |
| :--- | :--- | :--- | :--- |
| **`core`** | [`packages/core/`](packages/core/) | Pure Domain Core | Pure domain models (`DocumentChunk`, `BoundingBox`), Ports, and Hybrid Search RRF algorithms. |
| **`api`** | [`apps/api/`](apps/api/) | Delivery & Observability | FastAPI backend, pure ASGI TTFB tracing, OpenAI Responses API agents, and storage adapters. 👉 **[Read API Guide](apps/api/README.md)** |
| **`web`** | [`apps/web/`](apps/web/) | User Interface | React 19, TypeScript, Tailwind CSS, PDF.js canvas, Cytoscape graph, and LaTeX sandbox. 👉 **[Read Web Guide](apps/web/README.md)** |
| **`infra`** | [`docker-compose.yml`](docker-compose.yml) | Infrastructure | Multi-container stack with PostgreSQL 18 (`pgvector` HNSW) and Redis 7. |

---

## 🚀 Quickstart

### Prerequisites
- **Python 3.12+**
- **[uv](https://docs.astral.sh/uv/)** (ultra-fast Python package and project manager)
- **Node.js 20+** & **npm** (or **[pnpm](https://pnpm.io/)**)
- **Docker & Docker Compose** (for PostgreSQL 18 + `pgvector` and Redis 7)

### 1. Clone & Install Dependencies
```bash
git clone https://github.com/dammanhdungvn/VeriScholar.git
cd VeriScholar

# Install all Python workspace dependencies (core, api, dev tools)
uv sync --all-packages

# Install Frontend dependencies
npm --prefix apps/web install
```

### 2. Launch Local Database Infrastructure
Start containerized PostgreSQL with `pgvector` and Redis:
```bash
# Start PostgreSQL 18 + pgvector and Redis 7 in the background
docker compose up -d

# Verify containers are healthy
docker compose ps
# Expected: verischolar-postgres-dev ... Up (healthy)
```

### 3. Configure Environment Variables
Copy and customize the root environment template:
```bash
cp .env.example .env
```
Ensure your database credentials and optional `OPENAI_API_KEY` are configured in `.env` (or leave `LLM_PROVIDER=mock` for zero-cost local development without paid API keys). See [API Configuration Guide](apps/api/README.md#%EF%B8%8F-configuration-reference).

### 4. Seed Landmark Papers & Developer Account
Populate your local database with sample papers, vector embeddings, and knowledge graph entities:
```bash
make seed
```
Default seeded credentials:
- **Email**: `dev@verischolar.edu.vn`
- **Password**: `ScholarDev@123456`

### 5. Launch Development Servers
Launch both the FastAPI backend and the Vite frontend:
```bash
make dev
```
Open your browser at `http://localhost:5173`. Interactive OpenAPI documentation is accessible at `http://localhost:8000/docs`.

---

### Alternative: All-In-One Docker Compose (`--profile full`)
Run the full VeriScholar stack (PostgreSQL 18 + `pgvector`, Redis 7, FastAPI backend with TeXLive, and React 19 frontend via Nginx) inside Docker without local Python or Node dependencies:
```bash
docker compose --profile full up --build
```
Access the application at `http://localhost:5173` and log in with `dev@verischolar.edu.vn` / `ScholarDev@123456`.

---

## 🛡 The 4 Verification Gates

VeriScholar enforces 4 mandatory verification gates across both Python and TypeScript stacks. Every change must achieve 100% exit code 0 before merging:

```bash
# Gate 1: Python Linter & Formatter (Ruff)
uv run ruff check . && uv run ruff format --check .

# Gate 2: Full Backend & Architectural Boundary Test Suite (Pytest)
uv run pytest

# Gate 3: Frontend Unit Tests (Vitest)
npm --prefix apps/web run test -- --run

# Gate 4: Frontend Production Typecheck & Build (Vite)
npm --prefix apps/web run build
```

### Verification Gate Checkpoints
- [x] **Gate 1 (Ruff):** Zero linting errors and 100% compliant formatting across all Python files.
- [x] **Gate 2 (Pytest):** 684+ unit, integration, and mechanical architecture boundary tests passing cleanly (enforcing pure Hexagonal boundaries, banning legacy artifacts, and forbidding broken relative markdown links or `file:///` URLs).
- [x] **Gate 3 (Vitest):** 78 test suites and 431+ unit tests passing cleanly across React components, Zustand stores, and visual canvas utilities.
- [x] **Gate 4 (Build):** Strict TypeScript compilation (`tsc -b`) and production asset bundling with zero type errors.

---

## 📚 Documentation & Specifications

The authoritative specifications and living engineering guides are maintained across:
- **[Contributor Architecture Guide (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md):** Clean Hexagonal design, monorepo directory layout, data flows, and mechanical boundary invariants.
- **[Product North Star (`docs/PRODUCT_NORTH_STAR.md`)](docs/PRODUCT_NORTH_STAR.md):** Core product mission, 4 canonical models, 3 AI assistants, and non-negotiable UX laws.
- **[Session State Handoff (`docs/HANDOFF.md`)](docs/HANDOFF.md):** Living session state, recent refactoring milestones, and protected system invariants.
- **[Universal Agent Constitution (`.agents/AGENTS.md`)](.agents/AGENTS.md):** Behavioral protocol, Hexagonal isolation rules, and mandatory verification gates.
- **[Specifications Portal (`docs/README.md`)](docs/README.md):** Master index of Business Analysis PRDs (`00..08`) and Technical Architecture Specs (`00..09`).
  - [PRD 00: Overview & Scope Cleanup](docs/PRD/00-overview-and-cleanup.md)
  - [PRD 01: Authentication, Profile & BYOK](docs/PRD/01-auth-and-user.md)
  - [PRD 02: Discovery & Documents CRUD](docs/PRD/02-discovery-and-documents-crud.md)
  - [PRD 03: Sessions & Deep Reading CRUD](docs/PRD/03-sessions-and-deep-reading-crud.md)
  - [PRD 04: Context Table & Roadmap](docs/PRD/04-context-table-and-roadmap.md)
  - [PRD 05: Favorite Library & 4-Entity GraphRAG](docs/PRD/05-favorite-library-and-graphrag.md)
  - [PRD 06: Agentic Overleaf Writing Workspace](docs/PRD/06-agentic-overleaf-writing.md)
  - [PRD 07: Monitoring, Observability & Langfuse](docs/PRD/07-monitoring-and-langfuse.md)
  - [PRD 08: Azure Ubuntu Deployment & System Evaluation](docs/PRD/08-deployment-and-system-evaluation.md)
  - [Technical Spec 09: Deployment, CI/CD & Evaluation Spec](docs/specs/09-deployment-cicd-and-evaluation-spec.md)

---

## 🤝 Contributing

We welcome contributions to VeriScholar! Before opening a pull request, please:
1. Review our [Contributing Guide (`CONTRIBUTING.md`)](CONTRIBUTING.md) for local setup, branching, and PR workflows.
2. Review our [Code of Conduct (`CODE_OF_CONDUCT.md`)](CODE_OF_CONDUCT.md) and [Security Policy (`SECURITY.md`)](SECURITY.md).
3. Review our [Contributor Architecture Guide (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md) and [`.agents/AGENTS.md`](.agents/AGENTS.md) for architectural invariants.
4. Ensure commit messages follow Conventional Commits: `<type>(<scope>): <description>`.
5. Verify that all [4 Verification Gates](#-the-4-verification-gates) pass cleanly with zero errors (`bash scripts/dev/verify.sh`).

---

## 📄 License

This project is licensed under the terms of the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

<div align="center">
  <sub>Built with precision for researchers worldwide by <b>Dam Manh Dung</b>.</sub>
</div>
