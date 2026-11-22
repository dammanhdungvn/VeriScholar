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


# ---------------------------------------------------------------------------
# Deep Track 2 Task 3: Single-Call GPT-6 Query Rewrite Bundle,
# Cross-Lingual Hybrid Reranking & Token-Budgeted Post-CRAG Retention
# ---------------------------------------------------------------------------


class _SpyRewriteSpan:
    """Minimal spy generation span capturing usage, output, and fallback calls."""

    def __init__(self, name: str, model: str | None = None, metadata: dict | None = None) -> None:
        self.name = name
        self.model = model
        self.metadata = dict(metadata or {})
        self.normalized_usage = None
        self.output = None
        self.fallback_calls: list[dict] = []

    def __enter__(self) -> "_SpyRewriteSpan":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False

    def set_normalized_usage(self, usage) -> None:
        self.normalized_usage = usage

    def set_output(self, output) -> None:
        self.output = output

    def set_metadata(self, metadata: dict) -> None:
        self.metadata.update(metadata)

    def mark_fallback(
        self, reason: str, error_code: str | None = None, level: str = "WARNING"
    ) -> None:
        self.fallback_calls.append({"reason": reason, "error_code": error_code, "level": level})


class _SpyRewriteTracer:
    def __init__(self) -> None:
        self.generations: list[_SpyRewriteSpan] = []

    def generation(self, name: str, model: str | None = None, metadata: dict | None = None, **_kw):
        span = _SpyRewriteSpan(name=name, model=model, metadata=metadata)
        self.generations.append(span)
        return span


@pytest.mark.asyncio
async def test_rewrite_query_bundle_single_gpt6_call_records_usage_without_hardcoded_temperature(
    monkeypatch,
):
    """rewrite_query_bundle must make 1 structured GPT-6 call with factory + dispatch params + usage."""
    import json

    from api.core.config import get_openai_dispatch_params
    from api.services.session_chat_service import QueryRewriteBundle
    from pydantic import SecretStr

    monkeypatch.setattr("api.services.session_chat_service.settings.ENVIRONMENT", "development")
    monkeypatch.setattr("api.services.session_chat_service.settings.OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(
        "api.services.session_chat_service.settings.OPENAI_API_KEY",
        SecretStr("sk-test-rewrite-key-123456"),
    )

    captured_kwargs: list[dict] = []

    async def _fake_create(**kwargs):
        captured_kwargs.append(kwargs)
        payload = {
            "condensed_query": "Công thức Scaled Dot-Product Attention trong Transformer là gì?",
            "english_query": "Scaled Dot-Product Attention formula in Transformer",
            "hyde_passage": (
                "Scaled Dot-Product Attention computes attention weights as "
                "softmax(Q K^T / sqrt(d_k)) V where Q, K, V denote query, key, and value matrices "
                "with key dimensionality d_k to prevent large dot-product magnitudes from saturating softmax."
            ),
        }
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
            usage=SimpleNamespace(
                prompt_tokens=120,
                completion_tokens=85,
                total_tokens=205,
            ),
        )

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=AsyncMock(side_effect=_fake_create))
        )
    )
    factory_spy = MagicMock(return_value=fake_client)
    monkeypatch.setattr(
        "api.services.session_chat_service.create_async_openai_client",
        factory_spy,
    )

    tracer = _SpyRewriteTracer()
    service = SessionChatService(db=MagicMock(), ai_tracing=tracer)

    bundle = await service.rewrite_query_bundle(
        raw_query="Công thức Attention của nó là gì?",
        chat_history=[{"role": "user", "content": "Tôi đang đọc paper Transformer"}],
    )

    assert isinstance(bundle, QueryRewriteBundle)
    assert "Transformer" in bundle.condensed_query
    assert bundle.english_query == "Scaled Dot-Product Attention formula in Transformer"
    assert "softmax" in bundle.hyde_passage.lower()

    # Single structured call via centralized OpenAI client factory & model-aware dispatch params
    factory_spy.assert_called_once()
    assert len(captured_kwargs) == 1
    expected_dispatch = get_openai_dispatch_params("gpt-6-luna")
    for k, v in expected_dispatch.items():
        assert captured_kwargs[0].get(k) == v
    assert captured_kwargs[0].get("temperature") not in (0.0, 0.3)

    # Real-time rag.query_rewrite span recorded normalized usage
    assert len(tracer.generations) == 1
    gen_span = tracer.generations[0]
    assert gen_span.name == "rag.query_rewrite"
    assert gen_span.normalized_usage is not None
    assert gen_span.normalized_usage.input_tokens == 120
    assert gen_span.normalized_usage.output_tokens == 85
    assert gen_span.normalized_usage.total_tokens == 205
    assert gen_span.fallback_calls == []


