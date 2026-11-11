"""Unit & integration tests for Langfuse hierarchical trace tree in SessionChatService.

Covers:
1. Hierarchical Langfuse trace tree (admit_turn, task_decomposer, tool_discoverer,
   plan_trigger, capability:<skill>, subgraph:<skill>, synthesize, turn.closing).
2. Canonical 16-field RAGFlow schema in knowledge_base.ragflow retriever observation.
3. Skill routing (_resolve_capability_skill) mapping 6 canonical skills to synthesizers.
4. Real token usage extraction via stream_options: {"include_usage": True}.
5. Eliminating Ghost Transformer fallback on crag_abstain = True for non-Transformer documents.
"""

import json
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.db.models.user import UserModel
from api.schemas.session import SessionChatMessageRequest
from api.services.session_chat_service import (
    AmbiguityType,
    IntentType,
    SessionChatService,
)
from sqlalchemy.ext.asyncio import AsyncSession


class SpySpan:
    """Spy trace/span context manager capturing hierarchical calls."""

    def __init__(
        self,
        name: str,
        as_type: str = "span",
        initial_input: Any = None,
        initial_output: Any = None,
        metadata: dict[str, Any] | None = None,
        parent: "SpySpan | None" = None,
    ) -> None:
        self.name = name
        self.as_type = as_type
        self.input_data = initial_input
        self.output_data = initial_output
        self.metadata = metadata or {}
        self.parent = parent
        self.children: list[SpySpan] = []
        self.usage_details: dict[str, int] = {}
        self.scores: list[dict[str, Any]] = []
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
    ) -> None:
        self.usage_details = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens or (prompt_tokens + completion_tokens + reasoning_tokens),
            "reasoning_tokens": reasoning_tokens,
        }

    def score(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.scores.append({"name": name, "value": value, "comment": comment, "metadata": metadata})

    def update(self, **kwargs: Any) -> None:
        if "input" in kwargs and kwargs["input"] is not None:
            self.input_data = kwargs["input"]
        if "output" in kwargs and kwargs["output"] is not None:
            self.output_data = kwargs["output"]
        if "metadata" in kwargs and kwargs["metadata"] is not None:
            self.metadata.update(kwargs["metadata"])
        if "usage_details" in kwargs and kwargs["usage_details"] is not None:
            self.usage_details.update(kwargs["usage_details"])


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
        if session_id:
            meta["session_id"] = str(session_id)
        span = SpySpan(
            name=name,
            as_type="chain",
            initial_input=input,
            initial_output=output,
            metadata=meta,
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
    ) -> SpySpan:
        return self.span(
            name=name, input=input, output=output, metadata=metadata, as_type="retriever"
        )

    def guardrail(
        self,
        name: str = "guardrail",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> SpySpan:
        return self.span(
            name=name, input=input, output=output, metadata=metadata, as_type="guardrail"
        )


@pytest_asyncio.fixture
async def sample_test_env(
    db_session: AsyncSession,
) -> tuple[UserModel, ResearchSessionModel, DocumentModel]:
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
    )
    db_session.add(chunk)
    await db_session.commit()

    return user, sess, doc


@pytest.mark.asyncio
async def test_session_chat_emits_full_trace_hierarchy(
    db_session: AsyncSession, sample_test_env: tuple[UserModel, ResearchSessionModel, DocumentModel]
) -> None:
    """Verify that stream_chat emits the full hierarchical Langfuse trace tree.

    admit_turn -> task_decomposer -> tool_discoverer -> plan_trigger ->
    capability:<skill> -> subgraph:<skill> -> retrieve (ragflow with 16 fields) ->
    synthesize -> turn.closing
    """
    user, sess, doc = sample_test_env
    spy = SpyAITracingService()
    chat_service = SessionChatService(db=db_session, ai_tracing=spy)

    request = SessionChatMessageRequest(
        question="Tóm tắt nội dung chính của bài báo?",
        scope="multi_paper",
    )

    async def mock_is_disconnected() -> bool:
        return False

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
                    "content": "Attention Is All You Need introduces Transformer.",
                    "page_number": 1,
                    "chunk_index": 0,
                    "rrf_score": 0.85,
                    "similarity": 0.85,
                }
            ],
            [
                {
                    "citation_id": "cit_1",
                    "document_id": str(doc.id),
                    "document_title": doc.title,
                    "page_number": 1,
                    "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 1]],
                    "snippet": "Attention Is All You Need introduces Transformer.",
                }
            ],
            False,
        )

        events: list[str] = []
        async for chunk in chat_service.stream_chat(
            session_id=sess.id,
            user_id=user.id,
            request=request,
            is_disconnected=mock_is_disconnected,
        ):
            events.append(chunk)

    assert len(spy.traces) == 1
    assert spy.traces[0].name == "session_chat"

    span_names = [s.name for s in spy.spans]

    # 1. admit_turn & children
    assert "admit_turn" in span_names
    assert "input_guardrail_scan" in span_names
    assert "anchor_memory_loader" in span_names

    # 2. task_decomposer & children
    assert "task_decomposer" in span_names
    assert "query_condenser" in span_names
    assert "sub_query_planner" in span_names
    assert "goal_review_merge" in span_names
    assert "category_merge" in span_names
    assert "finalize" in span_names

    # 3. tool_discoverer & children
    assert "tool_discoverer" in span_names
    assert "skills_discovery" in span_names
    assert "skill_router" in span_names

    # 4. plan_trigger & capability
    assert "plan_trigger" in span_names
    skill_spans = [s for s in spy.spans if s.name.startswith("capability:")]
    assert len(skill_spans) >= 1
    selected_skill = skill_spans[0].name.split("capability:")[1]
    assert f"subgraph:{selected_skill}" in span_names
    assert f"{selected_skill}:retrieve" in span_names

    # 5. Retrieval child spans: embedding_encode, knowledge_base.ragflow, POST, semantic_reranker, crag_confidence_gate
    assert "embedding_encode" in span_names
    assert "knowledge_base.ragflow" in span_names
    ragflow_span = next(s for s in spy.spans if s.name == "knowledge_base.ragflow")
    assert ragflow_span.output_data is not None
    chunks_out = ragflow_span.output_data.get("body", {}).get("data", {}).get("chunks", [])
    assert len(chunks_out) >= 1
    first_chunk = chunks_out[0]

    # Verify all 16 canonical RAGFlow fields
    required_ragflow_fields = {
        "chunk_id",
        "doc_id",
        "doc_type_kwd",
        "docnm_kwd",
        "image_id",
        "important_kwd",
        "kb_id",
        "kb_name",
        "mom_id",
        "page_citation",
        "positions",
        "content_ltks",
        "content_with_weight",
        "similarity",
        "term_similarity",
        "vector_similarity",
    }
    assert required_ragflow_fields.issubset(first_chunk.keys())

    assert "semantic_reranker" in span_names
    assert "crag_confidence_gate" in span_names

    # 6. Synthesize & synthesizer child spans
    assert "synthesize" in span_names
    synthesizer_spans = [s for s in spy.spans if s.name.endswith("Synthesizer.run")]
    assert len(synthesizer_spans) >= 1

    # 7. turn.closing & children
    assert "turn.closing" in span_names
    assert "bridge_hint_resolver" in span_names
    assert "output_grounding_guardrail" in span_names
    assert "persist_session_turn" in span_names


