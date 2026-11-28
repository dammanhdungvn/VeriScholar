---
name: langfuse-observability
description: Production Langfuse observability standard, Trace Taxonomy, OpenAI Responses API token/cache accounting, privacy content modes, and forbidden anti-patterns for VeriScholar AI pipelines.
---

# VeriScholar Langfuse Production Observability Standard

Read this skill before adding or modifying **any** LLM call, Embedding call, Retrieval step, Agent loop, Tool call, Background Ingestion job, or Evaluation pipeline in `apps/api/`.

## 1. Mandatory Production Rules (Definition of Done)

Every AI feature change MUST satisfy all 6 invariants before commit:
1. **Single Client Factories Only:**
   - Obtain Langfuse tracing exclusively via `get_ai_tracing_service()` (or injected `ai_tracing: AITracingService`). Never call `Langfuse(...)` outside `apps/api/src/api/services/ai_tracing_service.py`.
   - Obtain OpenAI clients exclusively via `create_async_openai_client(...)` / `create_openai_client(...)` in `apps/api/src/api/services/openai_client_factory.py`.
2. **One Root Trace per Request/Job (`<workspace>.<feature>.<action>`):**
   - Only `ai_tracing.trace(...)` creates a root trace (`is_root=True`).
   - Child spans (`span`, `retriever`, `tool`, `generation`, `embedding`, `guardrail`) MUST NEVER hijack root ownership or overwrite `TRACE_NAME`.
3. **Real-Time Spans Only (Zero Theater Spans):**
   - Wrap the actual execution inside `with` / `async with ai_tracing.<method>(...)`.
   - **FORBIDDEN:** `with ai_tracing.span(...): pass` (0ms post-hoc spans are blocked by CI in `test_architecture_boundary.py`).
4. **Canonical OpenAI Usage & Prompt Cache Accounting:**
   - Extract usage from Responses API, Chat Completions API, and Embeddings API via `extract_openai_usage(...)` and apply via `span.set_normalized_usage(...)` (or `UsageAccumulator` across multi-turn ReAct loops).
   - Streaming Chat Completions fallbacks MUST pass `stream_options={"include_usage": True}`; Responses API streams MUST capture usage from `response.completed`.
5. **1x Idempotent User Pseudonymization & Environment-Aware Content Mode:**
   - Pass raw `user_id` into `ai_tracing.trace(...)` — `pseudonymize_user_id()` hashes it **once** into `usr_<64hex>` for both `TRACE_USER_ID` and `metadata.user_id_hash`. Never pre-hash in callers.
   - Respect `LANGFUSE_CONTENT_MODE`: `full` (default in dev/staging), `redacted` (default in prod — secrets & PII scrubbed, long text truncated with SHA-256 fingerprint, structured technical metadata preserved), `metadata_only` (strict ZDR).
6. **Silent Failure Visibility & Online Quality Scores:**
   - Any caught fallback/error inside an AI pipeline MUST call `span.mark_fallback(reason=..., error_code=...)` or `span.update(level="WARNING"|"ERROR", status_message=...)` and set `fallback_triggered=True` in metadata.
   - Attach online quality scores to the root trace when available (`retrieval_chunk_count`, `retrieval_empty`, `citation_verified_ratio`, `tool_error_count`, `fallback_triggered`, `user_feedback`).

---

## 2. Standard Trace Taxonomy & 5-Stage QC Contract

Every interactive AI assistant turn emits **one root trace** with `session_id = str(thread_id)` (grouping Turn 1..N inside Langfuse Sessions) and wraps **actual execution** inside the **5 uniform QC-readable stages**:

1. `"1. Load Memory (Short & Long Term)"` (`SPAN`) — wraps `ConversationMemoryService.load_turn_memory` and emits `memory_mode` (`"first_turn" | "short_term_only" | "short_and_long_term"`), `short_term_turns_count`, `long_term_digest_used`, `workspace_anchors_count`.
2. `"2. Normalize & Understand Question"` (`SPAN`) — wraps query normalization/coreference resolution; emits child `GENERATION` `"llm.query_rewrite"` **only** when LLM rewrite executes (never 0ms theater spans).
3. `"3. Retrieve Evidence"` (`RETRIEVER`) — wraps vector/graph/note retrieval + child `EMBEDDING` `"rag.query_embedding"` when embedding runs; emits `evidence_count`, `papers_matched`, `isolated_cross_folder_count`, `retrieval_empty`.
4. `"4. Generate Answer & Tools"` (`CHAIN`) — wraps real `GENERATION` (`"llm.response.<model>"`) + real `TOOL` spans (`"tool.<name>"`); captures normalized usage via `extract_openai_usage` and upstream errors via `classify_ai_pipeline_error`.
5. `"5. Verify Quality & Save Memory"` (`SPAN`) — wraps citation/grounding/compile/folder-isolation checks + DB commit + optional `"llm.memory_compaction"` `GENERATION` (Turn 6+), then calls `finalize_qc_trace_verdict(...)` on the root trace.

