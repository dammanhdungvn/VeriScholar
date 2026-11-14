"""Unit and integration tests for References List API, 2-Tier Fast Session Ingestion, and SSE Bridge Hint.

Complies with Hexagonal Architecture and TDD methodology.
"""

from __future__ import annotations

import time
from uuid import UUID, uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel, SessionTurnModel
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_get_document_references_with_session_id_and_is_in_session(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """GET /documents/{document_id}/references with optional session_id accurately populates is_in_session."""
    # 1. Create a session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Session for Reference Testing"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    # 2. Upload source document
    pdf_bytes = b"%PDF-1.4 source document " + (b"word " * 100)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("source.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = upload_res.json()["data"]["id"]

    # Also get the user_id
    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 3. Create resolved target document
    resolved_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="resolved_target.pdf",
        title="Attention Is All You Need",
        content_hash="hash_resolved_target_01",
        file_size_bytes=1024,
        status="ready",
        access_status="open_access_pdf",
    )
    db_session.add(resolved_doc)
    await db_session.flush()

    # Link resolved_doc to the session
    sess_doc = SessionDocumentModel(
        session_id=session_id,
        document_id=resolved_doc.id,
        display_order=0,
    )
    db_session.add(sess_doc)

    # 4. Insert two reference items for source document:
    # Ref 1: resolved to resolved_doc (which is in session)
    # Ref 2: not resolved (not in session)
    ref1 = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=1,
        raw_text="Vaswani et al. (2017). Attention is all you need.",
        parsed_title="Attention Is All You Need",
        parsed_authors=["Vaswani et al."],
        parsed_year=2017,
        arxiv_id="1706.03762",
        doi="10.48550/arXiv.1706.03762",
        resolved_document_id=resolved_doc.id,
    )
    ref2 = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=2,
        raw_text="Devlin et al. (2018). BERT: Pre-training of Deep Bidirectional Transformers.",
        parsed_title="BERT: Pre-training of Deep Bidirectional Transformers",
        parsed_authors=["Devlin et al."],
        parsed_year=2018,
        arxiv_id="1810.04805",
        doi="10.48550/arXiv.1810.04805",
        resolved_document_id=None,
    )
    db_session.add_all([ref1, ref2])
    await db_session.commit()

    # 5. Call GET /documents/{id}/references without session_id
    res_no_sess = await async_client.get(
        f"/api/v1/documents/{doc_id}/references",
        headers=auth_headers,
    )
    assert res_no_sess.status_code == 200
    data_no_sess = res_no_sess.json()["data"]
    assert data_no_sess["total_references"] == 2
    for r in data_no_sess["references"]:
        assert r["is_in_session"] is False

    # 6. Call GET /documents/{id}/references WITH session_id
    res_with_sess = await async_client.get(
        f"/api/v1/documents/{doc_id}/references?session_id={session_id}",
        headers=auth_headers,
    )
    assert res_with_sess.status_code == 200
    data_with_sess = res_with_sess.json()["data"]
    assert data_with_sess["total_references"] == 2

    r1 = next(r for r in data_with_sess["references"] if r["ref_index"] == 1)
    r2 = next(r for r in data_with_sess["references"] if r["ref_index"] == 2)
    assert r1["is_in_session"] is True
    assert r2["is_in_session"] is False
    assert r1["pdf_url"] == "https://arxiv.org/pdf/1706.03762.pdf"
    assert r1["access_status"] == "open_access_pdf"


