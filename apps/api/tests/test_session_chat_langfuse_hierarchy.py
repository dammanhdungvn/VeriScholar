"""Unit & integration tests for unified 5-stage QC Langfuse traces, Dual Memory, and 5-paper retrieval in SessionChatService.

Covers:
1. Unified `reading.chat.turn` root trace (`session_id=str(active_thread_id)`) with real Steps 1-5
   and zero legacy `admit_turn`/`sub_query_planner`/`goal_review_merge`/`category_merge` spans.
2. Real child spans (`llm.query_rewrite` only when rewritten via LLM, `rag.query_embedding`,
   `llm.response.<model>`).
3. Dual Memory integration across Turns 1-7 with Turn-5 constraint overwrite preservation.
4. 5-paper balanced retrieval (`MAX_SESSION_DOCUMENTS = 5`) preventing starvation of papers #3-#5.
5. `401 AuthenticationError` classification as `AUTH_API_KEY_INVALID_OR_EXPIRED` + secret scrubbing.
6. Eliminating Ghost Transformer fallback on `crag_abstain = True`.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import httpx
import openai
import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.session import (
    ResearchSessionModel,
    SessionDocumentModel,
    SessionThreadModel,
    SessionTurnModel,
)
from api.db.models.user import UserModel
from api.schemas.session import SessionChatMessageRequest
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    NormalizedUsage,
    QCErrorDiagnosis,
)
from api.services.session_chat_service import (
    AmbiguityType,
    IntentType,
    SessionChatService,
)
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

LEGACY_BANNED_SPAN_NAMES: frozenset[str] = frozenset(
    {
        "session_chat",
        "admit_turn",
        "input_guardrail_scan",
        "anchor_memory_loader",
        "task_decomposer",
        "query_condenser",
        "sub_query_planner",
        "goal_review_merge",
        "category_merge",
        "finalize",
        "tool_discoverer",
        "skills_discovery",
        "skill_router",
        "plan_trigger",
        "embedding_encode",
        "knowledge_base.ragflow",
        "semantic_reranker",
        "crag_confidence_gate",
        "synthesize",
        "turn.closing",
        "bridge_hint_resolver",
        "output_grounding_guardrail",
        "persist_session_turn",
    }
)


class SpySpan:
    """Spy trace/span context manager capturing hierarchical calls & QC metadata."""

    def __init__(
        self,
        name: str,
        as_type: str = "span",
        initial_input: Any = None,
        initial_output: Any = None,
        metadata: dict[str, Any] | None = None,
        parent: "SpySpan | None" = None,
        session_id: str | None = None,
    ) -> None:
        self.name = name
        self.as_type = as_type
        self.session_id = session_id
        self.input_data = initial_input
        self.output_data = initial_output
        self.metadata = dict(metadata or {})
        self.parent = parent
        self.children: list[SpySpan] = []
        self.usage_details: dict[str, int] = {}
        self.scores: list[dict[str, Any]] = []
        self.trace_scores: list[dict[str, Any]] = []
        self.level: str | None = None
        self.status_message: str | None = None
        self.fallback_calls: list[dict[str, Any]] = []
        self.qc_failures: list[QCErrorDiagnosis] = []
        self.entered = False
        self.exited = False

    def __enter__(self) -> "SpySpan":
        self.entered = True
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        self.exited = True
        return False

    async def __aenter__(self) -> "SpySpan":
        return self.__enter__()

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        return self.__exit__(exc_type, exc_val, exc_tb)

    def set_input(self, input_data: Any) -> None:
        self.input_data = input_data

    def set_output(self, output_data: Any) -> None:
        self.output_data = output_data

    def set_metadata(self, metadata: dict[str, Any]) -> None:
        self.metadata.update(metadata)

    def set_usage(
        self,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        reasoning_tokens: int = 0,
        cached_input_tokens: int = 0,
    ) -> None:
        self.usage_details = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens or (prompt_tokens + completion_tokens + reasoning_tokens),
            "reasoning_tokens": reasoning_tokens,
            "cached_input_tokens": cached_input_tokens,
        }

    def set_normalized_usage(self, usage: NormalizedUsage) -> None:
        self.usage_details = usage.to_langfuse_usage_details()

    def mark_fallback(
        self,
        reason: str,
        error_code: str | None = None,
        level: str = "WARNING",
    ) -> None:
        self.fallback_calls.append({"reason": reason, "error_code": error_code, "level": level})
        self.level = level
        self.status_message = reason

    def score(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.scores.append({"name": name, "value": value, "comment": comment, "metadata": metadata})

    def score_trace(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.trace_scores.append(
            {"name": name, "value": value, "comment": comment, "metadata": metadata}
        )

    def record_qc_failure(self, diagnosis: QCErrorDiagnosis) -> None:
        self.qc_failures.append(diagnosis)
        self.level = diagnosis.level
        self.status_message = diagnosis.qc_human_diagnosis
        self.metadata.update(diagnosis.to_metadata())

    def update(self, **kwargs: Any) -> None:
        if "input" in kwargs and kwargs["input"] is not None:
            self.input_data = kwargs["input"]
        if "output" in kwargs and kwargs["output"] is not None:
            self.output_data = kwargs["output"]
        if "metadata" in kwargs and kwargs["metadata"] is not None:
            self.metadata.update(kwargs["metadata"])
        if "usage_details" in kwargs and kwargs["usage_details"] is not None:
            self.usage_details.update(kwargs["usage_details"])
        if "level" in kwargs and kwargs["level"] is not None:
            self.level = kwargs["level"]
        if "status_message" in kwargs and kwargs["status_message"] is not None:
            self.status_message = kwargs["status_message"]


class SpyAITracingService:
    """Spy implementation of AITracingService capturing hierarchical traces and spans."""

    def __init__(self) -> None:
        self.traces: list[SpySpan] = []
        self.spans: list[SpySpan] = []
        self._current_span: SpySpan | None = None

    def trace(
        self,
        name: str,
        session_id: Any = None,
        user_id: Any = None,
        document_id: Any = None,
        metadata: dict[str, Any] | None = None,
        input: Any = None,
        output: Any = None,
        **kwargs: Any,
    ) -> SpySpan:
        meta = dict(metadata or {})
        sid_str = str(session_id) if session_id else None
        if sid_str:
            meta["session_id"] = sid_str
        span = SpySpan(
            name=name,
            as_type="chain",
            initial_input=input,
            initial_output=output,
            metadata=meta,
            session_id=sid_str,
        )
        self.traces.append(span)
        return span

    def span(
        self,
        name: str,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        as_type: str = "span",
        **kwargs: Any,
    ) -> SpySpan:
        span = SpySpan(
            name=name,
            as_type=as_type,
            initial_input=input,
            initial_output=output,
            metadata=metadata,
            parent=self._current_span,
        )
        self.spans.append(span)
        return span

    def generation(
        self,
        name: str,
        model: str | None = None,
        input: Any = None,
        output: Any = None,
        usage_details: dict[str, int] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SpySpan:
        meta = dict(metadata or {})
        if model:
            meta["model"] = model
        span = SpySpan(
            name=name,
            as_type="generation",
            initial_input=input,
            initial_output=output,
            metadata=meta,
            parent=self._current_span,
        )
        if usage_details:
            span.usage_details = usage_details
        self.spans.append(span)
        return span

    def retriever(
        self,
        name: str = "retrieval",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SpySpan:
        return self.span(
            name=name, input=input, output=output, metadata=metadata, as_type="retriever"
        )

    def embedding(
        self,
        name: str = "embedding",
        model: str | None = None,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SpySpan:
        meta = dict(metadata or {})
        if model:
            meta["model"] = model
        return self.span(name=name, input=input, output=output, metadata=meta, as_type="embedding")

    def tool(
        self,
        name: str = "tool",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SpySpan:
        return self.span(name=name, input=input, output=output, metadata=metadata, as_type="tool")

    def guardrail(
        self,
        name: str = "guardrail",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SpySpan:
        return self.span(
            name=name, input=input, output=output, metadata=metadata, as_type="guardrail"
        )


@pytest_asyncio.fixture
async def sample_test_env(
    db_session: AsyncSession,
) -> tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel]:
    user = UserModel(
        id=uuid4(),
        email=f"langfuse_test_{uuid4().hex[:8]}@verischolar.edu",
        hashed_password="pw",
        full_name="Dr. Hierarchy Test",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    sess = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Langfuse Tree Session",
    )
    db_session.add(sess)
    await db_session.flush()

    thread = SessionThreadModel(
        id=uuid4(),
        session_id=sess.id,
        user_id=user.id,
        title="New Chat",
    )
    db_session.add(thread)
    await db_session.flush()

    doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        title="Attention Is All You Need",
        filename="vaswani2017.pdf",
        status="ready",
        access_status="ready",
        content_hash=uuid4().hex,
        page_count=15,
        file_size_bytes=2048,
        parsed_metadata={
            "abstract": "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks."
        },
    )
    db_session.add(doc)
    await db_session.flush()

    link = SessionDocumentModel(
        session_id=sess.id,
        document_id=doc.id,
        display_order=0,
    )
    db_session.add(link)

    chunk = DocumentChunkModel(
        id=uuid4(),
        document_id=doc.id,
        user_id=user.id,
        chunk_index=0,
        page_number=1,
        content="The dominant sequence transduction models are based on recurrent neural networks in an encoder-decoder configuration.",
        embedding=[0.01] * 1536,
        bounding_boxes=[[0.1, 0.1, 0.9, 0.3, 1]],
        content_tsv=func.to_tsvector(
            "english",
            "The dominant sequence transduction models are based on recurrent neural networks",
        ),
    )
    db_session.add(chunk)
    await db_session.commit()

    return user, sess, thread, doc


@pytest.mark.asyncio
async def test_session_chat_emits_full_trace_hierarchy(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify stream_chat emits unified reading.chat.turn with Steps 1-5 and zero legacy spans."""
    from api.adapters.mock_llm import LocalMockOpenAIClient

    user, sess, thread, doc = sample_test_env
    spy = SpyAITracingService()
    chat_service = SessionChatService(
        db=db_session, ai_tracing=spy, openai_client=LocalMockOpenAIClient()
    )

    monkeypatch.setattr(
        chat_service,
        "embedding_service",
        MagicMock(get_embedding=AsyncMock(return_value=[0.01] * 1536)),
    )

    request = SessionChatMessageRequest(
        question="What sequence transduction models are discussed in the paper?",
        scope="multi_paper",
        thread_id=thread.id,
    )

    async def mock_is_disconnected() -> bool:
        return False

    events: list[str] = []
    async for chunk in chat_service.stream_chat(
        session_id=sess.id,
        user_id=user.id,
        request=request,
        is_disconnected=mock_is_disconnected,
    ):
        events.append(chunk)

    assert len(spy.traces) == 1
    root = spy.traces[0]
    assert root.name == "reading.chat.turn"
    assert root.session_id == str(thread.id)
    assert root.metadata.get("research_session_id") == str(sess.id)
    assert root.metadata.get("qc_verdict") in {"PASS", "WARN_DEGRADED"}

    span_names = [s.name for s in spy.spans]

    # Exact 5 standardized QC stages
    for stage_name in (
        QC_STAGE_1_LOAD_MEMORY,
        QC_STAGE_2_NORMALIZE_QUESTION,
        QC_STAGE_3_RETRIEVE_EVIDENCE,
        QC_STAGE_4_GENERATE_ANSWER,
        QC_STAGE_5_VERIFY_AND_SAVE,
    ):
        assert stage_name in span_names, f"Missing QC stage: {stage_name}"

    stage3_span = next(s for s in spy.spans if s.name == QC_STAGE_3_RETRIEVE_EVIDENCE)
    assert stage3_span.as_type == "retriever"

    # Real child spans: rag.query_embedding and llm.response.<model>
    assert "rag.query_embedding" in span_names
    assert any(name.startswith("llm.response.") for name in span_names)
    # Offline deterministic heuristic rewrite must NOT emit a fake llm.query_rewrite span
    assert "llm.query_rewrite" not in span_names

    # Zero legacy theater spans
    for banned in LEGACY_BANNED_SPAN_NAMES:
        assert banned not in span_names, f"Legacy span '{banned}' leaked into trace"
    assert not any(name.startswith(("capability:", "subgraph:")) for name in span_names)
    assert not any(name.endswith((":retrieve", "Synthesizer.run")) for name in span_names)

    # Finalize QC trace verdict scores attached to root trace
    trace_score_names = {s["name"] for s in root.trace_scores}
    assert "qc_passed" in trace_score_names
    assert "retrieval_chunk_count" in trace_score_names


