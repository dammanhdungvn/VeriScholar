# Spec 12 — Open-Source Readiness & Contributor Onboarding Design

> **Status:** Approved  
> **Target Branch:** `main`  
> **Primary Audience:** External open-source contributors, maintainers, and self-hosters

---

## 1. Intent & Why

VeriScholar has matured into a working 4-space academic research platform (`/reading`, `/graph`, `/writing`, `/search`) with automated 2-tier CI quality gates. However, the `main` branch currently carries private development defaults (personal emails, hardcoded VPS IP and domain, stale `.env.example` keys, duplicate `apps/api/.env.example`, mismatched root `package.json` license) and lacks standard open-source community files, human-centric contributor documentation, and a zero-API-key local experience.

This design transforms `main` into a welcoming, self-contained, production-grade open-source repository where an external developer can:
1. Understand repository governance, contribution workflow, and security policy within minutes.
2. Clone and run the entire stack locally—including AI assistants (`/reading`, `/graph`, `/writing`), realistic sample papers, and LaTeX compilation—without needing paid external API keys or private credentials.
3. Read clear, English-language architectural boundaries and pass all 4 verification gates before opening a Pull Request.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Complete GitHub Community Standards:** Provide `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `.github/ISSUE_TEMPLATE/` (bug report & feature request forms + config), and `.github/PULL_REQUEST_TEMPLATE.md` in clean, standard international English.
- **Human-Friendly Architecture Guide:** Add `docs/ARCHITECTURE.md` explaining the Hexagonal Monorepo (`packages/core`, `apps/api`, `apps/web`), the 4 verification gates, and repository directory roles without requiring AI-harness familiarity.
- **OSS Hygiene & Credential Scrubbing:** Remove hardcoded personal emails (`dungdam.gg15@gmail.com`), personal domain defaults (`verischolar.duckdns.org`), and hardcoded VPS IP (`48.193.46.15`) from production configs, templates, CI/CD, and seed/deploy scripts; consolidate to one root `.env.example`; align root `package.json` metadata (`MIT` license, functional `test` script).
- **Zero-API-Key Dev Experience (`LLM_PROVIDER=mock` + `make seed`):** Support seamless mock AI streaming when `LLM_PROVIDER=mock` and no real OpenAI key (BYOK or `OPENAI_API_KEY`) is configured across all 3 AI assistants and session SSE streams, plus one-command idempotent seeding (`make seed` / `scripts/start-project.sh --seed`) using `dev@verischolar.edu.vn`.
- **Optional Full-Stack Docker Compose (`--profile full`):** Extend `docker-compose.yml` with a `full` profile (`docker compose --profile full up --build`) reusing `deploy/Dockerfile.api` and `deploy/Dockerfile.web` with auto-seeding and container LaTeX support so contributors with only Docker can run every workspace end-to-end.

### Non-Goals
- Rewriting or translating existing Vietnamese graduation thesis documents inside `report-datn/` or internal agent rules inside `.agents/`.
- Setting up GitHub Codespaces / `.devcontainer`, Dependabot, or automated release changelog pipelines (deferred to future post-launch work).
- Removing maintainer VPS deployment capability (`scripts/deploy_to_vps.sh` and `scripts/sync_db_to_vps.py` remain functional when configured via environment variables).
- Changing any of the 4 canonical OpenAI models (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`) or flat Responses API tool schemas.

### Anti-Goals
- **Breaking existing CI or local tests:** Existing tests in `apps/api/tests/` and `apps/web/` must continue passing 100%.
- **Blocking BYOK / real API keys when `.env.example` uses `mock`:** A user who starts with `LLM_PROVIDER=mock` from `.env.example` and later configures BYOK in the UI or `OPENAI_API_KEY` in `.env` must automatically get real LLM calls without having to troubleshoot `.env` flags.
- **Silent mock responses in production:** `LLM_PROVIDER=mock` must fail fast during settings validation if `ENVIRONMENT == "production"`.
- **Bloating Tier-2 CI Docker builds:** Default `docker build` for `deploy/Dockerfile.api` stays lean; optional TeXLive installation is controlled via build-arg.
- **Documentation drift / broken markdown links:** All new `.md` files must pass `test_no_forbidden_absolute_file_urls` and `test_no_broken_relative_links_in_markdown` in `apps/api/tests/test_architecture_boundary.py`.

---

## 3. Constraints

