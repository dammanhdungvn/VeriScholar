"""Integration tests for reference resolution persistence and concurrent batch endpoint.

Verifies:
1. Resolving an unverified item persists OA PDF URL, status, sources, resolved_at,
   and upgrades noisy parsed title, with GET /references returning persisted fields.
2. Batch resolving with force_refresh=False skips already-resolved items and returns all requested items.
3. Force re-extract resets non-arXiv items to unverified while preserving materialized local PDFs.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.reference import ReferenceItemModel
from api.deps import get_academic_resolver, get_document_service
from api.main import app
from core.domain.entities.reference import (
    ExtractedReference,
    ResolvedAcademicReference,
)
from core.ports.academic_resolver import IAcademicSearchResolverPort
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class CountingMockResolver(IAcademicSearchResolverPort):
    """Test double implementing IAcademicSearchResolverPort and counting calls."""

    def __init__(self, responses: dict[int, ResolvedAcademicReference] | None = None) -> None:
        self.call_count = 0
        self.called_indices: list[int] = []
        self.responses = responses or {}

    async def resolve_reference(
        self,
        reference: ExtractedReference,
        force_refresh: bool = False,
    ) -> ResolvedAcademicReference:
        self.call_count += 1
        self.called_indices.append(reference.ref_index)
        if reference.ref_index in self.responses:
            return self.responses[reference.ref_index]
        return ResolvedAcademicReference(
            ref_index=reference.ref_index,
            raw_text=reference.raw_text,
            title=reference.parsed.title or "Resolved Title",
            authors=reference.parsed.authors or [],
            year=reference.parsed.year,
            doi=reference.parsed.doi,
            arxiv_id=reference.parsed.arxiv_id,
            open_access_pdf_url=None,
            access_status="no_public_pdf",
            sources=["MockResolver"],
        )

    async def resolve_batch(
        self, references: list[ExtractedReference]
    ) -> list[ResolvedAcademicReference]:
        return [await self.resolve_reference(ref) for ref in references]


@pytest.mark.asyncio
async def test_resolve_persists_pdf_url_status_sources_and_cleans_noisy_fields(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Resolving an unverified item updates DB columns and upgrades noisy title, reflected in GET /references."""
    # 1. Upload a document
    pdf_bytes = b"%PDF-1.4 test paper " + (b"word " * 100)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("noisy_title_doc.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = UUID(upload_res.json()["data"]["id"])

    doc_obj = await db_session.get(DocumentModel, doc_id)
    assert doc_obj is not None
    user_id = doc_obj.user_id

    # 2. Insert an unverified reference with hyphen-broken noisy title
    ref_item = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=1,
        raw_text="He, K., Zhang, X., Ren, S., & Sun, J. (2016). Deep residual learning for im- age recognition. In CVPR.",
        parsed_title="Deep residual learning for im- age recognition",
        parsed_authors=["He, K.", "Zhang, X."],
        parsed_year=2016,
        doi="10.1109/CVPR.2016.90",
        arxiv_id=None,
        open_access_pdf_url=None,
        landing_url=None,
        access_status="unverified",
        resolution_sources=None,
        resolved_at=None,
    )
    db_session.add(ref_item)
    await db_session.commit()

    # 3. Configure mock resolver returning clean metadata and verified OA PDF
    mock_resolved = ResolvedAcademicReference(
        ref_index=1,
        raw_text=ref_item.raw_text,
        title="Deep Residual Learning for Image Recognition",
        authors=["He, K.", "Zhang, X.", "Ren, S.", "Sun, J."],
        year=2016,
        doi="10.1109/CVPR.2016.90",
        arxiv_id="1512.03385",
        open_access_pdf_url="https://arxiv.org/pdf/1512.03385.pdf",
        landing_url="https://arxiv.org/abs/1512.03385",
        sources=["OpenAlex", "arXiv"],
        access_status="open_access_pdf",
    )
    resolver = CountingMockResolver(responses={1: mock_resolved})
    app.dependency_overrides[get_academic_resolver] = lambda: resolver

    try:
        # 4. Call POST /documents/{id}/references:resolve
        resolve_res = await async_client.post(
            f"/api/v1/documents/{doc_id}/references:resolve",
            headers=auth_headers,
            json={"ref_indices": [1], "force_refresh": False},
        )
        assert resolve_res.status_code == 200
        data = resolve_res.json()["data"]
        assert data["total_resolved"] == 1
        ref_out = data["references"][0]
        assert ref_out["title"] == "Deep Residual Learning for Image Recognition"
        assert ref_out["access_status"] == "open_access_pdf"
        assert ref_out["open_access_pdf_url"] == "https://arxiv.org/pdf/1512.03385.pdf"
        assert "OpenAlex" in ref_out["sources"]

        # 5. Verify DB row was persisted with resolution results and clean title
        ref_in_db = (
            await db_session.execute(
                select(ReferenceItemModel).where(
                    ReferenceItemModel.document_id == doc_id,
                    ReferenceItemModel.ref_index == 1,
                )
            )
        ).scalar_one()

        assert ref_in_db.open_access_pdf_url == "https://arxiv.org/pdf/1512.03385.pdf"
        assert ref_in_db.landing_url == "https://arxiv.org/abs/1512.03385"
        assert ref_in_db.access_status == "open_access_pdf"
        assert ref_in_db.resolution_sources == ["OpenAlex", "arXiv"]
        assert ref_in_db.resolved_at is not None
        assert ref_in_db.parsed_title == "Deep Residual Learning for Image Recognition"
        assert ref_in_db.arxiv_id == "1512.03385"

        # 6. Subsequent GET /documents/{id}/references returns persisted data without calling resolver
        resolver.call_count = 0
        get_res = await async_client.get(
            f"/api/v1/documents/{doc_id}/references",
            headers=auth_headers,
        )
        assert get_res.status_code == 200
        get_data = get_res.json()["data"]
        assert get_data["total_references"] == 1
        get_item = get_data["references"][0]
        assert get_item["access_status"] == "open_access_pdf"
        assert get_item["pdf_url"] == "https://arxiv.org/pdf/1512.03385.pdf"
        assert get_item["parsed_title"] == "Deep Residual Learning for Image Recognition"
        assert get_item["sources"] == ["OpenAlex", "arXiv"]
        assert get_item["landing_url"] == "https://arxiv.org/abs/1512.03385"
        assert get_item["resolved_at"] is not None
        assert resolver.call_count == 0
    finally:
        app.dependency_overrides.pop(get_academic_resolver, None)