@pytest.mark.asyncio
async def test_rewrite_query_bundle_marks_fallback_and_returns_deterministic_bundle_on_llm_error(
    monkeypatch,
):
    """LLM errors inside rewrite_query_bundle must call mark_fallback and return a deterministic bundle."""
    from api.services.session_chat_service import QueryRewriteBundle
    from pydantic import SecretStr

    monkeypatch.setattr("api.services.session_chat_service.settings.ENVIRONMENT", "development")
    monkeypatch.setattr("api.services.session_chat_service.settings.OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(
        "api.services.session_chat_service.settings.OPENAI_API_KEY",
        SecretStr("sk-test-rewrite-key-123456"),
    )

    failing_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=AsyncMock(side_effect=RuntimeError("API 503")))
        )
    )
    monkeypatch.setattr(
        "api.services.session_chat_service.create_async_openai_client",
        MagicMock(return_value=failing_client),
    )

    tracer = _SpyRewriteTracer()
    service = SessionChatService(db=MagicMock(), ai_tracing=tracer)

    bundle = await service.rewrite_query_bundle(
        raw_query="Độ phức tạp của mô hình này là bao nhiêu?",
        chat_history=[{"role": "user", "content": "Phân tích kiến trúc Mamba-2"}],
    )

    assert isinstance(bundle, QueryRewriteBundle)
    assert "Mamba-2" in bundle.condensed_query
    assert "Mamba-2" in bundle.english_query
    assert "complexity" in bundle.english_query.lower()
    assert len(bundle.hyde_passage.split()) >= 15

    assert len(tracer.generations) == 1
    assert tracer.generations[0].name == "rag.query_rewrite"
    assert len(tracer.generations[0].fallback_calls) == 1
    assert tracer.generations[0].fallback_calls[0]["error_code"] == "RuntimeError"


@pytest.mark.asyncio
async def test_rewrite_query_bundle_offline_test_fallback_produces_bilingual_bundle():
    """In offline/test environment, rewrite_query_bundle deterministically populates all 3 fields."""
    from api.services.session_chat_service import QueryRewriteBundle

    service = SessionChatService(db=MagicMock())
    bundle = await service.rewrite_query_bundle(
        raw_query="Giải thích cơ chế Attention và công thức của nó",
        chat_history=[{"role": "user", "content": "Bài báo giới thiệu Transformer"}],
    )

    assert isinstance(bundle, QueryRewriteBundle)
    assert "Transformer" in bundle.condensed_query
    assert "attention" in bundle.english_query.lower()
    assert "transformer" in bundle.english_query.lower()
    assert "mechanism" in bundle.english_query.lower() or "formula" in bundle.english_query.lower()
    assert len(bundle.hyde_passage.split()) >= 20


def test_semantic_reranker_defaults_to_minilm_l12_and_accepts_override():
    """Default local FlashRank model must be ms-marco-MiniLM-L-12-v2 while honoring explicit overrides."""
    from api.services.semantic_reranker_service import SemanticRerankerService

    default_reranker = SemanticRerankerService()
    assert default_reranker.model_name == "ms-marco-MiniLM-L-12-v2"

    override_reranker = SemanticRerankerService(model_name="ms-marco-TinyBERT-L-2-v2")
    assert override_reranker.model_name == "ms-marco-TinyBERT-L-2-v2"


def test_semantic_reranker_uses_cohere_v35_when_configured_and_falls_back_safely(monkeypatch):
    """Cohere rerank-v3.5 runs when COHERE_API_KEY is set outside test env and fails over safely."""
    import httpx
    from api.services.semantic_reranker_service import SemanticRerankerService
    from pydantic import SecretStr

    reranker = SemanticRerankerService()
    candidates = [
        {"id": "c1", "content": "Unrelated weather forecast for Seattle."},
        {"id": "c2", "content": "Transformer achieves 28.4 BLEU on WMT 2014 English-to-German."},
    ]

    # 1. Production + COHERE_API_KEY -> calls Cohere rerank-v3.5
    monkeypatch.setattr("api.services.semantic_reranker_service.settings.ENVIRONMENT", "production")
    monkeypatch.setattr(
        "api.services.semantic_reranker_service.settings.COHERE_API_KEY",
        SecretStr("cohere-secret-test-key"),
    )

    captured_req: dict = {}

    class _FakeCohereResponse:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "results": [
                    {"index": 1, "relevance_score": 0.96},
                    {"index": 0, "relevance_score": 0.09},
                ]
            }

    def _fake_post(self, url, **kwargs):
        captured_req["url"] = url
        captured_req["json"] = kwargs.get("json")
        return _FakeCohereResponse()

    monkeypatch.setattr(httpx.Client, "post", _fake_post)
    ranked, abstain = reranker.rerank(
        query="Transformer BLEU score WMT 2014",
        candidates=candidates,
        top_k=2,
    )
    assert abstain is False
    assert captured_req["json"]["model"] == "rerank-v3.5"
    assert ranked[0]["id"] == "c2"
    assert ranked[0]["rerank_score"] == pytest.approx(0.96)

    # 2. Cohere raises error -> fails over to FlashRank -> token overlap without crashing
    def _failing_post(self, url, **kwargs):
        raise httpx.ConnectTimeout("cohere timeout")

    monkeypatch.setattr(httpx.Client, "post", _failing_post)
    monkeypatch.setattr(reranker, "_get_ranker", lambda *_a, **_kw: None)
    ranked_fb, abstain_fb = reranker.rerank(
        query="Transformer BLEU WMT 2014",
        candidates=candidates,
        top_k=2,
    )
    assert abstain_fb is False
    assert ranked_fb[0]["id"] == "c2"

    # 3. Test environment must NEVER call Cohere even if COHERE_API_KEY is set
    monkeypatch.setattr("api.services.semantic_reranker_service.settings.ENVIRONMENT", "test")
    post_spy = MagicMock(side_effect=AssertionError("Cohere must not be called in test env"))
    monkeypatch.setattr(httpx.Client, "post", post_spy)
    ranked_test, _ = reranker.rerank(
        query="Transformer BLEU WMT 2014",
        candidates=candidates,
        top_k=2,
    )
    assert post_spy.call_count == 0
    assert ranked_test[0]["id"] == "c2"


