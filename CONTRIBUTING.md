# Contributing to VeriScholar

Thank you for your interest in contributing to **VeriScholar**! We are building an open-source, verifiable, citation-grounded research and writing platform for researchers, scientists, and students worldwide.

This guide outlines our development workflow, environment setup, coding conventions, and pull request review process.

---

## Code of Conduct

Everyone contributing to VeriScholar is expected to adhere to our [Code of Conduct](CODE_OF_CONDUCT.md). Please report any unacceptable behavior privately via GitHub Security Advisories or maintainer channels.

---

## Prerequisites

Before setting up VeriScholar locally, ensure you have the following installed on your machine:

- **Python 3.12+**
- **[uv](https://docs.astral.sh/uv/)** (recommended Python package and project manager)
- **Node.js 22+** & **npm** (or **[pnpm](https://pnpm.io/)**)
- **Docker & Docker Compose** (for PostgreSQL 18 with `pgvector` and Redis 7)
- *(Optional)* **TeXLive** (required only if you plan to compile LaTeX documents locally without containerization: `pdflatex`, `latexmk`, `booktabs`)

---

## Getting Started

You can run VeriScholar using either the **Native Development Setup** or the **All-In-One Docker Compose (`--profile full`)**.

### Option A: Native Development Setup (Recommended)

1. **Clone the Repository**:
   ```bash
   git clone https://github.com/dammanhdungvn/VeriScholar.git
   cd VeriScholar
   ```

2. **Run One-Command Setup**:
   ```bash
   make setup
   ```
   *Alternatively*: `bash scripts/dev/setup.sh`. This script installs all Python dependencies across the monorepo via `uv sync`, installs frontend packages in `apps/web` via `npm install`, and links `.env.example` to `apps/api/.env`.

3. **Start Local Infrastructure**:
   ```bash
   docker compose up -d
   ```
   This spins up PostgreSQL 18 with `pgvector` and Redis 7.

4. **Seed Realistic Academic Data**:
   ```bash
   make seed
   ```
   *Alternatively*: `uv run python scripts/dev/seed.py`.  
   This populates your local database with landmark academic papers, pre-computed vector embeddings, knowledge graph nodes, and default developer credentials:
   - **Email**: `dev@verischolar.edu.vn`
   - **Password**: `ScholarDev@123456`

5. **Start Development Servers**:
   ```bash
   make dev
   ```
   *Alternatively*: `bash scripts/start-project.sh`.  
   This launches both the FastAPI backend (`http://localhost:8000`) and the Vite React frontend (`http://localhost:5173`).

---

### Option B: All-In-One Docker Compose (`--profile full`)

If you prefer to run everything inside containers without installing Python or Node.js locally:

```bash
docker compose --profile full up --build
```

This launches:
- PostgreSQL 18 with `pgvector`
- Redis 7
- FastAPI Backend container with TeXLive support enabled
- React 19 Frontend container served via Nginx with unbuffered SSE streaming

Once containers are up, access the platform at `http://localhost:5173` and log in with `dev@verischolar.edu.vn` / `ScholarDev@123456`.

---

## Zero-Cost Local Development (`LLM_PROVIDER=mock`)

VeriScholar provides a zero-key mock development mode so contributors can test the entire platform without paid external API keys:

- In your `.env` file, set `LLM_PROVIDER=mock`.
- All 3 AI assistants (`/reading`, `/graph`, `/writing`) will stream realistic, deterministic academic responses, 2D bounding-box citations, and LaTeX diffs without contacting OpenAI.
- If you configure a real OpenAI key (either via your user profile Bring-Your-Own-Key setting or `OPENAI_API_KEY` in `.env`), the system automatically upgrades to the real OpenAI Responses API.

---

## Repository Architecture

Please read our [Architecture Guide](docs/ARCHITECTURE.md) before writing code. Key principles:

- **Hexagonal Isolation (`packages/core`)**: The business domain core must remain pure Python and Pydantic. Never import FastAPI, SQLAlchemy, or I/O libraries into `packages/core`.
- **4 Canonical Models**: VeriScholar exclusively uses canonical flagship models: `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, and `gpt-6-astra`. Do not introduce deprecated or unapproved model names.
- **Flat Tool Schemas**: Tools passed to OpenAI Responses API must follow flat schemas (`{"type": "function", "name": "...", "parameters": ...}`).

---

## Development Workflow & Conventional Commits

1. **Branch Naming**:
   - `feat/feature-name`
   - `fix/bug-description`
   - `docs/topic-name`
   - `refactor/scope-name`

2. **Conventional Commits**:
   Commit messages must follow the [Conventional Commits](https://www.conventionalcommits.org/) specification:
   ```text
   <type>(<scope>): <short description>

   [optional body]
   ```
   Examples:
   - `feat(reading): add multi-source open-access resolver for arXiv papers`
   - `fix(graph): prevent force layout node overlap on dense clusters`
   - `docs(oss): update contributor onboarding guide`

---

## The 4 Verification Gates

Before submitting a Pull Request, all 4 verification gates must pass with **100% exit code 0**. You can run them all in one command:

```bash
bash scripts/dev/verify.sh
```

Or execute each gate individually:

1. **Gate 1 — Python Linter & Formatter**:
   ```bash
   uv run ruff check . && uv run ruff format --check .
   ```
2. **Gate 2 — Backend & Architecture Boundary Tests**:
   ```bash
   uv run pytest
   ```
3. **Gate 3 — Frontend Unit Tests**:
   ```bash
   npm --prefix apps/web run test -- --run
   ```
4. **Gate 4 — Frontend Production Build**:
   ```bash
   npm --prefix apps/web run build
   ```

---

## Submitting a Pull Request

1. Push your branch to your GitHub fork.
2. Open a Pull Request targeting `main`.
3. Complete all fields in the [Pull Request Template](.github/PULL_REQUEST_TEMPLATE.md).
4. Verify that CI passes on GitHub Actions.
5. Address code review feedback promptly and thoughtfully.

Thank you for contributing to VeriScholar!