def test_resolve_capability_skill_mapping() -> None:
    """Verify _resolve_capability_skill maps intents & queries to the 6 canonical skills."""
    doc_id1 = uuid4()
    doc_id2 = uuid4()

    skill, synth = SessionChatService._resolve_capability_skill(
        question="Tôi muốn tìm hiểu từ con số 0",
        intent=IntentType.AMBIGUOUS_ROADMAP,
        ambiguity=AmbiguityType.UNDER_SPECIFIED_TARGET,
        interactive_options=[{"id": "A", "label": "Beginner"}],
    )
    assert skill == "socratic_roadmap_elicitation"
    assert synth == "SocraticElicitationSynthesizer.run"

    skill, synth = SessionChatService._resolve_capability_skill(
        question="Công thức Attention(Q, K, V) được tính như thế nào?",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "equation_grounding"
    assert synth == "EquationGroundingSynthesizer.run"

    skill, synth = SessionChatService._resolve_capability_skill(
        question="Tóm tắt mục 1 phần Introduction của tài liệu",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "section_deep_dive"
    assert synth == "SectionDeepDiveSynthesizer.run"

    skill, synth = SessionChatService._resolve_capability_skill(
        question="So sánh sự khác biệt giữa hai mô hình trong các bài báo",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
        target_doc_ids=[doc_id1, doc_id2],
    )
    assert skill == "cross_paper_compare"
    assert synth == "CrossPaperCompareSynthesizer.run"

    skill, synth = SessionChatService._resolve_capability_skill(
        question="Encoder trong Transformer dùng RNN hay LSTM?",
        intent=IntentType.ADVERSARIAL_PRESUPPOSITION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "socratic_critic"
    assert synth == "SocraticCriticSynthesizer.run"

    skill, synth = SessionChatService._resolve_capability_skill(
        question="Tập dữ liệu nào được sử dụng trong phần thực nghiệm?",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "paper_fact_qa"
    assert synth == "PaperFactQASynthesizer.run"


@pytest.mark.asyncio
async def test_stream_options_includes_usage_and_records_tokens(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
) -> None:
    """Verify llm.response.<model> generation span records real token counts and live rewrite emits llm.query_rewrite."""
    user, sess, thread, doc = sample_test_env
    spy = SpyAITracingService()
    chat_service = SessionChatService(db=db_session, ai_tracing=spy)

    request = SessionChatMessageRequest(
        question="Mô hình được huấn luyện trên phần cứng nào?",
        scope="single_paper",
        focused_document_id=doc.id,
        thread_id=thread.id,
    )

    async def mock_is_disconnected() -> bool:
        return False

    captured_payload: dict[str, Any] = {}

    class MockStreamResponse:
        def __init__(self, status_code: int = 200) -> None:
            self.status_code = status_code

        async def aiter_lines(self):
            lines = [
                'data: {"choices":[{"delta":{"content":"Được huấn luyện trên "}}]}',
                'data: {"choices":[{"delta":{"content":"8 GPU NVIDIA P100."}}]}',
                'data: {"choices":[],"usage":{"prompt_tokens":145,"completion_tokens":62,"total_tokens":207}}',
                "data: [DONE]",
            ]
            for line in lines:
                yield line

        async def aread(self) -> bytes:
            return b""

    class MockAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return False

        def stream(self, method: str, url: str, **kwargs):
            nonlocal captured_payload
            captured_payload = kwargs.get("json", {})

            class StreamContext:
                async def __aenter__(self_ctx):
                    return MockStreamResponse(200)

                async def __aexit__(self_ctx, exc_type, exc_val, exc_tb):
                    return False

            return StreamContext()

    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_ret:
        mock_ret.return_value = (
            [
                {
                    "chunk_id": str(uuid4()),
                    "doc_id": str(doc.id),
                    "document_id": str(doc.id),
                    "title": doc.title,
                    "content": "We trained on 8 NVIDIA P100 GPUs.",
                    "page_number": 7,
                    "chunk_index": 5,
                    "rrf_score": 0.9,
                }
            ],
            [
                {
                    "citation_id": "cit_1",
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "page_number": 7,
                    "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 7]],
                    "snippet": "We trained on 8 NVIDIA P100 GPUs.",
                }
            ],
            False,
        )

        with patch("httpx.AsyncClient", MockAsyncClient):
            with patch("api.services.session_chat_service.settings.ENVIRONMENT", "production"):
                with patch("api.services.session_chat_service.settings.OPENAI_API_KEY") as mock_key:
                    mock_key.get_secret_value.return_value = "sk-test-key-12345"
                    events = []
                    async for chunk in chat_service.stream_chat(
                        session_id=sess.id,
                        user_id=user.id,
                        request=request,
                        is_disconnected=mock_is_disconnected,
                    ):
                        events.append(chunk)

    assert captured_payload.get("stream_options") == {"include_usage": True}

    gen_spans = [s for s in spy.spans if s.name.startswith("llm.response.")]
    assert len(gen_spans) >= 1
    gen_span = gen_spans[0]
    assert gen_span.usage_details.get("input") == 145
    assert gen_span.usage_details.get("output") == 62
    assert gen_span.usage_details.get("total") == 207
    assert any(s.name == "llm.query_rewrite" for s in spy.spans)


@pytest.mark.asyncio
async def test_crag_abstain_no_transformer_leak_for_non_transformer_paper(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
) -> None:
    """When crag_abstain is True on a non-Transformer paper, response must reference actual title and abstain cleanly."""
    user, sess, thread, _ = sample_test_env

    resnet_doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        title="ResNet Deep Residual Learning",
        filename="resnet_2015.pdf",
        status="ready",
        access_status="ready",
        content_hash=uuid4().hex,
        page_count=12,
        file_size_bytes=3000,
        parsed_metadata={"abstract": "Deeper neural networks are more difficult to train."},
    )
    db_session.add(resnet_doc)
    await db_session.flush()

    sess_link = SessionDocumentModel(
        session_id=sess.id,
        document_id=resnet_doc.id,
        display_order=1,
    )
    db_session.add(sess_link)
    await db_session.commit()

    spy = SpyAITracingService()
    chat_service = SessionChatService(db=db_session, ai_tracing=spy)

    request = SessionChatMessageRequest(
        question="Số lượng layer và số chiều ẩn của mô hình là bao nhiêu?",
        scope="single_paper",
        focused_document_id=resnet_doc.id,
        thread_id=thread.id,
    )

    async def mock_is_disconnected() -> bool:
        return False

    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_ret:
        mock_ret.return_value = ([], [], True)

        events: list[str] = []
        async for chunk in chat_service.stream_chat(
            session_id=sess.id,
            user_id=user.id,
            request=request,
            is_disconnected=mock_is_disconnected,
        ):
            events.append(chunk)

    full_output = "".join(events)
    tokens = [
        json.loads(line[6:])["token"]
        for line in full_output.splitlines()
        if line.startswith('data: {"token":')
    ]
    answer_text = "".join(tokens)

    assert "ResNet Deep Residual Learning" in answer_text
    assert "Vaswani" not in answer_text
    assert "512" not in answer_text
    assert "28.4" not in answer_text
    assert "Attention Is All You Need" not in answer_text

    # Abstention is clean PASS with no fake llm.response.* generation span
    assert spy.traces[0].metadata.get("qc_verdict") == "PASS"
    assert not any(s.name.startswith("llm.response.") for s in spy.spans)


@pytest.mark.asyncio
async def test_reading_dual_memory_turn_6_compaction_turn_5_overwrite_and_turn_7_recall(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
) -> None:
    """Turn 6 compacts Turn 1 into session_threads; Turn 5 revision supersedes FP16 24GB -> INT8 16GB on Turn 7."""
    from datetime import UTC, datetime, timedelta

    user, sess, thread, doc = sample_test_env

    # Seed 5 prior turns where Turn 1 sets FP16 24GB + notation + Vietnamese, Turn 5 revises to INT8 16GB
    base_time = datetime.now(UTC) - timedelta(minutes=20)
    seed_turns = [
        (
            r"Use GPU FP16 24GB budget, answer in tiếng Việt, and keep notation \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
            r"Đã ghi nhận GPU FP16 24GB, tiếng Việt, và ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
        ),
        (
            "Explain Scaled Dot-Product Attention.",
            "Scaled Dot-Product Attention divides by sqrt(d_k).",
        ),
        ("What is Multi-Head Attention?", "Multi-Head Attention uses h=8 parallel heads."),
        ("How fast is Transformer training?", "Trained on 8 P100 GPUs in 3.5 days."),
        (
            "Đổi ngân sách GPU từ FP16 24GB sang INT8 16GB, giữ nguyên quy ước ký hiệu Turn 1.",
            "Đã cập nhật ngân sách GPU sang INT8 16GB và giữ nguyên ký hiệu & tiếng Việt.",
        ),
    ]
    for idx, (q, a) in enumerate(seed_turns):
        db_session.add(
            SessionTurnModel(
                id=uuid4(),
                user_id=user.id,
                session_id=sess.id,
                thread_id=thread.id,
                question=q,
                answer=a,
                citations=[],
                prompt_tokens=20,
                completion_tokens=20,
                latency_ms=100,
                finish_reason="stop",
                created_at=base_time + timedelta(minutes=idx),
            )
        )
    await db_session.commit()

    captured_agent_calls: list[dict[str, Any]] = []

    async def _fake_responses_create(**kwargs: Any):
        captured_agent_calls.append(kwargs)
        if kwargs.get("stream"):

            async def _stream():
                yield MagicMock(
                    type="response.output_text.delta",
                    delta="Tóm tắt trong ngân sách INT8 16GB [Cite:1|GPU Budget].",
                )
                yield MagicMock(
                    type="response.completed",
                    response=MagicMock(
                        id="resp_t6",
                        usage=MagicMock(input_tokens=180, output_tokens=30, total_tokens=210),
                    ),
                )

            return _stream()
        # Compaction call shouldn't be needed if offline or returns clean digest
        return MagicMock(output_text="")

    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(side_effect=_fake_responses_create)

    spy = SpyAITracingService()
    chat_service = SessionChatService(db=db_session, ai_tracing=spy, openai_client=fake_client)

    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_ret:
        mock_ret.return_value = (
            [
                {
                    "chunk_id": str(uuid4()),
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "content": "We trained the base and big models on 8 NVIDIA P100 GPUs.",
                    "page_number": 7,
                    "chunk_index": 5,
                    "rrf_score": 0.9,
                }
            ],
            [
                {
                    "citation_id": "cit_1",
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "page_number": 7,
                    "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 7]],
                    "snippet": "We trained on 8 NVIDIA P100 GPUs.",
                }
            ],
            False,
        )

        # Execute Turn 6 -> triggers compaction of Turn 1 into session_threads.memory_summary
        async for _ in chat_service.stream_chat(
            session_id=sess.id,
            user_id=user.id,
            request=SessionChatMessageRequest(
                question="What is the WMT14 EN-DE BLEU score?",
                scope="single_paper",
                focused_document_id=doc.id,
                thread_id=thread.id,
            ),
            is_disconnected=AsyncMock(return_value=False),
        ):
            pass

        await db_session.refresh(thread)
        assert thread.memory_summary is not None
        assert thread.memory_summary_turn_count == 1
        assert "FP16 24GB" in thread.memory_summary

        # Execute Turn 7 -> loads Turn 1 digest + verbatim Turns 2..6 (5 turns)
        captured_agent_calls.clear()
        async for _ in chat_service.stream_chat(
            session_id=sess.id,
            user_id=user.id,
            request=SessionChatMessageRequest(
                question="Summarize our constraints and current findings.",
                scope="single_paper",
                focused_document_id=doc.id,
                thread_id=thread.id,
            ),
            is_disconnected=AsyncMock(return_value=False),
        ):
            pass

    stream_call = next(c for c in captured_agent_calls if c.get("stream") is True)
    serialized_input = "\n".join(
        m.get("content")
        if isinstance(m.get("content"), str)
        else json.dumps(m.get("content"), ensure_ascii=False)
        for m in stream_call["input"]
    )
    assert "Long-Term Session Memory Digest" in serialized_input
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in serialized_input
    assert "INT8 16GB" in serialized_input
    assert "WMT14 EN-DE BLEU" in serialized_input

    # Verify Stage 1 metadata recorded short_and_long_term on Turn 7
    stage1_spans = [s for s in spy.spans if s.name == QC_STAGE_1_LOAD_MEMORY]
    assert stage1_spans[-1].metadata.get("memory_mode") == "short_and_long_term"


@pytest.mark.asyncio
async def test_reading_five_paper_balanced_retrieval_prevents_starvation(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With MAX_SESSION_DOCUMENTS=5 attached papers, papers #3-#5 must never be starved."""
    user, sess, _thread, doc1 = sample_test_env

    # Attach 4 more papers (total 5) with distinct benchmark facts
    extra_specs = [
        ("FlashAttention-2", "FlashAttention-2 reaches 225 TFLOPs/s with 72% GPU utilization."),
        ("PagedAttention vLLM", "PagedAttention reduces KV-cache memory waste below 4%."),
        ("QLoRA 4-bit", "QLoRA fine-tunes 65B models on a single 48GB GPU using NF4."),
        (
            "RoFormer RoPE",
            "Rotary Position Embedding encodes relative positions via rotation matrices.",
        ),
    ]
    all_docs = [doc1]
    for idx, (title, text_body) in enumerate(extra_specs, start=1):
        d = DocumentModel(
            id=uuid4(),
            user_id=user.id,
            title=title,
            filename=f"paper_{idx}.pdf",
            status="ready",
            access_status="ready",
            content_hash=uuid4().hex,
            page_count=10,
            file_size_bytes=2048,
        )
        db_session.add(d)
        await db_session.flush()
        db_session.add(
            SessionDocumentModel(session_id=sess.id, document_id=d.id, display_order=idx)
        )
        all_docs.append(d)

    # Seed 40 high-similarity, high-FTS-density chunks each on Paper 1 and Paper 2 (80 dominant chunks total)
    # so unpartitioned global RRF SQL top-30 would fill exclusively with Papers 1 & 2 and starve Papers 3-5.
    for dominant_idx, dominant_doc in enumerate((doc1, all_docs[1]), start=1):
        for j in range(1, 41):
            content_text = f"Paper {dominant_idx} efficiency benchmark memory GPU efficiency benchmark memory GPU section {j}."
            db_session.add(
                DocumentChunkModel(
                    id=uuid4(),
                    document_id=dominant_doc.id,
                    user_id=user.id,
                    chunk_index=j,
                    page_number=2,
                    content=content_text,
                    embedding=[0.95, 0.05] + [0.0] * 1534,
                    bounding_boxes=[[0.1, 0.1, 0.9, 0.3, 2]],
                    content_tsv=func.to_tsvector("english", content_text),
                )
            )

    for d, (_title, text_body) in zip(all_docs[2:], extra_specs[1:], strict=True):
        db_session.add(
            DocumentChunkModel(
                id=uuid4(),
                document_id=d.id,
                user_id=user.id,
                chunk_index=0,
                page_number=1,
                content=f"{text_body} Efficiency benchmark memory GPU.",
                embedding=[0.55, 0.83] + [0.0] * 1534,
                bounding_boxes=[[0.1, 0.1, 0.9, 0.3, 1]],
                content_tsv=func.to_tsvector(
                    "english",
                    f"{text_body} Efficiency benchmark memory GPU",
                ),
            )
        )
    await db_session.commit()

    chat_service = SessionChatService(db=db_session)
    query_vec = [1.0, 0.0] + [0.0] * 1534
    monkeypatch.setattr(
        chat_service,
        "embedding_service",
        MagicMock(get_embedding=AsyncMock(return_value=query_vec)),
    )

    hybrid_rows = await chat_service.retrieve_hybrid_chunks(
        session_id=sess.id,
        user_id=user.id,
        query_text="Compare efficiency benchmark memory GPU across all 5 papers",
        query_embedding=query_vec,
        target_doc_ids=[d.id for d in all_docs],
        limit=10,
    )
    hybrid_doc_ids = {str(c["document_id"]) for c in hybrid_rows}
    for d in all_docs:
        assert str(d.id) in hybrid_doc_ids, f"Paper {d.title} was starved in RRF SQL hybrid_rows!"

    chunks, citations, abstain = await chat_service.retrieve_and_prepare_context(
        session_id=sess.id,
        user_id=user.id,
        question="Compare efficiency benchmark memory GPU across all 5 papers",
        target_doc_ids=[d.id for d in all_docs],
        limit=10,
    )

    assert abstain is False
    assert len(chunks) >= 5
    represented_doc_ids = {str(c["document_id"]) for c in chunks}
    cited_doc_ids = {str(c["document_id"]) for c in citations}
    for d in all_docs:
        assert str(d.id) in represented_doc_ids, f"Paper {d.title} was starved in chunks!"
        assert str(d.id) in cited_doc_ids, f"Paper {d.title} was starved in citations!"

    # Also verify CRAG expansion (has_formula path) retains all 5 papers
    crag_status, crag_chunks, _crag_abstain = await chat_service.evaluate_crag_and_expand(
        candidate_chunks=hybrid_rows,
        is_formula_query=True,
    )
    assert crag_status in ("CORRECT", "AMBIGUOUS_EXPANDED")
    crag_doc_ids = {str(c["document_id"]) for c in crag_chunks}
    for d in all_docs:
        assert str(d.id) in crag_doc_ids, f"Paper {d.title} was dropped by CRAG expansion!"


@pytest.mark.asyncio
async def test_reading_gen_span_closes_on_early_sse_disconnect(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Early SSE client disconnect (.aclose()) mid-Stage-4 must exit llm.response.<model> gen_span cleanly."""
    user, sess, thread, doc = sample_test_env
    spy = SpyAITracingService()

    async def _slow_stream():
        yield SimpleNamespace(type="response.output_text.delta", delta="First partial token")
        await asyncio.sleep(0.05)
        yield SimpleNamespace(
            type="response.output_text.delta", delta="Second token never consumed"
        )

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(return_value=_slow_stream())

    chat_service = SessionChatService(db=db_session, ai_tracing=spy, openai_client=mock_client)
    monkeypatch.setattr("api.services.session_chat_service.settings.ENVIRONMENT", "development")

    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_ret:
        mock_ret.return_value = (
            [
                {
                    "chunk_id": str(uuid4()),
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "content": "Transformer uses multi-head attention.",
                    "page_number": 1,
                    "chunk_index": 0,
                    "rrf_score": 0.9,
                }
            ],
            [
                {
                    "citation_id": "cit_1",
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "page_number": 1,
                    "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 1]],
                    "snippet": "Transformer uses multi-head attention.",
                }
            ],
            False,
        )

        sse_stream = chat_service.stream_chat(
            session_id=sess.id,
            user_id=user.id,
            request=SessionChatMessageRequest(
                question="Explain multi-head attention.",
                scope="single_paper",
                focused_document_id=doc.id,
                thread_id=thread.id,
            ),
            is_disconnected=AsyncMock(return_value=False),
        )
        try:
            async for chunk in sse_stream:
                if "event: token" in chunk:
                    break
        finally:
            await sse_stream.aclose()

    gen_spans = [s for s in spy.spans if s.name.startswith("llm.response.")]
    assert len(gen_spans) == 1
    assert gen_spans[0].entered is True
    assert gen_spans[0].exited is True
    assert spy.traces[0].exited is True


@pytest.mark.asyncio
async def test_reading_outer_qc_handler_records_failure_on_stage2_exception(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
) -> None:
    """Uncaught Stage 2 exception must trigger outer QC handler: FAIL verdict + qc_failed_stage + SSE error."""
    user, sess, thread, doc = sample_test_env
    spy = SpyAITracingService()
    chat_service = SessionChatService(db=db_session, ai_tracing=spy)

    with patch.object(
        chat_service,
        "rewrite_query_bundle",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Unexpected Stage 2 query normalizer crash"),
    ):
        events: list[str] = [
            chunk
            async for chunk in chat_service.stream_chat(
                session_id=sess.id,
                user_id=user.id,
                request=SessionChatMessageRequest(
                    question="What is FlashAttention?",
                    scope="single_paper",
                    focused_document_id=doc.id,
                    thread_id=thread.id,
                ),
                is_disconnected=AsyncMock(return_value=False),
            )
        ]

    combined_sse = "".join(events)
    assert "STREAM_RUNTIME_ERROR" in combined_sse
    root = spy.traces[0]
    assert root.exited is True
    assert root.metadata.get("qc_verdict") == "FAIL"
    assert root.metadata.get("qc_failed_stage") == QC_STAGE_2_NORMALIZE_QUESTION
    assert root.qc_failures
    assert root.qc_failures[0].qc_failed_stage == QC_STAGE_2_NORMALIZE_QUESTION


@pytest.mark.asyncio
async def test_reading_classifies_401_auth_error_and_scrubs_api_key(
    db_session: AsyncSession,
    sample_test_env: tuple[UserModel, ResearchSessionModel, SessionThreadModel, DocumentModel],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """401 AuthenticationError during Stage 4 must emit AUTH_API_KEY_INVALID_OR_EXPIRED with scrubbed secret."""
    user, sess, thread, doc = sample_test_env
    spy = SpyAITracingService()

    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    resp = httpx.Response(status_code=401, request=req)
    auth_exc = openai.AuthenticationError(
        "Incorrect API key provided: sk-proj-reading-secret-1234567890abcdef",
        response=resp,
        body={"error": {"code": "invalid_api_key"}},
    )
    failing_client = MagicMock()
    failing_client.responses = MagicMock()
    failing_client.responses.create = AsyncMock(side_effect=auth_exc)

    chat_service = SessionChatService(db=db_session, ai_tracing=spy, openai_client=failing_client)
    monkeypatch.setattr("api.services.session_chat_service.settings.ENVIRONMENT", "development")
    monkeypatch.setattr(
        "api.services.session_chat_service.settings.OPENAI_API_KEY",
        SecretStr("sk-proj-reading-secret-1234567890abcdef"),
    )

    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_ret:
        mock_ret.return_value = (
            [
                {
                    "chunk_id": str(uuid4()),
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "content": "Transformer relies on self-attention.",
                    "page_number": 1,
                    "chunk_index": 0,
                    "rrf_score": 0.9,
                }
            ],
            [
                {
                    "citation_id": "cit_1",
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "page_number": 1,
                    "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 1]],
                    "snippet": "Transformer relies on self-attention.",
                }
            ],
            False,
        )

        events: list[str] = []
        async for chunk in chat_service.stream_chat(
            session_id=sess.id,
            user_id=user.id,
            request=SessionChatMessageRequest(
                question="What is self-attention?",
                scope="single_paper",
                focused_document_id=doc.id,
                thread_id=thread.id,
            ),
            is_disconnected=AsyncMock(return_value=False),
        ):
            events.append(chunk)

    root = spy.traces[0]
    assert root.metadata.get("qc_verdict") == "FAIL"
    assert root.metadata.get("qc_error_category") == "AUTH_API_KEY_INVALID_OR_EXPIRED"
    assert root.metadata.get("qc_failed_stage") == QC_STAGE_4_GENERATE_ANSWER
    assert "sk-proj-reading-secret-1234567890abcdef" not in json.dumps(root.output_data)

    gen_spans = [s for s in spy.spans if s.name.startswith("llm.response.")]
    assert len(gen_spans) == 1
    assert gen_spans[0].qc_failures
    assert gen_spans[0].qc_failures[0].qc_error_category == "AUTH_API_KEY_INVALID_OR_EXPIRED"
    assert "sk-proj-reading-secret-1234567890abcdef" not in (gen_spans[0].status_message or "")
    assert "OPENAI_AUTH_FAILED" in "".join(events)

    # Failed 401 turns must never pollute session_turns or trigger compaction
    persisted_turn_count = await db_session.scalar(
        select(func.count(SessionTurnModel.id)).where(SessionTurnModel.thread_id == thread.id)
    )
    assert persisted_turn_count == 0
    await db_session.refresh(thread)
    assert thread.memory_summary is None