@pytest.mark.asyncio
async def test_retrieve_and_prepare_context_passes_english_query_and_sorts_by_fused_score():
    """retrieve_and_prepare_context passes english_query to hybrid FTS + reranker and sorts by fused_score."""
    from api.services.session_chat_service import QueryRewriteBundle

    doc_id = uuid4()
    session_id = uuid4()
    user_id = uuid4()

    service = SessionChatService(db=MagicMock())
    service.rewrite_query_bundle = AsyncMock(
        return_value=QueryRewriteBundle(
            condensed_query="Cơ chế Scaled Dot-Product Attention trong Transformer",
            english_query="Scaled Dot-Product Attention mechanism in Transformer",
            hyde_passage="Scaled Dot-Product Attention computes softmax(QK^T / sqrt(d_k))V.",
        )
    )
    service.embedding_service = SimpleNamespace(get_embedding=AsyncMock(return_value=[0.05] * 1536))

    hybrid_candidates = [
        {
            "chunk_id": "c_high_rrf",
            "id": "c_high_rrf",
            "document_id": str(doc_id),
            "chunk_index": 2,
            "page_number": 3,
            "content": "Scaled Dot-Product Attention computes attention weights over keys and values.",
            "text_content": "Scaled Dot-Product Attention computes attention weights over keys and values.",
            "bounding_boxes": [[0.1, 0.2, 0.9, 0.3, 3]],
            "token_count": 40,
            "document_title": "Attention Is All You Need",
            "filename": "attention.pdf",
            "rrf_score": 0.032,
            "cosine_sim": 0.80,
            "max_cosine_sim": 0.80,
        },
        {
            "chunk_id": "c_low_rrf",
            "id": "c_low_rrf",
            "document_id": str(doc_id),
            "chunk_index": 9,
            "page_number": 6,
            "content": "General discussion of attention weights in sequence models.",
            "text_content": "General discussion of attention weights in sequence models.",
            "bounding_boxes": [[0.1, 0.4, 0.9, 0.5, 6]],
            "token_count": 35,
            "document_title": "Attention Is All You Need",
            "filename": "attention.pdf",
            "rrf_score": 0.004,
            "cosine_sim": 0.55,
            "max_cosine_sim": 0.55,
        },
    ]

    hybrid_mock = AsyncMock(return_value=hybrid_candidates)
    service.retrieve_hybrid_chunks = hybrid_mock

    rerank_queries: list[str] = []

    def _fake_rerank(query: str, candidates: list[dict], top_k: int = 5):
        rerank_queries.append(query)
        out = []
        for c in candidates:
            copy_c = dict(c)
            # Deliberately give lower-RRF chunk a higher noisy rerank_score
            copy_c["rerank_score"] = 0.45 if c["chunk_id"] == "c_high_rrf" else 0.60
            out.append(copy_c)
        return out, False

    service.reranker_service = SimpleNamespace(rerank=_fake_rerank)

    selected_chunks, citations, abstain = await service.retrieve_and_prepare_context(
        session_id=session_id,
        user_id=user_id,
        question="Cơ chế Attention trong bài báo hoạt động ra sao?",
        target_doc_ids=[doc_id],
        limit=8,
    )

    assert abstain is False
    # 1. english_query passed to both retrieve_hybrid_chunks(fts_extra_query=...) and reranker
    assert (
        hybrid_mock.await_args.kwargs["fts_extra_query"]
        == "Scaled Dot-Product Attention mechanism in Transformer"
    )
    assert rerank_queries == ["Scaled Dot-Product Attention mechanism in Transformer"]

    # 2. High-RRF hit stays #1 via fused_score = 0.65 * rerank + 0.35 * normalized_rrf
    assert [c["chunk_id"] for c in selected_chunks] == ["c_high_rrf", "c_low_rrf"]
    assert selected_chunks[0]["fused_score"] == pytest.approx(0.65 * 0.45 + 0.35 * 1.0, abs=1e-4)
    assert selected_chunks[1]["fused_score"] == pytest.approx(
        0.65 * 0.60 + 0.35 * (0.004 / 0.032), abs=1e-4
    )
    assert len(citations) == 2


