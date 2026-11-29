"""TDD regression suite for the 5 systematic-debugging root causes across VeriScholar 4-AI."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.services.session_chat_service import QueryRewriteBundle, SessionChatService
from pydantic import SecretStr


@pytest.mark.asyncio
async def test_standalone_english_turn1_rewrite_skips_llm_while_multiturn_uses_responses_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Root Cause #2A: Turn-1 standalone English queries skip redundant LLM rewrite;
    Vietnamese or multi-turn queries use Responses API when available."""
    monkeypatch.setattr("api.services.session_chat_service.settings.ENVIRONMENT", "development")
    monkeypatch.setattr("api.services.session_chat_service.settings.OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(
        "api.services.session_chat_service.settings.OPENAI_API_KEY",
        SecretStr("sk-test-live-rewrite-key"),
    )

    responses_spy = AsyncMock(
        return_value=SimpleNamespace(
            output_text=(
                '{"condensed_query": "How does PagedAttention cut waste?", '
                '"english_query": "PagedAttention KV-cache waste under 4%", '
                '"hyde_passage": "PagedAttention partitions KV cache into non-contiguous blocks."}'
            ),
            usage=SimpleNamespace(input_tokens=80, output_tokens=45, total_tokens=125),
        )
    )
    fake_client = SimpleNamespace(responses=SimpleNamespace(create=responses_spy))
    factory_spy = MagicMock(return_value=fake_client)
    monkeypatch.setattr(
        "api.services.session_chat_service.create_async_openai_client",
        factory_spy,
    )

    svc = SessionChatService(db=MagicMock())

    # 1. Standalone Turn-1 English query (no chat_history, no Vietnamese) -> ZERO LLM calls
    en_bundle = await svc.rewrite_query_bundle(
        raw_query="Compare FlashAttention and FlashAttention-2 A100 FLOPs/s utilization.",
        chat_history=[],
    )
    assert isinstance(en_bundle, QueryRewriteBundle)
    assert "FlashAttention-2" in en_bundle.condensed_query
    assert "FlashAttention-2" in en_bundle.english_query
    assert responses_spy.await_count == 0
    assert factory_spy.call_count == 0

    # 2. Vietnamese Turn-1 query -> invokes Responses API to translate technical keywords
    vi_bundle = await svc.rewrite_query_bundle(
        raw_query="PagedAttention giảm lãng phí bộ nhớ KV-cache như thế nào?",
        chat_history=[],
    )
    assert responses_spy.await_count == 1
    assert "PagedAttention" in vi_bundle.english_query


@pytest.mark.asyncio
async def test_retrieve_evidence_for_agent_skips_redundant_llm_query_rewrite() -> None:
    """Root Cause #2B: Agent tool callback _retrieve_evidence_for_agent must supply a
    deterministic precomputed_bundle so every tool call does not fire another LLM rewrite."""
    svc = SessionChatService(db=MagicMock())
    svc.rewrite_query_bundle = AsyncMock(
        side_effect=AssertionError(
            "Agent tool retrieval must NOT trigger another LLM rewrite_query_bundle call!"
        )
    )

    captured_kwargs: dict[str, object] = {}

    async def _fake_retrieve_context(**kwargs: object):
        captured_kwargs.update(kwargs)
        return [], [], False

    svc.retrieve_and_prepare_context = _fake_retrieve_context  # type: ignore[method-assign]

    res = await svc._retrieve_evidence_for_agent(
        session_id=uuid4(),
        user_id=uuid4(),
        query="Table 2 Amazon2M 4-layer GCN training time 36 minutes",
        target_doc_ids=[uuid4()],
        target_section="experiments",
        limit=8,
    )
    assert res == []
    pre_bundle = captured_kwargs.get("precomputed_bundle")
    assert isinstance(pre_bundle, QueryRewriteBundle)
    assert "experiments" in pre_bundle.condensed_query.lower()
    assert "Amazon2M" in pre_bundle.english_query


def test_socratic_system_prompt_unifies_with_yaml_without_legacy_cite_conflict() -> None:
    """Root Cause #5B: Reading system prompt must come from canonical socratic_agent.yaml
    and never instruct legacy [cite:chunk_id:page:...] syntax that conflicts with [Cite:N|Label]."""
    from api.services.prompt_manager import PromptManager

    yaml_prompt = PromptManager().get_prompt("agents/socratic_agent").system_prompt
    service_prompt = SessionChatService._build_socratic_system_prompt()

    assert yaml_prompt.strip() in service_prompt
    assert "[Cite:N|" in service_prompt or "[Cite:1|" in service_prompt
    assert "[cite:chunk_id:" not in service_prompt
    assert "[cite:TênKháiNiệm]" not in service_prompt


