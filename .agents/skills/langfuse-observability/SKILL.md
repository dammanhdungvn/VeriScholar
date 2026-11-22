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

## 2. Standard Trace Taxonomy

| Workspace | Root Trace Name | Child Observations |
| :--- | :--- | :--- |
| `/reading` | `reading.chat.turn` | `rag.query_rewrite`, `rag.hybrid_retrieve` (`retriever`), `rag.rerank_and_expand`, `agent.socratic.step_<n>` (`generation`), `tool.<name>` (`tool`), `verification.citations` (`guardrail`) |
| `/writing` | `writing.coauthor.turn`, `writing.inline.assist` | `agent.latex_coauthor.step_<n>` (`generation`), `tool.<name>` (`tool`), `sandbox.latex_compile` (`tool`) |
| `/graph` | `graph.assistant.turn`, `graph.extraction.document`, `graph.delta.compute` | `graph.retrieve_subgraph` (`retriever`), `agent.graph.step_<n>` (`generation`), `tool.<name>` (`tool`), `graph.llm_extract` (`generation`) |
| `/discovery` | `discovery.search.query` | `tool.exa_search` (`tool`), `tool.openalex_search` (`tool`), `discovery.ranker` |
| `/notes` | `notes.synthesize`, `notes.summary` | `notes.llm_generate` (`generation`) |
| Ingestion | `ingestion.document.pipeline` | `ingestion.parse_layout`, `ingestion.chunk`, `ingestion.embed` (`embedding`), `ingestion.metadata_extract` (`generation`), `ingestion.graph_extract` |
| Eval | `eval.benchmark.run` | `eval.item.<id>`, `eval.llm_judge` (`generation`) |

### Standard Tags (`build_trace_tags`)
- `env:<verischolar-dev|verischolar-prod|test>`
- `workspace:<reading|writing|graph|notes|discovery|ingestion|eval>`
- `model:<resolved_model>`
- `status:<ok|fallback|error>`
- `cache:<hit|miss|na>`

### Standard Metadata Keys (Never Redacted in Any Mode)
`workspace`, `feature`, `route`, `request_id`, `prompt_name`, `prompt_version`, `reasoning_effort`, `document_count`, `tool_calls_count`, `fallback_triggered`, `error_code`, `ttfb_ms`, `cache_hit_ratio`, `retrieval_chunk_count`, `citation_verified_ratio`.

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