@pytest.mark.asyncio
async def test_post_crag_retention_preserves_expanded_chunks_within_5000_token_budget():
    """Post-CRAG retention keeps up to 10 (12 full-section/formula) chunks within 5000 tokens,
    while honoring explicit small limit <= 5 when not expanded."""
    from api.services.session_chat_service import QueryRewriteBundle

    doc_id = uuid4()
    session_id = uuid4()
    user_id = uuid4()

    def _make_chunks(count: int, token_count: int = 300, adjacent_from: int | None = None):
        items = []
        for i in range(count):
            items.append(
                {
                    "chunk_id": f"chk_{i}",
                    "id": f"chk_{i}",
                    "document_id": str(doc_id),
                    "chunk_index": i,
                    "page_number": 1 + i // 3,
                    "content": f"Detailed Transformer architecture evidence paragraph {i}.",
                    "text_content": f"Detailed Transformer architecture evidence paragraph {i}.",
                    "bounding_boxes": [[0.1, 0.1, 0.9, 0.2, 1 + i // 3]],
                    "token_count": token_count,
                    "document_title": "Attention Is All You Need",
                    "filename": "attention.pdf",
                    "rrf_score": 0.03 - i * 0.001,
                    "cosine_sim": 0.82,
                    "max_cosine_sim": 0.82,
                    **(
                        {"is_adjacent_formula_context": True}
                        if adjacent_from is not None and i >= adjacent_from
                        else {}
                    ),
                }
            )
        return items

    def _build_service(crag_verdict: str, crag_chunks: list[dict]) -> SessionChatService:
        svc = SessionChatService(db=MagicMock())
        svc.rewrite_query_bundle = AsyncMock(
            return_value=QueryRewriteBundle(
                condensed_query="Transformer encoder architecture details",
                english_query="Transformer encoder architecture details",
                hyde_passage="The Transformer encoder stack consists of six identical layers.",
            )
        )
        svc.embedding_service = SimpleNamespace(get_embedding=AsyncMock(return_value=[0.05] * 1536))
        svc.retrieve_hybrid_chunks = AsyncMock(return_value=crag_chunks[:8])
        svc.reranker_service = SimpleNamespace(
            rerank=lambda query, candidates, top_k=5: (
                [{**c, "rerank_score": 0.85} for c in candidates],
                False,
            )
        )
        svc.evaluate_crag_and_expand = AsyncMock(return_value=(crag_verdict, crag_chunks, False))
        return svc

    # 1. Expanded query retains 9 chunks (not truncated at 5!) within 5000 tokens
    svc_exp = _build_service(
        "AMBIGUOUS_EXPANDED", _make_chunks(9, token_count=400, adjacent_from=5)
    )
    chunks_exp, cits_exp, abstain_exp = await svc_exp.retrieve_and_prepare_context(
        session_id=session_id,
        user_id=user_id,
        question="Explain encoder layer normalization",
        target_doc_ids=[doc_id],
        limit=8,
    )
    assert abstain_exp is False
    assert len(chunks_exp) == 9
    assert len(cits_exp) == 9

    # 2. Standard query with limit > 5 caps at 10 chunks
    svc_std = _build_service("CORRECT", _make_chunks(12, token_count=200))
    chunks_std, cits_std, _ = await svc_std.retrieve_and_prepare_context(
        session_id=session_id,
        user_id=user_id,
        question="Explain encoder layer normalization",
        target_doc_ids=[doc_id],
        limit=12,
    )
    assert len(chunks_std) == 10
    assert len(cits_std) == 10

    # 3. Full-section query allows up to 12 chunks within 5000-token budget
    svc_full = _build_service("CORRECT", _make_chunks(14, token_count=200))
    chunks_full, cits_full, _ = await svc_full.retrieve_and_prepare_context(
        session_id=session_id,
        user_id=user_id,
        question="Dịch toàn bộ phần 3 Model Architecture",
        target_doc_ids=[doc_id],
        limit=12,
    )
    assert len(chunks_full) == 12
    assert len(cits_full) == 12

    # 4. 5000-token budget stops adding chunks before exceeding 5000 tokens (5 * 900 = 4500 <= 5000)
    svc_budget = _build_service("CORRECT", _make_chunks(10, token_count=900))
    chunks_budget, cits_budget, _ = await svc_budget.retrieve_and_prepare_context(
        session_id=session_id,
        user_id=user_id,
        question="Explain encoder layer normalization",
        target_doc_ids=[doc_id],
        limit=10,
    )
    assert len(chunks_budget) == 5
    assert sum(c["token_count"] for c in chunks_budget) <= 5000
    assert len(cits_budget) == 5

    # 5. Explicit small limit <= 5 without expansion is still respected
    svc_small = _build_service("CORRECT", _make_chunks(8, token_count=100))
    chunks_small, cits_small, _ = await svc_small.retrieve_and_prepare_context(
        session_id=session_id,
        user_id=user_id,
        question="Explain encoder layer normalization",
        target_doc_ids=[doc_id],
        limit=5,
    )
    assert len(chunks_small) == 5
    assert len(cits_small) == 5


# ---------------------------------------------------------------------------
# Deep Track 2 Task 4: Approach A Prefetch, Full-Chunk Evidence,
# get_paper_structure Fallback & GPT-6 Prompt Caching
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retrieve_evidence_for_agent_returns_full_chunks_not_truncated_snippets():
    """_retrieve_evidence_for_agent must return full chunks (>300 chars) enriched with normalized bboxes."""
    doc_id = uuid4()
    session_id = uuid4()
    user_id = uuid4()

    long_content = (
        "3.2.1 Scaled Dot-Product Attention\n"
        + ("The Transformer computes attention weights over queries, keys, and values. " * 8)
        + "UNIQUE_FULL_CHUNK_TAIL_28.4_BLEU_FORMULA_SQRT_DK"
    )
    assert len(long_content) > 500

    c_res = [
        {
            "chunk_id": "chk_full_1",
            "document_id": str(doc_id),
            "document_title": "Attention Is All You Need",
            "page_number": 4,
            "chunk_index": 7,
            "content": long_content,
            "text_content": long_content,
            "bounding_boxes": [[0.1, 0.2, 0.9, 0.4]],
            "rrf_score": 0.032,
        }
    ]
    cit_res = [
        {
            "citation_id": "cit_1",
            "document_id": str(doc_id),
            "document_title": "Attention Is All You Need",
            "page_number": 4,
            "chunk_index": 7,
            "bounding_boxes": [[0.1, 0.2, 0.9, 0.4, 4]],
            "score": 0.92,
            "snippet": long_content[:300].strip(),
            "concept_name": "Scaled Dot-Product Attention",
        }
    ]

    service = SessionChatService(db=MagicMock())
    service.retrieve_and_prepare_context = AsyncMock(return_value=(c_res, cit_res, False))

    evidence = await service._retrieve_evidence_for_agent(
        session_id=session_id,
        user_id=user_id,
        query="Scaled Dot-Product Attention formula",
        target_doc_ids=[doc_id],
        chat_history=[],
    )

    assert len(evidence) == 1
    assert len(evidence[0]["content"]) > 500
    assert "UNIQUE_FULL_CHUNK_TAIL_28.4_BLEU_FORMULA_SQRT_DK" in evidence[0]["content"]
    assert evidence[0]["bounding_boxes"] == [[0.1, 0.2, 0.9, 0.4, 4]]
    assert evidence[0]["score"] == pytest.approx(0.92)
    assert evidence[0]["concept_name"] == "Scaled Dot-Product Attention"


def test_socratic_agent_process_citations_feeds_full_content_to_llm_and_short_snippet_to_ui():
    """_process_and_register_citations sends full content/text_content to LLM while keeping UI snippet <= 300."""
    from api.agents.socratic_agent import SocraticAgent

    long_content_1 = (
        "Section 3.2 Scaled Dot-Product Attention. "
        + ("Dot products are scaled by 1/sqrt(d_k) to stabilize gradients. " * 8)
        + "TAIL_MARKER_CHUNK_ONE_650_CHARS"
    )
    long_content_2 = (
        "Section 5.4 Regularization and Label Smoothing. "
        + ("We employ residual dropout with P_drop = 0.1 and label smoothing eps = 0.1. " * 7)
        + "TAIL_MARKER_CHUNK_TWO_TEXT_CONTENT"
    )
    assert len(long_content_1) > 450
    assert len(long_content_2) > 450

    agent = SocraticAgent(openai_client=MagicMock())
    all_citations: list[dict] = []

    llm_evidence = agent._process_and_register_citations(
        raw_chunks=[
            {
                "document_id": "doc-1",
                "document_title": "Attention Is All You Need",
                "page_number": 4,
                "content": long_content_1,
                "snippet": long_content_1[:300],
                "bounding_boxes": [[0.1, 0.2, 0.9, 0.4, 4]],
                "score": 0.94,
            },
            {
                "document_id": "doc-1",
                "document_title": "Attention Is All You Need",
                "page_number": 7,
                "text_content": long_content_2,
                "bounding_boxes": [[0.1, 0.3, 0.9, 0.5, 7]],
                "score": 0.88,
            },
        ],
        all_citations=all_citations,
    )

    assert "[Cite:1]" in llm_evidence
    assert "TAIL_MARKER_CHUNK_ONE_650_CHARS" in llm_evidence
    assert "[Cite:2]" in llm_evidence
    assert "TAIL_MARKER_CHUNK_TWO_TEXT_CONTENT" in llm_evidence

    assert len(all_citations) == 2
    assert len(all_citations[0]["snippet"]) <= 300
    assert len(all_citations[1]["snippet"]) <= 300
    assert "TAIL_MARKER_CHUNK_ONE_650_CHARS" not in all_citations[0]["snippet"]
    assert "TAIL_MARKER_CHUNK_TWO_TEXT_CONTENT" not in all_citations[1]["snippet"]


@pytest.mark.asyncio
async def test_socratic_agent_approach_a_prefetch_answers_in_one_turn_with_zero_redundant_retrieval():
    """Prefetched evidence pre-registers [Cite:1..N], emits initial citations, and answers in 1 turn with 0 tool calls."""
    from api.agents.socratic_agent import SocraticAgent

    long_chunk_1 = (
        "The Transformer base model achieves 27.3 BLEU on WMT 2014 English-to-German. "
        + ("Training took only 12 hours on 8 NVIDIA P100 GPUs. " * 8)
        + "PREFETCH_FULL_TAIL_ONE"
    )
    long_chunk_2 = (
        "The Transformer big model achieves 28.4 BLEU on WMT 2014 English-to-German. "
        + ("It establishes a new single-model state-of-the-art score. " * 8)
        + "PREFETCH_FULL_TAIL_TWO"
    )
    prefetched = [
        {
            "document_id": "doc-1",
            "document_title": "Attention Is All You Need",
            "page_number": 8,
            "content": long_chunk_1,
            "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 8]],
            "score": 0.95,
        },
        {
            "document_id": "doc-1",
            "document_title": "Attention Is All You Need",
            "page_number": 8,
            "content": long_chunk_2,
            "bounding_boxes": [[0.1, 0.4, 0.9, 0.6, 8]],
            "score": 0.93,
        },
    ]

    captured_calls: list[dict] = []

    async def _fake_stream():
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="Mô hình Transformer big đạt 28.4 BLEU [Cite:2|BLEU Score] và base đạt 27.3 [Cite:1|Base Model].",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_prefetch_1",
                usage={"input_tokens": 500, "output_tokens": 45, "total_tokens": 545},
            ),
        )

    def _fake_create(**kwargs):
        captured_calls.append(kwargs)
        return _fake_stream()

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()
    mock_openai.responses.create = AsyncMock(side_effect=_fake_create)
    retrieve_spy = AsyncMock(return_value=[])

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieve_spy)
    events = [
        ev
        async for ev in agent.execute_turn(
            user_query="Điểm BLEU trên WMT 2014 là bao nhiêu?",
            session_id="sess-prefetch-1",
            model="gpt-6-luna",
            system_prompt="STABLE_SOCRATIC_SYSTEM_PREFIX",
            prefetched_evidence=prefetched,
            dynamic_directive="SYSTEM RETRY DIRECTIVE: Cite exact BLEU numbers.",
        )
    ]

    # 1. Answered in 1 LLM turn with 0 redundant retrieve_evidence calls
    assert len(captured_calls) == 1
    assert retrieve_spy.await_count == 0

    # 2. Initial citations event emitted BEFORE tokens with pre-registered cit_1, cit_2
    event_types = [e["type"] for e in events]
    assert "citations" in event_types
    assert event_types.index("citations") < event_types.index("token")
    cit_event = next(e for e in events if e["type"] == "citations")
    assert [c["citation_id"] for c in cit_event["citations"]] == ["cit_1", "cit_2"]
    assert all(len(c["snippet"]) <= 300 for c in cit_event["citations"])

    # 3. Cacheable developer prefix is untouched; prefetched evidence + directive live in user msg
    call_kwargs = captured_calls[0]
    assert "instructions" not in call_kwargs
    inp = call_kwargs["input"]
    assert isinstance(inp, list)
    assert inp[0] == {"role": "developer", "content": "STABLE_SOCRATIC_SYSTEM_PREFIX"}
    user_msg = inp[-1]
    assert user_msg["role"] == "user"
    assert "Điểm BLEU trên WMT 2014 là bao nhiêu?" in user_msg["content"]
    assert "[Cite:1]" in user_msg["content"]
    assert "PREFETCH_FULL_TAIL_ONE" in user_msg["content"]
    assert "[Cite:2]" in user_msg["content"]
    assert "PREFETCH_FULL_TAIL_TWO" in user_msg["content"]
    assert "SYSTEM RETRY DIRECTIVE: Cite exact BLEU numbers." in user_msg["content"]

    # 4. Done event preserves registered citations
    done_evt = next(e for e in events if e["type"] == "done")
    assert [c["citation_id"] for c in done_evt["citations"]] == ["cit_1", "cit_2"]


