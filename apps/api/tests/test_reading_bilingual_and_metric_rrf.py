"""TDD tests for Reading cross-lingual query expansion, quantitative RRF boost, and 5-paper balancing."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.db.models.user import UserModel
from api.services.session_chat_service import (
    QueryRewriteBundle,
    SessionChatService,
    build_bilingual_fts_and_embedding_query,
    is_quantitative_query,
)
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession


def test_is_quantitative_query_detects_english_and_vietnamese_metric_prompts() -> None:
    """is_quantitative_query detects English and Vietnamese metric cues while ignoring conceptual prompts."""
    assert (
        is_quantitative_query("PagedAttention giảm lãng phí bộ nhớ xuống dưới bao nhiêu phần trăm?")
        is True
    )
    assert is_quantitative_query("What BLEU score does Transformer achieve?") is True
    assert is_quantitative_query("Compare 5-paper speedup and MFU") is True
    assert is_quantitative_query("What throughput and latency gain does DistServe report?") is True
    assert is_quantitative_query("Bảng Table 2 đạt kết quả ra sao?") is True

    assert is_quantitative_query("Explain the intuition behind self-attention") is False
    assert is_quantitative_query("Describe how residual connections stabilize deep layers") is False
    assert is_quantitative_query("") is False


def test_bilingual_vietnamese_query_expands_english_metric_terms() -> None:
    """Vietnamese technical and metric terms expand into canonical English search keywords."""
    kv_expanded = build_bilingual_fts_and_embedding_query(
        "PagedAttention giảm lãng phí bộ nhớ xuống dưới bao nhiêu phần trăm?",
        "",
    ).lower()
    assert "pagedattention" in kv_expanded
    assert "waste" in kv_expanded
    assert "fragmentation" in kv_expanded
    assert "percentage" in kv_expanded
    assert "memory" in kv_expanded
    assert "kv" in kv_expanded
    assert "cache" in kv_expanded

    bleu_expanded = build_bilingual_fts_and_embedding_query(
        "Điểm BLEU của Transformer trên bảng Table 2 là bao nhiêu?",
        "Transformer score",
    ).lower()
    assert "transformer" in bleu_expanded
    assert "bleu" in bleu_expanded
    assert "score" in bleu_expanded
    assert "table" in bleu_expanded
    assert "results" in bleu_expanded

    perf_expanded = build_bilingual_fts_and_embedding_query(
        "So sánh tốc độ tăng tốc, thông lượng và độ trễ của lượng tử hóa W8A8",
        "",
    ).lower()
    assert "speedup" in perf_expanded
    assert "throughput" in perf_expanded
    assert "latency" in perf_expanded
    assert "quantization" in perf_expanded
    assert "w8a8" in perf_expanded


@pytest.mark.asyncio
async def test_five_paper_quantitative_rrf_boosts_results_table_chunks(
    db_session: AsyncSession,
) -> None:
    """5-paper quantitative retrieval boosts table/metric chunks (+0.008) with per_doc_pool >= 6 and balanced retention."""
    user = UserModel(
        id=uuid4(),
        email=f"read_quant_{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Reading Quant Scholar",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    session = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="5-Paper Quantitative Test",
        workspace_type="reading",
    )
    db_session.add(session)
    await db_session.flush()

    doc_specs = [
        (
            "Attention Is All You Need",
            "attention.pdf",
            "The Transformer architecture replaces recurrence with self-attention layers across encoder stacks.",
            "Table 2 reports WMT 2014 EN-FR 41.8 BLEU single model and EN-DE 28.4 BLEU results.",
        ),
        (
            "PagedAttention vLLM",
            "vllm.pdf",
            "vLLM partitions KV cache blocks into virtual memory pages during autoregressive decoding.",
            "PagedAttention reduces KV cache memory waste under 4% and delivers 2.4x throughput speedup.",
        ),
        (
            "Alpa Distributed",
            "alpa.pdf",
            "Alpa automates inter-operator and intra-operator parallelism for distributed model training.",
            "On 32 GPUs Alpa achieves 2.6x speedup over baseline operator partitioning strategies.",
        ),
        (
            "DistServe",
            "distserve.pdf",
            "DistServe disaggregates prefill and decoding computation onto separate GPU pools.",
            "Disaggregated serving achieves 7.4x higher request capacity under strict latency SLAs.",
        ),
        (
            "MegaScale",
            "megascale.pdf",
            "MegaScale designs full-stack distributed training infrastructure for large language models.",
            "MegaScale sustains 55.2% MFU across 12288 GPUs during large-scale 175B LLM pretraining.",
        ),
    ]

    docs: list[DocumentModel] = []
    query_vec = [1.0, 0.0] + [0.0] * 1534
    prose_vec = [0.95, 0.31] + [0.0] * 1534
    table_vec = [0.85, 0.52] + [0.0] * 1534

    for idx, (title, fname, prose_txt, table_txt) in enumerate(doc_specs):
        doc = DocumentModel(
            id=uuid4(),
            user_id=user.id,
            filename=fname,
            title=title,
            content_hash=f"quant_hash_{idx}_{uuid4().hex[:8]}",
            file_size_bytes=4096,
            status="ready",
            is_persistent=True,
        )
        db_session.add(doc)
        await db_session.flush()
        db_session.add(
            SessionDocumentModel(
                session_id=session.id,
                document_id=doc.id,
                display_order=idx,
            )
        )
        # Generic prose chunk has slightly stronger vector similarity, while table chunk holds metrics
        prose_chunk = DocumentChunkModel(
            id=uuid4(),
            user_id=user.id,
            document_id=doc.id,
            chunk_index=0,
            page_number=2,
            content=prose_txt,
            embedding=prose_vec,
            bounding_boxes=[[0.1, 0.1, 0.9, 0.3, 2]],
            token_count=20,
            content_tsv=func.to_tsvector("english", prose_txt),
        )
        table_chunk = DocumentChunkModel(
            id=uuid4(),
            user_id=user.id,
            document_id=doc.id,
            chunk_index=1,
            page_number=6,
            content=table_txt,
            embedding=table_vec,
            bounding_boxes=[[0.1, 0.4, 0.9, 0.7, 6]],
            token_count=22,
            content_tsv=func.to_tsvector("english", table_txt),
        )
        db_session.add_all([prose_chunk, table_chunk])
        docs.append(doc)
    await db_session.commit()

    # 1. Inspect SQL execution params on mock DB to verify per_doc_pool >= 6 and +0.008 RRF boost
    captured_params: list[dict] = []
    captured_sql: list[str] = []

    async def _spy_execute(stmt, params=None):
        captured_sql.append(str(stmt))
        captured_params.append(dict(params or {}))
        doc_id = docs[0].id
        fake_rows = [
            SimpleNamespace(
                id=uuid4(),
                chunk_id=uuid4(),
                document_id=doc_id,
                chunk_index=0,
                page_number=2,
                content="Generic narrative prose discussing attention motivation without numbers.",
                text_content="Generic narrative prose discussing attention motivation without numbers.",
                bounding_boxes=[[0.1, 0.1, 0.9, 0.2, 2]],
                token_count=18,
                document_title="Attention Is All You Need",
                filename="attention.pdf",
                rrf_score=0.025,
                fts_score=0.20,
                max_cosine_sim=0.80,
            ),
            SimpleNamespace(
                id=uuid4(),
                chunk_id=uuid4(),
                document_id=doc_id,
                chunk_index=1,
                page_number=6,
                content="Table 2 shows Transformer (big) achieves 41.8 BLEU and waste under 4%.",
                text_content="Table 2 shows Transformer (big) achieves 41.8 BLEU and waste under 4%.",
                bounding_boxes=[[0.1, 0.3, 0.9, 0.5, 6]],
                token_count=20,
                document_title="Attention Is All You Need",
                filename="attention.pdf",
                rrf_score=0.022,
                fts_score=0.25,
                max_cosine_sim=0.78,
            ),
        ]
        res = MagicMock()
        res.fetchall.return_value = fake_rows
        return res

    spy_db = MagicMock()
    spy_db.execute = AsyncMock(side_effect=_spy_execute)
    spy_svc = SessionChatService(db=spy_db)
    boosted_rows = await spy_svc.retrieve_hybrid_chunks(
        session_id=session.id,
        user_id=user.id,
        query_text="Compare 5-paper BLEU speedup MFU and memory waste percentage",
        query_embedding=query_vec,
        limit=20,
        target_doc_ids=[d.id for d in docs],
    )
    assert captured_params[0]["per_doc_pool"] >= 6
    assert captured_params[0]["quant_boost"] == pytest.approx(0.008)
    assert "~*" in captured_sql[0]
    assert "Table 2" in boosted_rows[0]["content"]
    assert boosted_rows[0]["rrf_score"] == pytest.approx(0.022 + 0.008)

    # 2. Execute real Postgres retrieve_and_prepare_context across all 5 papers
    real_svc = SessionChatService(db=db_session)
    real_svc.embedding_service = SimpleNamespace(get_embedding=AsyncMock(return_value=query_vec))
    real_svc.rewrite_query_bundle = AsyncMock(
        return_value=QueryRewriteBundle(
            condensed_query="Compare 5-paper BLEU, speedup, MFU, and KV-cache memory waste",
            english_query="Table 2 BLEU 41.8 speedup throughput MFU memory waste 4%",
            hyde_passage="Empirical Table 2 results report 41.8 BLEU, 4% waste, 2.6x, 7.4x, and 55.2% MFU.",
        )
    )
    chunks, citations, abstain = await real_svc.retrieve_and_prepare_context(
        session_id=session.id,
        user_id=user.id,
        question="Compare 5-paper BLEU speedup and MFU metrics",
        target_doc_ids=[d.id for d in docs],
        limit=20,
    )
    assert abstain is False
    assert len(chunks) <= 24
    assert len(citations) == len(chunks)

    # Every one of the 5 papers must be represented with its quantitative table/metric chunk
    chunks_by_doc: dict[str, list[str]] = {}
    for ch in chunks:
        chunks_by_doc.setdefault(str(ch["document_id"]), []).append(ch["content"])
    assert len(chunks_by_doc) == 5

    expected_markers = ["41.8 BLEU", "4%", "2.6x", "7.4x", "55.2%"]
    for doc, marker in zip(docs, expected_markers, strict=True):
        joined = " ".join(chunks_by_doc[str(doc.id)])
        assert marker in joined, f"Missing quantitative chunk marker {marker!r} for {doc.title}"


def test_socratic_system_prompt_enforces_headline_table_and_scope_disclosure() -> None:
    """Socratic system prompt instructs headline single-model table priority and unattached scope disclosure."""
    prompt = SessionChatService._build_socratic_system_prompt()
    lower = prompt.lower()
    assert "biến thể mô hình" in lower and "đơn vị" in lower
    assert "single-model" in lower or "headline" in lower or "bảng thực nghiệm chính" in lower
    assert "không có trong" in lower or "not present" in lower or "không nằm trong" in lower


@pytest.mark.asyncio
async def test_multipaper_abstract_and_formula_queries_respect_hybrid_fetch_limit(
    db_session: AsyncSession,
) -> None:
    """Multi-paper abstract and formula queries with default limit=8 must retain hybrid_fetch_limit (> 8) pre-rerank candidates."""
    user = UserModel(
        id=uuid4(),
        email=f"read_limit_{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Multi-Paper Limit Scholar",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    session = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="5-Paper Abstract & Formula Fetch Limit Test",
        workspace_type="reading",
    )
    db_session.add(session)
    await db_session.flush()

    query_vec = [1.0, 0.0] + [0.0] * 1534
    docs: list[DocumentModel] = []

    for d_idx in range(5):
        doc = DocumentModel(
            id=uuid4(),
            user_id=user.id,
            filename=f"paper_{d_idx}.pdf",
            title=f"Foundation Paper {d_idx}",
            content_hash=f"limit_hash_{d_idx}_{uuid4().hex[:8]}",
            file_size_bytes=4096,
            status="ready",
            is_persistent=True,
            parsed_metadata={"abstract": f"Abstract of Foundation Paper {d_idx} on attention."},
        )
        db_session.add(doc)
        await db_session.flush()
        db_session.add(
            SessionDocumentModel(
                session_id=session.id,
                document_id=doc.id,
                display_order=d_idx,
            )
        )
        chunks_txt = [
            f"Abstract: Foundation Paper {d_idx} studies attention scaling and Equation (1).",
            f"Equation (1): Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V in Paper {d_idx}.",
            f"Section 3 methodology of Foundation Paper {d_idx} improves throughput.",
            f"Table 2 results of Foundation Paper {d_idx} report 28.{d_idx} BLEU and 2.{d_idx}x speedup.",
        ]
        for c_idx, txt in enumerate(chunks_txt):
            db_session.add(
                DocumentChunkModel(
                    id=uuid4(),
                    user_id=user.id,
                    document_id=doc.id,
                    chunk_index=c_idx,
                    page_number=c_idx + 1,
                    content=txt,
                    embedding=query_vec,
                    bounding_boxes=[[0.1, 0.1, 0.9, 0.3, c_idx + 1]],
                    token_count=20,
                    content_tsv=func.to_tsvector("english", txt),
                )
            )
        docs.append(doc)
    await db_session.commit()

    rerank_candidate_counts: list[int] = []

    def _spy_rerank(query: str, candidates: list[dict], top_k: int = 5):
        rerank_candidate_counts.append(len(candidates))
        return ([{**c, "rerank_score": 0.9} for c in candidates], False)

    svc = SessionChatService(db=db_session)
    svc.embedding_service = SimpleNamespace(get_embedding=AsyncMock(return_value=query_vec))
    svc.reranker_service = SimpleNamespace(rerank=_spy_rerank)

    # 1. Abstract query with default limit=8
    svc.rewrite_query_bundle = AsyncMock(
        return_value=QueryRewriteBundle(
            condensed_query="Summarize the abstract of all 5 papers",
            english_query="abstract attention scaling Equation 1",
            hyde_passage="Abstract summarizing attention scaling across papers.",
        )
    )
    abs_chunks, abs_cits, abs_abstain = await svc.retrieve_and_prepare_context(
        session_id=session.id,
        user_id=user.id,
        question="Summarize the abstract of all 5 papers",
        target_doc_ids=[d.id for d in docs],
        limit=8,
    )
    assert abs_abstain is False
    assert rerank_candidate_counts[-1] > 8
    assert len(abs_chunks) > 8
    assert len(abs_cits) == len(abs_chunks)
    assert len({str(c["document_id"]) for c in abs_chunks}) == 5

    # 2. Formula query with default limit=8
    svc.rewrite_query_bundle = AsyncMock(
        return_value=QueryRewriteBundle(
            condensed_query="Compare Equation (1) sqrt(d_k) across all 5 papers",
            english_query="Equation 1 softmax sqrt d_k attention formula",
            hyde_passage="Equation (1) computes softmax(QK^T / sqrt(d_k))V.",
        )
    )
    eq_chunks, eq_cits, eq_abstain = await svc.retrieve_and_prepare_context(
        session_id=session.id,
        user_id=user.id,
        question="Compare Equation (1) and sqrt(d_k) across all 5 papers",
        target_doc_ids=[d.id for d in docs],
        limit=8,
    )
    assert eq_abstain is False
    assert rerank_candidate_counts[-1] > 8
    assert len(eq_chunks) > 8
    assert len(eq_cits) == len(eq_chunks)
    assert len({str(c["document_id"]) for c in eq_chunks}) == 5
