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


# ---------------------------------------------------------------------------
# Deep Track 2 Task 2: Academic Layout-Aware Chunking (chunk_extractor.py)
# ---------------------------------------------------------------------------


def _build_pdf_from_blocks(blocks: list[tuple[tuple[float, float, float, float], str]]) -> bytes:
    """Create a minimal PDF with text inserted into explicit bounding rectangles."""
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for rect, text in blocks:
        x0, y0, x1, y1 = rect
        page.insert_textbox(pymupdf.Rect(x0, y0, x1, y1), text, fontsize=10)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_chunk_extractor_preserves_numeric_table_cells_while_filtering_diagram_scatter():
    """Narrow numeric metric cells must be kept; non-numeric diagram scatter stays filtered."""
    import pymupdf
    from api.adapters.chunk_extractor import PyMuPDFChunkExtractor

    numeric_cells = ["28.4", "41.8", "512", "0.1", "8x"]
    blocks: list[tuple[tuple[float, float, float, float], str]] = [
        (
            (72, 90, 520, 140),
            "Experimental results on the WMT 2014 English-to-German translation benchmark.",
        ),
        # Narrow numeric table/metric cells at distinct rows so PyMuPDF emits each as a <60px block
        ((80, 170, 125, 190), "28.4"),
        ((160, 210, 205, 230), "41.8"),
        ((240, 250, 285, 270), "512"),
        ((320, 290, 365, 310), "0.1"),
        ((400, 330, 445, 350), "8x"),
        # Isolated non-numeric diagram label scatter (width < 60px, no digits, no math symbols)
        ((460, 380, 500, 400), "foo"),
        (
            (72, 440, 520, 500),
            "The Transformer base model achieves competitive accuracy with lower training cost.",
        ),
    ]
    pdf_bytes = _build_pdf_from_blocks(blocks)

    # Sanity-check that PyMuPDF really produces narrow (<60px) blocks for each cell & scatter
    inspect_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    raw_blocks = {b[4].strip(): b for b in inspect_doc[0].get_text("blocks") if b[6] == 0}
    inspect_doc.close()
    for cell in [*numeric_cells, "foo"]:
        assert cell in raw_blocks, f"Expected raw PDF block for {cell!r}"
        bx0, _, bx1, _ = raw_blocks[cell][:4]
        assert (bx1 - bx0) < 60

    extractor = PyMuPDFChunkExtractor()
    chunks = extractor.extract_chunks(pdf_bytes, uuid4())
    combined = " ".join(c.content for c in chunks)

    for cell in numeric_cells:
        assert cell in combined, f"Numeric table cell {cell!r} was unexpectedly discarded"
        assert f"[Section: {cell}]" not in combined

    assert "foo" not in combined.split()


