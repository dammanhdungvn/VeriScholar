"""TDD tests for StudyAssistantService (`/notes`) 5-Stage QC Langfuse Traces & Dual Memory."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import openai
import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import ResearchSessionModel
from api.db.models.study import StudyMessageModel
from api.db.models.user import UserModel
from api.schemas.study import StudyChatStreamRequest
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
)
from api.services.study_assistant_service import StudyAssistantService
from sqlalchemy.ext.asyncio import AsyncSession


class _FakeOtelSpan:
    def __init__(self) -> None:
        self.attributes: dict[str, object] = {}

    def is_recording(self) -> bool:
        return True

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value


class _FakeRawSpan:
    def __init__(self, trace_id: str = "trace-notes-qc-001") -> None:
        self.trace_id = trace_id
        self._otel_span = _FakeOtelSpan()
        self.updates: list[dict[str, object]] = []
        self.scores: list[dict[str, object]] = []

    def update(self, **kwargs: object) -> None:
        self.updates.append(kwargs)

    def score(self, **kwargs: object) -> None:
        self.scores.append(kwargs)

    def score_trace(self, **kwargs: object) -> None:
        self.scores.append(kwargs)


class _FakeContextManager:
    def __init__(self, raw_span: _FakeRawSpan) -> None:
        self._raw_span = raw_span

    def __enter__(self) -> _FakeRawSpan:
        return self._raw_span

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> bool:
        return False


class _FakeLangfuseClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.spans: list[_FakeRawSpan] = []

    def start_as_current_observation(self, **kwargs: object) -> _FakeContextManager:
        self.calls.append(kwargs)
        span = _FakeRawSpan(trace_id="trace-notes-qc-001")
        self.spans.append(span)
        return _FakeContextManager(span)

    def get_current_trace_id(self) -> str:
        return "trace-notes-qc-001"


def _parse_sse_events(raw_chunks: list[str]) -> list[tuple[str, dict[str, Any]]]:
    text = "".join(raw_chunks)
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


@pytest_asyncio.fixture
async def notes_env(
    db_session: AsyncSession,
) -> tuple[UserModel, DocumentModel, ResearchNoteModel, ResearchSessionModel]:
    user = UserModel(
        id=uuid4(),
        email=f"notes_qc_{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Dr. Notes QC",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani"],
        publication_year=2017,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=4096,
        status="ready",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.flush()

    chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc.id,
        chunk_index=0,
        page_number=8,
        content="On WMT 2014 English-to-German, the big Transformer model achieves 28.4 BLEU.",
        bounding_boxes=[[72.0, 120.0, 520.0, 180.0]],
        token_count=20,
    )
    db_session.add(chunk)
    await db_session.flush()

    note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc.id,
        chunk_id=chunk.id,
        selected_text="Transformer big achieves 28.4 BLEU on WMT 2014 EN-DE.",
        user_note="Core translation benchmark number",
        page_number=8,
        bounding_boxes=[[72.0, 120.0, 520.0, 180.0]],
        tags=["bleu"],
        frozen_snapshot={"document_title": doc.title, "authors": doc.authors, "year": 2017},
        is_source_detached=False,
    )
    db_session.add(note)

    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        workspace_type="notes",
        title="Study QC Thread",
    )
    db_session.add(thread)
    await db_session.commit()
    return user, doc, note, thread


@pytest.mark.asyncio
async def test_study_assistant_emits_5_stage_qc_trace_and_injects_dual_memory_on_turn_7(
    db_session: AsyncSession,
    notes_env: tuple[UserModel, DocumentModel, ResearchNoteModel, ResearchSessionModel],
) -> None:
    """Verify notes.study.turn root trace, Steps 1-5, and Turn-7 Long-Term + Short-Term memory injection."""
    user, _doc, note, thread = notes_env

    # Seed 6 prior turns (12 messages): Turn 1 has initial GPU FP16 24GB + notation + Vietnamese;
    # Turn 5 revises GPU budget to INT8 16GB.
    base_ts = datetime.now(UTC) - timedelta(minutes=30)
    prior_pairs = [
        (
            r"Dùng ngân sách GPU FP16 24GB, trả lời bằng tiếng Việt và giữ ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
            r"Đã xác nhận GPU FP16 24GB, tiếng Việt và ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
        ),
        (
            "Explain Scaled Dot-Product Attention.",
            "Scaled Dot-Product Attention divides by sqrt(d_k) [1].",
        ),
        ("Why 8 heads?", "Multi-head attention projects into h=8 subspaces [1]."),
        ("What dataset is used?", "WMT 2014 EN-DE and EN-FR [1]."),
        (
            "Đổi ngân sách GPU từ FP16 24GB sang INT8 16GB, giữ nguyên quy ước ký hiệu Turn 1.",
            "Đã cập nhật ngân sách GPU sang INT8 16GB và giữ nguyên ký hiệu.",
        ),
        (
            "What BLEU did Transformer big reach?",
            "Transformer big achieved 28.4 BLEU on WMT14 EN-DE [1].",
        ),
    ]
    for idx, (q, a) in enumerate(prior_pairs):
        u_ts = base_ts + timedelta(minutes=idx * 2)
        a_ts = u_ts + timedelta(seconds=5)
        db_session.add(
            StudyMessageModel(
                id=uuid4(),
                user_id=user.id,
                thread_id=thread.id,
                role="user",
                content=q,
                selected_note_ids=[str(note.id)],
                source_attributions=[],
                follow_up_suggestions=[],
                created_at=u_ts,
                updated_at=u_ts,
            )
        )
        db_session.add(
            StudyMessageModel(
                id=uuid4(),
                user_id=user.id,
                thread_id=thread.id,
                role="assistant",
                content=a,
                selected_note_ids=[str(note.id)],
                source_attributions=[],
                follow_up_suggestions=[],
                created_at=a_ts,
                updated_at=a_ts,
            )
        )
    await db_session.commit()

    captured_calls: list[dict[str, Any]] = []

    async def _fake_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.reasoning_summary_text.delta", delta="Checking notes & chunks."
        )
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Với ngân sách INT8 16GB, Transformer đạt 28.4 BLEU [1].",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                usage=SimpleNamespace(input_tokens=320, output_tokens=45, total_tokens=365)
            ),
        )

    async def _responses_create(**kwargs: Any) -> Any:
        captured_calls.append(kwargs)
        if kwargs.get("stream"):
            return _fake_stream()
        # Compaction call at Turn 7 for Turn 1
        return SimpleNamespace(
            output_text=(
                "[User Constraints & Preferences]\n"
                "- Hardware/GPU: INT8 16GB\n"
                "- Language: tiếng Việt\n"
                r"- Notation: \mathbf{Q}, \mathbf{K}, \mathbf{V}"
                "\n\n"
                "[Established Findings & Numbers]\n"
                "- WMT 2014 EN-DE Transformer-big reaches 28.4 BLEU.\n\n"
                "[Target Scope]\n"
                "- Attention Is All You Need\n\n"
                "[Open Thread Direction]\n"
                "- Verify Transformer BLEU and memory constraints."
            ),
            usage=SimpleNamespace(input_tokens=200, output_tokens=60, total_tokens=260),
        )

    mock_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=_responses_create))
    )

    fake_langfuse = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="full")
    tracer.client = fake_langfuse

    service = StudyAssistantService(db=db_session, openai_client=mock_client, ai_tracing=tracer)

    raw_events = [
        chunk
        async for chunk in service.stream_message(
            user_id=user.id,
            thread_id=thread.id,
            payload=StudyChatStreamRequest(
                message="Tổng hợp lại ngân sách GPU hiện tại và kết quả BLEU.",
                selected_note_ids=[str(note.id)],
            ),
        )
    ]
    parsed = _parse_sse_events(raw_events)
    assert any(name == "done" for name, _ in parsed)
    assert not any(name == "error" for name, _ in parsed)

    # Verify Turn 7 injected BOTH Long-Term digest (carrying Turn 1 constraints) AND Short-Term 5 turns (Turns 2-6)
    stream_call = next(c for c in captured_calls if c.get("stream") is True)
    serialized_input = "\n".join(
        m.get("content")
        if isinstance(m.get("content"), str)
        else json.dumps(m.get("content"), ensure_ascii=False)
        for m in stream_call["input"]
    )
    assert "Long-Term" in serialized_input
    assert (
        "FP16 24GB" in serialized_input
    )  # Turn 1 aged into digest before Turn 5 overwrite or Turn 5 retained
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in serialized_input
    assert "What dataset is used?" in serialized_input
    assert "INT8 16GB" in serialized_input

    # Verify Layer 2 prompt explicitly directs cross-checking & correcting user note inaccuracies against PDF passages (NOTES-CORRECT)
    dev_prompt_lower = stream_call["input"][0]["content"].lower()
    assert "layer 1" in dev_prompt_lower and "layer 2" in dev_prompt_lower
    assert (
        "inaccurac" in dev_prompt_lower
        or "error" in dev_prompt_lower
        or "incorrect" in dev_prompt_lower
    )
    assert "correct" in dev_prompt_lower
    assert "ground truth" in dev_prompt_lower

    # Verify Langfuse trace structure: notes.study.turn + Steps 1-5 + OTel session_id
    from langfuse import LangfuseOtelSpanAttributes as A

    obs_names = [c["name"] for c in fake_langfuse.calls]
    assert obs_names[0] == "notes.study.turn"
    root_otel = fake_langfuse.spans[0]._otel_span.attributes
    assert root_otel[A.AS_ROOT] is True
    assert root_otel[A.TRACE_NAME] == "notes.study.turn"
    assert root_otel[A.TRACE_SESSION_ID] == str(thread.id)

    for stage_name in (
        QC_STAGE_1_LOAD_MEMORY,
        QC_STAGE_2_NORMALIZE_QUESTION,
        QC_STAGE_3_RETRIEVE_EVIDENCE,
        QC_STAGE_4_GENERATE_ANSWER,
        QC_STAGE_5_VERIFY_AND_SAVE,
    ):
        assert stage_name in obs_names, f"Missing QC stage in /notes trace: {stage_name}"

    stage3_call = next(c for c in fake_langfuse.calls if c["name"] == QC_STAGE_3_RETRIEVE_EVIDENCE)
    assert stage3_call["as_type"] == "retriever"
    assert any(
        c["name"] == "llm.response.gpt-6-luna" and c["as_type"] == "generation"
        for c in fake_langfuse.calls
    )

    # Root verdict PASS with citation_verified_ratio == 1.0
    root_final_update = fake_langfuse.spans[0].updates[-1]
    assert root_final_update["metadata"]["qc_verdict"] == "PASS"
    root_scores = {s["name"]: s["value"] for s in fake_langfuse.spans[0].scores}
    assert root_scores["qc_passed"] == 1.0
    assert root_scores["citation_verified_ratio"] == 1.0


@pytest.mark.asyncio
async def test_study_assistant_flags_fabricated_citation_and_classifies_401_auth_error(
    db_session: AsyncSession,
    notes_env: tuple[UserModel, DocumentModel, ResearchNoteModel, ResearchSessionModel],
) -> None:
    """Verify [99] fabricated citation fails QC verdict and 401 AuthenticationError maps to AUTH_API_KEY_INVALID_OR_EXPIRED."""
    user, _doc, note, thread = notes_env

    # 1. Fabricated [99] citation check
    async def _bad_cit_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Claim backed by nonexistent source [99].",
        )

    bad_cit_client = SimpleNamespace(
        responses=SimpleNamespace(
            create=AsyncMock(
                side_effect=lambda **kw: (
                    _bad_cit_stream() if kw.get("stream") else SimpleNamespace(output_text="Title")
                )
            )
        )
    )
    fake_lf_1 = _FakeLangfuseClient()
    tracer_1 = AITracingService(enabled=False, content_mode="redacted")
    tracer_1.client = fake_lf_1
    svc_1 = StudyAssistantService(db=db_session, openai_client=bad_cit_client, ai_tracing=tracer_1)

    events_1 = _parse_sse_events(
        [
            c
            async for c in svc_1.stream_message(
                user_id=user.id,
                thread_id=thread.id,
                payload=StudyChatStreamRequest(
                    message="Summarize the BLEU score.",
                    selected_note_ids=[str(note.id)],
                ),
            )
        ]
    )
    assert any(n == "done" for n, _ in events_1)
    root_1_meta = fake_lf_1.spans[0].updates[-1]["metadata"]
    assert root_1_meta["qc_verdict"] == "FAIL"
    assert root_1_meta["qc_error_category"] == "CITATION_MISMATCH_OR_FABRICATED"

    # 2. Simulated 401 AuthenticationError -> AUTH_API_KEY_INVALID_OR_EXPIRED + secret scrubbed
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    resp = httpx.Response(status_code=401, request=req)
    auth_exc = openai.AuthenticationError(
        "Incorrect API key provided: sk-proj-notes-secret-1234567890abcdef",
        response=resp,
        body={"error": {"code": "invalid_api_key"}},
    )
    auth_client = SimpleNamespace(responses=SimpleNamespace(create=AsyncMock(side_effect=auth_exc)))
    fake_lf_2 = _FakeLangfuseClient()
    tracer_2 = AITracingService(enabled=False, content_mode="redacted")
    tracer_2.client = fake_lf_2
    svc_2 = StudyAssistantService(db=db_session, openai_client=auth_client, ai_tracing=tracer_2)

    events_2 = _parse_sse_events(
        [
            c
            async for c in svc_2.stream_message(
                user_id=user.id,
                thread_id=thread.id,
                payload=StudyChatStreamRequest(
                    message="Trigger 401 auth failure",
                    selected_note_ids=[str(note.id)],
                ),
            )
        ]
    )
    err_events = [d for n, d in events_2 if n == "error"]
    assert len(err_events) == 1
    assert err_events[0]["code"] == "STUDY_STREAM_FAILED"

    root_2_update = fake_lf_2.spans[0].updates[-1]
    assert root_2_update["metadata"]["qc_verdict"] == "FAIL"
    assert root_2_update["metadata"]["qc_error_category"] == "AUTH_API_KEY_INVALID_OR_EXPIRED"
    assert root_2_update["metadata"]["qc_failed_stage"] == QC_STAGE_4_GENERATE_ANSWER
    assert "sk-proj-notes-secret-1234567890abcdef" not in json.dumps(root_2_update)