@pytest.mark.asyncio
async def test_socratic_agent_prefetch_followup_tool_call_continues_citation_numbering_without_duplicates():
    """If LLM calls retrieve_paper_evidence after prefetch, citations continue [Cite:N+1...] without duplicates."""
    from api.agents.socratic_agent import SocraticAgent

    chunk_1 = {
        "document_id": "doc-1",
        "document_title": "Attention Is All You Need",
        "page_number": 3,
        "content": "Scaled Dot-Product Attention computes softmax(QK^T / sqrt(d_k))V.",
        "bounding_boxes": [[0.1, 0.1, 0.9, 0.2, 3]],
    }
    chunk_2 = {
        "document_id": "doc-1",
        "document_title": "Attention Is All You Need",
        "page_number": 4,
        "content": "Multi-head attention allows the model to jointly attend to different subspaces.",
        "bounding_boxes": [[0.1, 0.3, 0.9, 0.4, 4]],
    }
    chunk_3 = {
        "document_id": "doc-1",
        "document_title": "Attention Is All You Need",
        "page_number": 5,
        "content": "Position-wise Feed-Forward Networks apply two linear transformations with ReLU.",
        "bounding_boxes": [[0.1, 0.5, 0.9, 0.6, 5]],
    }

    captured_calls: list[dict] = []

    async def _turn1_stream():
        fc_item = SimpleNamespace(
            type="function_call",
            call_id="call_followup_1",
            name="retrieve_paper_evidence",
            arguments='{"query": "Feed-Forward Networks"}',
        )
        yield SimpleNamespace(type="response.output_item.added", item=fc_item)
        yield SimpleNamespace(type="response.output_item.done", item=fc_item)
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_t1", usage={"input_tokens": 300, "output_tokens": 20}
            ),
        )

    async def _turn2_stream():
        yield SimpleNamespace(
            type="response.output_text.delta",
            delta="FFN nằm sau Multi-Head Attention [Cite:2|Multi-Head] và dùng ReLU [Cite:3|FFN Layer].",
        )
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_t2", usage={"input_tokens": 420, "output_tokens": 30}
            ),
        )

    streams = [_turn1_stream(), _turn2_stream()]

    def _fake_create(**kwargs):
        captured_calls.append(kwargs)
        return streams.pop(0)

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()
    mock_openai.responses.create = AsyncMock(side_effect=_fake_create)

    # Follow-up retrieval returns chunk_2 (already prefetched!) + new chunk_3
    retrieve_fn = AsyncMock(return_value=[chunk_2, chunk_3])

    agent = SocraticAgent(openai_client=mock_openai, retrieve_evidence_fn=retrieve_fn)
    events = [
        ev
        async for ev in agent.execute_turn(
            user_query="Giải thích FFN và Multi-Head Attention",
            session_id="sess-followup-1",
            model="gpt-6-luna",
            prefetched_evidence=[chunk_1, chunk_2],
        )
    ]

    assert len(captured_calls) == 2
    assert retrieve_fn.await_count == 1
    second_input = captured_calls[1]["input"]
    assert second_input[0]["type"] == "function_call_output"
    assert "[Cite:2]" in second_input[0]["output"]
    assert "[Cite:3]" in second_input[0]["output"]
    assert "[Cite:1]" not in second_input[0]["output"]

    done_evt = next(e for e in events if e["type"] == "done")
    assert [c["citation_id"] for c in done_evt["citations"]] == ["cit_1", "cit_2", "cit_3"]