@pytest.mark.asyncio
async def test_post_session_references_ingest_tier1_fast_sync(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest responds in < 500ms with HTTP 201 Created and links document."""
    # 1. Create a session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Fast Ingestion Test Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    # 2. Upload source document
    pdf_bytes = b"%PDF-1.4 fast ingest paper " + (b"word " * 100)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("fast_source.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = upload_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 3. Create reference item in DB
    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=3,
        raw_text="Vaswani et al. (2017). Attention is all you need.",
        parsed_title="Attention Is All You Need",
        parsed_authors=["Vaswani et al."],
        parsed_year=2017,
        arxiv_id="1706.03762",
        doi="10.48550/arXiv.1706.03762",
    )
    db_session.add(ref)
    await db_session.commit()

    # 4. Measure execution time of Tier 1 fast ingestion
    start_t = time.perf_counter()
    res = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={
            "document_id": doc_id,
            "ref_index": 3,
        },
    )
    elapsed_t = time.perf_counter() - start_t

    # Invariant: Tier 1 fast sync response must complete in < 500ms (0.5s)
    assert elapsed_t < 0.5, f"Tier 1 ingestion took {elapsed_t:.3f}s (must be < 0.5s)"
    assert res.status_code == 201
    body = res.json()
    data = body.get("data", body)
    assert data["status"] == "parsing"
    assert data["access_status"] == "open_access_pdf"
    new_doc_id = data["document_id"]

    # 5. Verify database link in session_documents
    link_stmt = select(SessionDocumentModel).where(
        SessionDocumentModel.session_id == session_id,
        SessionDocumentModel.document_id == new_doc_id,
    )
    link = (await db_session.execute(link_stmt)).scalar_one_or_none()
    assert link is not None


@pytest.mark.asyncio
async def test_session_references_ingest_capacity_limit_returns_409(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest returns HTTP 409 MAX_SESSION_DOCUMENTS_REACHED when 5 docs exist."""
    # 1. Create session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Max 5 Capacity Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 2. Pre-fill session with 5 documents
    for idx in range(5):
        d = DocumentModel(
            id=uuid4(),
            user_id=user_id,
            filename=f"doc_{idx}.pdf",
            title=f"Doc {idx}",
            content_hash=f"hash_cap_{idx}",
            file_size_bytes=100,
            status="ready",
        )
        db_session.add(d)
        await db_session.flush()
        db_session.add(
            SessionDocumentModel(
                session_id=session_id,
                document_id=d.id,
                display_order=idx,
            )
        )
    await db_session.commit()

    # 3. Create a source document with a reference to ingest
    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="src.pdf",
        title="Source Doc",
        content_hash="hash_src_doc",
        file_size_bytes=100,
        status="ready",
    )
    db_session.add(src_doc)
    await db_session.flush()

    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=1,
        raw_text="Paper 6 text",
        parsed_title="Paper 6",
        arxiv_id="1909.00001",
    )
    db_session.add(ref)
    await db_session.commit()

    # 4. Ingest 6th document -> Must fail with 409 MAX_SESSION_DOCUMENTS_REACHED
    res = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 1},
    )
    assert res.status_code == 409
    err = res.json()["error"]
    assert err["code"] == "MAX_SESSION_DOCUMENTS_REACHED"


@pytest.mark.asyncio
async def test_session_references_ingest_duplicate_returns_409(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest returns HTTP 409 REFERENCE_ALREADY_IN_SESSION on duplicate."""
    # 1. Create session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Duplicate Ingestion Test"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 2. Create source doc and reference
    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="src.pdf",
        title="Source Doc",
        content_hash="hash_dup_src",
        file_size_bytes=100,
        status="ready",
    )
    db_session.add(src_doc)
    await db_session.flush()

    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=1,
        raw_text="Paper dup text",
        parsed_title="Paper Dup",
        arxiv_id="2001.00001",
    )
    db_session.add(ref)
    await db_session.commit()

    # 3. First ingest succeeds (201)
    res1 = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 1},
    )
    assert res1.status_code == 201

    # 4. Second ingest of same reference returns 409 REFERENCE_ALREADY_IN_SESSION
    res2 = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 1},
    )
    assert res2.status_code == 409
    err = res2.json()["error"]
    assert err["code"] == "REFERENCE_ALREADY_IN_SESSION"


@pytest.mark.asyncio
async def test_session_references_ingest_paywall_fallback_abstract_only(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest blocks paywalled reference with 422 REFERENCE_NO_PUBLIC_PDF."""
    # 1. Create session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Paywall Fallback Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 2. Source doc & paywalled reference (no arxiv_id, closed doi)
    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="src.pdf",
        title="Source Doc",
        content_hash="hash_paywall_src",
        file_size_bytes=100,
        status="ready",
    )
    db_session.add(src_doc)
    await db_session.flush()

    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=9,
        raw_text="Smith, J. (2015). Proprietary Paywalled Study. Journal of Closed Access, 10(2), 1-10.",
        parsed_title="Proprietary Paywalled Study",
        parsed_authors=["Smith, J."],
        parsed_year=2015,
        doi="10.1016/j.closed.2015.01.001",
        arxiv_id=None,
    )
    db_session.add(ref)
    await db_session.commit()

    # 3. Ingest paywalled reference -> returns 422 REFERENCE_NO_PUBLIC_PDF
    res = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 9},
    )
    assert res.status_code == 422
    err = res.json().get("error") or res.json().get("detail")
    assert err["code"] == "REFERENCE_NO_PUBLIC_PDF"

    # 4. Verify no new document was created in DB
    await db_session.refresh(ref)
    assert ref.resolved_document_id is None