1. **4 Mandatory Verification Gates must remain 100% green:**
   - Gate 1: `uv run ruff check . && uv run ruff format --check .`
   - Gate 2: `uv run pytest` (including `test_architecture_boundary.py` invariants on `docs/specs/0*.md` count = 10, `docs/PRD/0*.md` count = 9, Nginx SSE fragments, `deploy/Dockerfile.api` volume `/app/data/cas`, and valid relative Markdown links).
   - Gate 3: `npm --prefix apps/web run test -- --run`
   - Gate 4: `npm --prefix apps/web run build`
2. **Hexagonal Domain Isolation:** All LLM provider resolution and mock adapters live inside `apps/api/`, never inside `packages/core/src/core/domain/` or `ports/`.
3. **Canonical Models & Tool Schemas:** UI and defaults remain pinned exclusively to `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, and `gpt-6-astra`.
4. **English for Community & UI Controls:** All root community governance files, Issue/PR templates, `.env.example` comments, and `docs/ARCHITECTURE.md` must be written in clear international English.

---

## 4. Approaches Considered & Chosen

| Approach | Summary | Trade-Offs |
| :--- | :--- | :--- |
| **A (Chosen): Community Pack + Hygiene + Key-Aware `mock` LLM + `full` Docker Profile** | Delivers GitHub community files, `docs/ARCHITECTURE.md`, OSS hygiene cleanup, single `.env.example`, key-aware `LLM_PROVIDER=mock`, `make seed`, and Docker `full` profile (with auto-seed & `INSTALL_TEXLIVE` arg). | Eliminates every barrier for external contributors (governance, zero-secret cleanliness, zero-cost AI trial, containerized full stack) without `.devcontainer` or Dependabot churn. |
| **B: Docs & Hygiene Only** | Adds `CONTRIBUTING.md`, templates, `ARCHITECTURE.md`, and cleans `.env.example`/hardcoded personal strings. Skips `mock` LLM and Docker full profile. | Faster, but contributors without paid API keys or local toolchains hit immediate errors (`401 Unauthorized` on chats). |
| **C: Full Container Platform (+ DevContainer & Dependabot)** | Approach A plus `.devcontainer/devcontainer.json`, `CHANGELOG.md`, release workflow, and Dependabot. | Heavier maintenance surface before external community traction justifies it. |

**Decision:** Approach A was chosen.

---

## 5. Detailed Design Decisions

### Workstream 1 — GitHub Community Governance & Contributor Architecture Docs
1. **Root Governance Files (English):**
   - `CONTRIBUTING.md`: Prerequisites (`Python 3.12+`, `uv`, `Node 22+`, `pnpm`, `Docker`, optional `TeXLive`), quickstart (`make setup`, `make seed`, `make dev`, plus Docker-only `--profile full`), seeded login credentials (`dev@verischolar.edu.vn` / `ScholarDev@123456`), branching & Conventional Commits, PR checklist, and running the 4 Verification Gates (`scripts/dev/verify.sh`).
   - `CODE_OF_CONDUCT.md`: Contributor Covenant v2.1 referencing GitHub Discussions/Issues and security reporting channel.
   - `SECURITY.md`: Supported branch (`main`), private vulnerability reporting via GitHub Security Advisories, and CI Gitleaks secret protection.
2. **GitHub Templates:**
   - `.github/ISSUE_TEMPLATE/bug_report.yml`: Structured YAML form (affected workspace, reproduction steps, local vs Docker, logs).
   - `.github/ISSUE_TEMPLATE/feature_request.yml`: Structured YAML form (problem statement, proposal, affected workspace).
   - `.github/ISSUE_TEMPLATE/config.yml`: Blank issues disabled with pointers to Documentation & Discussions.
   - `.github/PULL_REQUEST_TEMPLATE.md`: Summary, linked issue, change type, verification gates checklist.
3. **Human Architecture Guide (`docs/ARCHITECTURE.md`):**
   - Visual Mermaid system overview diagram (React 19 SPA -> Nginx/Vite Proxy -> FastAPI API Adapters -> `packages/core` Domain -> PostgreSQL 18 + pgvector / Redis 7 / Local CAS Storage).
   - Monorepo map clarifying `packages/core`, `apps/api`, `apps/web`, `deploy/`, and `report-datn/` (archival academic thesis directory, outside normal app PR scope).
   - Explanation of Hexagonal boundaries and `test_architecture_boundary.py`.
4. **Root `package.json` & `README.md` Alignment:**
   - Fix root `package.json`: `"license": "MIT"`, `"test": "bash scripts/dev/verify.sh"`, `"seed": "uv run python scripts/dev/seed.py"`.
   - Update `README.md` Quickstart and Contributing sections to link to `CONTRIBUTING.md`, `docs/ARCHITECTURE.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, and remove references to deleted `apps/api/.env.example`.