@pytest.mark.asyncio
async def test_socratic_agent_gpt6_prompt_caching_developer_message_and_prompt_cache_key(
    monkeypatch,
):
    """Real openai.AsyncOpenAI Responses API calls must use leading developer message and prompt_cache_key."""
    import openai
    from api.agents.socratic_agent import SocraticAgent

    real_client = openai.AsyncOpenAI(api_key="sk-test-cache-key-000")
    captured_real: list[dict] = []

    async def _fake_stream():
        yield SimpleNamespace(type="response.output_text.delta", delta="Cached answer.")
        yield SimpleNamespace(
            type="response.completed",
            response=SimpleNamespace(
                id="resp_cache_1",
                usage={
                    "input_tokens": 1200,
                    "input_tokens_details": {"cached_tokens": 900},
                    "output_tokens": 25,
                    "total_tokens": 1225,
                },
            ),
        )

    async def _fake_create(**kwargs):
        captured_real.append(kwargs)
        return _fake_stream()

    monkeypatch.setattr(real_client.responses, "create", _fake_create)

    agent = SocraticAgent(openai_client=real_client)
    events = [
        ev
        async for ev in agent.execute_turn(
            user_query="Explain self-attention",
            session_id="sess-cache-42",
            model="gpt-6-luna",
            system_prompt="STABLE_DEVELOPER_SYSTEM_PROMPT",
            conversation_history=[
                {"role": "user", "content": "Prior question"},
                {"role": "assistant", "content": "Prior answer"},
            ],
            dynamic_directive="RETRY_NOTE_DYNAMIC",
        )
    ]

    assert len(captured_real) == 1
    call_kwargs = captured_real[0]
    assert "instructions" not in call_kwargs
    assert call_kwargs["prompt_cache_key"] == "verischolar:reading:sess-cache-42"
    assert call_kwargs["input"][0] == {
        "role": "developer",
        "content": "STABLE_DEVELOPER_SYSTEM_PROMPT",
    }
    assert call_kwargs["input"][1] == {"role": "user", "content": "Prior question"}
    assert call_kwargs["input"][2] == {"role": "assistant", "content": "Prior answer"}
    assert call_kwargs["input"][3]["role"] == "user"
    assert "Explain self-attention" in call_kwargs["input"][3]["content"]
    assert "RETRY_NOTE_DYNAMIC" in call_kwargs["input"][3]["content"]

    done_evt = next(e for e in events if e["type"] == "done")
    assert done_evt["usage"]["cached_tokens"] == 900

    # Strict mock client (not openai.AsyncOpenAI) must NOT receive prompt_cache_key
    captured_mock: list[dict] = []
    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(
        side_effect=lambda **kw: (captured_mock.append(kw), _fake_stream())[1]
    )
    mock_agent = SocraticAgent(openai_client=mock_client)
    async for _ in mock_agent.execute_turn(
        user_query="Explain self-attention",
        session_id="sess-mock-1",
        model="gpt-6-luna",
    ):
        pass
    assert len(captured_mock) == 1
    assert "prompt_cache_key" not in captured_mock[0]
    assert "instructions" not in captured_mock[0]
    assert captured_mock[0]["input"][0]["role"] == "developer"


