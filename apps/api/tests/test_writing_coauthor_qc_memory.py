"""TDD tests for `/writing` (DraftService + LatexCoauthorAgent) 5-Stage QC Traces & Dual Memory."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import httpx
import openai
import pytest
import pytest_asyncio
from api.db.models.draft import DraftModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.session import ResearchSessionModel
from api.db.models.user import UserModel
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
)
from api.services.auth_service import AuthService
from api.services.conversation_memory_service import ConversationMemoryService, TurnPair
from api.services.draft_service import (
    DraftService,
    _collect_workspace_bib_and_cited_keys,
    _extract_cited_keys_from_text,
)
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


class _FakeOtelSpan:
    def __init__(self) -> None:
        self.attributes: dict[str, object] = {}

    def is_recording(self) -> bool:
        return True

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value


class _FakeRawSpan:
    def __init__(self, trace_id: str = "trace-writing-qc-001") -> None:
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
        span = _FakeRawSpan(trace_id="trace-writing-qc-001")
        self.spans.append(span)
        return _FakeContextManager(span)

    def get_current_trace_id(self) -> str:
        return "trace-writing-qc-001"


@pytest_asyncio.fixture
async def writing_env(
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[UserModel, DraftModel, ResearchSessionModel]:
    from api.core.config import settings

    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "WRITING_WORKSPACES_DIR", str(tmp_path / "workspaces"))

    token = auth_headers["Authorization"].split(" ")[1]
    uid = UUID(AuthService.decode_token(token)["sub"])
    user = await db_session.get(UserModel, uid)
    assert user is not None

    draft = DraftModel(
        id=uuid4(),
        user_id=user.id,
        title="Transformer Survey Paper",
        content=(
            "\\documentclass{article}\n"
            "\\begin{document}\n"
            "\\section{Introduction}\n"
            "Attention models \\cite{vaswani2017}.\n"
            "\\end{document}\n"
        ),
        bib_content=(
            "@inproceedings{vaswani2017,\n"
            "  title={Attention Is All You Need},\n"
            "  author={Vaswani, Ashish},\n"
            "  year={2017}\n"
            "}\n"
        ),
        version=1,
    )
    db_session.add(draft)
    await db_session.flush()

    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        draft_id=draft.id,
        workspace_type="writing",
        title="Writing QC Thread",
    )
    db_session.add(thread)
    await db_session.commit()
    return user, draft, thread


@pytest.mark.asyncio
async def test_writing_coauthor_emits_5_stage_qc_trace_dual_memory_and_preserves_draft_version(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    writing_env: tuple[UserModel, DraftModel, ResearchSessionModel],
    db_session: AsyncSession,
) -> None:
    """Verify writing.coauthor.turn emits Steps 1-5 with tools, Dual Memory on Turn 7, and zero draft version bump from compaction."""
    user, draft, thread = writing_env

    # Seed 6 prior turns (12 messages)
    base_ts = datetime.now(UTC) - timedelta(minutes=30)
    prior_pairs = [
        (
            r"Dùng ngân sách GPU FP16 24GB, chuẩn IEEE và giữ ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
            r"Đã xác nhận IEEE, FP16 24GB và ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}.",
        ),
        ("Add intro sentence.", "Added intro sentence citing \\cite{vaswani2017}."),
        ("Explain multi-head attention.", "Described 8-head projection."),
        ("Add WMT14 table.", "Added WMT14 EN-DE BLEU 28.4 table."),
        (
            "Đổi ngân sách GPU từ FP16 24GB sang INT8 16GB, giữ nguyên ký hiệu Turn 1.",
            "Đã cập nhật sang INT8 16GB.",
        ),
        ("Check references.bib.", "Verified \\cite{vaswani2017} in references.bib."),
    ]
    for idx, (q, a) in enumerate(prior_pairs):
        u_ts = base_ts + timedelta(minutes=idx * 2)
        a_ts = u_ts + timedelta(seconds=5)
        db_session.add(
            DraftMessageModel(
                id=uuid4(),
                user_id=user.id,
                draft_id=draft.id,
                thread_id=thread.id,
                role="user",
                content=q,
                created_at=u_ts,
            )
        )
        db_session.add(
            DraftMessageModel(
                id=uuid4(),
                user_id=user.id,
                draft_id=draft.id,
                thread_id=thread.id,
                role="assistant",
                content=a,
                created_at=a_ts,
            )
        )
    await db_session.commit()

    captured_calls: list[dict[str, Any]] = []
    edit_args = json.dumps(
        {
            "path": "main.tex",
            "target_block": "Attention models \\cite{vaswani2017}.",
            "replacement_block": "Attention models \\cite{vaswani2017} achieve 28.4 BLEU under INT8 16GB.",
        }
    )

    async def _step1_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.added",
            output_index=0,
            item={
                "id": "fc_edit",
                "type": "function_call",
                "call_id": "call_edit_1",
                "name": "edit_file_block",
                "arguments": edit_args,
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_edit",
                "type": "function_call",
                "call_id": "call_edit_1",
                "name": "edit_file_block",
                "arguments": edit_args,
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_w1",
                usage=SimpleNamespace(input_tokens=240, output_tokens=30, total_tokens=270),
            ),
        )

    async def _step2_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.added",
            output_index=0,
            item={
                "id": "fc_comp",
                "type": "function_call",
                "call_id": "call_comp_1",
                "name": "run_latex_compiler",
                "arguments": "{}",
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_comp",
                "type": "function_call",
                "call_id": "call_comp_1",
                "name": "run_latex_compiler",
                "arguments": "{}",
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_w2",
                usage=SimpleNamespace(input_tokens=280, output_tokens=20, total_tokens=300),
            ),
        )

    async def _step3_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Updated main.tex with \\cite{vaswani2017} and compiled PDF cleanly.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_w3",
                usage=SimpleNamespace(input_tokens=320, output_tokens=35, total_tokens=355),
            ),
        )

    step_idx = 0

    async def _responses_create(**kwargs: Any) -> Any:
        nonlocal step_idx
        captured_calls.append(kwargs)
        if kwargs.get("stream"):
            step_idx += 1
            if step_idx == 1:
                return _step1_stream()
            if step_idx == 2:
                return _step2_stream()
            return _step3_stream()
        return SimpleNamespace(
            output_text=(
                "[User Constraints & Preferences]\n"
                "- Hardware/GPU: INT8 16GB\n"
                "- Format/Style: IEEE\n"
                r"- Notation: \mathbf{Q}, \mathbf{K}, \mathbf{V}"
                "\n\n"
                "[Established Findings & Numbers]\n"
                "- WMT14 EN-DE BLEU 28.4 with \\cite{vaswani2017}.\n\n"
                "[Target Scope]\n"
                "- main.tex\n\n"
                "[Open Thread Direction]\n"
                "- Refine introduction and compile."
            ),
            usage=SimpleNamespace(input_tokens=190, output_tokens=45, total_tokens=235),
        )

    fake_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=_responses_create))
    )
    fake_langfuse = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="full")
    tracer.client = fake_langfuse

    fake_compiler = MagicMock()
    fake_compiler.compile = AsyncMock(
        return_value={"success": True, "pdf_path": None, "diagnostics": []}
    )

    from api.deps import get_ai_tracing_service as dep_tracing
    from api.main import app

    app.dependency_overrides[dep_tracing] = lambda: tracer

    try:
        with (
            patch(
                "api.services.clsi_latex_compiler.CLSILatexCompiler.compile",
                fake_compiler.compile,
            ),
            patch(
                "api.adapters.mock_llm.resolve_openai_key_for_user",
                AsyncMock(return_value="sk-test-writing-qc-key-123456"),
            ),
            patch(
                "api.services.openai_client_factory.create_async_openai_client",
                return_value=fake_client,
            ),
        ):
            async with async_client.stream(
                "POST",
                f"/api/v1/drafts/{draft.id}/chat:stream",
                headers=auth_headers,
                json={
                    "prompt": "Update main.tex with current GPU budget and compile.",
                    "thread_id": str(thread.id),
                },
            ) as resp:
                assert resp.status_code == 200
                body = (await resp.aread()).decode("utf-8")
                assert "event: done" in body
                assert "event: error" not in body
    finally:
        app.dependency_overrides.pop(dep_tracing, None)

    # Verify Turn 7 injected Long-Term Memory Digest + Short-Term turns
    stream_calls = [c for c in captured_calls if c.get("stream") is True]
    first_input_text = "\n".join(
        m.get("content")
        if isinstance(m.get("content"), str)
        else json.dumps(m.get("content"), ensure_ascii=False)
        for m in stream_calls[0]["input"]
    )
    assert "Long-Term" in first_input_text
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in first_input_text
    assert "INT8 16GB" in first_input_text

    # Verify Langfuse trace structure
    from langfuse import LangfuseOtelSpanAttributes as A

    obs_names = [c["name"] for c in fake_langfuse.calls]
    assert obs_names[0] == "writing.coauthor.turn"
    root_otel = fake_langfuse.spans[0]._otel_span.attributes
    assert root_otel[A.AS_ROOT] is True
    assert root_otel[A.TRACE_NAME] == "writing.coauthor.turn"
    assert root_otel[A.TRACE_SESSION_ID] == str(thread.id)

    for stage_name in (
        QC_STAGE_1_LOAD_MEMORY,
        QC_STAGE_2_NORMALIZE_QUESTION,
        QC_STAGE_3_RETRIEVE_EVIDENCE,
        QC_STAGE_4_GENERATE_ANSWER,
        QC_STAGE_5_VERIFY_AND_SAVE,
    ):
        assert stage_name in obs_names, f"Missing QC stage in /writing trace: {stage_name}"

    stage3_call = next(c for c in fake_langfuse.calls if c["name"] == QC_STAGE_3_RETRIEVE_EVIDENCE)
    assert stage3_call["as_type"] == "retriever"
    assert any(c["name"] == "tool.edit_file_block" for c in fake_langfuse.calls)
    assert any(c["name"] == "tool.run_latex_compiler" for c in fake_langfuse.calls)

    root_final_update = fake_langfuse.spans[0].updates[-1]
    assert root_final_update["metadata"]["qc_verdict"] == "PASS"
    root_scores = {s["name"]: s["value"] for s in fake_langfuse.spans[0].scores}
    assert root_scores["qc_passed"] == 1.0
    assert root_scores["citation_verified_ratio"] == 1.0

    # Verify memory summary persisted to research_sessions and standalone compaction never bumps drafts.version
    draft_id = draft.id
    thread_id = thread.id
    db_session.expire_all()
    refreshed_draft = await db_session.get(DraftModel, draft_id)
    refreshed_thread = await db_session.get(ResearchSessionModel, thread_id)
    assert refreshed_draft is not None and refreshed_thread is not None
    assert refreshed_thread.memory_summary
    version_after_turn = refreshed_draft.version
    assert version_after_turn == 2

    mem_svc = ConversationMemoryService(ai_tracing=tracer)
    extra_turns = [TurnPair(question=f"Q{i}", answer=f"A{i}", turn_number=i) for i in range(1, 9)]
    compacted_again = await mem_svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="writing",
        thread_id=thread_id,
        all_turns=extra_turns,
        openai_client=None,
    )
    assert compacted_again is True
    db_session.expire_all()
    draft_after_compaction = await db_session.get(DraftModel, draft_id)
    assert draft_after_compaction is not None
    assert draft_after_compaction.version == version_after_turn


@pytest.mark.asyncio
async def test_writing_coauthor_detects_missing_bibkey_and_429_insufficient_quota(
    db_session: AsyncSession,
    writing_env: tuple[UserModel, DraftModel, ResearchSessionModel],
) -> None:
    """Verify Step 5 flags nonexistent \\cite{missing_key} as CITATION_MISMATCH_OR_FABRICATED and 429 insufficient_quota as BILLING_QUOTA_EXHAUSTED."""
    user, draft, thread = writing_env

    # 1. Nonexistent \cite{missing_key} in main.tex -> CITATION_MISMATCH_OR_FABRICATED
    async def _bad_cite_edit() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.added",
            output_index=0,
            item={
                "id": "fc_bad_cite",
                "type": "function_call",
                "call_id": "call_bad_cite",
                "name": "edit_file_block",
                "arguments": json.dumps(
                    {
                        "path": "main.tex",
                        "target_block": "Attention models \\cite{vaswani2017}.",
                        "replacement_block": (
                            "Attention models \\cite{vaswani2017,missing_key_2099}."
                        ),
                    }
                ),
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_bad_cite",
                "type": "function_call",
                "call_id": "call_bad_cite",
                "name": "edit_file_block",
                "arguments": json.dumps(
                    {
                        "path": "main.tex",
                        "target_block": "Attention models \\cite{vaswani2017}.",
                        "replacement_block": (
                            "Attention models \\cite{vaswani2017,missing_key_2099}."
                        ),
                    }
                ),
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_bad_cite_edit",
                usage=SimpleNamespace(input_tokens=150, output_tokens=20, total_tokens=170),
            ),
        )

    async def _bad_cite_stream() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Added citation \\cite{missing_key_2099} to introduction.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_bad_cite",
                usage=SimpleNamespace(input_tokens=150, output_tokens=20, total_tokens=170),
            ),
        )

    cite_idx = 0

    async def _bad_cite_create(**kwargs: Any) -> Any:
        nonlocal cite_idx
        cite_idx += 1
        return _bad_cite_edit() if cite_idx == 1 else _bad_cite_stream()

    bad_cite_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=_bad_cite_create))
    )
    fake_lf_cite = _FakeLangfuseClient()
    tracer_cite = AITracingService(enabled=False, content_mode="full")
    tracer_cite.client = fake_lf_cite

    svc_cite = DraftService(db=db_session, ai_tracing=tracer_cite, openai_client=bad_cite_client)
    events_cite = [
        ev
        async for ev in svc_cite.stream_chat_assist(
            user_id=user.id,
            draft_id=draft.id,
            thread_id=thread.id,
            thread=thread,
            message="Cite the missing key",
        )
    ]
    assert any((e.get("event") or e.get("type")) == "done" for e in events_cite)
    cite_meta = fake_lf_cite.spans[0].updates[-1]["metadata"]
    assert cite_meta["qc_verdict"] == "FAIL"
    assert cite_meta["qc_error_category"] == "CITATION_MISMATCH_OR_FABRICATED"

    # 2. 429 insufficient_quota -> BILLING_QUOTA_EXHAUSTED
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    resp_429 = httpx.Response(status_code=429, request=req)
    quota_exc = openai.RateLimitError(
        "You exceeded your current quota, please check your plan and billing details.",
        response=resp_429,
        body={"error": {"code": "insufficient_quota", "type": "insufficient_quota"}},
    )
    quota_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=quota_exc))
    )
    fake_lf_quota = _FakeLangfuseClient()
    tracer_quota = AITracingService(enabled=False, content_mode="redacted")
    tracer_quota.client = fake_lf_quota

    svc_quota = DraftService(db=db_session, ai_tracing=tracer_quota, openai_client=quota_client)
    with pytest.raises(openai.RateLimitError):
        async for _ in svc_quota.stream_chat_assist(
            user_id=user.id,
            draft_id=draft.id,
            thread_id=thread.id,
            thread=thread,
            message="Trigger quota error",
        ):
            pass

    quota_meta = next(
        u["metadata"] for u in reversed(fake_lf_quota.spans[0].updates) if "metadata" in u
    )
    assert quota_meta["qc_verdict"] == "FAIL"
    assert quota_meta["qc_error_category"] == "BILLING_QUOTA_EXHAUSTED"
    assert quota_meta["qc_failed_stage"] == QC_STAGE_4_GENERATE_ANSWER


@pytest.mark.asyncio
async def test_writing_coauthor_detects_clsi_compile_failure_as_latex_compile_error(
    db_session: AsyncSession,
    writing_env: tuple[UserModel, DraftModel, ResearchSessionModel],
) -> None:
    """Verify Step 5 catches unresolved CLSILatexCompiler failure as LATEX_COMPILE_ERROR."""
    user, draft, thread = writing_env

    async def _step1_compile() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.added",
            output_index=0,
            item={
                "id": "fc_comp_err",
                "type": "function_call",
                "call_id": "call_comp_err",
                "name": "run_latex_compiler",
                "arguments": "{}",
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_comp_err",
                "type": "function_call",
                "call_id": "call_comp_err",
                "name": "run_latex_compiler",
                "arguments": "{}",
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_comp_1",
                usage=SimpleNamespace(input_tokens=150, output_tokens=20, total_tokens=170),
            ),
        )

    async def _step2_final() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Compilation failed due to undefined control sequence.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_comp_2",
                usage=SimpleNamespace(input_tokens=180, output_tokens=20, total_tokens=200),
            ),
        )

    idx = 0

    async def _create(**kwargs: Any) -> Any:
        nonlocal idx
        idx += 1
        return _step1_compile() if idx == 1 else _step2_final()

    client = SimpleNamespace(responses=SimpleNamespace(create=AsyncMock(side_effect=_create)))
    fake_compiler = MagicMock()
    fake_compiler.compile = AsyncMock(
        return_value={
            "success": False,
            "pdf_path": None,
            "diagnostics": [{"line": 4, "message": "Undefined control sequence \\badmacro"}],
            "error": "Undefined control sequence",
        }
    )

    fake_lf = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="full")
    tracer.client = fake_lf

    svc = DraftService(
        db=db_session,
        clsi_compiler=fake_compiler,
        ai_tracing=tracer,
        openai_client=client,
    )
    events = [
        ev
        async for ev in svc.stream_chat_assist(
            user_id=user.id,
            draft_id=draft.id,
            thread_id=thread.id,
            thread=thread,
            message="Compile main.tex",
        )
    ]
    assert any((e.get("event") or e.get("type")) == "done" for e in events)
    comp_meta = fake_lf.spans[0].updates[-1]["metadata"]
    assert comp_meta["qc_verdict"] == "FAIL"
    assert comp_meta["qc_error_category"] == "LATEX_COMPILE_ERROR"
    assert comp_meta["qc_failed_stage"] == QC_STAGE_5_VERIFY_AND_SAVE


@pytest.mark.asyncio
async def test_writing_coauthor_recovered_compile_and_edit_errors_do_not_contradict_pass_verdict(
    db_session: AsyncSession,
    writing_env: tuple[UserModel, DraftModel, ResearchSessionModel],
) -> None:
    """Intermediate edit_file_block miss + initial broken compile that heal cleanly must yield qc_verdict=PASS with zero ERROR spans."""
    user, draft, thread = writing_env

    async def _step1_bad_edit_and_compile() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_edit_miss",
                "type": "function_call",
                "call_id": "call_edit_miss",
                "name": "edit_file_block",
                "arguments": json.dumps(
                    {
                        "path": "main.tex",
                        "target_block": "NON_EXISTENT_LINE",
                        "replacement_block": "NEW_LINE",
                    }
                ),
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=1,
            item={
                "id": "fc_comp_fail",
                "type": "function_call",
                "call_id": "call_comp_fail",
                "name": "run_latex_compiler",
                "arguments": "{}",
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_heal_1",
                usage=SimpleNamespace(input_tokens=100, output_tokens=20, total_tokens=120),
            ),
        )

    async def _step2_good_edit_and_compile() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_edit_ok",
                "type": "function_call",
                "call_id": "call_edit_ok",
                "name": "edit_file_block",
                "arguments": json.dumps(
                    {
                        "path": "main.tex",
                        "target_block": "Attention models \\cite{vaswani2017}.",
                        "replacement_block": "Healed Attention models \\cite{vaswani2017}.",
                    }
                ),
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=1,
            item={
                "id": "fc_comp_ok",
                "type": "function_call",
                "call_id": "call_comp_ok",
                "name": "run_latex_compiler",
                "arguments": "{}",
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_heal_2",
                usage=SimpleNamespace(input_tokens=120, output_tokens=20, total_tokens=140),
            ),
        )

    async def _step3_final() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Healed main.tex and compiled cleanly.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_heal_3",
                usage=SimpleNamespace(input_tokens=140, output_tokens=15, total_tokens=155),
            ),
        )

    idx = 0

    async def _create(**kwargs: Any) -> Any:
        nonlocal idx
        idx += 1
        if idx == 1:
            return _step1_bad_edit_and_compile()
        if idx == 2:
            return _step2_good_edit_and_compile()
        return _step3_final()

    client = SimpleNamespace(responses=SimpleNamespace(create=AsyncMock(side_effect=_create)))
    fake_compiler = MagicMock()
    fake_compiler.compile = AsyncMock(
        side_effect=[
            {
                "success": False,
                "pdf_path": None,
                "diagnostics": [{"line": 1, "message": "err"}],
                "error": "err",
            },
            {"success": True, "pdf_path": "/tmp/fake.pdf", "diagnostics": []},
        ]
    )

    fake_lf = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="full")
    tracer.client = fake_lf

    svc = DraftService(
        db=db_session,
        clsi_compiler=fake_compiler,
        ai_tracing=tracer,
        openai_client=client,
    )
    events = [
        ev
        async for ev in svc.stream_chat_assist(
            user_id=user.id,
            draft_id=draft.id,
            thread_id=thread.id,
            thread=thread,
            message="Heal and compile main.tex",
        )
    ]
    assert any((e.get("event") or e.get("type")) == "done" for e in events)
    comp_meta = fake_lf.spans[0].updates[-1]["metadata"]
    assert comp_meta["qc_verdict"] == "PASS"
    assert comp_meta["tool_error_count"] == 0
    error_updates = [
        u for sp in fake_lf.spans for u in sp.updates if str(u.get("level", "")).upper() == "ERROR"
    ]
    assert error_updates == []


@pytest.mark.asyncio
async def test_writing_coauthor_recoverable_diagnostic_misses_and_unrecoverable_tool_errors(
    db_session: AsyncSession,
    writing_env: tuple[UserModel, DraftModel, ResearchSessionModel],
) -> None:
    """Recoverable non-exception read_file/list_dir misses emit PASS, whereas recoverable=False emits FAIL."""
    user, draft, thread = writing_env

    # 1. Recoverable non-exception misses (read_file on missing path, grep_search miss) without retrying same tool
    async def _step1_read_miss() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=0,
            item={
                "id": "fc_read_miss",
                "type": "function_call",
                "call_id": "call_read_miss",
                "name": "read_file",
                "arguments": json.dumps({"path": "sections/nonexistent.tex"}),
            },
        )
        yield SimpleNamespace(
            type="response.output_item.done",
            output_index=1,
            item={
                "id": "fc_comp_ok",
                "type": "function_call",
                "call_id": "call_comp_ok",
                "name": "run_latex_compiler",
                "arguments": "{}",
            },
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_rec_1",
                usage=SimpleNamespace(input_tokens=100, output_tokens=20, total_tokens=120),
            ),
        )

    async def _step2_done() -> AsyncIterator[Any]:
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Compiled main.tex cleanly after probing sections/nonexistent.tex.",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_rec_2",
                usage=SimpleNamespace(input_tokens=120, output_tokens=15, total_tokens=135),
            ),
        )

    idx = 0

    async def _create_rec(**kwargs: Any) -> Any:
        nonlocal idx
        idx += 1
        return _step1_read_miss() if idx == 1 else _step2_done()

    client_rec = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=_create_rec))
    )
    fake_compiler = MagicMock()
    fake_compiler.compile = AsyncMock(
        return_value={"success": True, "pdf_path": None, "diagnostics": []}
    )
    fake_lf_rec = _FakeLangfuseClient()
    tracer_rec = AITracingService(enabled=False, content_mode="full")
    tracer_rec.client = fake_lf_rec

    svc_rec = DraftService(
        db=db_session,
        clsi_compiler=fake_compiler,
        ai_tracing=tracer_rec,
        openai_client=client_rec,
    )
    events = [
        ev
        async for ev in svc_rec.stream_chat_assist(
            user_id=user.id,
            draft_id=draft.id,
            thread_id=thread.id,
            thread=thread,
            message="Inspect and compile",
        )
    ]
    assert any((e.get("event") or e.get("type")) == "done" for e in events)
    rec_meta = fake_lf_rec.spans[0].updates[-1]["metadata"]
    assert rec_meta["qc_verdict"] == "PASS"
    assert rec_meta["tool_error_count"] == 0

    # 2. Python exception inside tool execution (recoverable=False) still flags TOOL_EXECUTION_ERROR
    fake_lf_err = _FakeLangfuseClient()
    tracer_err = AITracingService(enabled=False, content_mode="full")
    tracer_err.client = fake_lf_err

    async def _failing_agent_stream(**kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        yield {
            "type": "observation",
            "event": "observation",
            "data": {
                "name": "read_file",
                "result": {"success": False, "error": "disk I/O crash", "recoverable": False},
            },
        }
        yield {
            "type": "done",
            "event": "done",
            "data": {"final_answer": "Encountered disk crash."},
        }

    svc_err = DraftService(
        db=db_session,
        clsi_compiler=fake_compiler,
        ai_tracing=tracer_err,
        openai_client=client_rec,
    )
    with patch(
        "api.agents.latex_coauthor_agent.LatexCoauthorAgent.run_stream",
        side_effect=_failing_agent_stream,
    ):
        async for _ in svc_err.stream_chat_assist(
            user_id=user.id,
            draft_id=draft.id,
            thread_id=thread.id,
            thread=thread,
            message="Trigger unrecoverable error",
        ):
            pass

    err_meta = fake_lf_err.spans[0].updates[-1]["metadata"]
    assert err_meta["qc_verdict"] == "FAIL"
    assert err_meta["qc_error_category"] == "TOOL_EXECUTION_ERROR"
    assert err_meta["tool_error_count"] == 1


def test_writing_coauthor_strips_latex_comments_and_scopes_citation_audit(tmp_path: Path) -> None:
    """Comments (% \\cite{ghost}) and unrelated workspace .tex files must be excluded from citation audit."""
    main_tex = (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "Achieves 50\\% speedup \\cite{vaswani2017}.\n"
        "% \\cite{commented_ghost_key}\n"
        "\\input{sections/method}\n"
        "\\end{document}\n"
    )
    bib_text = "@inproceedings{vaswani2017, title={Attention}, year={2017}}\n"

    assert _extract_cited_keys_from_text(main_tex) == ["vaswani2017"]

    (tmp_path / "sections").mkdir()
    (tmp_path / "sections" / "method.tex").write_text(
        "% \\cite{subfile_comment_ghost}\nMethod uses \\cite{dao2022}.\n",
        encoding="utf-8",
    )
    # Unrelated pre-existing .tex file not referenced by \input and not touched
    (tmp_path / "scratch").mkdir()
    (tmp_path / "scratch" / "unused_notes.tex").write_text(
        "Old draft \\cite{unrelated_unused_key}.\n",
        encoding="utf-8",
    )

    valid_bib, cited = _collect_workspace_bib_and_cited_keys(
        tmp_path,
        main_tex,
        bib_text,
        "Updated section.",
    )
    assert valid_bib == {"vaswani2017"}
    assert "vaswani2017" in cited
    assert "dao2022" in cited
    assert "commented_ghost_key" not in cited
    assert "subfile_comment_ghost" not in cited
    assert "unrelated_unused_key" not in cited

    # Touched subfile IS included when explicitly edited in the turn
    _, cited_with_touched = _collect_workspace_bib_and_cited_keys(
        tmp_path,
        main_tex,
        bib_text,
        "Updated scratch.",
        touched_tex_paths={"scratch/unused_notes.tex"},
    )
    assert "unrelated_unused_key" in cited_with_touched
