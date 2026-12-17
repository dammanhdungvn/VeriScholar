<div align="center">

# VeriScholar

**Open-Source Academic Research, Knowledge Graph & LaTeX Co-Authoring Platform**  
*Two-Phase Agentic RAG with 2D Bounding-Box PDF Grounding, 4-Entity GraphRAG, and Self-Healing LaTeX Compilation*

**🇬🇧 English** • **[🇻🇳 Tiếng Việt](README.vi.md)**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async%20%2B%20SSE-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL 18 + pgvector](https://img.shields.io/badge/PostgreSQL-18%20%2B%20pgvector-336791.svg?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Redis 7](https://img.shields.io/badge/Redis-7-DC382D.svg?logo=redis&logoColor=white)](https://redis.io)
[![React 19](https://img.shields.io/badge/React-19%20%2B%20TypeScript-61DAFB.svg?logo=react&logoColor=black)](https://react.dev)
[![Docker Compose](https://img.shields.io/badge/Docker-Multi--Mode-2496ED.svg?logo=docker&logoColor=white)](docker-compose.yml)
[![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg?logo=ruff&logoColor=white)](https://github.com/astral-sh/ruff)

[Product Demo](#-product-demo) •
[Workspaces](#-unified-research-workspaces) •
[Architecture](#-architecture) •
[Quickstart](#-quickstart) •
[Configuration](#-configuration) •
[Verification Gates](#-the-4-verification-gates) •
[Documentation](#-documentation) •
[Contributing](CONTRIBUTING.md)

</div>

---

## Overview

**VeriScholar** is an open-source research intelligence platform designed for researchers, graduate students, and engineers. Instead of generic chat interfaces that hallucinate citations or flatten scientific PDFs into broken plain text, VeriScholar unifies **literature discovery, deep paper reading, cross-paper Knowledge Graph exploration, structured study notes, and agentic LaTeX writing** on a single verifiable knowledge store.

Every synthesized explanation, mathematical derivation, and empirical comparison is anchored to **2D Bounding Box coordinates (`[Cite:...]`)** directly on the original PDF page, with native reasoning traces and Langfuse observability.

### Problems VeriScholar Solves
- **Layout Loss & Spatial Blindness:** Naive PDF chunkers destroy two-column layouts, equations, and figures. VeriScholar preserves 2-column reading order and normalized 2D coordinates on every indexed chunk.
- **Unverified Citations:** Generic LLMs fabricate references or misquote metrics. VeriScholar enforces Hybrid Retrieval (`pgvector` HNSW 1536d + PostgreSQL `tsvector` BM25 + RRF) gated by Corrective RAG (CRAG) verification and visual PDF grounding.
- **Fragmented Research Workflow:** Reading PDFs, mapping cross-paper methodology lineages, taking study notes, and authoring LaTeX manuscripts usually span five disconnected apps. VeriScholar links all stages on one ACID PostgreSQL + `pgvector` database.
- **Fragile AI LaTeX Edits:** AI-generated LaTeX often breaks compilation. VeriScholar pairs its `LatexCoauthorAgent` with a ReAct sandbox (`CLSILatexCompiler` / E2B MicroVM) that inspects compiler diagnostics, repairs errors iteratively, and presents clean side-by-side diffs.

---

## 🎬 Product Demo

> **Try the full platform locally in 1 command (zero API keys required):**
> ```bash
> git clone https://github.com/dammanhdungvn/VeriScholar.git && cd VeriScholar
> docker compose up --build
> ```
> Open **http://localhost:5173** and sign in with the auto-seeded developer account:  
> **Email:** `dev@verischolar.edu.vn` • **Password:** `ScholarDev@123456`  
> *(Boots with 12 seeded landmark papers, populated 4-entity Knowledge Graph, offline EN/VI LaTeX compilation, and zero-cost mock AI streaming — add an OpenAI/Azure key via `.env` or in-app BYOK anytime to switch to live reasoning.)*

### Interactive Workspace Walkthrough

#### Deep Reading & 2D Bounding-Box Grounding (`/reading`)
![Deep Reading with 2D Bounding-Box Grounding](docs/assets/deep-reading.png)
*Dual-pane PDF canvas with interactive 2D bounding-box highlight overlays directly on the source page, Socratic 5-layer pedagogical dissection, citation pills, follow-up questions, and `GPT-6 Luna` selector.*

| Workspace Dashboard | Academic Paper Discovery (`/search`) |
| :---: | :---: |
| ![Workspace Dashboard](docs/assets/dashboard.png) | ![Paper Discovery](docs/assets/paper-discovery.png) |
| *Clean researcher command center with instant Paper Search / Research toggle and topic quick starters.* | *Concurrent multi-source discovery across arXiv, Semantic Scholar, CrossRef, and Exa with Open Access & Peer-Reviewed filters.* |

| 4-Entity Knowledge Graph Explorer (`/graph`) | Dual-Layer Research Study Studio (`/notes`) |
| :---: | :---: |
| ![Knowledge Graph](docs/assets/knowledge-graph.png) | ![Study Studio](docs/assets/study-notes.png) |
| *Color-coded 7-domain galaxy linking `Paper`, `Method`, `Dataset`, and `MetricResult` entities across 62 Louvain communities with `GraphAgent`.* | *Cross-paper highlights, structured study lessons, 80/20 takeaways, method comparison matrices, and oral-defense quizzes.* |

| Academic Library & Folder Scoping (`/library`) | Agentic LaTeX Writing Studio (`/writing`) |
| :---: | :---: |
| ![My Library](docs/assets/my-library.png) | ![Writing Studio](docs/assets/writing-studio.png) |
| *100+ indexed arXiv papers organized across domain folders with SHA-256 CAS deduplication and 1-click Graph Hub launch.* | *Four-pane LaTeX studio combining file tree, CodeMirror editor, live compiled PDF preview (`booktabs` & math), and `AI Academic Co-Author`.* |

| Bring Your Own Key (BYOK) Vault | End-to-End Langfuse AI Tracing |
| :---: | :---: |
| ![BYOK Settings](docs/assets/byok-settings.png) | ![Langfuse Tracing](docs/assets/langfuse-tracing.png) |
| *Encrypted user-supplied API key vault so researchers can connect personal OpenAI or Azure credentials safely.* | *Structured OpenAI Responses API token/cache accounting and multi-stage agent trace inspection in Langfuse.* |

---

## Unified Research Workspaces

| Route | Assistant / Engine | Key Capabilities |
| :--- | :--- | :--- |
| **`/reading`** | `SocraticAssistant` | Multi-tab PDF canvas, 5-layer pedagogical dissection (Intuition → Math → Architecture → Empirical Rigor → Frontiers), Hybrid RAG + CRAG, `[Cite:...]` 2D bounding-box highlight overlays. |
| **`/graph`** | `GraphAgent` | 4-entity Knowledge Graph (`Paper`, `Method`, `Dataset`, `MetricResult`) stored natively in PostgreSQL + `pgvector`, Louvain community summaries, Ego-Graph Spotlight, `PaperDeltaDrawer` rapid paper comparison. |
| **`/notes`** | Study & Synthesis Studio | Structured personal research notes, interactive study lessons, and cross-session synthesis backed by hybrid retrieval. |
| **`/writing`** | `LatexCoauthorAgent` | ReAct agent workspace with `CLSILatexCompiler` (offline `pdflatex` + `xelatex`) or E2B MicroVM sandbox, automated compile self-healing loop, BibTeX cleanup, and side-by-side Diff Review with optimistic concurrency control. |
| **`/library` & `/search`** | Discovery & CAS Shelf | Concurrent multi-source paper search (arXiv, Semantic Scholar, CrossRef, Exa), SHA-256 content-addressable PDF deduplication, and folder-scoped corpus management. |

---

## Architecture

### 1. Two-Phase Agentic RAG Pipeline

VeriScholar unifies **Advanced Hybrid RAG**, **4-Entity GraphRAG**, **LangGraph ReAct orchestration**, and **CRAG verification** over one shared knowledge store:

```mermaid
flowchart TB
    subgraph INDEXING ["Phase 1 — Indexing Pipeline"]
        PDF["Academic PDF Documents"] --> Layout["2-Column Layout Parser and 2D BBox Extractor"]
        Layout --> Chunks["Spatial Chunks with Normalized Coordinates"]
        Chunks --> Store[("Unified Knowledge Store: PostgreSQL 18 + pgvector HNSW 1536d + tsvector BM25 + 4-Entity Graph + Louvain Summaries")]
    end

    subgraph QUERY ["Phase 2 — Agentic RAG Query Pipeline"]
        User["Researcher Query"] --> Thought["ReAct Thought: Plan and Route"]
        Thought --> Action["ReAct Action: Select Specialized Tools"]
        Action --> HybridRAG["Advanced Hybrid RAG: Dense + BM25 + RRF + Reranker"]
        Action --> GraphRAG["GraphRAG: Local, Global, and Hybrid Entity Traversal"]
        Action --> ExecTools["External Search and LaTeX Sandbox Tools"]
        HybridRAG --> Obs["Observation: Evidence and Diagnostics"]
        GraphRAG --> Obs
        ExecTools --> Obs
        Store --> HybridRAG
        Store --> GraphRAG
        Obs --> CRAG{"CRAG Verification Gate"}
        CRAG -->|Insufficient or Compile Error| Thought
        CRAG -->|Verified Evidence| Synth["OpenAI Responses API Synthesis"]
        Synth --> Answer["Grounded Response with 2D BBox Citations and SSE Reasoning Trace"]
    end
```

### 2. Four-Layer Hexagonal Stack

VeriScholar enforces strict **Hexagonal (Ports & Adapters)** isolation: `packages/core` contains pure domain models, ports, and RRF/grounding algorithms with zero framework or I/O imports.

```mermaid
flowchart LR
    subgraph L1 ["Layer 1: Presentation and Streaming"]
        React["React 19"]
        TS["TypeScript"]
        SSE["SSE Real-Time Token Stream"]
    end

    subgraph L2 ["Layer 2: Application and Agent Runtime"]
        Py["Python 3.12"]
        FastAPI["FastAPI Async Gateway"]
        LangGraph["LangGraph ReAct Orchestrator"]
        GPT6["OpenAI GPT-6 Flagship Models"]
    end

    subgraph L3 ["Layer 3: Unified Data and Cache"]
        PG[("PostgreSQL 18 ACID")]
        PGV[("pgvector HNSW 1536d")]
        Redis[("Redis 7 Cache and Sessions")]
    end

    subgraph L4 ["Layer 4: Infrastructure and LLMOps"]
        E2B["CLSI TeXLive and E2B Sandbox"]
        Langfuse["Langfuse Observability"]
        Docker["Multi-Mode Docker and Nginx"]
    end

    L1 --> L2
    L2 --> L3
    L2 --> L4
```

*Canonical OpenAI Responses API models supported in UI and agents: `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, and `gpt-6-astra`.*

For deeper layer contracts and mechanical boundary tests, see the [Architecture Guide](docs/ARCHITECTURE.md) and [Database ERD](docs/DATABASE_ERD.md).

---

## Quickstart

Choose the workflow that fits your machine:

### Option 1: Docker One-Command (Recommended for Quick Try)

No local Python, Node.js, TeXLive, or `.env` configuration required:

```bash
git clone https://github.com/dammanhdungvn/VeriScholar.git
cd VeriScholar
docker compose up --build
```

- **Web UI:** http://localhost:5173
- **Interactive OpenAPI Docs:** http://localhost:8000/docs
- **Demo Account:** `dev@verischolar.edu.vn` / `ScholarDev@123456`
- **Offline LaTeX Included:** Builds with TeXLive + XeTeX (`INSTALL_TEXLIVE=true`) so both English and Vietnamese LaTeX projects compile offline in `/writing`. Want a smaller/faster image when using E2B Cloud instead? Run `INSTALL_TEXLIVE=false docker compose up --build`.
- **Switch to Real AI Models:** Copy `.env.example` to `.env`, set `LLM_PROVIDER=openai` (or `azure`) plus your API key, and restart `docker compose up -d` — or enter your key directly in the in-app **BYOK Settings** modal.

### Option 2: Prebuilt GHCR Images (Fastest — Zero Local Build)

Pull prebuilt container images directly from GitHub Container Registry:

```bash
docker compose -f docker-compose.prebuilt.yml up
# or: make docker-prebuilt
```

### Option 3: Contributor Development Workflows

#### A. Docker Hot-Reload (No Host Python/Node Needed)
Mounts `./apps/api/src`, `./packages/core/src`, and `./apps/web` with live `uvicorn --reload` and Vite HMR:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
# or: make docker-dev
```

#### B. Native Local Development (`uv` + `pnpm`)
**Prerequisites:** Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, [pnpm](https://pnpm.io/), Docker (for PostgreSQL + Redis).

```bash
git clone https://github.com/dammanhdungvn/VeriScholar.git
cd VeriScholar
cp .env.example .env

make infra-up    # Starts PostgreSQL 18 (pgvector) + Redis 7
make setup       # Installs Python (uv) & Web (pnpm) dependencies and initializes DB
make seed        # Seeds 12 landmark papers, Knowledge Graph & demo account
make dev         # Launches FastAPI (:8000) and Vite (:5173)
```

---

## Configuration

Copy `.env.example` to `.env` to customize providers or integrations (Docker automatically reads `.env` if present while overriding container-internal `DATABASE_URL` and `REDIS_URL`):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `mock` | `mock` (zero-cost local demo), `openai`, `azure`, `gemini`, or `ollama`. |
| `OPENAI_API_KEY` | *(empty)* | OpenAI API key for live Responses API synthesis and 1536d embeddings. |
| `OPENAI_MODEL` | `gpt-6-luna` | Default model (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`). |
| `AZURE_OPENAI_API_KEY` | *(empty)* | Optional Azure AI Foundry / Azure OpenAI credentials (`LLM_PROVIDER=azure`). |
| `EXA_API_KEY` | *(empty)* | Optional Exa semantic search integration alongside arXiv & Semantic Scholar. |
| `E2B_API_KEY` | *(empty)* | Optional E2B MicroVM cloud sandbox for isolated LaTeX execution (falls back to local TeXLive). |
| `LANGFUSE_ENABLED` | `false` | Set `true` with `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` for real-time LLM tracing. |
| `AUTO_SEED_DEV_DATA` | `true` | Auto-seeds landmark papers + Knowledge Graph on first empty Docker boot. |
| `INSTALL_TEXLIVE` | `true` *(compose)* | Controls TeXLive + XeTeX installation inside the API Docker image. |

---

## Project Structure

```text
VeriScholar/
├── packages/core/             # Pure Hexagonal Domain Core (entities, ports, RRF & grounding)
├── apps/
│   ├── api/                   # FastAPI REST/SSE backend, LangGraph agents, SQLAlchemy 2.0, evals
│   └── web/                   # React 19 + TypeScript + Vite + Tailwind + PDF.js + Cytoscape SPA
├── deploy/                    # Dockerfile.api, Dockerfile.web, entrypoint.sh, Nginx SSE configs
├── infra/postgres/            # PostgreSQL pgvector initialization SQL
├── data/papers/               # Seed landmark paper fixtures
├── docs/                      # Living documentation (ARCHITECTURE, DATABASE_ERD, PRODUCT_NORTH_STAR, assets)
├── scripts/                   # Dev setup, seeding, verification & production rollout scripts
├── docker-compose.yml         # Default 1-command full stack
├── docker-compose.dev.yml     # Hot-reload Docker dev overlay
├── docker-compose.infra.yml   # Postgres + Redis only (native dev)
└── docker-compose.prebuilt.yml # Zero-build GHCR images stack
```

---

## The 4 Verification Gates

Every pull request must pass all 4 verification gates with exit code 0 (`make verify`):

```bash
# Gate 1: Python Linter & Formatter (Ruff)
uv run ruff check . && uv run ruff format --check .

# Gate 2: Backend, Hexagonal Boundary & OSS Hygiene Suite (Pytest)
uv run pytest

# Gate 3: Frontend Unit & Component Suite (Vitest)
npm --prefix apps/web run test -- --run

# Gate 4: TypeScript Check & Production Bundle (Vite)
npm --prefix apps/web run build
```

---

## Documentation

- **[Documentation Portal](docs/README.md)** — Central index of living technical guides
- **[Architecture Guide](docs/ARCHITECTURE.md)** — Two-phase Agentic RAG design, Hexagonal boundaries, and SSE streaming
- **[Database ERD](docs/DATABASE_ERD.md)** — PostgreSQL 18 + `pgvector` schema and entity relationships
- **[Product North Star](docs/PRODUCT_NORTH_STAR.md)** — Core AI philosophy, canonical models, and workflow design
- **[Backend API Guide](apps/api/README.md)** & **[Frontend Web Guide](apps/web/README.md)** — Package-level developer handbooks
- **[Changelog](CHANGELOG.md)** — Release history and milestones

---

## Contributing & Community

Contributions are welcome! Please read:
1. [Contributing Guide](CONTRIBUTING.md) — Local setup, Docker dev mode, branching, and Conventional Commits
2. [Code of Conduct](CODE_OF_CONDUCT.md)
3. [Security Policy](SECURITY.md)

## License

Released under the [MIT License](LICENSE).