### Workstream 2 — OSS Hygiene, CI Fork-Safety & Environment Consolidation
1. **Single `.env.example` Source of Truth *(Builder Call)*:**
   - Delete duplicate stale `apps/api/.env.example`. Root `.env.example` + symlink `apps/api/.env -> ../../.env` (already managed by `scripts/dev/setup.sh` and `scripts/start-project.sh`) becomes the sole configuration pattern.
   - Overhaul root `.env.example`: English comments, `VITE_APP_TITLE="VeriScholar — Academic Research & Writing Assistant"`, `APP_PUBLIC_URL=http://localhost:5173`, `JWT_SECRET_KEY=change-me-to-a-random-32-byte-secret-in-production`, `BYOK_ENCRYPTION_KEY=0000000000000000000000000000000000000000000000000000000000000000` (dev placeholder), `LANGFUSE_ENABLED=false`, `LLM_PROVIDER=mock`, `OPENAI_MODEL=gpt-6-luna`, and explicit `EXA_API_KEY=` placeholder.
2. **Scrub Personal Domain, Email & VPS IP Defaults:**
   - `apps/api/src/api/core/config.py`, `email_service.py`, `email_templates.py`: Change default `APP_PUBLIC_URL` / `app_url` from `"https://verischolar.duckdns.org"` to `"http://localhost:5173"`.
   - `scripts/dev/seed_landmark_papers.py`: Default target user email changes from `["dungdam.gg15@gmail.com", "dev@verischolar.edu.vn"]` to `["dev@verischolar.edu.vn"]` (preserving `--email` CLI flag).
   - `apps/api/src/api/scripts/seed_large_library.py`: Default `TARGET_USER_EMAIL` changes to `"dev@verischolar.edu.vn"` (preserving `--email` CLI flag; tests using `dungdam.gg15@gmail.com` explicitly pass or create that user in their own test fixture).
   - `scripts/deploy_to_vps.sh` & `scripts/sync_db_to_vps.py`: Remove hardcoded IP `48.193.46.15` and domain `verischolar.duckdns.org`; read `SSH_HOST` and `PUBLIC_URL` from environment variables. In `deploy_to_vps.sh`, if `SSH_HOST` is unset (especially in `--fast` post-commit mode), print an informational message and exit `0` gracefully.
   - `apps/web/src/features/auth/components/SocialConnectModal.tsx`: Replace hardcoded `https://verischolar.duckdns.org` with dynamic `window.location.origin` (falling back to `http://localhost:5173`).
3. **Fork-Safe CI/CD & Generic Nginx Production Config *(Builder Call)*:**
   - `.github/workflows/cd.yml`: Gate CD job with `if: github.repository == 'dammanhdungvn/VeriScholar'` and move hardcoded URL into `vars.DEPLOY_PUBLIC_URL` (with safe check) so community forks pushing to `main` never fail on maintainer-only CD steps.
   - `deploy/nginx/production-host.conf`: Replace personal domain references with template/example domain `verischolar.example.org` (and explanatory comments) while preserving all required SSE `location` fragments asserted by `test_deployment_configs_and_nginx_sse_routes`.

### Workstream 3 — Key-Aware `mock` LLM & One-Command Seeding
1. **Precedence & Scope of `LLM_PROVIDER=mock` *(User-Confirmed Decision)*:**
   - Extend `Settings.LLM_PROVIDER` in `apps/api/src/api/core/config.py` to `Literal["mock", "docker-model-runner", "openai", "gemini", "ollama"]`.
   - **Auto-upgrade precedence:** When `LLM_PROVIDER == "mock"`, assistants check whether a real non-empty OpenAI key is available (via user BYOK stored in `UserApiKeyRepository` or `settings.OPENAI_API_KEY`).
     - If a real API key exists -> use the real OpenAI Responses / Chat API automatically.
     - If no API key exists -> activate the mock adapter cleanly instead of sending empty/invalid `"None"` keys and crashing with `401 Unauthorized`.
   - **Production guard:** If `ENVIRONMENT == "production"` and `LLM_PROVIDER == "mock"`, raise a `ValueError` in `Settings` model validation so mock mode can never run in production.