@pytest.mark.asyncio
async def test_session_chat_stream_strips_bridge_hint_and_emits_event(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """SSE chat stream strips <bridge_hint .../> tag from tokens/turn answer and emits event: bridge_hint."""
    # 1. Create a session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Socratic Roadmap Chat Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 2. Create document with reference [3]
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="diffusion_paper.pdf",
        title="Denoising Diffusion Probabilistic Models",
        content_hash="hash_diffusion_01",
        file_size_bytes=1000,
        status="ready",
    )
    db_session.add(doc)
    await db_session.flush()

    sess_doc = SessionDocumentModel(
        session_id=session_id,
        document_id=doc.id,
        display_order=0,
    )
    ref3 = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc.id,
        ref_index=3,
        raw_text="Vaswani et al. (2017). Attention is all you need.",
        parsed_title="Attention Is All You Need",
        parsed_authors=["Vaswani et al."],
        parsed_year=2017,
        arxiv_id="1706.03762",
        doi="10.48550/arXiv.1706.03762",
    )
    db_session.add_all([sess_doc, ref3])
    await db_session.commit()

    # 3. Ask question that triggers tailored roadmap or bridge hint
    chat_res = await async_client.post(
        f"/api/v1/sessions/{session_id}/messages",
        headers=auth_headers,
        json={
            "question": "Tôi muốn lộ trình học chi tiết để hiểu sâu thuật toán này từ con số 0.",
            "scope": "multi_paper",
        },
    )
    assert chat_res.status_code == 200
    stream_text = chat_res.text

    # Verify event: bridge_hint is emitted
    assert "event: bridge_hint" in stream_text, (
        f"Expected 'event: bridge_hint' in SSE stream, got:\n{stream_text[:500]}"
    )
    assert '"ref_index": 3' in stream_text or '"ref_index":3' in stream_text

    # Verify <bridge_hint is NOT present in any token events
    for line in stream_text.splitlines():
        if line.startswith("data: ") and "token" in line:
            assert "<bridge_hint" not in line
            assert "</bridge_hint>" not in line

    # Verify event: done is emitted
    assert "event: done" in stream_text

    # Verify database SessionTurnModel has cleanly stripped answer text
    stmt = (
        select(SessionTurnModel)
        .where(SessionTurnModel.session_id == session_id)
        .order_by(SessionTurnModel.created_at.desc())
    )
    turn = (await db_session.execute(stmt)).scalars().first()
    assert turn is not None
    assert "<bridge_hint" not in turn.answer
    assert "</bridge_hint>" not in turn.answer