@pytest.mark.asyncio
async def test_stream_chat_passes_prefetched_evidence_and_dynamic_directive_keeping_system_prompt_stable():
    """SessionChatService.stream_chat must pass prefetched_evidence and dynamic_directive without mutating system_prompt."""
    from unittest.mock import patch

    from api.schemas.session import FeedbackContextPayload, SessionChatMessageRequest

    doc_id = uuid4()
    session_id = uuid4()
    user_id = uuid4()

    long_chunk = (
        "Table 2: The Transformer (big) achieves 28.4 BLEU on WMT 2014 English-to-German. "
        + ("Additional training details and hyperparameter schedules. " * 7)
        + "STREAM_CHAT_PREFETCH_FULL_TAIL"
    )
    assert len(long_chunk) > 450

    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
        )
    )
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()

    service = SessionChatService(db=mock_db)
    service.retrieve_and_prepare_context = AsyncMock(
        return_value=(
            [
                {
                    "chunk_id": "chk-stream-1",
                    "document_id": str(doc_id),
                    "document_title": "Attention Is All You Need",
                    "page_number": 8,
                    "chunk_index": 12,
                    "content": long_chunk,
                    "text_content": long_chunk,
                    "bounding_boxes": [[0.1, 0.2, 0.9, 0.4]],
                    "rrf_score": 0.031,
                }
            ],
            [
                {
                    "citation_id": "cit_1",
                    "document_id": str(doc_id),
                    "document_title": "Attention Is All You Need",
                    "page_number": 8,
                    "chunk_index": 12,
                    "bounding_boxes": [[0.1, 0.2, 0.9, 0.4, 8]],
                    "score": 0.91,
                    "snippet": long_chunk[:300].strip(),
                    "concept_name": "Table 2",
                }
            ],
            False,
        )
    )

    captured_kwargs: dict = {}

    async def _fake_execute_turn(*args, **kwargs):
        captured_kwargs.update(kwargs)
        yield {"type": "token", "content": "Transformer big đạt 28.4 BLEU [Cite:1|BLEU Score]."}
        yield {"type": "done", "full_content": "Transformer big đạt 28.4 BLEU [Cite:1|BLEU Score]."}

    req = SessionChatMessageRequest(
        question="Điểm BLEU của Transformer big là bao nhiêu?",
        feedback_context=FeedbackContextPayload(
            category="incorrect_information",
            details="Missing Table 2 BLEU comparison.",
            reference_message_id=uuid4(),
        ),
    )

    with (
        patch.object(
            service, "_resolve_active_model_and_client", return_value=("gpt-6-luna", MagicMock())
        ),
        patch(
            "api.agents.socratic_agent.SocraticAgent.execute_turn", side_effect=_fake_execute_turn
        ),
    ):
        async for _ in service.stream_chat(
            session_id=session_id,
            user_id=user_id,
            request=req,
            is_disconnected=AsyncMock(return_value=False),
        ):
            pass

    prefetched = captured_kwargs.get("prefetched_evidence") or []
    assert len(prefetched) == 1
    assert "STREAM_CHAT_PREFETCH_FULL_TAIL" in prefetched[0]["content"]
    assert prefetched[0]["bounding_boxes"] == [[0.1, 0.2, 0.9, 0.4, 8]]

    dynamic_directive = captured_kwargs.get("dynamic_directive") or ""
    assert "incorrect_information" in dynamic_directive
    assert "Missing Table 2 BLEU comparison." in dynamic_directive
    assert "incorrect_information" not in (captured_kwargs.get("system_prompt") or "")
    assert "Missing Table 2 BLEU comparison." not in (captured_kwargs.get("system_prompt") or "")