def test_chunk_extractor_applies_sentence_level_overlap_when_enabled():
    """Consecutive prose chunks must carry trailing sentences up to ~chunk_overlap words."""
    from api.adapters.chunk_extractor import PyMuPDFChunkExtractor

    para1 = (
        "Recurrent neural networks process tokens sequentially across time steps during training. "
        "This sequential dependency precludes parallelization within long training examples on GPUs. "
        "Alpha tail sentence explains why memory constraints limit batching across long sequences."
    )
    para2 = (
        "Convolutional architectures reduce sequential computation by stacking local filter layers. "
        "However the number of operations required to relate distant positions still grows with distance. "
        "Beta tail sentence highlights that learning long-range dependencies remains difficult in practice."
    )
    para3 = (
        "Self-attention relates different positions of a single sequence in constant sequential steps. "
        "Multi-head projections allow the network to attend jointly to distinct representation subspaces. "
        "Gamma tail sentence summarizes how attention weights aggregate contextual value vectors."
    )
    para4 = (
        "Positional encodings inject explicit order information into the input token embeddings. "
        "Sinusoidal functions of different wavelengths enable extrapolation to longer sequence lengths. "
        "Delta tail sentence confirms that learned and sinusoidal encodings yield nearly identical BLEU."
    )

    pdf_bytes = _build_pdf_from_blocks(
        [
            ((72, 80, 520, 170), para1),
            ((72, 200, 520, 290), para2),
            ((72, 320, 520, 410), para3),
            ((72, 440, 520, 530), para4),
        ]
    )

    extractor = PyMuPDFChunkExtractor()
    doc_id = uuid4()

    chunks_overlap = extractor.extract_chunks(pdf_bytes, doc_id, chunk_size=80, chunk_overlap=25)
    assert len(chunks_overlap) >= 4

    # Each chunk i+1 must begin with trailing sentence(s) from chunk i (up to ~25 words)
    expected_tails = [
        "Alpha tail sentence explains why memory constraints limit batching across long sequences.",
        "Beta tail sentence highlights that learning long-range dependencies remains difficult in practice.",
        "Gamma tail sentence summarizes how attention weights aggregate contextual value vectors.",
    ]
    next_para_starts = [
        "Convolutional architectures reduce sequential computation",
        "Self-attention relates different positions",
        "Positional encodings inject explicit order information",
    ]
    for idx, (tail, next_start) in enumerate(zip(expected_tails, next_para_starts, strict=True)):
        prev_content = chunks_overlap[idx].content
        next_content = chunks_overlap[idx + 1].content
        assert prev_content.endswith(tail)
        # Overlap prefix sits immediately before the next paragraph's first sentence
        body_offset = next_content.index(next_start)
        overlap_prefix = next_content[:body_offset].strip()
        assert overlap_prefix, f"Expected non-empty sentence overlap at chunk {idx + 1}"
        assert prev_content.endswith(overlap_prefix)
        assert overlap_prefix.endswith(tail)
        assert len(overlap_prefix.split()) <= 25
        # Must not duplicate the entire previous chunk
        assert overlap_prefix != prev_content

    # When chunk_overlap=0, consecutive chunks must NOT repeat trailing sentences
    chunks_zero = extractor.extract_chunks(pdf_bytes, doc_id, chunk_size=80, chunk_overlap=0)
    assert len(chunks_zero) >= 4
    for idx, (tail, next_start) in enumerate(zip(expected_tails, next_para_starts, strict=True)):
        assert chunks_zero[idx + 1].content.startswith(next_start)
        assert tail not in chunks_zero[idx + 1].content


def test_chunk_extractor_splits_long_paragraph_with_sentence_overlap():
    """A single oversized prose block must split on sentence boundaries with overlap."""
    from api.adapters.chunk_extractor import PyMuPDFChunkExtractor

    sentences = [
        f"Sentence {i} discusses transformer encoder layer {i} normalization and residual connections clearly."
        for i in range(1, 13)
    ]
    long_para = " ".join(sentences)
    pdf_bytes = _build_pdf_from_blocks([((72, 80, 520, 600), long_para)])

    extractor = PyMuPDFChunkExtractor()
    doc_id = uuid4()

    chunks_overlap = extractor.extract_chunks(pdf_bytes, doc_id, chunk_size=80, chunk_overlap=25)
    assert len(chunks_overlap) >= 2
    for prev_chunk, next_chunk in zip(chunks_overlap, chunks_overlap[1:], strict=False):
        prev_sents = [
            s.strip() for s in re.split(r"(?<=[.!?])\s+", prev_chunk.content) if s.strip()
        ]
        assert prev_sents
        assert next_chunk.content.startswith(prev_sents[-1]) or any(
            next_chunk.content.startswith(" ".join(prev_sents[-k:]))
            for k in range(1, min(4, len(prev_sents)) + 1)
        )

    chunks_zero = extractor.extract_chunks(pdf_bytes, doc_id, chunk_size=80, chunk_overlap=0)
    assert len(chunks_zero) >= 2
    for prev_chunk, next_chunk in zip(chunks_zero, chunks_zero[1:], strict=False):
        prev_sents = [
            s.strip() for s in re.split(r"(?<=[.!?])\s+", prev_chunk.content) if s.strip()
        ]
        assert not next_chunk.content.startswith(prev_sents[-1])


