"""Integration tests for 2-Tier Reference Ingestion and Background PDF Resolution.

Complies with VeriScholar PRD §3.3:
- Tier 1 Synchronous (< 500ms): Ingest reference, enforce 5-paper limit, duplicate check.
- Free-First detection: arXiv, OpenReview, ACL Anthology.
- Tier 2 Asynchronous: Background multi-source PDF resolver & structured abstract fallback.
"""

from __future__ import annotations

import time
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.v1.endpoints.sessions import ingest_reference_tier2_background
from core.domain.entities.reference import ResolvedAcademicReference
from core.services.exa_resolver import InMemoryAcademicResolverAdapter
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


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

    # 3. Create reference item in DB (arXiv)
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
async def test_post_session_references_ingest_openreview_fast_sync(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest with OpenReview URL resolves open_access_pdf synchronously."""
    # 1. Create a session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "OpenReview Fast Ingestion Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    # 2. Upload source document
    pdf_bytes = b"%PDF-1.4 openreview paper " + (b"word " * 100)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("or_source.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = upload_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 3. Create reference item with OpenReview URL in raw text
    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=7,
        raw_text="Author et al. (2024). OpenReview Frontier Paper. https://openreview.net/forum?id=kXZvL89",
        parsed_title="OpenReview Frontier Paper",
        parsed_authors=["Author et al."],
        parsed_year=2024,
        arxiv_id=None,
        doi=None,
    )
    db_session.add(ref)
    await db_session.commit()

    # 4. Ingest OpenReview reference
    start_t = time.perf_counter()
    res = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={
            "document_id": doc_id,
            "ref_index": 7,
        },
    )
    elapsed_t = time.perf_counter() - start_t
    assert elapsed_t < 0.5, f"Tier 1 OpenReview took {elapsed_t:.3f}s"
    assert res.status_code == 201
    data = res.json().get("data", res.json())
    assert data["status"] == "parsing"
    assert data["access_status"] == "open_access_pdf"


@pytest.mark.asyncio
async def test_session_references_ingest_capacity_limit_returns_409(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest enforces strict capacity limit (max 5 docs) returning 409."""
    # 1. Create session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Capacity Limit Test Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 2. Pre-fill session with 5 documents
    for i in range(5):
        d = DocumentModel(
            id=uuid4(),
            user_id=user_id,
            filename=f"doc_{i}.pdf",
            title=f"Paper {i}",
            content_hash=f"hash_cap_{i}",
            file_size_bytes=100,
            status="ready",
        )
        db_session.add(d)
        await db_session.flush()

        sd = SessionDocumentModel(
            session_id=session_id,
            document_id=d.id,
            display_order=i,
        )
        db_session.add(sd)

    # 3. Source doc and 6th reference
    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="source_doc.pdf",
        title="Source Doc",
        content_hash="hash_src_cap",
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
        raw_text="Overflow et al. (2024). 6th paper beyond limit.",
        parsed_title="6th Paper",
        arxiv_id="2401.00001",
    )
    db_session.add(ref)
    await db_session.commit()

    # 4. Attempt to ingest 6th paper -> should fail with HTTP 409
    res = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 1},
    )
    assert res.status_code == 409
    body = res.json()
    assert body["error"]["code"] == "MAX_SESSION_DOCUMENTS_REACHED"


@pytest.mark.asyncio
async def test_session_references_ingest_duplicate_returns_409(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest returns 409 if reference target already exists in session."""
    # 1. Create session
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Duplicate Ingestion Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    # 2. Existing doc in session
    existing_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="existing.pdf",
        title="Existing Paper",
        content_hash="hash_existing_01",
        file_size_bytes=100,
        status="ready",
    )
    db_session.add(existing_doc)
    await db_session.flush()

    sd = SessionDocumentModel(
        session_id=session_id,
        document_id=existing_doc.id,
        display_order=0,
    )
    db_session.add(sd)

    # 3. Source doc & reference pointing to existing_doc
    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="src.pdf",
        title="Source Doc",
        content_hash="hash_src_dup",
        file_size_bytes=100,
        status="ready",
    )
    db_session.add(src_doc)
    await db_session.flush()

    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=5,
        raw_text="Existing Reference pointing to existing_doc",
        parsed_title="Existing Paper",
        resolved_document_id=existing_doc.id,
    )
    db_session.add(ref)
    await db_session.commit()

    # 4. Attempt to ingest duplicate -> returns 409
    res = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 5},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "REFERENCE_ALREADY_IN_SESSION"


@pytest.mark.asyncio
async def test_session_references_ingest_paywall_fallback_abstract_only(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest creates status='abstract_only' when reference is paywalled."""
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

    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="src.pdf",
        title="Source Doc",
        content_hash="hash_paywall_src_2",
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

    res = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 9},
    )
    assert res.status_code == 201
    body = res.json()
    data = body.get("data", body)
    assert data["status"] == "abstract_only"
    assert data["access_status"] in ("paywalled", "abstract_only")

    created_doc = await db_session.get(DocumentModel, data["document_id"])
    assert created_doc is not None
    assert created_doc.status == "abstract_only"