@pytest.mark.asyncio
async def test_get_structure_for_agent_reads_nested_flat_and_chunk_heading_fallback():
    """_get_structure_for_agent must read meta['structure']['sections'], meta['sections'], and fallback to chunk headings."""
    doc_nested_id = uuid4()
    doc_flat_id = uuid4()
    doc_fallback_id = uuid4()

    doc_nested = SimpleNamespace(
        id=doc_nested_id,
        title="Nested Meta Paper",
        filename="nested.pdf",
        parsed_metadata={
            "structure": {
                "abstract": "Nested abstract text.",
                "sections": [
                    {"title": "1 Introduction", "page_number": 1},
                    {"title": "3 Model Architecture", "page_number": 3},
                ],
            }
        },
    )
    doc_flat = SimpleNamespace(
        id=doc_flat_id,
        title="Flat Meta Paper",
        filename="flat.pdf",
        parsed_metadata={
            "abstract": "Flat abstract text.",
            "sections": [{"title": "2 Related Work", "page_number": 2}],
        },
    )
    doc_fallback = SimpleNamespace(
        id=doc_fallback_id,
        title="Chunk Fallback Paper",
        filename="fallback.pdf",
        parsed_metadata={"abstract": "Fallback abstract text.", "sections": []},
    )

    chunk_rows = [
        SimpleNamespace(
            content="1 Introduction\nRecurrent neural networks process tokens sequentially.",
            page_number=1,
        ),
        SimpleNamespace(
            content="[Section: 3.1 Encoder and Decoder Stacks]\nThe encoder consists of 6 identical layers.",
            page_number=3,
        ),
        SimpleNamespace(
            content="3.2 Attention\nAn attention function maps a query and key-value pairs to an output.",
            page_number=3,
        ),
        SimpleNamespace(
            content="[Section: 3.1 Encoder and Decoder Stacks]\nDuplicate section prefix must be deduplicated.",
            page_number=4,
        ),
    ]

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = chunk_rows
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(return_value=mock_result)

    service = SessionChatService(db=mock_db)

    # 1. Nested meta["structure"]["sections"] & meta["structure"]["abstract"]
    res_nested = await service._get_structure_for_agent(
        active_documents=[doc_nested],
        document_id=str(doc_nested_id),
    )
    assert res_nested["abstract"] == "Nested abstract text."
    assert len(res_nested["sections"]) == 2
    assert res_nested["sections"][0]["title"] == "1 Introduction"

    # 2. Flat meta["sections"] & meta["abstract"]
    res_flat = await service._get_structure_for_agent(
        active_documents=[doc_flat],
        document_id=str(doc_flat_id),
    )
    assert res_flat["abstract"] == "Flat abstract text."
    assert res_flat["sections"] == [{"title": "2 Related Work", "page_number": 2}]

    # 3. Fallback scanning DocumentChunkModel rows when parsed_metadata has empty sections
    res_fallback = await service._get_structure_for_agent(
        active_documents=[doc_fallback],
        document_id=str(doc_fallback_id),
    )
    assert res_fallback["abstract"] == "Fallback abstract text."
    titles = [s["title"] if isinstance(s, dict) else str(s) for s in res_fallback["sections"]]
    assert "1 Introduction" in titles
    assert "3.1 Encoder and Decoder Stacks" in titles
    assert "3.2 Attention" in titles
    assert titles.count("3.1 Encoder and Decoder Stacks") == 1
