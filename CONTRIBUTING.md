# Contributing to VeriScholar

Thank you for your interest in contributing to **VeriScholar**! We are building an open-source, verifiable, citation-grounded research and writing platform for researchers, scientists, and students worldwide.

This guide outlines our development workflows (Docker and Native), coding conventions, and pull request review process.

---

## Code of Conduct

Everyone contributing to VeriScholar is expected to adhere to our [Code of Conduct](CODE_OF_CONDUCT.md). Please report security vulnerabilities privately via [SECURITY.md](SECURITY.md).

---

## Prerequisites

- **Docker-Only Contributors (No Host Python/Node Required):**
  - **Docker & Docker Compose v2+**
- **Native Local Contributors:**
  - **Python 3.12+** & **[uv](https://docs.astral.sh/uv/)**
  - **Node.js 22+** & **[pnpm 9+](https://pnpm.io/)**
  - **Docker & Docker Compose** (for PostgreSQL 18 with `pgvector` and Redis 7)
  - *(Optional)* **TeXLive + XeTeX** (`pdflatex`, `xelatex`, `latexmk`) if compiling LaTeX locally without Docker or E2B

---

## Getting Started

### Option A: Docker Hot-Reload Development (Zero Host Toolchain)

Mount local backend (`apps/api/src`, `packages/core/src`) and frontend (`apps/web`) source code with live `uvicorn --reload` and Vite HMR:

```bash
git clone https://github.com/dammanhdungvn/VeriScholar.git
cd VeriScholar
make docker-dev
# equivalent: docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Open **http://localhost:5173** and log in with the seeded developer account:
- **Email:** `dev@verischolar.edu.vn`
- **Password:** `ScholarDev@123456`

### Option B: Native Local Development (`uv` + `pnpm`)

1. **Clone & Configure:**
   ```bash
   git clone https://github.com/dammanhdungvn/VeriScholar.git
   cd VeriScholar
   cp .env.example .env
   ```
2. **Start Local Infrastructure (PostgreSQL 18 + pgvector & Redis 7):**
   ```bash
   make infra-up
   # equivalent: docker compose -f docker-compose.infra.yml up -d
   ```
3. **Install Dependencies & Initialize DB:**
   ```bash
   make setup
   ```
4. **Seed 12 Landmark Papers, Knowledge Graph & Demo Account:**
   ```bash
   make seed
   ```
5. **Start Backend (:8000) & Frontend (:5173):**
   ```bash
   make dev
   ```

### Option C: Full-Stack Production-Like Docker Preview

Run the full containerized stack (Nginx + FastAPI + offline TeXLive/XeTeX + auto-seed):

```bash
docker compose up --build
# or using prebuilt GHCR images:
docker compose -f docker-compose.prebuilt.yml up
```

---

## Zero-Cost Local Development (`LLM_PROVIDER=mock`)

VeriScholar ships with a deterministic zero-key mock mode so contributors can exercise every workspace without paid API keys:
- `LLM_PROVIDER=mock` is the default in `.env.example` and `docker-compose.yml`.
- All assistants (`/reading`, `/graph`, `/notes`, `/writing`) stream realistic responses, 2D bounding-box citations, and LaTeX diffs without external API calls.
- Providing an `OPENAI_API_KEY` (or Azure credentials in `.env`, or personal BYOK in the Web UI) automatically upgrades to live OpenAI Responses API reasoning.

---

## Architectural Guardrails

Read our [Architecture Guide](docs/ARCHITECTURE.md) before modifying code:
- **Hexagonal Isolation (`packages/core`):** Pure Python Standard Library + `pydantic` only. Never import FastAPI, SQLAlchemy, Redis, OpenAI, or HTTP clients into `packages/core`.
- **4 Canonical Models:** UI and agent defaults exclusively use `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, and `gpt-6-astra`.
- **Flat OpenAI Responses API Tool Schemas:** Pass tools as `{"type": "function", "name": "...", "parameters": ...}` without nested `"function": {...}` wrappers.
- **Managed Factories:** Instantiate OpenAI clients via `openai_client_factory.py` and Langfuse via `get_ai_tracing_service()`.

---

## Branching, Commits & Verification Gates

1. **Branch Naming:** `feat/<name>`, `fix/<name>`, `docs/<name>`, `refactor/<name>`
2. **Conventional Commits:** `<type>(<scope>): <concise description>`
3. **Run All 4 Mandatory Verification Gates Before Opening a PR:**
   ```bash
   make verify
   # Runs:
   # 1. uv run ruff check . && uv run ruff format --check .
   # 2. uv run pytest
   # 3. npm --prefix apps/web run test -- --run
   # 4. npm --prefix apps/web run build
   ```
4. **Pull Request Review:** Fill out `.github/PULL_REQUEST_TEMPLATE.md` and confirm CI (Gitleaks, Backend Gates, Frontend Gates, Docker Validation) is 100% green.
