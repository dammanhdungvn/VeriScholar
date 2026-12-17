# VeriScholar Architecture Guide

Welcome to the VeriScholar architecture guide. This document details the system's two-phase Agentic RAG pipeline, Clean Hexagonal boundaries, monorepo directory structure, and mechanical verification invariants.

---

## 1. Two-Phase Agentic RAG Pipeline

VeriScholar unifies **Advanced Hybrid RAG**, **4-Entity Knowledge Graph (GraphRAG)**, **LangGraph ReAct orchestration**, and **Corrective RAG (CRAG)** over a single ACID PostgreSQL + `pgvector` knowledge store:

```mermaid
flowchart TB
    subgraph INDEXING ["Phase 1 — Indexing Pipeline"]
        PDF["Academic PDF Documents"] --> Layout["2-Column Layout Parser and 2D BBox Extractor"]
        Layout --> Chunks["Spatial Chunks with Normalized Coordinates"]
        Chunks --> Store[("Unified Knowledge Store: PostgreSQL 18 + pgvector HNSW 1536d + tsvector BM25 + 4-Entity Graph + Louvain Summaries")]
    end

    subgraph QUERY ["Phase 2 — Agentic RAG Query Pipeline"]
        User["Researcher Query"] --> Thought["ReAct Thought: Plan and Route"]
        Thought --> Action["ReAct Action: Dispatch Tools"]
        Action --> HybridRAG["Hybrid RAG: Dense 1536d + BM25 + RRF + Cross-Encoder"]
        Action --> GraphRAG["GraphRAG: Local, Global, and Hybrid Entity Traversal"]
        Action --> ExecTools["External arXiv Search and LaTeX Sandbox Tools"]
        HybridRAG --> Obs["Observation: Grounded Evidence and Compiler Logs"]
        GraphRAG --> Obs
        ExecTools --> Obs
        Store --> HybridRAG
        Store --> GraphRAG
        Obs --> CRAG{"CRAG Verification Gate"}
        CRAG -->|Insufficient Evidence or Compile Error| Thought
        CRAG -->|Verified Evidence| Synth["OpenAI Responses API Synthesis"]
        Synth --> Answer["Grounded Response with 2D BBox Citations and SSE Reasoning Trace"]
    end
```

---

## 2. Clean Hexagonal Design & 4-Layer Stack

VeriScholar enforces **Hexagonal Architecture (Ports & Adapters)** across four standardized layers:

```mermaid
flowchart TD
    subgraph PRESENTATION ["Layer 1: Presentation and Streaming (apps/web)"]
        UI["React 19 + TypeScript SPA"]
        PDFCanvas["PDF.js 2D Grounding Canvas"]
        GraphVisualizer["Cytoscape Force-Directed Graph"]
        WritingSandbox["Agentic LaTeX Sandbox UI"]
    end

    subgraph API_LAYER ["Layer 2: Application and Agent Runtime (apps/api)"]
        ASGIMiddleware["Pure ASGI TTFB Tracing Middleware"]
        HTTPRouters["FastAPI HTTP and Unbuffered SSE Endpoints"]
        Assistants["SocraticAssistant / GraphAgent / LatexCoauthorAgent"]
        Adapters["Database, Storage, Search, and LLM Adapters"]
    end

    subgraph DOMAIN_CORE ["Hexagonal Core (packages/core)"]
        Ports["Abstract Domain Ports"]
        Entities["Domain Entities and Value Objects"]
        Algorithms["Hybrid Search RRF and Coordinate Normalization"]
    end

    subgraph INFRASTRUCTURE ["Layers 3 and 4: Data, Sandbox, and LLMOps"]
        DB[("PostgreSQL 18 + pgvector HNSW 1536d")]
        Cache[("Redis 7 Cache and Sessions")]
        Storage["Content-Addressable Blob Storage (SHA-256)"]
        Sandbox["CLSI TeXLive and E2B MicroVM Sandbox"]
        Observability["OpenAI Responses API and Langfuse Tracing"]
    end

    UI --> ASGIMiddleware
    PDFCanvas --> UI
    GraphVisualizer --> UI
    WritingSandbox --> UI
    ASGIMiddleware --> HTTPRouters
    HTTPRouters --> Assistants
    Assistants --> Ports
    Adapters --> Ports
    Ports --> Entities
    Algorithms --> Entities
    Adapters --> DB
    Adapters --> Cache
    Adapters --> Storage
    Adapters --> Sandbox
    Adapters --> Observability
```

---

## 3. Monorepo Organization & Layer Responsibilities

```text
VeriScholar/
├── packages/
│   └── core/                  # Pure Domain Core (Hexagonal Center)
├── apps/
│   ├── api/                   # FastAPI REST/SSE Delivery, LangGraph Agents, Adapters, Evals
│   └── web/                   # React 19 + TypeScript + Vite + Tailwind Frontend SPA
├── deploy/                    # Dockerfile.api, Dockerfile.web, entrypoint.sh, Nginx SSE configs
├── infra/postgres/            # PostgreSQL pgvector initialization scripts
├── data/papers/               # Landmark academic paper fixtures for seeding
├── docs/                      # Living architecture, ERD, product north star, and demo assets
├── scripts/                   # Development setup, seeding, verification, and deployment scripts
├── docker-compose.yml         # Default 1-command full-stack container topology
├── docker-compose.dev.yml     # Hot-reload Docker development overlay
├── docker-compose.infra.yml   # Postgres + Redis infrastructure for native development
└── docker-compose.prebuilt.yml # Zero-build GHCR prebuilt images stack
```