@pytest.mark.asyncio
async def test_batch_resolve_mixed_skips_already_resolved_when_not_forced_and_returns_all(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Requesting ref_indices=[1, 2] with force_refresh=False resolves only unverified items and returns both."""
    pdf_bytes = b"%PDF-1.4 batch doc " + (b"word " * 100)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("batch_doc.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = UUID(upload_res.json()["data"]["id"])
    doc_obj = await db_session.get(DocumentModel, doc_id)
    assert doc_obj is not None
    user_id = doc_obj.user_id

    # Item 1: Already resolved to open_access_pdf
    item1 = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=1,
        raw_text="Vaswani et al. Attention is all you need.",
        parsed_title="Attention Is All You Need",
        parsed_authors=["Vaswani, A."],
        parsed_year=2017,
        arxiv_id="1706.03762",
        doi="10.48550/arXiv.1706.03762",
        open_access_pdf_url="https://arxiv.org/pdf/1706.03762.pdf",
        landing_url="https://arxiv.org/abs/1706.03762",
        access_status="open_access_pdf",
        resolution_sources=["arXiv"],
        resolved_at=datetime.now(timezone.utc),
    )
    # Item 2: Unverified
    item2 = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=2,
        raw_text="Devlin et al. BERT: Pre-training of Deep Bidirectional Transformers.",
        parsed_title="BERT: Pre-training of Deep Bidirectional Transformers",
        parsed_authors=["Devlin, J."],
        parsed_year=2018,
        arxiv_id=None,
        doi=None,
        open_access_pdf_url=None,
        landing_url=None,
        access_status="unverified",
        resolution_sources=None,
        resolved_at=None,
    )
    db_session.add_all([item1, item2])
    await db_session.commit()

    mock_resolved_2 = ResolvedAcademicReference(
        ref_index=2,
        raw_text=item2.raw_text,
        title="BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
        authors=["Devlin, J.", "Chang, M.", "Lee, K.", "Toutanova, K."],
        year=2018,
        doi="10.18653/v1/N19-1423",
        arxiv_id="1810.04805",
        open_access_pdf_url="https://arxiv.org/pdf/1810.04805.pdf",
        landing_url="https://arxiv.org/abs/1810.04805",
        sources=["Semantic Scholar", "arXiv"],
        access_status="open_access_pdf",
    )
    resolver = CountingMockResolver(responses={2: mock_resolved_2})
    app.dependency_overrides[get_academic_resolver] = lambda: resolver

    try:
        resolve_res = await async_client.post(
            f"/api/v1/documents/{doc_id}/references:resolve",
            headers=auth_headers,
            json={"ref_indices": [1, 2], "force_refresh": False},
        )
        assert resolve_res.status_code == 200
        data = resolve_res.json()["data"]
        # Resolver should be called ONLY ONCE (for item 2)
        assert resolver.call_count == 1
        assert resolver.called_indices == [2]

        # Both items returned in order
        assert data["total_resolved"] == 2
        refs = data["references"]
        assert len(refs) == 2
        assert refs[0]["ref_index"] == 1
        assert refs[0]["title"] == "Attention Is All You Need"
        assert refs[0]["access_status"] == "open_access_pdf"
        assert refs[0]["open_access_pdf_url"] == "https://arxiv.org/pdf/1706.03762.pdf"

        assert refs[1]["ref_index"] == 2
        assert refs[1]["access_status"] == "open_access_pdf"
        assert refs[1]["open_access_pdf_url"] == "https://arxiv.org/pdf/1810.04805.pdf"
        assert "Semantic Scholar" in refs[1]["sources"]
    finally:
        app.dependency_overrides.pop(get_academic_resolver, None)


@pytest.mark.asyncio
async def test_force_reextract_resets_non_arxiv_items_to_unverified(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """extract_document_references(..., force_reextract=True) resets non-arxiv items while preserving materialized local PDFs."""
    import pymupdf

    # 1. Build a synthetic PDF with 3 references
    doc_pdf = pymupdf.open()
    page = doc_pdf.new_page(width=595, height=842)
    page.insert_text((72, 50), "Test Source Paper with References", fontsize=14)
    page.insert_text((72, 90), "REFERENCES", fontsize=12)
    page.insert_text(
        (72, 120),
        "[1] Vaswani, A., et al. (2017). Attention is all you need. arXiv:1706.03762.",
        fontsize=10,
    )
    page.insert_text(
        (72, 150),
        "[2] He, K., et al. (2016). Deep residual learning for image recognition. CVPR.",
        fontsize=10,
    )
    page.insert_text(
        (72, 180),
        "[3] Smith, J. (2020). Proprietary closed research paper. Closed Journal.",
        fontsize=10,
    )
    pdf_bytes = doc_pdf.tobytes()

    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("reextract_test.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = UUID(upload_res.json()["data"]["id"])
    doc_obj = await db_session.get(DocumentModel, doc_id)
    assert doc_obj is not None
    user_id = doc_obj.user_id

    # 2. Create an already materialized local document (file_size_bytes > 0)
    materialized_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="he2016_resnet.pdf",
        title="Deep residual learning for image recognition",
        content_hash="hash_resnet_mat_01",
        file_size_bytes=204800,
        status="ready",
        access_status="open_access_pdf",
    )
    # And a stub document without file (file_size_bytes == 0)
    stub_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="stub_smith.pdf",
        title="Proprietary closed research paper",
        content_hash="hash_stub_smith_01",
        file_size_bytes=0,
        status="ready",
        access_status="paywalled",
    )
    db_session.add_all([materialized_doc, stub_doc])
    await db_session.commit()

    # 3. First extract references
    service = app.dependency_overrides.get(get_document_service, lambda: None)()
    if service is None:
        service = get_document_service()

    extract_data = await service.extract_document_references(
        document_id=doc_id,
        user_id=user_id,
        db=db_session,
        force_reextract=False,
    )
    assert extract_data.total_extracted == 3

    # Link Ref 2 to materialized doc, and Ref 3 to stub doc
    ref2 = (
        await db_session.execute(
            select(ReferenceItemModel).where(
                ReferenceItemModel.document_id == doc_id,
                ReferenceItemModel.ref_index == 2,
            )
        )
    ).scalar_one()
    ref2.resolved_document_id = materialized_doc.id
    ref2.access_status = "open_access_pdf"

    ref3 = (
        await db_session.execute(
            select(ReferenceItemModel).where(
                ReferenceItemModel.document_id == doc_id,
                ReferenceItemModel.ref_index == 3,
            )
        )
    ).scalar_one()
    ref3.resolved_document_id = stub_doc.id
    ref3.access_status = "paywalled"
    await db_session.commit()

    # 4. Trigger force_reextract=True
    reextracted = await service.extract_document_references(
        document_id=doc_id,
        user_id=user_id,
        db=db_session,
        force_reextract=True,
    )
    assert reextracted.total_extracted == 3

    # Query items from DB
    res_items = (
        (
            await db_session.execute(
                select(ReferenceItemModel)
                .where(ReferenceItemModel.document_id == doc_id)
                .order_by(ReferenceItemModel.ref_index.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(res_items) == 3

    # Ref 1: arXiv item detected directly -> open_access_pdf
    assert res_items[0].arxiv_id == "1706.03762"
    assert res_items[0].access_status == "open_access_pdf"
    assert res_items[0].open_access_pdf_url == "https://arxiv.org/pdf/1706.03762.pdf"
    assert res_items[0].resolution_sources == ["arXiv"]

    # Ref 2: Matched to materialized local PDF (file_size_bytes > 0) -> preserved open_access_pdf
    assert res_items[1].resolved_document_id == materialized_doc.id
    assert res_items[1].access_status == "open_access_pdf"

    # Ref 3: Linked only to unmaterialized stub doc (file_size_bytes == 0) -> reset to unverified
    assert res_items[2].access_status == "unverified"
    assert res_items[2].open_access_pdf_url is None


@pytest.mark.asyncio
async def test_force_reextract_index_shift_does_not_inherit_old_document_id(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """When reference indices shift upon re-extraction, shifted indices never inherit old document links."""
    import pymupdf

    # Initial PDF with 1 reference: Attention Is All You Need
    doc_pdf1 = pymupdf.open()
    p1 = doc_pdf1.new_page(width=595, height=842)
    p1.insert_text((72, 90), "REFERENCES", fontsize=12)
    p1.insert_text(
        (72, 120),
        "[1] Vaswani, A., et al. (2017). Attention is all you need. Neural Information Processing Systems.",
        fontsize=10,
    )
    pdf_bytes1 = doc_pdf1.tobytes()

    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("shift_test.pdf", pdf_bytes1, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = UUID(upload_res.json()["data"]["id"])
    doc_obj = await db_session.get(DocumentModel, doc_id)
    assert doc_obj is not None
    user_id = doc_obj.user_id

    # Materialized local document for Attention
    vaswani_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="vaswani2017.pdf",
        title="Attention is all you need",
        content_hash="hash_vaswani_mat_01",
        file_size_bytes=1048576,
        status="ready",
        access_status="open_access_pdf",
    )
    db_session.add(vaswani_doc)
    await db_session.commit()

    service = app.dependency_overrides.get(get_document_service, lambda: None)()
    if service is None:
        service = get_document_service()

    # Initial extraction: index 1 is Vaswani
    await service.extract_document_references(
        document_id=doc_id,
        user_id=user_id,
        db=db_session,
        force_reextract=False,
    )
    ref1 = (
        await db_session.execute(
            select(ReferenceItemModel).where(
                ReferenceItemModel.document_id == doc_id,
                ReferenceItemModel.ref_index == 1,
            )
        )
    ).scalar_one()
    ref1.resolved_document_id = vaswani_doc.id
    ref1.access_status = "open_access_pdf"
    await db_session.commit()

    # Now update the underlying PDF blob in storage so references shift:
    # Index 1 is now a completely different paper: BERT (which has no match to vaswani_doc)
    # Index 2 is now Vaswani
    doc_pdf2 = pymupdf.open()
    p2 = doc_pdf2.new_page(width=595, height=842)
    p2.insert_text((72, 90), "REFERENCES", fontsize=12)
    p2.insert_text(
        (72, 120),
        "[1] Devlin, J., et al. (2018). BERT: Pre-training of Deep Bidirectional Transformers.",
        fontsize=10,
    )
    p2.insert_text(
        (72, 150),
        "[2] Vaswani, A., et al. (2017). Attention is all you need. Neural Information Processing Systems.",
        fontsize=10,
    )
    pdf_bytes2 = doc_pdf2.tobytes()

    async def _stream_bytes(data: bytes):
        yield data

    new_hash = hashlib.sha256(pdf_bytes2).hexdigest()
    await service.storage.save_blob(_stream_bytes(pdf_bytes2), new_hash)
    doc_obj.content_hash = new_hash
    await db_session.commit()

    # Trigger force_reextract=True
    reextracted = await service.extract_document_references(
        document_id=doc_id,
        user_id=user_id,
        db=db_session,
        force_reextract=True,
    )
    assert reextracted.total_extracted == 2

    res_items = (
        (
            await db_session.execute(
                select(ReferenceItemModel)
                .where(ReferenceItemModel.document_id == doc_id)
                .order_by(ReferenceItemModel.ref_index.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(res_items) == 2

    # Ref 1 is BERT at index 1: MUST NOT inherit vaswani_doc
    assert "BERT" in (res_items[0].parsed_title or "")
    assert res_items[0].resolved_document_id is None
    assert res_items[0].access_status == "unverified"

    # Ref 2 is Attention at index 2: Matches vaswani_doc by title!
    assert "Attention" in (res_items[1].parsed_title or "")
    assert res_items[1].resolved_document_id == vaswani_doc.id
    assert res_items[1].access_status == "open_access_pdf"


@pytest.mark.asyncio
async def test_force_refresh_skips_already_open_access_references(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """force_refresh=True skips papers already verified as open_access_pdf and only re-queries non-open ones."""
    pdf_bytes = b"%PDF-1.4 force refresh test " + (b"word " * 100)
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("force_refresh_doc.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    doc_id = UUID(upload_res.json()["data"]["id"])
    doc = await db_session.get(DocumentModel, doc_id)
    assert doc is not None

    open_item = ReferenceItemModel(
        user_id=doc.user_id,
        document_id=doc_id,
        ref_index=1,
        raw_text="[1] Vaswani et al. (2017). Attention Is All You Need.",
        parsed_title="Attention Is All You Need",
        access_status="open_access_pdf",
        open_access_pdf_url="https://arxiv.org/pdf/1706.03762.pdf",
        landing_url="https://arxiv.org/abs/1706.03762",
        resolution_sources=["arXiv"],
    )
    paywalled_item = ReferenceItemModel(
        user_id=doc.user_id,
        document_id=doc_id,
        ref_index=2,
        raw_text="[2] Srivastava et al. (2014). Dropout.",
        parsed_title="Dropout",
        access_status="paywalled",
        open_access_pdf_url=None,
        landing_url="https://jmlr.org/papers/v15/srivastava14a.html",
        resolution_sources=["OpenAlex"],
    )
    db_session.add_all([open_item, paywalled_item])
    await db_session.commit()

    upgraded_ref2 = ResolvedAcademicReference(
        ref_index=2,
        raw_text=paywalled_item.raw_text,
        title="Dropout: A Simple Way to Prevent Neural Networks from Overfitting",
        open_access_pdf_url="https://jmlr.org/papers/volume15/srivastava14a/srivastava14a.pdf",
        landing_url="https://jmlr.org/papers/v15/srivastava14a.html",
        sources=["OpenAlex"],
        access_status="open_access_pdf",
    )
    resolver = CountingMockResolver(responses={2: upgraded_ref2})
    app.dependency_overrides[get_academic_resolver] = lambda: resolver

    try:
        res = await async_client.post(
            f"/api/v1/documents/{doc_id}/references:resolve",
            headers=auth_headers,
            json={"ref_indices": [1, 2], "force_refresh": True},
        )
        assert res.status_code == 200
        # Resolver must ONLY be called for non-open ref_index=2, NOT already-open ref_index=1
        assert resolver.call_count == 1
        assert resolver.called_indices == [2]
    finally:
        app.dependency_overrides.pop(get_academic_resolver, None)
