# Scholarly Conversational Query & Langfuse Tracing Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix conversational query handling in scholarly search (so queries like "Find all the papers about 'RAG' and 'Graph RAG' for me" return valid papers with direct PDFs) and fix Langfuse distributed tracing so all spans inherit session/user context and input/normalized_query are clearly tracked.

**Architecture:** 
1. `QueryDecomposer` strips conversational prefixes/suffixes (English & Vietnamese) and extracts `normalized_query` without conversational stopwords.
2. `ScholarlySearchAdapter` uses `normalized_query` for Jaccard relevance filtering and includes RAG and Graph RAG landmark papers in curated literature.
3. `AITracingService` introduces `contextvars` context propagation so child spans inherit `session_id`, `user_id`, and `tags` across all execution layers, and logs `input`/`output` on `discovery_search`.

**Tech Stack:** FastAPI, Python 3.12, Langfuse Python SDK / OpenTelemetry, Pydantic v2, Pytest.

**Spec:** User request on 2026-11-07: Fix conversational paper search, missing PDFs, missing query/normalized_query in Langfuse, and session/trace attribution.

## Global Constraints
- Zero hardcoded personal machine paths (`/home/dammanhdungvn/...`).
- Strict 6-tier academic priority ranking ladder (Tier 1 to Tier 6) must remain 100% intact.
- Radical Minimalism 80/20 in UI (no clutter, clean badges).
- All 4 Verification Gates must pass with exit code 0 (Ruff, Pytest, Vitest, Vite Build).
- In-Plan VPS Sync Protocol: run `bash scripts/deploy_to_vps.sh --fast` after each task commit.

## Review Focus
1. Conversational noise ("Find all the papers about ... for me") must not contaminate arXiv boolean queries or Jaccard relevance checks.
2. Both RAG and Graph RAG landmark papers must have valid open-access PDF links from arXiv.
3. Langfuse root trace `discovery_search` must have `input` containing `raw_query` and `normalized_query`.
4. All child spans in `session_chat` and `discovery_search` must carry `session_id` and `user_id`.
5. Existing unit test suite (525 tests) must remain green with zero regressions.

---

### Task 1: Conversational Query Normalizer & RAG Landmark Literature

**Files:**
- Modify: `apps/api/src/api/services/query_decomposer.py`
- Modify: `apps/api/src/api/adapters/scholarly_search_adapter.py`
- Test: `apps/api/tests/unit/test_scholarly_conversational_queries.py`

**Steps:**
- [x] Step 1: Write TDD failing tests in `apps/api/tests/unit/test_scholarly_conversational_queries.py` asserting conversational query stripping and RAG/Graph RAG discovery.
- [x] Step 2: Run `uv run pytest apps/api/tests/unit/test_scholarly_conversational_queries.py` to confirm failure (RED).
- [x] Step 3: Implement conversational prefix/suffix stripping, add `find`, `paper`, `papers`, `article`, `show`, `give`, `me`, `please` to `STOPWORDS`, and add `normalized_query: str` to `DecomposedQuery`.
- [x] Step 4: Add Patrick Lewis et al. (2020) and Darren Edge et al. (2024) to `CURATED_SAMPLE_PAPERS` in `scholarly_search_adapter.py`.
- [x] Step 5: Update `_is_relevant_result` in `scholarly_search_adapter.py` to evaluate against `normalized_query` instead of raw conversational text.
- [x] Step 6: Run `uv run pytest apps/api/tests/unit/test_scholarly_conversational_queries.py` to confirm pass (GREEN).
- [x] Step 7: Commit changes and run VPS sync script.

---

### Task 2: Langfuse Distributed Tracing with ContextVars & Session Propagation

**Files:**
- Modify: `apps/api/src/api/services/ai_tracing_service.py`
- Modify: `apps/api/src/api/adapters/scholarly_search_adapter.py`
- Test: `apps/api/tests/unit/test_discovery_langfuse_tracing.py`

**Steps:**
- [ ] Step 1: Write TDD tests in `apps/api/tests/unit/test_discovery_langfuse_tracing.py` asserting `session_id` propagation to child spans and `input`/`output` logging on `discovery_search`.
- [ ] Step 2: Run `uv run pytest apps/api/tests/unit/test_discovery_langfuse_tracing.py` to confirm failure (RED).
- [ ] Step 3: Implement `_active_trace_context` via `contextvars.ContextVar` in `ai_tracing_service.py` so all child spans inherit `session_id`, `user_id`, and `tags`.
- [ ] Step 4: Update `scholarly_search_adapter.py` to pass `input={"raw_query": clean_query, "limit": limit}` to `discovery_search` root trace and set final output.
- [ ] Step 5: Run `uv run pytest apps/api/tests/unit/test_discovery_langfuse_tracing.py` to confirm pass (GREEN).
- [ ] Step 6: Commit changes and run VPS sync script.

---

### Task 3: Whole-Suite Verification across 4 Verification Gates

**Files:**
- All touched files

**Steps:**
- [ ] Step 1: Run Gate 1 (Ruff): `uv run ruff check . && uv run ruff format --check .`
- [ ] Step 2: Run Gate 2 (Pytest): `uv run pytest` across all backend test suites.
- [ ] Step 3: Run Gate 3 (Vitest): `npm --prefix apps/web run test:run`.
- [ ] Step 4: Run Gate 4 (Vite Build): `npm --prefix apps/web run build`.
- [ ] Step 5: Commit any formatting or doc updates and execute VPS sync.