| Workspace | Root Trace Name | Stage 4 Core Observations |
| :--- | :--- | :--- |
| `/reading` | `reading.chat.turn` | `llm.response.<model>` (`generation`), `tool.<name>` (`tool`), `verification.citations` (in Stage 5) |
| `/notes` | `notes.study.turn` | `llm.response.<model>` (`generation`), dual-layer citation/fact check (in Stage 5) |
| `/graph` | `graph.assistant.turn`, `graph.extraction.document`, `graph.delta.compute` | `llm.response.<model>` (`generation`), `tool.<name>` (`tool`), `graph.llm_extract` (`generation`) |
| `/writing` | `writing.coauthor.turn`, `writing.inline.assist` | `llm.response.<model>` (`generation`), `tool.<name>` (`tool`), `tool.compile_latex` (`tool`) |
| `/discovery` | `discovery.search.query` | `tool.exa_search` (`tool`), `tool.openalex_search` (`tool`), `discovery.ranker` |
| Ingestion | `ingestion.document.pipeline` | `ingestion.parse_layout`, `ingestion.chunk`, `ingestion.embed` (`embedding`), `ingestion.metadata_extract` (`generation`), `ingestion.graph_extract` |
| Eval | `eval.benchmark.run` | `eval.item.<id>`, `eval.llm_judge` (`generation`) |

### QC Failure Attribution & Root Scores (`classify_ai_pipeline_error` + `finalize_qc_trace_verdict`)
- Any caught OpenAI/tool/LaTeX/quality fault MUST pass through `classify_ai_pipeline_error(exc, stage=..., component=...)` and call `span.record_qc_failure(diagnosis)`.
- Canonical `QC_ERROR_CATEGORIES`: `AUTH_API_KEY_INVALID_OR_EXPIRED` (401/403), `BILLING_QUOTA_EXHAUSTED` (429 `insufficient_quota` / 402), `RATE_LIMIT_TRANSIENT` (429 RPM/TPM), `UPSTREAM_TIMEOUT_OR_NETWORK`, `CONTEXT_OR_MODEL_INVALID`, `EMPTY_EVIDENCE_RETRIEVAL`, `FOLDER_ISOLATION_LEAK`, `HALLUCINATION_OR_UNGROUNDED`, `CITATION_MISMATCH_OR_FABRICATED`, `MEMORY_LOST_ACROSS_TURNS`, `LATEX_COMPILE_ERROR`, `TOOL_EXECUTION_ERROR`, `INTERNAL_EXCEPTION`.
- Every assistant root trace MUST finish with `finalize_qc_trace_verdict(root_span, ...)` setting `qc_verdict` (`PASS` | `WARN_DEGRADED` | `FAIL`), `level` (`DEFAULT` | `WARNING` | `ERROR`), scrubbed `status_message`, and `score_trace` values for `qc_passed`, `citation_verified_ratio`, `retrieval_chunk_count`, `tool_error_count`, `memory_retained_flag`.

### Standard Tags (`build_trace_tags`)
- `env:<verischolar-dev|verischolar-prod|test>`
- `workspace:<reading|writing|graph|notes|discovery|ingestion|eval>`
- `model:<resolved_model>`
- `status:<ok|fallback|error>`
- `cache:<hit|miss|na>`

### Standard Metadata Keys (Never Redacted in Any Mode)
`workspace`, `feature`, `route`, `request_id`, `session_id`, `thread_id`, `research_session_id`, `turn_number`, `memory_mode`, `prompt_name`, `prompt_version`, `reasoning_effort`, `document_count`, `tool_calls_count`, `fallback_triggered`, `error_code`, `provider_error_code`, `qc_verdict`, `qc_error_category`, `qc_failed_stage`, `qc_failure_location`, `qc_action_hint`, `ttfb_ms`, `cache_hit_ratio`, `retrieval_chunk_count`, `citation_verified_ratio`.

---

## 3. Canonical Usage Snippet

```python
from api.services.ai_tracing_service import (
    PromptRef,
    UsageAccumulator,
    build_trace_tags,
    extract_openai_usage,
    get_ai_tracing_service,
)

ai_tracing = get_ai_tracing_service()
usage_acc = UsageAccumulator()

with ai_tracing.trace(
    name="reading.chat.turn",
    session_id=session_id,
    user_id=user_id,
    tags=build_trace_tags(workspace="reading", model=model),
    metadata={"workspace": "reading", "feature": "socratic_chat"},
) as root_span:
    with ai_tracing.generation(
        name="agent.socratic.step_1",
        model=model,
        prompt_ref=PromptRef.from_text("socratic_system", system_prompt),
        input=messages,
    ) as gen_span:
        response = await client.responses.create(...)
        usage = extract_openai_usage(response)
        gen_span.set_normalized_usage(usage)
        usage_acc.add(usage)
        gen_span.set_output(final_text)

    root_span.set_metadata(usage_acc.to_metadata())
```

---

## 4. Forbidden Anti-Patterns (Enforced by CI)

- `Langfuse(...)` outside `ai_tracing_service.py` -> **FAILS `test_no_unmanaged_langfuse_clients`**
- `AsyncOpenAI(...)` / `OpenAI(...)` outside `openai_client_factory.py` -> **FAILS `test_no_unmanaged_openai_clients`**
- `with ai_tracing.span(...): pass` -> **FAILS `test_no_empty_theater_spans`**
- Synchronous `ai_tracing.flush()` inside HTTP request handlers (use lifespan `shutdown()` instead).
- Double-hashing `user_id` before passing to `ai_tracing.trace(...)`.