@pytest.mark.asyncio
async def test_toggle_star_reference_saves_paper_to_my_library_and_persists_state(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /documents/{id}/references/{ref_index}:toggle-star saves paper directly to My Library without needing a session."""
    # 1. Create source document owned by test user
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("source_star.pdf", b"%PDF-1.4 " + (b"x" * 200), "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    src_doc_id = upload_res.json()["data"]["id"]
    src_doc = await db_session.get(DocumentModel, src_doc_id)
    assert src_doc is not None

    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=src_doc.user_id,
        document_id=src_doc.id,
        ref_index=1,
        raw_text="Vaswani et al. (2017). Attention Is All You Need.",
        parsed_title="Attention Is All You Need",
        parsed_authors=["Ashish Vaswani", "Noam Shazeer"],
        parsed_year=2017,
        arxiv_id="1706.03762",
        doi="10.48550/arXiv.1706.03762",
    )
    db_session.add(ref)
    await db_session.commit()

    # 2. Initially GET references reports is_starred=False
    list_res_1 = await async_client.get(
        f"/api/v1/documents/{src_doc_id}/references",
        headers=auth_headers,
    )
    assert list_res_1.status_code == 200
    refs_1 = list_res_1.json()["data"]["references"]
    assert len(refs_1) == 1
    assert refs_1[0]["is_starred"] is False

    # 3. Toggle star ON -> creates persistent starred DocumentModel in My Library
    star_res = await async_client.post(
        f"/api/v1/documents/{src_doc_id}/references/1:toggle-star",
        headers=auth_headers,
    )
    assert star_res.status_code == 200
    star_data = star_res.json()["data"]
    assert star_data["is_starred"] is True
    created_doc_id = star_data["document_id"]
    assert created_doc_id

    saved_doc = await db_session.get(DocumentModel, created_doc_id)
    assert saved_doc is not None
    assert saved_doc.is_persistent is True
    assert saved_doc.is_starred is True
    assert saved_doc.title == "Attention Is All You Need"

    # 4. Appears in My Library documents endpoint
    lib_res = await async_client.get(
        "/api/v1/documents?is_starred=true",
        headers=auth_headers,
    )
    assert lib_res.status_code == 200
    lib_ids = {item["id"] for item in lib_res.json()["data"]}
    assert created_doc_id in lib_ids

    # 5. GET references now reflects is_starred=True and resolved_document_id
    list_res_2 = await async_client.get(
        f"/api/v1/documents/{src_doc_id}/references",
        headers=auth_headers,
    )
    assert list_res_2.status_code == 200
    refs_2 = list_res_2.json()["data"]["references"]
    assert refs_2[0]["is_starred"] is True
    assert refs_2[0]["resolved_document_id"] == created_doc_id

    # 6. Toggle star OFF -> unstars while preserving library document
    unstar_res = await async_client.post(
        f"/api/v1/documents/{src_doc_id}/references/1:toggle-star",
        headers=auth_headers,
    )
    assert unstar_res.status_code == 200
    assert unstar_res.json()["data"]["is_starred"] is False
    await db_session.refresh(saved_doc)
    assert saved_doc.is_starred is False
    assert saved_doc.is_persistent is True


@pytest.mark.asyncio
async def test_extract_document_references_strips_null_bytes(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /documents/{id}:extract-references sanitizes NUL (0x00) bytes before PostgreSQL insert."""
    from api.services.document_service import DocumentService
    from core.domain.entities.reference import ExtractedReference, ParsedReferenceInfo

    pdf_bytes = b"%PDF-1.4 nul-byte test " + (b"x" * 150)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("nul_refs.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = upload_res.json()["data"]["id"]

    def _fake_extract(_self, _pdf_bytes: bytes) -> list[ExtractedReference]:
        return [
            ExtractedReference(
                ref_index=1,
                raw_text="1. Bad\x00 PDF\x00 raw text [2024].",
                parsed=ParsedReferenceInfo(
                    title="Paper\x00 Title With NUL",
                    authors=["Alice\x00 Smith", "Bob\x00 Lee"],
                    year=2024,
                    doi="10.1000/nul\x00test",
                    arxiv_id="2401.00001\x00",
                ),
            )
        ]

    monkeypatch.setattr(DocumentService, "_extract_references_from_pdf_stream", _fake_extract)

    res = await async_client.post(
        f"/api/v1/documents/{doc_id}:extract-references?force_reextract=true",
        headers=auth_headers,
    )
    assert res.status_code == 200
    refs = res.json()["data"]["references"]
    assert len(refs) == 1
    assert "\x00" not in refs[0]["raw_text"]
    assert "\x00" not in refs[0]["parsed"]["title"]
    assert all("\x00" not in a for a in refs[0]["parsed"]["authors"])

    saved_rows = (
        (
            await db_session.execute(
                select(ReferenceItemModel).where(
                    ReferenceItemModel.document_id == UUID(doc_id),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(saved_rows) == 1
    assert "\x00" not in saved_rows[0].raw_text
    assert saved_rows[0].parsed_title == "Paper Title With NUL"
    assert saved_rows[0].parsed_authors == ["Alice Smith", "Bob Lee"]


@pytest.mark.asyncio
async def test_get_document_detail_exposes_access_status_and_abstract(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """GET /documents/{id} returns access_status, abstract, and parsed_metadata for abstract-only docs."""
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Detail Abstract Exposure Session"},
    )
    assert sess_res.status_code == 201
    sess_obj = await db_session.get(ResearchSessionModel, sess_res.json()["data"]["id"])
    assert sess_obj is not None

    abstract_doc = DocumentModel(
        id=uuid4(),
        user_id=sess_obj.user_id,
        filename="paywalled_ref.pdf",
        title="Le",
        authors=["Denny Britz", "Anna Goldie"],
        publication_year=2017,
        doi="10.1234/paywalled",
        content_hash=f"cas_ref_detail_{uuid4().hex[:12]}",
        file_size_bytes=0,
        status="abstract_only",
        access_status="paywalled",
        parsed_metadata={
            "abstract": "Massive Exploration of Neural Machine Translation Architectures.",
            "arxiv_id": "1703.03906",
        },
        is_persistent=False,
    )
    db_session.add(abstract_doc)
    await db_session.commit()

    detail_res = await async_client.get(
        f"/api/v1/documents/{abstract_doc.id}",
        headers=auth_headers,
    )
    assert detail_res.status_code == 200
    data = detail_res.json()["data"]
    assert data["access_status"] == "paywalled"
    assert data["abstract"] == "Massive Exploration of Neural Machine Translation Architectures."
    assert (
        data["parsed_metadata"]["abstract"]
        == "Massive Exploration of Neural Machine Translation Architectures."
    )


@pytest.mark.asyncio
async def test_resolve_document_pdf_endpoint_success_and_paywall_fallback(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /documents/{id}:resolve-pdf attempts OA PDF resolution and updates status transparently."""
    from api.services.document_service import DocumentService
    from core.domain.entities.reference import ResolvedAcademicReference
    from core.services.exa_resolver import ExaAcademicResolverAdapter

    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Resolve PDF Endpoint Session"},
    )
    assert sess_res.status_code == 201
    sess_obj = await db_session.get(ResearchSessionModel, sess_res.json()["data"]["id"])
    assert sess_obj is not None

    # 1. Case A: Found OA PDF -> transitions to processing and returns resolved=True
    oa_doc = DocumentModel(
        id=uuid4(),
        user_id=sess_obj.user_id,
        filename="le_paper.pdf",
        title="Massive Exploration of Neural Machine Translation Architectures",
        authors=["Denny Britz"],
        publication_year=2017,
        content_hash=f"cas_ref_oa_{uuid4().hex[:12]}",
        file_size_bytes=0,
        status="abstract_only",
        access_status="paywalled",
        parsed_metadata={"arxiv_id": "1703.03906"},
        is_persistent=False,
    )
    # 2. Case B: Paywalled / Not found -> remains abstract_only and returns resolved=False with message
    closed_doc = DocumentModel(
        id=uuid4(),
        user_id=sess_obj.user_id,
        filename="closed_paper.pdf",
        title="Proprietary Workshop Paper",
        content_hash=f"cas_ref_closed_{uuid4().hex[:12]}",
        file_size_bytes=0,
        status="abstract_only",
        access_status="paywalled",
        parsed_metadata={},
        is_persistent=False,
    )
    db_session.add_all([oa_doc, closed_doc])
    await db_session.commit()

    async def _fake_resolve(self, extracted_ref):
        if "Massive Exploration" in (extracted_ref.parsed.title or ""):
            return ResolvedAcademicReference(
                ref_index=extracted_ref.ref_index,
                raw_text=extracted_ref.raw_text,
                title="Massive Exploration of Neural Machine Translation Architectures",
                open_access_pdf_url="https://arxiv.org/pdf/1703.03906.pdf",
                access_status="open_access_pdf",
                abstract="Resolved abstract from OpenAlex.",
                arxiv_id="1703.03906",
            )
        return ResolvedAcademicReference(
            ref_index=extracted_ref.ref_index,
            raw_text=extracted_ref.raw_text,
            title=extracted_ref.parsed.title or "Unknown",
            access_status="abstract_only",
        )

    async def _fake_ingest_pdf_from_url(self, pdf_url: str, db=None):
        return ("f" * 64, 2048)

    async def _fake_parse_bg(self, document_id, user_id):
        return None

    monkeypatch.setattr(ExaAcademicResolverAdapter, "resolve_reference", _fake_resolve)
    monkeypatch.setattr(DocumentService, "ingest_pdf_from_url", _fake_ingest_pdf_from_url)
    monkeypatch.setattr(DocumentService, "parse_document_background", _fake_parse_bg)

    res_oa = await async_client.post(
        f"/api/v1/documents/{oa_doc.id}:resolve-pdf",
        headers=auth_headers,
    )
    assert res_oa.status_code == 200
    oa_payload = res_oa.json()["data"]
    assert oa_payload["resolved"] is True
    assert oa_payload["status"] == "processing"
    assert oa_payload["access_status"] == "open_access_pdf"
    assert oa_payload["pdf_url"] == "https://arxiv.org/pdf/1703.03906.pdf"

    await db_session.refresh(oa_doc)
    assert oa_doc.status == "processing"
    assert oa_doc.access_status == "open_access_pdf"
    assert oa_doc.file_size_bytes == 2048

    res_closed = await async_client.post(
        f"/api/v1/documents/{closed_doc.id}:resolve-pdf",
        headers=auth_headers,
    )
    assert res_closed.status_code == 200
    closed_payload = res_closed.json()["data"]
    assert closed_payload["resolved"] is False
    assert closed_payload["status"] == "abstract_only"
    assert closed_payload["access_status"] == "paywalled"
    assert closed_payload["message"]


@pytest.mark.asyncio
async def test_get_document_references_marks_missing_identifiers_as_unverified(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """GET /documents/{id}/references returns 'unverified' when no arXiv, DOI, or PDF exists."""
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Unverified Status Session"},
    )
    assert sess_res.status_code == 201
    sess_obj = await db_session.get(ResearchSessionModel, sess_res.json()["data"]["id"])
    assert sess_obj is not None

    pdf_bytes = b"%PDF-1.4 unverified status test " + (b"word " * 100)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("unverified_test.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = upload_res.json()["data"]["id"]

    ref_unverified = ReferenceItemModel(
        id=uuid4(),
        user_id=sess_obj.user_id,
        document_id=UUID(doc_id),
        ref_index=1,
        raw_text="Hochreiter, S. (1991). Untersuchungen zu dynamischen neuronalen Netzen.",
        parsed_title="Untersuchungen zu dynamischen neuronalen Netzen",
        parsed_authors=["Hochreiter, S."],
        parsed_year=1991,
        arxiv_id=None,
        doi=None,
        resolved_document_id=None,
    )
    db_session.add(ref_unverified)
    await db_session.commit()

    res = await async_client.get(
        f"/api/v1/documents/{doc_id}/references",
        headers=auth_headers,
    )
    assert res.status_code == 200
    refs = res.json()["data"]["references"]
    assert len(refs) == 1
    assert refs[0]["access_status"] == "unverified"
    assert refs[0]["pdf_url"] is None


def test_extract_references_from_pdf_stream_author_year_stops_at_lettered_appendix() -> None:
    """Author-year PDFs with running headers and lettered Appendix ('A MODEL ARCHITECTURE') extract cleanly."""
    import pymupdf
    from api.services.document_service import DocumentService

    doc = pymupdf.open()

    # Page 1: Acknowledgments + References (hanging indent, running header & page footer)
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((72, 42), "Published as a conference paper at ICLR 2015", fontsize=9)
    p1.insert_text((72, 85), "ACKNOWLEDGMENTS", fontsize=12)
    p1.insert_text((72, 105), "We acknowledge support from NSERC and CIFAR.", fontsize=10)
    p1.insert_text((72, 145), "REFERENCES", fontsize=12)

    refs_p1 = [
        (
            "Axelrod, A., He, X., and Gao, J. (2011). Domain adaptation via pseudo",
            "in-domain data selection. In Proceedings of EMNLP, pages 355-362.",
        ),
        (
            "Bastien, F., Lamblin, P., Pascanu, R., and Bengio, Y. (2012). Theano: new",
            "features and speed improvements. NIPS Workshop.",
        ),
        (
            "Graves, A. (2013). Generating sequences with recurrent neural networks.",
            "arXiv:1308.0850 [cs.NE].",
        ),
    ]
    y = 175
    for line1, line2 in refs_p1:
        p1.insert_text((72, y), line1, fontsize=10)
        p1.insert_text((88, y + 13), line2, fontsize=10)
        y += 34
    p1.insert_text((295, 800), "10", fontsize=10)

    # Page 2: More references
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((72, 42), "Published as a conference paper at ICLR 2015", fontsize=9)
    refs_p2 = [
        (
            "Hochreiter, S. and Schmidhuber, J. (1997). Long short-term memory.",
            "Neural Computation, 9(8), 1735-1780.",
        ),
        (
            "Zeiler, M. D. (2012). ADADELTA: An adaptive learning rate method.",
            "arXiv:1212.5701 [cs.LG].",
        ),
    ]
    y = 85
    for line1, line2 in refs_p2:
        p2.insert_text((72, y), line1, fontsize=10)
        p2.insert_text((88, y + 13), line2, fontsize=10)
        y += 34
    p2.insert_text((295, 800), "11", fontsize=10)

    # Page 3: Lettered Appendix WITHOUT the word 'Appendix'
    p3 = doc.new_page(width=595, height=842)
    p3.insert_text((72, 42), "Published as a conference paper at ICLR 2015", fontsize=9)
    p3.insert_text((72, 85), "A", fontsize=12)
    p3.insert_text((95, 85), "MODEL ARCHITECTURE", fontsize=12)
    p3.insert_text(
        (72, 120), "The new state si of the RNN employing n hidden units is:", fontsize=10
    )
    p3.insert_text(
        (72, 140), "si = f(si-1, yi-1, ci) = (1 - zi) * si-1 + zi * si_tilde", fontsize=10
    )
    p3.insert_text((72, 180), "Table 2: Translation examples from English to French.", fontsize=10)
    p3.insert_text((295, 800), "12", fontsize=10)

    pdf_bytes = doc.tobytes()
    extracted = DocumentService._extract_references_from_pdf_stream(pdf_bytes)

    assert len(extracted) == 5
    titles = [item.parsed.title for item in extracted]
    assert any("Domain adaptation" in (t or "") for t in titles)
    assert any("ADADELTA" in (t or "") for t in titles)
    # Must NOT leak running header or appendix formulas/table text
    for item in extracted:
        assert "ICLR 2015" not in item.raw_text
        assert "si = f(si-1" not in item.raw_text
        assert "Table 2" not in item.raw_text
        assert not any("Published as a conference paper" in a for a in item.parsed.authors)
