# Changelog

All notable changes to **VeriScholar** are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Multi-Mode Docker Experience:** Default 1-command `docker compose up --build` full stack (PostgreSQL 18 + `pgvector`, Redis 7, FastAPI API with offline TeXLive + XeTeX, React 19 Nginx UI), hot-reload Docker dev overlay (`docker-compose.dev.yml`), infra-only compose (`docker-compose.infra.yml`), and zero-build GHCR compose (`docker-compose.prebuilt.yml`).
- **Container Entrypoint & Automated Seeding:** Added `deploy/entrypoint.sh` with PostgreSQL readiness checks, automatic schema initialization, and idempotent seeding of 12 landmark papers + 4-entity Knowledge Graph (`--if-empty --with-landmark`).
- **GHCR CI/CD Pipeline:** Added `.github/workflows/docker.yml` to validate all compose stacks, build/smoke-test container images on PRs, and publish `ghcr.io/<owner>/verischolar-api` and `verischolar-web` images on `main` and release tags (`v*`).
- **Bilingual Documentation & Product Demo Showcase:** Added Vietnamese `README.vi.md` alongside refreshed English `README.md` featuring an 8-screenshot visual demo gallery (`docs/assets/`) and 2-phase Agentic RAG + 4-layer Hexagonal architecture diagrams.

### Changed
- **Repository Hygiene & Community Focus:** Separated graduation thesis archive (`report-datn/`, `slides-datn/`, thesis scripts) onto dedicated `baocao-datn` branch; pruned outdated early MVP docs, local IDE plugins/hooks, and third-party skills from `main`; scrubbed personal identifiers repo-wide with automated regression tests.
- **Container Dev Proxy:** Added `VITE_API_PROXY_TARGET` support in `apps/web/vite.config.ts` for containerized hot-reload development.
- **BERT Seed Deduplication:** Aligned base BERT title in `scripts/dev/seed.py` with `landmark_papers_seeder.py`.

## [0.2.0] - 2026-12-15

### Added
- **Native Reasoning & Concrete Evidence Trace (`UnifiedReasoningTrace`):** Real-time reasoning stream across `/reading`, `/graph`, `/notes`, and `/writing` with evidence snippets and `SpeculativeFollowUpRunner`.
- **1-Click Grounded Quick Flows:** Grounded Vietnamese/English quick flows and My Library attribution across Reading, Graph, and Writing workspaces.
- **4-Entity Knowledge Graph & PaperDeltaDrawer:** Force-directed Cytoscape canvas with Ego-Graph spotlighting, Louvain community summaries, and rapid cross-paper technical delta comparisons.
- **Agentic LaTeX Writing Studio:** `LatexCoauthorAgent` with `CLSILatexCompiler` (offline `pdflatex` + `xelatex`), E2B MicroVM sandbox integration, automated compile self-healing, and visual Diff Review.
- **Langfuse Observability & Evaluation Suite:** Standardized `<workspace>.<feature>.<action>` trace taxonomy, OpenAI Responses API token/cache accounting, and 4-workspace evaluation datasets.

### Fixed
- SSE keepalive heartbeats and Firefox input-stream error handling in Writing and Notes workspaces.
- Same-origin SSE routing and session hydration race conditions in Deep Reading.
- Hidden compiler cache dot-directories in the Writing workspace file explorer.