def test_compute_socratic_max_tool_iterations_avoids_multipaper_starvation() -> None:
    """Root Cause #3: Having 1 prefetched chunk per paper across 3-5 papers must NOT
    throttle SocraticAgent down to max_tool_iterations=2."""
    from api.services.session_chat_service import _compute_socratic_max_tool_iterations

    five_docs = [uuid4() for _ in range(5)]
    prefetched_5 = [{"document_id": str(d)} for d in five_docs]
    assert _compute_socratic_max_tool_iterations(five_docs, prefetched_5) == 4

    one_doc = [uuid4()]
    prefetched_1 = [{"document_id": str(one_doc[0])}]
    assert _compute_socratic_max_tool_iterations(one_doc, prefetched_1) == 3
    assert _compute_socratic_max_tool_iterations(one_doc, []) == 4


def test_extract_bibtex_paper_hints_parses_titles_and_arxiv_ids() -> None:
    """Root Cause #4A: Extract clean paper titles and arXiv IDs from draft references.bib."""
    from api.services.graph_rag_service import extract_bibtex_paper_hints

    bib = """
    @article{dao2023flashattention2,
      title={{FlashAttention-2}: Faster Attention with Better Parallelism and Work Partitioning},
      author={Dao, Tri},
      journal={arXiv preprint arXiv:2307.08691},
      year={2023}
    }
    @inproceedings{kwon2023efficient,
      title={Efficient Memory Management for Large Language Model Serving with {PagedAttention}},
      eprint={2309.06180},
      year={2023}
    }
    """
    titles, arxiv_ids = extract_bibtex_paper_hints(bib)
    assert (
        "FlashAttention-2: Faster Attention with Better Parallelism and Work Partitioning" in titles
    )
    assert (
        "Efficient Memory Management for Large Language Model Serving with PagedAttention" in titles
    )
    assert "2307.08691" in arxiv_ids
    assert "2309.06180" in arxiv_ids


@pytest.mark.asyncio
async def test_retrieve_writing_evidence_prioritizes_bibtex_scoped_documents(
    db_session,
) -> None:
    """Root Cause #4B: retrieve_writing_evidence boosts chunks from papers cited in references.bib
    even when generic lexical gates would otherwise drop or bury the metric chunk."""
    from api.db.models.chunk import DocumentChunkModel
    from api.db.models.document import DocumentModel
    from api.db.models.user import UserModel
    from api.services.ai_tracing_service import AITracingService
    from api.services.graph_rag_service import GraphRAGService

    test_user = UserModel(
        id=uuid4(),
        email=f"bib-scope-{uuid4().hex[:8]}@example.com",
        hashed_password="hashed",
        full_name="Bib Scope Tester",
    )
    db_session.add(test_user)
    await db_session.flush()

    cited_doc = DocumentModel(
        id=uuid4(),
        user_id=test_user.id,
        filename="2307.08691.pdf",
        title="FlashAttention-2: Faster Attention with Better Parallelism and Work Partitioning",
        authors=["Tri Dao"],
        publication_year=2023,
        content_hash="a" * 64,
        file_size_bytes=1024,
        status="ready",
        stage="completed",
    )
    distractor_doc = DocumentModel(
        id=uuid4(),
        user_id=test_user.id,
        filename="distractor.pdf",
        title="Generic GPU Throughput Survey",
        authors=["Other Author"],
        publication_year=2022,
        content_hash="b" * 64,
        file_size_bytes=1024,
        status="ready",
        stage="completed",
    )
    db_session.add_all([cited_doc, distractor_doc])
    await db_session.flush()

    target_vec = [0.2] * 1536
    # Cited paper chunk holds the exact metric (225 TFLOPs/s, 72% MFU) with slightly lower raw cosine
    cited_chunk = DocumentChunkModel(
        id=uuid4(),
        document_id=cited_doc.id,
        user_id=test_user.id,
        chunk_index=4,
        page_number=6,
        content="End-to-end GPT training reaches up to 225 TFLOPs/s per A100 GPU (72% MFU).",
        token_count=24,
        embedding=target_vec,
    )
    distractor_chunk = DocumentChunkModel(
        id=uuid4(),
        document_id=distractor_doc.id,
        user_id=test_user.id,
        chunk_index=0,
        page_number=1,
        content="Audit draft numeric consistency across GPU throughput claims in section 4.",
        token_count=20,
        embedding=target_vec,
    )
    db_session.add_all([cited_chunk, distractor_chunk])
    await db_session.flush()

    fake_emb = SimpleNamespace(get_embedding=AsyncMock(return_value=target_vec))
    rag = GraphRAGService(embedding_service=fake_emb, ai_tracing=AITracingService(enabled=False))

    results = await rag.retrieve_writing_evidence(
        db=db_session,
        user_id=test_user.id,
        query="Audit draft numeric consistency across GPU throughput claims in section 4",
        top_k=5,
        preferred_titles=[
            "FlashAttention-2: Faster Attention with Better Parallelism and Work Partitioning"
        ],
        preferred_arxiv_ids=["2307.08691"],
    )
    assert len(results) >= 1
    assert results[0]["document_id"] == str(cited_doc.id)
    assert "225 TFLOPs/s" in results[0]["excerpt"]


