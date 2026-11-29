"""TDD tests for 12-turn multi-cycle memory compaction, quantitative anchor pinning, and active framing."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
import pytest_asyncio
from api.db.models.session import ResearchSessionModel
from api.db.models.user import UserModel
from api.services.ai_tracing_service import AITracingService
from api.services.conversation_memory_service import (
    ConversationMemoryService,
    MemoryContextBundle,
    TurnPair,
    extract_quantitative_anchors,
)
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> UserModel:
    """Create an isolated test scholar user in the rollback transaction."""
    user = UserModel(
        id=uuid4(),
        email=f"memory.12turn.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="hashed-test-password",
        full_name="Dr. Twelve Turn Tester",
    )
    db_session.add(user)
    await db_session.commit()
    return user


def _make_turn(idx: int, q: str | None = None, a: str | None = None) -> TurnPair:
    return TurnPair(
        question=q or f"Turn {idx} question about FlashAttention-2",
        answer=a or f"Turn {idx} answer: FlashAttention-2 reaches 225 TFLOPs/s (72% MFU).",
        turn_number=idx,
    )


def test_extract_quantitative_anchors_retains_metrics_and_prunes_superseded() -> None:
    """Quantitative anchors preserve exact metrics/units, prefix scope, deduplicate, and prune superseded."""
    turns = [
        TurnPair(
            question=(
                "For Attention Is All You Need under FP16 24GB budget, what BLEU did it reach?"
            ),
            answer=(
                "WMT14 EN-DE reaches 28.4 BLEU. "
                "WMT14 EN-FR reaches 41.8 BLEU. "
                "wmt14 en-de reaches 28.4 bleu. "
                "PagedAttention achieves <4% KV-cache waste and 2.4× throughput. "
                "FlashAttention-2 hits 225 TFLOPs/s at 72% MFU, while retrieval reaches MRR@10 of 0.42 and pass@1 of 68.5%."
            ),
            turn_number=1,
        ),
        TurnPair(
            question="Use FP16 24GB budget for evaluation.",
            answer="Acknowledged FP16 24GB budget. HippoRAG improves multi-hop QA under 4% overhead.",
            turn_number=2,
        ),
    ]

    anchors = extract_quantitative_anchors(turns, superseded_values=["FP16 24GB"])
    joined = "\n".join(anchors)

    assert "28.4 BLEU" in joined
    assert "WMT14 EN-DE" in joined
    assert "41.8 BLEU" in joined
    assert "EN-FR" in joined
    assert "<4% KV-cache waste" in joined
    assert "225 TFLOPs/s" in joined
    assert "72% MFU" in joined
    assert "MRR@10" in joined
    assert "pass@1" in joined
    assert "2.4×" in joined
    assert "under 4%" in joined
    assert "FP16 24GB" not in joined

    # Scope token prefixed when absent from the sentence itself
    bleu_items = [item for item in anchors if "28.4 BLEU" in item]
    assert len(bleu_items) == 1
    assert bleu_items[0].startswith("Attention Is All You Need:")


@pytest.mark.asyncio
async def test_12_turn_two_cycle_compaction_preserves_early_numbers_when_llm_abbreviates(
    db_session: AsyncSession,
    test_user: UserModel,
) -> None:
    """Turn 6 and Turn 11+ compactions preserve 28.4 BLEU despite abbreviated LLM digests and overwrite budgets cleanly."""
    thread = ResearchSessionModel(
        id=uuid4(),
        user_id=test_user.id,
        title="12-Turn Multi-Cycle Memory Thread",
        workspace_type="reading",
    )
    db_session.add(thread)
    await db_session.commit()

    turns_14: list[TurnPair] = [
        TurnPair(
            question=(
                "Use GPU FP16 24GB budget, answer in tiếng Việt, and keep notation "
                r"\mathbf{Q}, \mathbf{K}, \mathbf{V} for Attention Is All You Need."
            ),
            answer=(
                "Attention Is All You Need reaches 28.4 BLEU on WMT14 EN-DE and 41.8 BLEU on EN-FR. "
                "PagedAttention achieves <4% KV-cache waste."
            ),
            turn_number=1,
        ),
        _make_turn(2),
        _make_turn(3),
        _make_turn(4),
        TurnPair(
            question="Update GPU budget from FP16 24GB to INT8 16GB, keep notation from Turn 1.",
            answer="Updated GPU budget to INT8 16GB while retaining Turn 1 notation.",
            turn_number=5,
        ),
        _make_turn(6),
        _make_turn(7),
        _make_turn(8),
        TurnPair(
            question="Switch GPU budget from INT8 16GB to BF16 40GB, keep notation from Turn 1.",
            answer="Switched GPU budget to BF16 40GB while keeping Turn 1 notation.",
            turn_number=9,
        ),
        _make_turn(10),
        _make_turn(11),
        _make_turn(12),
        _make_turn(13),
        _make_turn(14),
    ]

    # LLM stub intentionally omits 28.4 BLEU and retains stale values to test deterministic safeguard
    turn_6_abbreviated_llm = (
        "[User Constraints & Preferences]\n"
        "- Hardware/GPU: FP16 24GB\n"
        "- Language: tiếng Việt\n"
        "- Notation: \\mathbf{Q}, \\mathbf{K}, \\mathbf{V}\n\n"
        "[Established Findings & Numbers]\n"
        "- PagedAttention achieves <4% KV-cache waste.\n\n"
        "[Target Scope]\n"
        "- Attention Is All You Need\n\n"
        "[Open Thread Direction]\n"
        "- Continue evaluating Attention Is All You Need under FP16 24GB."
    )
    turn_11_abbreviated_llm = (
        "[User Constraints & Preferences]\n"
        "- Hardware/GPU: FP16 24GB\n"
        "- Hardware/GPU: INT8 16GB\n"
        "- Language: tiếng Việt\n"
        "- Notation: \\mathbf{Q}, \\mathbf{K}, \\mathbf{V}\n\n"
        "[Established Findings & Numbers]\n"
        "- FlashAttention-2 reaches 225 TFLOPs/s (72% MFU).\n\n"
        "[Target Scope]\n"
        "- Attention Is All You Need\n\n"
        "[Open Thread Direction]\n"
        "- Evaluate FP16 24GB and INT8 16GB memory bounds."
    )
    turn_14_abbreviated_llm = (
        "[User Constraints & Preferences]\n"
        "- Hardware/GPU: INT8 16GB\n"
        "- Hardware/GPU: BF16 40GB\n"
        "- Language: tiếng Việt\n"
        "- Notation: \\mathbf{Q}, \\mathbf{K}, \\mathbf{V}\n\n"
        "[Established Findings & Numbers]\n"
        "- FlashAttention-2 reaches 225 TFLOPs/s (72% MFU).\n\n"
        "[Target Scope]\n"
        "- Attention Is All You Need\n\n"
        "[Open Thread Direction]\n"
        "- Evaluate INT8 16GB vs BF16 40GB throughput."
    )

    fake_client = MagicMock()
    fake_client.responses = MagicMock()
    fake_client.responses.create = AsyncMock(
        side_effect=[
            SimpleNamespace(output_text=turn_6_abbreviated_llm, usage=None),
            SimpleNamespace(output_text=turn_11_abbreviated_llm, usage=None),
            SimpleNamespace(output_text=turn_14_abbreviated_llm, usage=None),
        ]
    )

    svc = ConversationMemoryService(ai_tracing=AITracingService(enabled=False))

    # Cycle 1: Turn 6 compaction (older_turns = 1)
    ok_t6 = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="reading",
        thread_id=thread.id,
        all_turns=turns_14[:6],
        openai_client=fake_client,
        model="gpt-6-luna",
    )
    assert ok_t6 is True
    await db_session.refresh(thread)
    assert thread.memory_summary_turn_count == 1
    assert thread.memory_summary is not None
    assert "28.4 BLEU" in thread.memory_summary
    assert "41.8 BLEU" in thread.memory_summary
    assert "<4% KV-cache waste" in thread.memory_summary
    assert fake_client.responses.create.call_args.kwargs["max_output_tokens"] == 1200

    # Cycle 2: Turn 11 compaction (older_turns = 6, includes Turn 5 overwrite)
    ok_t11 = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="reading",
        thread_id=thread.id,
        all_turns=turns_14[:11],
        openai_client=fake_client,
        model="gpt-6-luna",
    )
    assert ok_t11 is True
    await db_session.refresh(thread)
    assert thread.memory_summary_turn_count == 6
    assert thread.memory_summary is not None
    assert "28.4 BLEU" in thread.memory_summary
    assert "INT8 16GB" in thread.memory_summary
    assert "FP16 24GB" not in thread.memory_summary
    assert r"\mathbf{Q}, \mathbf{K}, \mathbf{V}" in thread.memory_summary

    # Cycle 3: Turn 14 compaction (older_turns = 9, includes Turn 9 overwrite to BF16 40GB)
    ok_t14 = await svc.refresh_long_term_memory_if_needed(
        db_session,
        workspace="reading",
        thread_id=thread.id,
        all_turns=turns_14,
        openai_client=fake_client,
        model="gpt-6-luna",
    )
    assert ok_t14 is True
    await db_session.refresh(thread)
    assert thread.memory_summary_turn_count == 9
    assert thread.memory_summary is not None
    assert "28.4 BLEU" in thread.memory_summary
    assert "BF16 40GB" in thread.memory_summary
    assert "FP16 24GB" not in thread.memory_summary
    assert "INT8 16GB" not in thread.memory_summary


def test_build_prompt_blocks_includes_active_session_memory_contract() -> None:
    """ACTIVE SESSION MEMORY CONTRACT is prepended when constraints exist in digest or short-term turns."""
    svc = ConversationMemoryService(ai_tracing=AITracingService(enabled=False))

    # 1. Empty / first_turn -> empty prompt block
    empty_bundle = MemoryContextBundle(
        memory_mode="first_turn",
        short_term_turns=[],
        short_term_preview=[],
        long_term_digest=None,
        long_term_digest_used=False,
    )
    assert svc.build_prompt_blocks(empty_bundle) == ""

    # 2. Pure informational short-term turn without constraints -> no contract header
    no_constraint_bundle = MemoryContextBundle(
        memory_mode="short_term_only",
        short_term_turns=[
            TurnPair(
                question="What is the latency of FlashAttention?",
                answer="FlashAttention reduces HBM reads and speeds up attention.",
                turn_number=1,
            )
        ],
        short_term_preview=[],
        long_term_digest=None,
        long_term_digest_used=False,
        total_prior_turns=1,
    )
    no_constraint_blocks = svc.build_prompt_blocks(no_constraint_bundle)
    assert "ACTIVE SESSION MEMORY CONTRACT" not in no_constraint_blocks

    # 3. Non-empty [User Constraints & Preferences] in long_term_digest -> contract prepended
    digest_bundle = MemoryContextBundle(
        memory_mode="short_and_long_term",
        short_term_turns=[_make_turn(6)],
        short_term_preview=[],
        long_term_digest=(
            "[User Constraints & Preferences]\n"
            "- Hardware/GPU: BF16 40GB\n\n"
            "[Established Findings & Numbers]\n"
            "- Attention Is All You Need: WMT14 EN-DE reaches 28.4 BLEU.\n\n"
            "[Target Scope]\n"
            "- Attention Is All You Need\n\n"
            "[Open Thread Direction]\n"
            "- Summarize takeaways."
        ),
        long_term_digest_used=True,
        total_prior_turns=6,
    )
    digest_blocks = svc.build_prompt_blocks(digest_bundle)
    assert digest_blocks.startswith("ACTIVE SESSION MEMORY CONTRACT")
    assert "BF16 40GB" in digest_blocks
    assert "[Established Findings & Numbers]" in digest_blocks

    # 4. Short-term turns containing constraint slot -> contract prepended even without digest
    short_term_constraint_bundle = MemoryContextBundle(
        memory_mode="short_term_only",
        short_term_turns=[
            TurnPair(
                question="Use GPU INT8 16GB and answer in Vietnamese.",
                answer="Confirmed INT8 16GB in Vietnamese.",
                turn_number=1,
            )
        ],
        short_term_preview=[],
        long_term_digest=None,
        long_term_digest_used=False,
        total_prior_turns=1,
    )
    short_blocks = svc.build_prompt_blocks(short_term_constraint_bundle)
    assert short_blocks.startswith("ACTIVE SESSION MEMORY CONTRACT")
    assert "Short-Term Verbatim Recent Turns" in short_blocks

    # 5. Declarative non-constraint sentence with slot keywords -> must NOT trigger contract
    declarative_bundle = MemoryContextBundle(
        memory_mode="short_term_only",
        short_term_turns=[
            TurnPair(
                question="FlashAttention-2 improves H100 throughput. How does tiling work?",
                answer="SRAM tiling fuses QK^T and softmax to avoid HBM round-trips.",
                turn_number=1,
            )
        ],
        short_term_preview=[],
        long_term_digest=None,
        long_term_digest_used=False,
        total_prior_turns=1,
    )
    declarative_blocks = svc.build_prompt_blocks(declarative_bundle)
    assert "ACTIVE SESSION MEMORY CONTRACT" not in declarative_blocks


def test_llm_constraint_update_without_revision_pattern_not_reverted_by_existing_constraints() -> (
    None
):
    """LLM constraint updates not matching regex revision patterns are preserved instead of reverted."""
    svc = ConversationMemoryService(ai_tracing=AITracingService(enabled=False))
    existing_summary = (
        "[User Constraints & Preferences]\n"
        "- Hardware/GPU: FP16 24GB\n"
        "- Language: Vietnamese (tiếng Việt)\n"
        "- Notation: \\mathbf{Q}, \\mathbf{K}, \\mathbf{V}\n\n"
        "[Established Findings & Numbers]\n"
        "- Attention Is All You Need: WMT14 EN-DE reaches 28.4 BLEU.\n\n"
        "[Target Scope]\n"
        "- Attention Is All You Need\n\n"
        "[Open Thread Direction]\n"
        "- Analyze memory bounds."
    )
    newly_aged_turns = [
        TurnPair(
            question="Từ giờ chỉ viết bằng tiếng Anh nhé. We moved to an A100 node.",
            answer="Understood: English responses for A100 node.",
            turn_number=7,
        )
    ]
    # LLM correctly picks up the implicit updates while omitting the unchanged Notation line
    llm_normalized = (
        "[User Constraints & Preferences]\n"
        "- Hardware/GPU: A100 node\n"
        "- Language: English\n\n"
        "[Established Findings & Numbers]\n"
        "- Attention Is All You Need: WMT14 EN-DE reaches 28.4 BLEU.\n\n"
        "[Target Scope]\n"
        "- Attention Is All You Need\n\n"
        "[Open Thread Direction]\n"
        "- Analyze memory bounds on A100."
    )

    merged = svc._merge_and_scrub_llm_digest(
        normalized=llm_normalized,
        existing_summary=existing_summary,
        newly_aged_turns=newly_aged_turns,
    )
    assert "Language: English" in merged
    assert "Hardware/GPU: A100 node" in merged
    assert "Vietnamese (tiếng Việt)" not in merged
    assert "FP16 24GB" not in merged
    assert r"Notation: \mathbf{Q}, \mathbf{K}, \mathbf{V}" in merged


def test_distinct_percentage_and_multiplier_anchors_not_collapsed() -> None:
    """Distinct numeric tokens (4% vs 24%, 2x vs 12x) are both retained without substring collapse."""
    turns = [
        TurnPair(
            question="Compare KV-cache waste and speedup across methods.",
            answer=(
                "Baseline suffers 24% KV-cache waste and achieves 12x batching capacity. "
                "PagedAttention achieves 4% KV-cache waste and 2x higher throughput."
            ),
            turn_number=1,
        )
    ]
    anchors = extract_quantitative_anchors(turns)
    joined = "\n".join(anchors)
    assert "24% KV-cache waste" in joined
    assert "4% KV-cache waste" in joined
    assert "12x batching capacity" in joined
    assert "2x higher throughput" in joined

    from api.services.conversation_memory_service import _merge_quantitative_findings

    merged = _merge_quantitative_findings(
        llm_findings=["Baseline suffers 24% KV-cache waste and achieves 12x batching capacity."],
        existing_findings=[],
        new_anchors=["PagedAttention achieves 4% KV-cache waste and 2x higher throughput."],
        superseded_values=[],
    )
    assert len(merged) == 2
    assert any("24%" in item and "12x" in item for item in merged)
    assert any("4%" in item and "2x" in item for item in merged)
