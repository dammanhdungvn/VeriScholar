# VeriScholar Scripts Index

Utility scripts for local development, database seeding, verification, and production rollout:

| Script | Purpose | Command |
| :--- | :--- | :--- |
| [`scripts/dev/setup.sh`](./dev/setup.sh) | Bootstrap local native environment (`.env`, `uv sync`, `pnpm install`, PostgreSQL + Redis startup, DB init). | `make setup` |
| [`scripts/dev/seed.py`](./dev/seed.py) | Idempotent seeder for demo scholar account (`dev@verischolar.edu.vn`), 12 landmark papers, chunks, and 4-entity Knowledge Graph (`--if-empty`, `--with-landmark`). | `make seed` |
| [`scripts/dev/seed_landmark_papers.py`](./dev/seed_landmark_papers.py) | Standalone landmark papers & Knowledge Graph seeder for an existing scholar account. | `uv run python scripts/dev/seed_landmark_papers.py` |
| [`scripts/dev/verify.sh`](./dev/verify.sh) | Runs all 4 mandatory verification gates (`ruff`, `pytest`, `vitest`, `vite build`). | `make verify` |
| [`scripts/start-project.sh`](./start-project.sh) | Starts/stops/checks local FastAPI + Vite dev servers (`--stop`, `--status`, `--seed`). | `make dev` |
| [`scripts/verify_gates.sh`](./verify_gates.sh) | Quick verification runner wrapper for CI/local checks. | `bash scripts/verify_gates.sh` |
| [`scripts/backfill_chunk_embeddings.py`](./backfill_chunk_embeddings.py) | Backfills missing 1536-dim vector embeddings on indexed document chunks. | `uv run python scripts/backfill_chunk_embeddings.py` |
| [`scripts/purge_all.py`](./purge_all.py) | Purges test documents and CAS blobs cleanly via REST API (`DELETE /api/v1/documents/{id}`). | `uv run python scripts/purge_all.py` |
| [`scripts/verify_ai_release_gate.py`](./verify_ai_release_gate.py) | Verifies Langfuse AI quality release gate receipt against production thresholds. | `uv run python scripts/verify_ai_release_gate.py` |
| [`scripts/deploy_production.sh`](./deploy_production.sh) | Zero-downtime production deployment helper (migrations, web build, service reload, `/health` check). | `bash scripts/deploy_production.sh` |
| [`scripts/deploy_web.sh`](./deploy_web.sh) | Builds and deploys the static frontend bundle (`apps/web/dist`) to Nginx. | `bash scripts/deploy_web.sh` |
