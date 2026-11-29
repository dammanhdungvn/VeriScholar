"""TDD tests for Shared Dual Memory Engine (ConversationMemoryService + DB migration)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import openai
import pytest
import pytest_asyncio
from api.db.models.draft import DraftModel
from api.db.models.session import ResearchSessionModel, SessionThreadModel
from api.db.models.user import UserModel
from api.services.ai_tracing_service import AITracingService, NoOpTraceSpan
from api.services.conversation_memory_service import (
    SHORT_TERM_TURNS,
    ConversationMemoryService,
    MemoryContextBundle,
    TurnPair,
)
from sqlalchemy.ext.asyncio import AsyncSession

REQUIRED_DIGEST_SECTIONS = (
    "[User Constraints & Preferences]",
    "[Established Findings & Numbers]",
    "[Target Scope]",
    "[Open Thread Direction]",
)


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> UserModel:
    """Create an isolated test scholar user in the rollback transaction."""
    user = UserModel(
        id=uuid4(),
        email=f"memory.tester.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="hashed-test-password",
        full_name="Dr. Memory Tester",
    )
    db_session.add(user)
    await db_session.commit()
    return user


def _make_turn(idx: int, q: str | None = None, a: str | None = None) -> TurnPair:
    return TurnPair(
        question=q or f"Turn {idx} question about FlashAttention-2",
        answer=a or f"Turn {idx} answer: FlashAttention-2 reaches 225 TFLOPs/s (72% utilization).",
    )


@pytest.mark.asyncio
async def test_turn_1_first_turn_memory_mode(
    db_session: AsyncSession,
    test_user: UserModel,
) -> None:
    """Turn 1 -> memory_mode == 'first_turn', short_term_turns == [], long_term_digest_used is False."""
    session = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Memory Reading Session",
        workspace_type="reading",
    )
    thread = SessionThreadModel(
        id=uuid4(),
        session_id=session.id,
        user_id=test_user.id,
        title="New Chat",
    )
    db_session.add_all([session, thread])
    await db_session.commit()

    svc = ConversationMemoryService()
    bundle = await svc.load_turn_memory(
        db_session,
        workspace="reading",
        thread_id=thread.id,
        all_prior_turns=[],
        workspace_anchors_count=0,
    )

    assert isinstance(bundle, MemoryContextBundle)
    assert SHORT_TERM_TURNS == 5
    assert bundle.memory_mode == "first_turn"
    assert bundle.short_term_turns == []
    assert bundle.short_term_preview == []
    assert bundle.long_term_digest is None
    assert bundle.long_term_digest_used is False
    assert bundle.workspace_anchors_count == 0
    assert bundle.total_prior_turns == 0
    assert svc.build_prompt_blocks(bundle) == ""


@pytest.mark.asyncio
async def test_turn_3_short_term_only_returns_exact_prior_2_turns(
    db_session: AsyncSession,
    test_user: UserModel,
) -> None:
    """Turn 3 -> memory_mode == 'short_term_only', returns exact prior 2 turns, long_term_digest_used is False."""
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Graph Inquiry",
        workspace_type="graph",
    )
    db_session.add(thread)
    await db_session.commit()

    prior_turns = [
        TurnPair(
            question="Use GPU FP16 24GB and answer in Vietnamese.",
            answer="Understood: GPU FP16 24GB budget, Vietnamese explanations.",
        ),
        TurnPair(
            question="Compare FlashAttention vs standard attention.",
            answer="FlashAttention uses O(N) SRAM tiling and achieves 2.4x speedup.",
        ),
    ]

    svc = ConversationMemoryService()
    bundle = await svc.load_turn_memory(
        db_session,
        workspace="graph",
        thread_id=thread.id,
        all_prior_turns=prior_turns,
        workspace_anchors_count=2,
    )

    assert bundle.memory_mode == "short_term_only"
    assert bundle.short_term_turns == prior_turns
    assert len(bundle.short_term_preview) == 2
    assert bundle.long_term_digest_used is False
    assert bundle.long_term_digest is None
    assert bundle.workspace_anchors_count == 2
    assert bundle.total_prior_turns == 2

    prompt_block = svc.build_prompt_blocks(bundle)
    assert "Short-Term" in prompt_block
    assert "GPU FP16 24GB" in prompt_block
    assert "2.4x speedup" in prompt_block
    assert "Long-Term Session Memory Digest" not in prompt_block


@pytest.mark.asyncio
async def test_turn_6_compaction_and_turn_7_recall_for_reading_and_writing_without_bumping_draft_version(
    db_session: AsyncSession,
    test_user: UserModel,
) -> None:
    """Turn 6 compacts Turn 1 into 4-section digest on session_threads & research_sessions without touching drafts."""
    reading_session = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Attention Is All You Need",
        workspace_type="reading",
    )
    reading_thread = SessionThreadModel(
        id=uuid4(),
        session_id=reading_session.id,
        user_id=test_user.id,
        title="Math Thread",
    )
    draft = DraftModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Memory Paper Draft",
        content=r"\section{Method} Initial content.",
        bib_content="",
        format="latex",
        version=1,
    )
    writing_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Writing Thread",
        workspace_type="writing",
        draft_id=draft.id,
    )
    db_session.add_all([reading_session, reading_thread, draft, writing_thread])
    await db_session.commit()

    turns_6 = [
        TurnPair(
            question=(
                "Use GPU FP16 24GB budget, answer in tiếng Việt, and keep notation "
                r"\mathbf{Q}, \mathbf{K}, \mathbf{V} for Attention Is All You Need."
            ),
            answer=(
                "Confirmed: GPU FP16 24GB, tiếng Việt, notation \\mathbf{Q}, \\mathbf{K}, \\mathbf{V}. "
                "WMT14 EN-DE Transformer-big reaches 28.4 BLEU [Cite: doc1, p.8]."
            ),
        ),
        _make_turn(2),
        _make_turn(3),
        _make_turn(4),
        _make_turn(5),
        _make_turn(6),
    ]

    svc = ConversationMemoryService()

    # Compact Reading thread (session_threads)
    refreshed_reading = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="reading",
        thread_id=reading_thread.id,
        all_turns=turns_6,
        openai_client=None,
    )
    assert refreshed_reading is True

    # Calling again with identical turn count must be idempotent
    refreshed_reading_again = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="reading",
        thread_id=reading_thread.id,
        all_turns=turns_6,
        openai_client=None,
    )
    assert refreshed_reading_again is False

    # Compact Writing thread (research_sessions), verify drafts.version stays 1
    refreshed_writing = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="writing",
        thread_id=writing_thread.id,
        all_turns=turns_6,
        openai_client=None,
    )
    assert refreshed_writing is True

    await db_session.refresh(reading_thread)
    await db_session.refresh(writing_thread)
    await db_session.refresh(draft)

    assert reading_thread.memory_summary is not None
    assert reading_thread.memory_summary_turn_count == 1
    assert writing_thread.memory_summary is not None
    assert writing_thread.memory_summary_turn_count == 1
    assert draft.version == 1

    for section_header in REQUIRED_DIGEST_SECTIONS:
        assert section_header in reading_thread.memory_summary
        assert section_header in writing_thread.memory_summary

    # Turn 7 load_turn_memory reads pre-persisted memory_summary
    bundle_t7 = await svc.load_turn_memory(
        db_session,
        workspace="reading",
        thread_id=reading_thread.id,
        all_prior_turns=turns_6,
        workspace_anchors_count=1,
    )
    assert bundle_t7.memory_mode == "short_and_long_term"
    assert bundle_t7.long_term_digest_used is True
    assert bundle_t7.long_term_digest == reading_thread.memory_summary
    assert len(bundle_t7.short_term_turns) == SHORT_TERM_TURNS
    assert bundle_t7.short_term_turns == turns_6[-SHORT_TERM_TURNS:]

    prompt_blocks = svc.build_prompt_blocks(bundle_t7)
    assert "FP16 24GB" in prompt_blocks
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in prompt_blocks
    assert prompt_blocks.index("Long-Term Session Memory Digest") < prompt_blocks.index(
        "Short-Term Verbatim Recent Turns"
    )


@pytest.mark.asyncio
async def test_live_openai_responses_compaction_and_error_fallback(
    db_session: AsyncSession,
    test_user: UserModel,
) -> None:
    """Live compaction calls openai_client.responses.create (gpt-6-luna) with usage accounting and falls back on error."""
    notes_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Study Thread",
        workspace_type="notes",
    )
    db_session.add(notes_thread)
    await db_session.commit()

    llm_digest = (
        "[User Constraints & Preferences]\n"
        "- Hardware/GPU: INT8 16GB\n"
        "- Language: tiếng Việt\n\n"
        "[Established Findings & Numbers]\n"
        "- WMT14 EN-DE Transformer-big achieves 28.4 BLEU.\n\n"
        "[Target Scope]\n"
        "- Attention Is All You Need\n\n"
        "[Open Thread Direction]\n"
        "- Verify KV-cache memory bounds under INT8 16GB."
    )
    fake_response = SimpleNamespace(
        output_text=llm_digest,
        usage=SimpleNamespace(
            input_tokens=420,
            output_tokens=95,
            total_tokens=515,
            input_tokens_details=SimpleNamespace(cached_tokens=100),
            output_tokens_details=SimpleNamespace(reasoning_tokens=0),
        ),
    )
    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(return_value=fake_response)

    tracing = AITracingService(enabled=False)
    gen_spy = MagicMock(return_value=NoOpTraceSpan())
    tracing.generation = gen_spy  # type: ignore[method-assign]

    svc = ConversationMemoryService(ai_tracing=tracing)
    turns_6 = [_make_turn(i) for i in range(1, 7)]

    ok = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="notes",
        thread_id=notes_thread.id,
        all_turns=turns_6,
        openai_client=fake_client,
        model="gpt-6-luna",
    )
    assert ok is True
    fake_client.responses.create.assert_awaited_once()
    call_kwargs = fake_client.responses.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-6-luna"
    assert isinstance(call_kwargs["input"], list)
    assert call_kwargs["input"][0]["role"] == "developer"
    assert "SUPERSEDE" in call_kwargs["input"][0]["content"].upper()
    gen_spy.assert_called_once()
    assert gen_spy.call_args.args[0] == "llm.memory_compaction"

    await db_session.refresh(notes_thread)
    assert notes_thread.memory_summary is not None
    assert "Hardware/GPU: INT8 16GB" in notes_thread.memory_summary
    assert "WMT14 EN-DE Transformer-big achieves 28.4 BLEU." in notes_thread.memory_summary
    assert "225 TFLOPs/s" in notes_thread.memory_summary
    assert "Verify KV-cache memory bounds under INT8 16GB." in notes_thread.memory_summary
    assert notes_thread.memory_summary_turn_count == 1

    # Now simulate Turn 7 where OpenAI raises AuthenticationError -> warning fallback to deterministic extractor
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    resp = httpx.Response(status_code=401, request=req)
    failing_client = MagicMock()
    failing_client.responses = MagicMock()
    failing_client.responses.create = AsyncMock(
        side_effect=openai.AuthenticationError(
            "Incorrect API key sk-secret-1234567890abcdef",
            response=resp,
            body={"error": {"code": "invalid_api_key"}},
        )
    )
    turns_7 = turns_6 + [
        TurnPair(
            question="Update GPU budget from FP16 24GB to INT8 16GB.",
            answer="Updated GPU budget to INT8 16GB.",
        )
    ]
    ok_fallback = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="notes",
        thread_id=notes_thread.id,
        all_turns=turns_7,
        openai_client=failing_client,
        model="gpt-6-luna",
    )
    assert ok_fallback is True
    await db_session.refresh(notes_thread)
    assert notes_thread.memory_summary_turn_count == 2
    assert notes_thread.memory_summary is not None
    for section_header in REQUIRED_DIGEST_SECTIONS:
        assert section_header in notes_thread.memory_summary


@pytest.mark.asyncio
async def test_turn_5_constraint_revision_supersedes_stale_value_and_retains_unchanged(
    db_session: AsyncSession,
    test_user: UserModel,
) -> None:
    """Turn 5 revision (FP16 24GB -> INT8 16GB) supersedes stale budget while keeping unchanged Turn 1 constraints."""
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Long-Turn Overwrite Thread",
        workspace_type="graph",
    )
    db_session.add(thread)
    await db_session.commit()

    turn_1 = TurnPair(
        question=(
            "Tôi đang dùng ngân sách GPU FP16 24GB, hãy trả lời bằng tiếng Việt "
            r"và giữ quy ước ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}."
        ),
        answer=(
            "Đã ghi nhận ngân sách GPU FP16 24GB, trả lời bằng tiếng Việt và giữ "
            r"ký hiệu \mathbf{Q}, \mathbf{K}, \mathbf{V}."
        ),
    )
    turn_5 = TurnPair(
        question="Đổi ngân sách GPU từ FP16 24GB sang INT8 16GB, giữ nguyên quy ước ký hiệu Turn 1.",
        answer="Đã cập nhật ngân sách GPU sang INT8 16GB và giữ nguyên quy ước ký hiệu và tiếng Việt.",
    )
    all_10_turns = [
        turn_1,
        _make_turn(2),
        _make_turn(3),
        _make_turn(4),
        turn_5,
        _make_turn(6),
        _make_turn(7),
        _make_turn(8),
        _make_turn(9),
        _make_turn(10),
    ]

    svc = ConversationMemoryService()

    # Incremental path: Turn 6 compacts Turn 1, then Turn 10 compacts Turns 2..5 (including Turn 5 overwrite)
    assert (
        await svc.refresh_long_term_memory_if_needed(
            db_session,
            workspace="graph",
            thread_id=thread.id,
            all_turns=all_10_turns[:6],
            openai_client=None,
        )
        is True
    )
    await db_session.refresh(thread)
    assert thread.memory_summary is not None
    assert "FP16 24GB" in thread.memory_summary

    assert (
        await svc.refresh_long_term_memory_if_needed(
            db_session,
            workspace="graph",
            thread_id=thread.id,
            all_turns=all_10_turns,
            openai_client=None,
        )
        is True
    )
    await db_session.refresh(thread)
    assert thread.memory_summary_turn_count == 5
    assert thread.memory_summary is not None

    bundle_t11 = await svc.load_turn_memory(
        db_session,
        workspace="graph",
        thread_id=thread.id,
        all_prior_turns=all_10_turns,
    )
    assert bundle_t11.memory_mode == "short_and_long_term"
    assert bundle_t11.long_term_digest_used is True
    assert bundle_t11.long_term_digest is not None
    assert "INT8 16GB" in bundle_t11.long_term_digest
    assert "FP16 24GB" not in bundle_t11.long_term_digest
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in bundle_t11.long_term_digest
    assert "tiếng Việt" in bundle_t11.long_term_digest

    # Single-shot path: fresh thread compacted directly at Turn 10 must also overwrite FP16 24GB -> INT8 16GB
    fresh_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Single-Shot Overwrite Thread",
        workspace_type="graph",
    )
    db_session.add(fresh_thread)
    await db_session.commit()

    assert (
        await svc.refresh_long_term_memory_if_needed(
            db_session,
            workspace="graph",
            thread_id=fresh_thread.id,
            all_turns=all_10_turns,
            openai_client=None,
        )
        is True
    )
    await db_session.refresh(fresh_thread)
    assert fresh_thread.memory_summary_turn_count == 5
    assert fresh_thread.memory_summary is not None
    assert "INT8 16GB" in fresh_thread.memory_summary
    assert "FP16 24GB" not in fresh_thread.memory_summary
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in fresh_thread.memory_summary
    assert "tiếng Việt" in fresh_thread.memory_summary


@pytest.mark.asyncio
async def test_parse_existing_digest_markdown_headers_and_empty_summary_guard(
    db_session: AsyncSession,
    test_user: UserModel,
) -> None:
    """_parse_existing_digest strips leading Markdown markers and compaction ignores stale turn_count when summary is None."""
    from api.services.conversation_memory_service import _parse_existing_digest

    md_digest = (
        "### [User Constraints & Preferences]\n"
        "- GPU: INT8 16GB\n"
        "**[Established Findings & Numbers]**\n"
        "- BLEU: 28.4\n"
    )
    parsed = _parse_existing_digest(md_digest)
    assert parsed["[User Constraints & Preferences]"] == ["GPU: INT8 16GB"]
    assert parsed["[Established Findings & Numbers]"] == ["BLEU: 28.4"]

    corrupted_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Corrupted Turn Count Thread",
        workspace_type="graph",
        memory_summary=None,
        memory_summary_turn_count=3,
    )
    db_session.add(corrupted_thread)
    await db_session.commit()

    svc = ConversationMemoryService()
    turns_6 = [_make_turn(i) for i in range(1, 7)]
    compacted = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="graph",
        thread_id=corrupted_thread.id,
        all_turns=turns_6,
        openai_client=None,
    )
    assert compacted is True
    await db_session.refresh(corrupted_thread)
    assert corrupted_thread.memory_summary is not None
    assert corrupted_thread.memory_summary_turn_count == 1
