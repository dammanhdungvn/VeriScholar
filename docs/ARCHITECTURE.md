# VeriScholar Architecture Guide

Welcome to the VeriScholar architecture guide. This document provides a high-level overview of the architectural design, layer boundaries, and directory layout for contributors, maintainers, and system designers.

---

## 1. High-Level Architecture & Clean Hexagonal Design

VeriScholar is designed around **Clean Architecture / Ports & Adapters (Hexagonal Architecture)**. The core philosophy is strict separation of concerns: domain logic remains pure and isolated from database engines, transport protocols, web frameworks, and third-party AI provider APIs.

```mermaid
flowchart TD
    subgraph PRESENTATION ["Presentation Layer (apps/web)"]
        UI["Web Single Page Application"]
        PDFCanvas["PDF Grounding Canvas"]
        GraphVisualizer["Force-Directed Graph Canvas"]
        WritingSandbox["Agentic LaTeX Sandbox"]
    end

    subgraph API_LAYER ["Delivery and Application Layer (apps/api)"]
        ASGIMiddleware["ASGI Tracing Middleware"]
        HTTPRouters["FastAPI HTTP and SSE Endpoints"]
        Assistants["SocraticAssistant / GraphAgent / LatexCoauthorAgent"]
        Adapters["Storage and Model Adapters"]
    end

    subgraph DOMAIN_CORE ["Pure Domain Core (packages/core)"]
        Ports["Domain Ports"]
        Entities["Domain Models and Entities"]
        Algorithms["Hybrid Search RRF and Grounding Algorithms"]
    end

    subgraph INFRASTRUCTURE ["Infrastructure and Services"]
        DB[("PostgreSQL 18 with pgvector")]
        Cache[("Redis 7 Session Store")]
        Storage["Content Addressable Blob Storage"]
        OpenAI["OpenAI Responses Gateway"]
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
    Adapters --> OpenAI
```

---

## 2. Monorepo Organization & Layer Responsibilities

The codebase is organized as a monorepo managed with `uv` (for Python packages) and `npm` / `pnpm` (for the web application):

```text
VeriScholar/
├── packages/
│   └── core/               # Pure Domain Core (Hexagonal Center)
├── apps/
│   ├── api/                # FastAPI Application, HTTP/SSE Routers, Adapters
│   └── web/                # React 19 Frontend SPA
├── deploy/                 # Dockerfiles, Docker Compose, Nginx configurations
├── docs/                   # Architectural Specs, PRDs, and Documentation
├── scripts/                # Development, seeding, and verification scripts
└── report-datn/            # Archival Graduation Thesis Monograph (historical)
```

### `packages/core` — Pure Domain Core
- **Responsibility**: Contains business entities (`DocumentChunk`, `BoundingBox`, `GroundingCitation`, `PaperNode`), domain ports (abstract protocols for document parsing, vector storage, and language model invocation), and pure algorithms (Reciprocal Rank Fusion, cosine similarity ranking, citation coordinates normalization).
- **Invariants**: Must depend **only** on the Python Standard Library and `pydantic`. It is strictly forbidden to import from `apps/api`, web frameworks (FastAPI, Starlette), database ORMs (SQLAlchemy, SQLModel), or I/O libraries (httpx, requests).

### `apps/api` — Delivery & Infrastructure Adapters
- **Responsibility**: Implements delivery mechanics (FastAPI routers, SSE streaming endpoints), authentication (JWT and argon2 password hashing), database persistence (SQLAlchemy 2.0 Async, PostgreSQL 18 with `pgvector`), Redis caching, pure ASGI TTFB latency measurement, and integration with the OpenAI Responses API.
- **AI Assistants**: Houses the 3 specialized academic assistants:
  - `SocraticAssistant`: 5-layer pedagogical inquiry with 2D bounding-box citations.
  - `GraphAgent`: Force-directed knowledge graph reasoning and research gap detection.
  - `LatexCoauthorAgent`: ReAct agent authoring workspace with CLSI self-healing LaTeX compilation.

### `apps/web` — Presentation Layer (Frontend)
- **Responsibility**: Modern Single Page Application built on React 19, TypeScript, Tailwind CSS, and Zustand.
- **Key Spaces**:
  - `/reading`: Dual-pane PDF viewer with 2D bounding-box highlight overlays rendered on top of PDF.js canvas.
  - `/graph`: Force-directed Cytoscape graph canvas with Ego-Graph spotlighting and PaperDeltaDrawer.
  - `/writing`: Dual-pane LaTeX editor with CodeMirror, live compilation preview, and interactive visual diff review.
  - `/search` & `/library`: Academic literature discovery and shelf management.

### `deploy/` — Containerization & Deployment
- Contains container definitions (`Dockerfile.api`, `Dockerfile.web`), multi-container orchestration (`docker-compose.yml`), and production Nginx reverse proxy configurations configured for unbuffered Server-Sent Events (`proxy_buffering off;`).

### `report-datn/` — Historical Thesis Archive
- **Archival Note**: This directory contains the original Vietnamese university graduation thesis monograph, LaTeX source files, and slide decks. It is preserved for academic provenance and institutional archival requirements. Contributors modifying application features or documentation can safely disregard this directory.

---

## 3. Data Flow & Communication Patterns

1. **Client to API**: The React frontend communicates with the FastAPI backend over HTTP REST (JSON) for CRUD operations and Server-Sent Events (SSE) for streaming AI assistant responses.
2. **Reverse Proxy Buffering**: Nginx and local development proxies must disable response buffering on `/api/v1/sessions/*/chat` and `/api/v1/workspaces/*/coauthor/stream` so tokens and citations stream immediately to the client with sub-second Time-To-First-Byte (TTFB).
3. **Multimodal Grounding Flow**:
   - PDF uploads are processed by document parsers into chunks annotated with normalized page coordinates `[x0, y0, x1, y1, page]`.
   - Chunks are indexed in PostgreSQL using both sparse `tsvector` and dense vector embeddings (`pgvector` with HNSW index).
   - Upon query, Hybrid Search combines dense and sparse rankings via Reciprocal Rank Fusion (RRF).
   - Socratic AI synthesizes responses embedding `[Cite: x0,y0,x1,y1,page]` tags, which the frontend viewer turns into visual highlight overlays on the PDF canvas.

---

## 4. Architectural Boundary Enforcement

To ensure architectural integrity is never violated during rapid iteration, VeriScholar relies on mechanical boundary tests defined in [test_architecture_boundary.py](../apps/api/tests/test_architecture_boundary.py):

- **Hexagonal Boundary Test**: Verifies that `packages/core` contains zero imports from `apps.api` or external I/O libraries.
- **Banned Artifacts Test**: Asserts that deprecated legacy files or patterns are not reintroduced into the codebase.
- **Documentation Link Integrity**: Confirms that all relative Markdown links in `docs/` and root `*.md` resolve to real files, and forbids `file:///` URLs.
- **Diagram Quality Standards**: Validates that Mermaid diagrams remain human-centric without code file extensions or HTML tags.

Run boundary tests locally at any time:
```bash
uv run pytest apps/api/tests/test_architecture_boundary.py -v
```

---

## 5. Further Reading

- [Contributor Onboarding Guide](../CONTRIBUTING.md)
- [Code of Conduct](../CODE_OF_CONDUCT.md)
- [Security Policy](../SECURITY.md)
- [Product North Star](PRODUCT_NORTH_STAR.md)
- [Session State Handoff](HANDOFF.md)