### `packages/core` — Pure Domain Core
- **Responsibility:** Holds pure domain entities (`DocumentChunk`, `BoundingBox`, `GroundingCitation`, `PaperNode`), abstract Ports (`DocumentParserPort`, `VectorStorePort`, `LLMGatewayPort`), and deterministic retrieval/grounding algorithms (Reciprocal Rank Fusion, coordinate normalization).
- **Strict Invariant:** Depends **only** on Python Standard Library and `pydantic`. Zero imports from `apps/api`, FastAPI, SQLAlchemy, Redis, OpenAI, or HTTP/file I/O libraries.

### `apps/api` — Delivery, Agent Runtime & Adapters
- **Responsibility:** FastAPI async HTTP & SSE endpoints, JWT + Argon2id authentication, encrypted BYOK vault, SQLAlchemy 2.0 Async persistence over PostgreSQL 18 + `pgvector` (1536-dim embeddings), Redis 7 caching, pure ASGI TTFB tracing, Langfuse observability, and OpenAI Responses API flat tool schemas (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`).
- **Specialized Assistants:**
  - `SocraticAssistant` (`/reading`): 5-layer pedagogical inquiry with `[Cite:...]` 2D bounding-box grounding and real-time reasoning traces.
  - `GraphAgent` (`/graph`): Local/Global/Hybrid 4-entity Knowledge Graph traversal, Ego-Graph spotlighting, and `PaperDeltaDrawer`.
  - `LatexCoauthorAgent` (`/writing`): ReAct workspace editing with `CLSILatexCompiler` (offline `pdflatex` + `xelatex`) or E2B MicroVM self-healing compilation and side-by-side Diff Review.

### `apps/web` — Presentation Layer
- **Responsibility:** React 19, TypeScript, Tailwind CSS, Zustand, PDF.js 2D bounding-box overlay viewer, Cytoscape force-directed Knowledge Graph canvas, CodeMirror LaTeX studio, and unified SSE streaming client (`UnifiedReasoningTrace`).

### `deploy/` & Root Compose Stack
- Multi-mode Docker setup (`docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.infra.yml`, `docker-compose.prebuilt.yml`) with `deploy/entrypoint.sh` (auto-wait, schema init, idempotent landmark + graph seeding) and `deploy/nginx/verischolar.conf` enforcing unbuffered SSE (`proxy_buffering off;`) across all streaming endpoints.

---

## 4. Data Flow & Communication Patterns

1. **Client to API:** REST (JSON) for CRUD and unbuffered Server-Sent Events (SSE) for streaming AI reasoning traces, citations, and diffs.
2. **Reverse Proxy Buffering:** Nginx disables buffering (`proxy_buffering off;` + `X-Accel-Buffering: no`) on `/api/v1/sessions/*/chat`, `/api/v1/sessions/*/messages:stream`, `/api/v1/sessions/*/context-table:stream`, `/api/v1/documents/*/summary:stream`, `/api/v1/library/graph:query`, and `/api/v1/drafts/*/chat:stream`.
3. **Multimodal Grounding Flow:**
   - Uploaded or discovered PDFs are deduplicated via SHA-256 CAS storage and parsed while preserving 2-column reading order and normalized `[x0, y0, x1, y1, page]` bounding boxes.
   - Chunks are indexed simultaneously in PostgreSQL (`pgvector` HNSW 1536d + `tsvector` BM25) and linked into the 4-entity Knowledge Graph (`Paper`, `Method`, `Dataset`, `MetricResult`).
   - Hybrid Search fuses dense and sparse candidates via RRF (`k=60`) and reranks evidence before CRAG verification and synthesis.

---

## 5. Mechanical Architectural Boundary Enforcement

All architectural invariants are enforced automatically in CI via [test_architecture_boundary.py](../apps/api/tests/test_architecture_boundary.py) and [test_opensource_readiness.py](../apps/api/tests/test_opensource_readiness.py):

- **Hexagonal Isolation:** AST scan verifying `packages/core` imports zero forbidden infrastructure/framework modules.
- **Managed AI & Observability Clients:** Enforces singleton `Langfuse` via `ai_tracing_service.py`, centralized OpenAI clients via `openai_client_factory.py`, and blocks empty 0ms theater spans.
- **Nginx SSE & Multi-Mode Docker Integrity:** Validates all 4 compose files, `deploy/entrypoint.sh`, `texlive-xetex` offline LaTeX capability, and unbuffered SSE routes.
- **Documentation & OSS Hygiene:** Verifies zero `file:///` links, zero broken relative Markdown links, clean Mermaid blocks, and zero personal identifiers repo-wide.

Run boundary and OSS tests locally:
```bash
uv run pytest apps/api/tests/test_architecture_boundary.py apps/api/tests/test_opensource_readiness.py -v
```

---

## 6. Further Reading

- [Database ERD](DATABASE_ERD.md)
- [Product North Star](PRODUCT_NORTH_STAR.md)
- [Documentation Portal](README.md)
- [Contributing Guide](../CONTRIBUTING.md)
- [Security Policy](../SECURITY.md)
