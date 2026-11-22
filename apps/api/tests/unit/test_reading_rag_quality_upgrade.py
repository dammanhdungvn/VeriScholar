"""TDD unit tests for Deep Track 2 Task 1: content_tsv trigger/backfill, zero-vector guard, and bilingual FTS."""

import re
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.db.init_db import ensure_database_schema
from api.services.session_chat_service import SessionChatService


def _normalize_sql(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip()


@pytest.mark.asyncio
async def test_ensure_database_schema_creates_content_tsv_trigger_and_backfill():
    """ensure_database_schema must create document_chunks_tsv_update trigger & backfill NULL rows."""
    executed_sql: list[str] = []

    async def _record_execute(statement, *_args, **_kwargs):
        executed_sql.append(str(statement))
        return MagicMock()

    mock_conn = MagicMock()
    mock_conn.dialect.name = "postgresql"
    mock_conn.execute = AsyncMock(side_effect=_record_execute)
    mock_conn.run_sync = AsyncMock()

    await ensure_database_schema(mock_conn)

    combined_sql = _normalize_sql("\n".join(executed_sql))

    assert "CREATE OR REPLACE FUNCTION document_chunks_tsv_update()" in combined_sql
    assert (
        "to_tsvector('english', COALESCE(NEW.content, '')) || "
        "to_tsvector('simple', COALESCE(NEW.content, ''))"
    ) in combined_sql
    assert "tgname = 'trg_document_chunks_tsv_update'" in combined_sql
    assert "CREATE TRIGGER trg_document_chunks_tsv_update" in combined_sql
    assert "BEFORE INSERT OR UPDATE OF content ON document_chunks" in combined_sql
    assert "FOR EACH ROW EXECUTE FUNCTION document_chunks_tsv_update()" in combined_sql
    assert (
        "UPDATE document_chunks SET content_tsv = "
        "to_tsvector('english', COALESCE(content, '')) || "
        "to_tsvector('simple', COALESCE(content, '')) "
        "WHERE content_tsv IS NULL"
    ) in combined_sql


def test_is_valid_embedding_rejects_invalid_and_zero_vectors():
    """_is_valid_embedding must reject None, empty, all-zero, and non-finite vectors."""
    from api.services.session_chat_service import _is_valid_embedding

    assert _is_valid_embedding(None) is False
    assert _is_valid_embedding([]) is False
    assert _is_valid_embedding([0.0] * 1536) is False
    assert _is_valid_embedding([float("nan")] + [0.1] * 1535) is False
    assert _is_valid_embedding([0.1] * 1535 + [float("inf")]) is False
    assert _is_valid_embedding([float("-inf")] + [0.1] * 1535) is False

    assert _is_valid_embedding([0.0, 0.25, -0.5]) is True
    assert _is_valid_embedding([0.05] * 1536) is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_vector",
    [
        [0.0] * 1536,
        [float("nan")] * 1536,
        [float("inf")] + [0.0] * 1535,
        [],
        None,
    ],
)
async def test_retrieve_hybrid_chunks_skips_pgvector_for_zero_or_invalid_embedding(bad_vector):
    """retrieve_hybrid_chunks must never execute pgvector <=> on zero/invalid embeddings."""
    doc_id = uuid4()
    session_id = uuid4()
    user_id = uuid4()
    chunk_id = uuid4()

    executed_calls: list[tuple[str, dict]] = []
    fake_row = SimpleNamespace(
        id=chunk_id,
        chunk_id=chunk_id,
        document_id=doc_id,
        chunk_index=3,
        page_number=4,
        content="Table 2 shows the Transformer achieves 28.4 BLEU on WMT 2014.",
        text_content="Table 2 shows the Transformer achieves 28.4 BLEU on WMT 2014.",
        bounding_boxes=[[10, 20, 300, 80, 4]],
        token_count=14,
        document_title="Attention Is All You Need",
        filename="attention.pdf",
        fts_score=0.42,
    )

    async def _mock_execute(stmt, params=None):
        executed_calls.append((str(stmt), dict(params or {})))
        result = MagicMock()
        result.fetchall.return_value = [fake_row]
        return result

    mock_db = MagicMock()
    mock_db.execute = AsyncMock(side_effect=_mock_execute)
    service = SessionChatService(db=mock_db)

    chunks = await service.retrieve_hybrid_chunks(
        session_id=session_id,
        user_id=user_id,
        query_text="Transformer BLEU 28.4",
        query_embedding=bad_vector,
        limit=5,
        target_doc_ids=[doc_id],
    )

    assert len(executed_calls) == 1
    sql_executed, params_executed = executed_calls[0]
    assert "<=>" not in sql_executed
    assert "CAST(:hyde_vector AS vector)" not in sql_executed
    assert "content_tsv" in sql_executed
    assert "fts_or_query" in params_executed
    assert "fts_query" in params_executed
    assert len(chunks) == 1
    assert chunks[0]["chunk_id"] == str(chunk_id)
    assert chunks[0]["rrf_score"] == pytest.approx(0.42)