2. **Scope Across Workspaces & Pipelines:**
   - Implement `apps/api/src/api/adapters/mock_llm.py` providing deterministic async SSE generators for:
     - **Deep Reading (`SessionChatService`):** `stream_chat` (5-layer pedagogical structure + `[Cite:...]` tag grounded to chunks in the active document if present), plus clean mock streams in `stream_context_table` and `stream_summary` when no key is set.
     - **Knowledge Graph (`GraphAgent`):** Realistic conceptual synthesis referencing nodes/papers in the user's graph and emitting valid canvas navigation events (`reasoning`, `delta`, `done`).
     - **LaTeX Coauthor (`LatexCoauthorAgent`):** Realistic academic coauthor stream proposing a valid `booktabs`/BibTeX LaTeX diff snippet compatible with `/writing`'s Diff Review panel.
   - Note: `EmbeddingService` (returns `None` via `get_embedding_service()`), `LLMGroundedSummarizer` (falls back to `HeuristicGroundedSummarizer`), and `TechnicalDeltaService` (already falls back heuristically) already degrade cleanly without an API key; verify edge cases where empty `OPENAI_API_KEY` might leak `"None"` string instead of `None`.
3. **One-Command Seeding (`make seed` & `--seed`):**
   - Refactor `scripts/dev/seed.py` to store CAS blobs under `settings.STORAGE_DIR` (instead of hardcoding `ROOT_DIR / "storage" / "blobs"`), ensuring consistency across host and Docker runs.
   - Add `seed:` target to `Makefile` running `seed.py` and `seed_landmark_papers.py --email dev@verischolar.edu.vn`.
   - Add `--seed` flag to `scripts/start-project.sh` for optional one-step bootstrap + seed.

### Workstream 4 — Full-Stack Docker Compose Profile (`--profile full`)
1. **Storage Config & Container Build Updates *(User-Confirmed + Builder Calls)*:**
   - In `apps/api/src/api/core/config.py`, support `CAS_STORAGE_ROOT` or `STORAGE_DIR` seamlessly so `Dockerfile.api`'s `/app/data/cas` volume matches `settings.STORAGE_DIR` when running inside Docker.
   - In `deploy/Dockerfile.api`:
     - Add `ARG INSTALL_TEXLIVE=false`. Only when `true`, install lean TeX packages (`texlive-latex-base`, `texlive-latex-recommended`, `texlive-fonts-recommended`, `latexmk`) so CI Tier-2 keeps fast default image builds while `--profile full` enables `/writing` PDF compilation inside Docker.
     - Copy `scripts/dev` and `data/papers` into the image alongside `packages/core` and `apps/api`, and configure `STORAGE_DIR=/app/data/cas`.
2. **Extend `docker-compose.yml`:**
   - Keep `postgres` and `redis` unprofiled so `docker compose up -d` continues serving host local development.
   - Add `api` and `web` services under `profiles: ["full"]`:
     - `api`: builds `deploy/Dockerfile.api` with `INSTALL_TEXLIVE: "true"`, receives `DATABASE_URL` pointing to `@postgres:5432`, `REDIS_URL=redis://redis:6379/0`, `LLM_PROVIDER=${LLM_PROVIDER:-mock}`, `OPENAI_API_KEY=${OPENAI_API_KEY:-}`, mounts `verischolar-cas-data:/app/data/cas`, and executes idempotent DB bootstrap + conditional dev seed (`AUTO_SEED_DEV_DATA=true` when `users` table is empty) before starting `uvicorn`.
     - `web`: builds `deploy/Dockerfile.web`, exposes `5173:80`, depends on `api`, leveraging `deploy/nginx/verischolar.conf` unbuffered SSE proxy routes to `http://api:8000`.

---

## 6. What's Left to the Builder

- Exact prose of `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, YAML Issue/PR templates, and `docs/ARCHITECTURE.md` (must satisfy `test_no_broken_relative_links_in_markdown` and zero `file:///` links).
- Exact SSE event payloads and canned Markdown/LaTeX mock content in `apps/api/src/api/adapters/mock_llm.py`, verified against existing frontend SSE parsers and backend integration tests.
- Checking `apps/api/tests/test_config.py` (or related settings tests) before adjusting `Settings` validators to keep 100% compatibility with existing test assertions.
- Building and smoke-testing `docker compose --profile full config` / build verification alongside all 4 mandatory verification gates.