def test_study_prompt_has_rule3_neutrality_and_concrete_note_index_range() -> None:
    """Root Cause #5A: Study Studio prompt must separate Rule 3 balanced verification
    (forbidding 'mostly accurate' false nitpicks on valid notes) and provide concrete
    [1]..[5] vs [6]..[9] index bounds in user turn content."""
    from api.services.study_assistant_service import (
        DualLayerContext,
        Layer1NoteItem,
        _build_developer_prompt,
        _build_user_turn_content,
    )

    dev_prompt = _build_developer_prompt(None)
    for num in ("1.", "2.", "3.", "4.", "5.", "6."):
        assert f"\n{num} " in f"\n{dev_prompt}"
    assert "mostly accurate" in dev_prompt.lower()

    ctx = DualLayerContext(
        notes=[
            Layer1NoteItem(
                note_id=f"n{i}",
                document_id="d1",
                document_title=f"Paper {i}",
                authors=["Author"],
                year=2023,
                page_number=i,
                selected_text=f"Quote {i}",
                user_note=f"Memo {i}",
                tags=[],
                is_source_detached=False,
            )
            for i in range(1, 6)
        ],
        chunks=[
            {
                "index": 5 + j,
                "chunk_id": f"c{j}",
                "document_id": "d1",
                "document_title": "Paper 1",
                "page_number": j,
                "content": f"Chunk {j}",
            }
            for j in range(1, 5)
        ],
    )
    turn_txt = _build_user_turn_content("Synthesize my 5 notes", ctx)
    assert "[1]..[5]" in turn_txt
    assert "[6]..[9]" in turn_txt


@pytest.mark.asyncio
async def test_eval_judge_rubric_and_dataset_prompt_fact_contract() -> None:
    """Root Cause #1: Judge system prompt must explicitly define PASS vs WARN vs FAIL
    without penalizing unasked sub-qualifiers, and golden prompts must ask for every
    dimension checked in expected_facts."""
    import json
    import sys
    from pathlib import Path

    apps_api_dir = Path(__file__).resolve().parents[2]
    if str(apps_api_dir) not in sys.path:
        sys.path.insert(0, str(apps_api_dir))

    from api.services.ai_tracing_service import AITracingService
    from evals.dataset_loader import load_golden_suites
    from scripts.run_4ai_live_eval import evaluate_with_llm_judge

    pack = load_golden_suites("all")
    by_id = {c.id: c for c in pack.cases}

    # 1. Dataset prompt <-> expected_facts 1:1 alignment
    bilingual = by_id["READ-BILINGUAL-04"]
    assert "tham số" in bilingual.prompt.lower() and "flops" in bilingual.prompt.lower()

    read_1p = by_id["READ-1P-03"]
    assert "copy-on-write" in read_1p.prompt.lower()

    read_3p = by_id["READ-3P-01"]
    assert "tiling" in read_3p.prompt.lower() and "work partitioning" in read_3p.prompt.lower()

    read_5p = by_id["READ-5P-01"]
    fa_fact = next(f for f in read_5p.expected_facts if f.startswith("FlashAttention:"))
    assert "3x" in fa_fact or "or " in fa_fact.lower()

    notes_synth = by_id["NOTES-SYNTH-01"]
    assert "training" in notes_synth.prompt.lower() and "serving" in notes_synth.prompt.lower()

    # 2. Judge rubric explicit PASS / WARN / FAIL decision contract
    captured_inputs: list[object] = []

    class _FakeResponses:
        async def create(self, **kwargs: object) -> object:
            captured_inputs.append(kwargs.get("input"))
            payload = {
                "faithfulness": 1.0,
                "answer_relevance": 1.0,
                "memory_retention": None,
                "verdict": "PASS",
                "missing_facts": [],
                "violated_forbidden_claims": [],
                "rationale": "Grounded and complete.",
            }
            return SimpleNamespace(output_text=json.dumps(payload), usage=None)

    fake_client = SimpleNamespace(responses=_FakeResponses())
    verdict = await evaluate_with_llm_judge(
        judge_client=fake_client,
        ai_tracing=AITracingService(enabled=False),
        judge_model="gpt-6-luna",
        case=read_1p,
        answer="PagedAttention uses virtual blocks (<4% waste, 2-4x throughput) [Cite:1|Blocks].",
        retrieved_evidence="PagedAttention partitions KV cache (<4% waste, 2-4x throughput).",
    )
    assert verdict.verdict == "PASS"
    dev_msg = captured_inputs[0][0]["content"]
    assert "Return `PASS`" in dev_msg
    assert "Return `WARN`" in dev_msg
    assert "Return `FAIL`" in dev_msg