@pytest.mark.asyncio
async def test_retrieve_hybrid_chunks_merges_fts_extra_query_for_bilingual_bm25():
    """fts_extra_query English keywords must be merged into fts_or_query and fts_query."""
    doc_id = uuid4()
    session_id = uuid4()
    user_id = uuid4()
    chunk_id = uuid4()

    executed_calls: list[tuple[str, dict]] = []
    fake_row = SimpleNamespace(
        id=chunk_id,
        chunk_id=chunk_id,
        document_id=doc_id,
        chunk_index=1,
        page_number=3,
        content="Scaled Dot-Product Attention computes softmax(QK^T / sqrt(d_k))V.",
        text_content="Scaled Dot-Product Attention computes softmax(QK^T / sqrt(d_k))V.",
        bounding_boxes=[[10, 20, 300, 80, 3]],
        token_count=12,
        document_title="Attention Is All You Need",
        filename="attention.pdf",
        rrf_score=0.032,
        max_cosine_sim=0.81,
        fts_score=0.55,
    )

    async def _mock_execute(stmt, params=None):
        executed_calls.append((str(stmt), dict(params or {})))
        result = MagicMock()
        result.fetchall.return_value = [fake_row]
        return result

    mock_db = MagicMock()
    mock_db.execute = AsyncMock(side_effect=_mock_execute)
    service = SessionChatService(db=mock_db)

    # 1. Valid vector path (Hybrid Vector + FTS RRF)
    await service.retrieve_hybrid_chunks(
        session_id=session_id,
        user_id=user_id,
        query_text="Công thức tính điểm tự chú ý trong Transformer",
        query_embedding=[0.05] * 1536,
        limit=5,
        target_doc_ids=[doc_id],
        fts_extra_query="Scaled Dot-Product Attention formula d_k 28.4",
    )

    assert len(executed_calls) == 1
    hybrid_sql, hybrid_params = executed_calls[0]
    assert "<=> CAST(:hyde_vector AS vector)" in hybrid_sql
    fts_or_tokens = [tok.strip().lower() for tok in hybrid_params["fts_or_query"].split(" or ")]
    assert "transformer" in fts_or_tokens
    assert "scaled" in fts_or_tokens
    assert "attention" in fts_or_tokens
    assert "formula" in fts_or_tokens
    assert "d_k" in fts_or_tokens
    assert "28.4" in fts_or_tokens
    assert "attention" in hybrid_params["fts_query"].lower()
    assert "d_k" in hybrid_params["fts_query"].lower()
    # Deduplicated case-insensitively
    assert len(fts_or_tokens) == len(set(fts_or_tokens))

    # 2. Zero-vector FTS-only path also receives merged bilingual FTS terms
    executed_calls.clear()
    await service.retrieve_hybrid_chunks(
        session_id=session_id,
        user_id=user_id,
        query_text="Điểm BLEU của Transformer là bao nhiêu?",
        query_embedding=[0.0] * 1536,
        limit=5,
        target_doc_ids=[doc_id],
        fts_extra_query="WMT 2014 English-to-German BLEU 28.4",
    )

    assert len(executed_calls) == 1
    fts_sql, fts_params = executed_calls[0]
    assert "<=>" not in fts_sql
    assert "websearch_to_tsquery('english', :fts_or_query)" in fts_sql
    assert "plainto_tsquery('english', :fts_query)" in fts_sql
    fts_only_tokens = [tok.strip().lower() for tok in fts_params["fts_or_query"].split(" or ")]
    assert "bleu" in fts_only_tokens
    assert "transformer" in fts_only_tokens
    assert "wmt" in fts_only_tokens
    assert "2014" in fts_only_tokens
    assert "28.4" in fts_only_tokens