def test_chunk_extractor_propagates_section_heading_to_subsequent_body_chunks():
    """Mid-section body chunks carry [Section: <heading>] prefix without duplicating on first chunk."""
    from api.adapters.chunk_extractor import PyMuPDFChunkExtractor

    heading_1 = "3.2.1 Scaled Dot-Product Attention"
    body_1a = (
        "We call our particular attention mechanism Scaled Dot-Product Attention in this architecture. "
        "The input consists of queries and keys of dimension dk and values of dimension dv."
    )
    body_1b = (
        "In practice we compute the attention function on a set of queries simultaneously in matrix form. "
        "Packing queries keys and values into matrices enables highly optimized matrix multiplication."
    )
    body_1c = (
        "The two most commonly used attention functions are additive attention and dot-product attention. "
        "We scale the dot products by the inverse square root of dk to prevent vanishing softmax gradients."
    )

    heading_2 = "3.2.2 Multi-Head Attention"
    body_2a = (
        "Instead of performing a single attention function we linearly project queries keys and values. "
        "Each parallel attention head operates on a reduced dimensionality subspace independently."
    )
    body_2b = (
        "The outputs from all parallel heads are concatenated and projected once more to produce final values. "
        "This design lets the model attend to information from different representation subspaces jointly."
    )

    pdf_bytes = _build_pdf_from_blocks(
        [
            ((72, 70, 520, 95), heading_1),
            ((72, 110, 520, 180), body_1a),
            ((72, 200, 520, 270), body_1b),
            ((72, 290, 520, 360), body_1c),
            ((72, 400, 520, 425), heading_2),
            ((72, 440, 520, 510), body_2a),
            ((72, 530, 520, 600), body_2b),
        ]
    )

    extractor = PyMuPDFChunkExtractor()
    chunks = extractor.extract_chunks(pdf_bytes, uuid4(), chunk_size=80, chunk_overlap=20)

    # First chunk of section 3.2.1 already starts with heading -> must NOT duplicate prefix
    first_321 = next(c for c in chunks if "We call our particular attention" in c.content)
    assert first_321.content.startswith(heading_1)
    assert f"[Section: {heading_1}]" not in first_321.content

    # Subsequent body chunks in section 3.2.1 must carry [Section: 3.2.1 Scaled Dot-Product Attention]
    second_321 = next(c for c in chunks if "Packing queries keys and values" in c.content)
    third_321 = next(c for c in chunks if "vanishing softmax gradients" in c.content)
    assert second_321.content.startswith(f"[Section: {heading_1}]\n")
    assert third_321.content.startswith(f"[Section: {heading_1}]\n")

    # Section 3.2.2 switches heading cleanly with no bleed from 3.2.1
    first_322 = next(c for c in chunks if "linearly project queries keys" in c.content)
    second_322 = next(c for c in chunks if "outputs from all parallel heads" in c.content)
    assert first_322.content.startswith(heading_2)
    assert f"[Section: {heading_1}]" not in first_322.content
    assert f"[Section: {heading_2}]" not in first_322.content
    # Overlap must NOT cross section boundaries
    assert "vanishing softmax gradients" not in first_322.content

    assert second_322.content.startswith(f"[Section: {heading_2}]\n")
    assert f"[Section: {heading_1}]" not in second_322.content

    # Document with NO section headings must NOT get any [Section: ...] prefix
    plain_pdf = _build_pdf_from_blocks(
        [((72, 80, 520, 150), "Simple standalone paragraph without any section headings at all.")]
    )
    plain_chunks = extractor.extract_chunks(plain_pdf, uuid4())
    assert len(plain_chunks) == 1
    assert "[Section:" not in plain_chunks[0].content