def test_resolve_capability_skill_mapping() -> None:
    """Verify _resolve_capability_skill maps intents & queries to the 6 canonical skills."""
    doc_id1 = uuid4()
    doc_id2 = uuid4()

    # 1. High ambiguity Micro-Quiz roadmap
    skill, synth = SessionChatService._resolve_capability_skill(
        question="Tôi muốn tìm hiểu từ con số 0",
        intent=IntentType.AMBIGUOUS_ROADMAP,
        ambiguity=AmbiguityType.UNDER_SPECIFIED_TARGET,
        interactive_options=[{"id": "A", "label": "Beginner"}],
    )
    assert skill == "socratic_roadmap_elicitation"
    assert synth == "SocraticElicitationSynthesizer.run"

    # 2. Formula grounding query
    skill, synth = SessionChatService._resolve_capability_skill(
        question="Công thức Attention(Q, K, V) được tính như thế nào?",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "equation_grounding"
    assert synth == "EquationGroundingSynthesizer.run"

    # 3. Section deep dive query
    skill, synth = SessionChatService._resolve_capability_skill(
        question="Tóm tắt mục 1 phần Introduction của tài liệu",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "section_deep_dive"
    assert synth == "SectionDeepDiveSynthesizer.run"

    # 4. Cross paper compare query
    skill, synth = SessionChatService._resolve_capability_skill(
        question="So sánh sự khác biệt giữa hai mô hình trong các bài báo",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
        target_doc_ids=[doc_id1, doc_id2],
    )
    assert skill == "cross_paper_compare"
    assert synth == "CrossPaperCompareSynthesizer.run"

    # 5. Socratic critic (adversarial presupposition / metric trap)
    skill, synth = SessionChatService._resolve_capability_skill(
        question="Encoder trong Transformer dùng RNN hay LSTM?",
        intent=IntentType.ADVERSARIAL_PRESUPPOSITION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "socratic_critic"
    assert synth == "SocraticCriticSynthesizer.run"

    # 6. Standard paper fact QA (default)
    skill, synth = SessionChatService._resolve_capability_skill(
        question="Tập dữ liệu nào được sử dụng trong phần thực nghiệm?",
        intent=IntentType.FACT_EXTRACTION,
        ambiguity=AmbiguityType.NONE,
    )
    assert skill == "paper_fact_qa"
    assert synth == "PaperFactQASynthesizer.run"


@pytest.mark.asyncio
async def test_stream_options_includes_usage_and_records_tokens(
    db_session: AsyncSession, sample_test_env: tuple[UserModel, ResearchSessionModel, DocumentModel]
) -> None:
    """Verify that OpenAI streaming payload includes stream_options: {"include_usage": True}

    and real token counts from the stream are passed to gen_span.set_usage().
    """
    user, sess, doc = sample_test_env
    spy = SpyAITracingService()
    chat_service = SessionChatService(db=db_session, ai_tracing=spy)

    request = SessionChatMessageRequest(
        question="Mô hình được huấn luyện trên phần cứng nào?",
        scope="single_paper",
        focused_document_id=doc.id,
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

    # 1. Assert stream_options was sent in request payload
    assert captured_payload.get("stream_options") == {"include_usage": True}

    # 2. Assert generation span received real token counts (not word count estimates)
    chat_spans = [s for s in spy.spans if s.name.startswith("chat ")]
    assert len(chat_spans) >= 1
    gen_span = chat_spans[0]
    assert gen_span.usage_details.get("prompt_tokens") == 145
    assert gen_span.usage_details.get("completion_tokens") == 62
    assert gen_span.usage_details.get("total_tokens") == 207


@pytest.mark.asyncio
async def test_crag_abstain_no_transformer_leak_for_non_transformer_paper(
    db_session: AsyncSession, sample_test_env: tuple[UserModel, ResearchSessionModel, DocumentModel]
) -> None:
    """When crag_abstain is True on a non-Transformer paper (e.g. ResNet Deep Residual Learning),

    the response MUST reference the actual paper title and NEVER leak Vaswani/Transformer numbers (512, 28.4, BLEU).
    """
    user, sess, _ = sample_test_env

    # Create a non-Transformer document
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
    )

    async def mock_is_disconnected() -> bool:
        return False

    with patch.object(
        chat_service, "retrieve_and_prepare_context", new_callable=AsyncMock
    ) as mock_ret:
        # crag_abstain = True with zero or low confidence chunks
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

    # 1. Must reference the document title in abstention
    assert "ResNet Deep Residual Learning" in answer_text

    # 2. Must NOT contain Transformer boilerplate or numbers
    assert "Vaswani" not in answer_text
    assert "512" not in answer_text
    assert "28.4" not in answer_text
    assert "Attention Is All You Need" not in answer_text