@pytest.mark.asyncio
async def test_session_references_tier2_background_discovers_pdf(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Verify ingest_reference_tier2_background resolves PDF via multi-source resolver when pdf_url was initially None."""
    # 1. Create a session to get authenticated user_id
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Tier 2 Background Test Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]
    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    doc_id = uuid4()
    target_doc = DocumentModel(
        id=doc_id,
        user_id=user_id,
        filename="target_doc.pdf",
        title="Target Open Access Paper",
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=0,
        status="abstract_only",
        access_status="paywalled",
        parsed_metadata={"abstract": "Initial raw reference text"},
    )
    db_session.add(target_doc)
    await db_session.commit()

    # 2. Mock resolver that returns a discovered PDF URL and structured abstract
    mock_resolver = InMemoryAcademicResolverAdapter()
    mock_resolved = ResolvedAcademicReference(
        ref_index=1,
        raw_text="Target Open Access Paper",
        title="Target Open Access Paper",
        open_access_pdf_url="https://arxiv.org/pdf/2401.99999.pdf",
        abstract="Discovered structured abstract from S2/Exa.",
        access_status="open_access_pdf",
    )
    mock_resolver.register_mock("Target Open Access Paper", mock_resolved)

    # 3. Create dummy doc service
    class DummyDocService:
        async def ingest_pdf_from_url(self, url: str, db: AsyncSession):
            return "hash_discovered_pdf_123", 2048

        async def parse_document_background(self, document_id, user_id):
            pass

    # 4. Invoke ingest_reference_tier2_background with pdf_url=None
    await ingest_reference_tier2_background(
        document_id=doc_id,
        user_id=user_id,
        pdf_url=None,
        doc_service=DummyDocService(),  # type: ignore
        title="Target Open Access Paper",
        resolver=mock_resolver,
        db=db_session,
    )

    # 5. Reload document and verify it transitioned to processing with open_access_pdf
    await db_session.refresh(target_doc)
    assert target_doc.status == "processing"
    assert target_doc.access_status == "open_access_pdf"
    assert target_doc.content_hash == "hash_discovered_pdf_123"
    assert target_doc.file_size_bytes == 2048
    assert (
        target_doc.parsed_metadata.get("abstract") == "Discovered structured abstract from S2/Exa."
    )


@pytest.mark.asyncio
async def test_ingest_reference_tier2_background_handles_unresolved_depends_and_backfills(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Verify ingest_reference_tier2_background runs safely with resolver=None and backfills newly discovered metadata."""
    # 1. Create a session to get authenticated user_id
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Unresolved Depends Safe Test Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]
    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    doc_id = uuid4()
    target_doc = DocumentModel(
        id=doc_id,
        user_id=user_id,
        filename="target_doc_placeholder.pdf",
        title="Reference [4]",  # placeholder title to be backfilled
        authors=[],
        publication_year=None,
        doi=None,
        content_hash=f"hash_{uuid4().hex[:12]}",
        file_size_bytes=0,
        status="abstract_only",
        access_status="paywalled",
        parsed_metadata={
            "abstract": "OpenReview Paper: https://openreview.net/forum?id=backfill_id_123"
        },
    )
    db_session.add(target_doc)
    await db_session.commit()

    class DummyDocService:
        async def ingest_pdf_from_url(self, url: str, db: AsyncSession):
            return "hash_backfilled_pdf_456", 4096

        async def parse_document_background(self, document_id, user_id):
            pass

    # Invoke with resolver=None so that get_academic_resolver() is called directly outside FastAPI DI
    # Must NOT raise AttributeError: 'Depends' object has no attribute 'get_by_reference'
    await ingest_reference_tier2_background(
        document_id=doc_id,
        user_id=user_id,
        pdf_url=None,
        doc_service=DummyDocService(),  # type: ignore
        raw_text="Attention Paper (2024). https://openreview.net/forum?id=backfill_id_123",
        title="Attention Paper (2024)",
        doi="10.1000/backfill.2024",
        resolver=None,
        db=db_session,
    )

    await db_session.refresh(target_doc)
    assert target_doc.status == "processing"
    assert target_doc.access_status == "open_access_pdf"
    assert target_doc.doi == "10.1000/backfill.2024"
    assert target_doc.title == "Attention Paper (2024)"
