"""Integration tests for strict backend no-PDF ingest & star guards.

Verifies:
1. POST /sessions/{id}/references:ingest blocked with 422 REFERENCE_NO_PUBLIC_PDF for paywalled / no-PDF references.
2. Ingest triggers one-shot resolve for 'unverified' items, persisting outcome and allowing or blocking accordingly.
3. POST /documents/{id}/references/{idx}:toggle-star blocks starring without PDF but allows unstarring existing stubs.
4. Tier 2 background download failure downgrades ReferenceItemModel access_status to 'paywalled' or 'no_public_pdf'.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.db.session import get_db
from api.deps import get_academic_resolver
from api.main import app
from api.services.reference_materializer import ingest_reference_tier2_background
from core.domain.entities.reference import ExtractedReference, ResolvedAcademicReference
from core.ports.academic_resolver import IAcademicSearchResolverPort
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class MockAcademicResolver(IAcademicSearchResolverPort):
    def __init__(self) -> None:
        self.call_count = 0
        self.responses: dict[str, ResolvedAcademicReference] = {}

    def register(self, key: str, res: ResolvedAcademicReference) -> None:
        self.responses[key] = res

    async def resolve_reference(
        self, reference: ExtractedReference, force_refresh: bool = False
    ) -> ResolvedAcademicReference:
        self.call_count += 1
        key = reference.raw_text or (reference.parsed.title if reference.parsed else "")
        if key in self.responses:
            return self.responses[key]
        return ResolvedAcademicReference(
            ref_index=reference.ref_index,
            raw_text=reference.raw_text,
            access_status="no_public_pdf",
            open_access_pdf_url=None,
        )

    async def resolve_batch(
        self, references: list[ExtractedReference]
    ) -> list[ResolvedAcademicReference]:
        return [await self.resolve_reference(r) for r in references]


@pytest.mark.asyncio
async def test_ingest_blocked_with_422_for_paywalled_or_no_pdf_reference(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /sessions/{id}/references:ingest on paywalled / no_public_pdf / abstract_only stub returns 422."""
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Guard Block Test Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]
    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="source_guard.pdf",
        title="Source Doc Guard",
        content_hash="hash_src_guard_1",
        file_size_bytes=1024,
        status="ready",
    )
    db_session.add(src_doc)
    await db_session.flush()

    # Three reference items without public PDF: paywalled, no_public_pdf, abstract_only
    ref_paywalled = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=1,
        raw_text="Author, A. (2020). Paywalled Paper. Nature 123.",
        parsed_title="Paywalled Paper",
        doi="10.1038/nature12345",
        access_status="paywalled",
        open_access_pdf_url=None,
    )
    ref_no_pdf = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=2,
        raw_text="Author, B. (2021). No PDF Anywhere. Obscure Press.",
        parsed_title="No PDF Anywhere",
        access_status="no_public_pdf",
        open_access_pdf_url=None,
    )
    ref_legacy_stub = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=3,
        raw_text="Author, C. (2019). Legacy Stub Reference. Old Conf.",
        parsed_title="Legacy Stub Reference",
        access_status="abstract_only",
        open_access_pdf_url=None,
    )
    db_session.add_all([ref_paywalled, ref_no_pdf, ref_legacy_stub])
    await db_session.commit()

    # 1. Attempt ingest on paywalled reference -> 422 REFERENCE_NO_PUBLIC_PDF
    res1 = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 1},
    )
    assert res1.status_code == 422
    err1 = res1.json().get("error") or res1.json().get("detail")
    assert err1["code"] == "REFERENCE_NO_PUBLIC_PDF"

    # 2. Attempt ingest on no_public_pdf reference -> 422 REFERENCE_NO_PUBLIC_PDF
    res2 = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 2},
    )
    assert res2.status_code == 422
    err2 = res2.json().get("error") or res2.json().get("detail")
    assert err2["code"] == "REFERENCE_NO_PUBLIC_PDF"

    # 3. Attempt ingest on legacy abstract_only reference -> 422 REFERENCE_NO_PUBLIC_PDF
    res3 = await async_client.post(
        f"/api/v1/sessions/{session_id}/references:ingest",
        headers=auth_headers,
        json={"document_id": str(src_doc.id), "ref_index": 3},
    )
    assert res3.status_code == 422
    err3 = res3.json().get("error") or res3.json().get("detail")
    assert err3["code"] == "REFERENCE_NO_PUBLIC_PDF"

    # Verify zero new DocumentModel or SessionDocumentModel rows were created for this user/session
    docs_stmt = select(DocumentModel).where(DocumentModel.user_id == user_id)
    user_docs = (await db_session.execute(docs_stmt)).scalars().all()
    assert len(user_docs) == 1
    assert user_docs[0].id == src_doc.id

    await db_session.refresh(ref_paywalled)
    await db_session.refresh(ref_no_pdf)
    await db_session.refresh(ref_legacy_stub)
    assert ref_paywalled.resolved_document_id is None
    assert ref_no_pdf.resolved_document_id is None
    assert ref_legacy_stub.resolved_document_id is None

    sess_docs_stmt = select(SessionDocumentModel).where(
        SessionDocumentModel.session_id == session_id
    )
    sess_docs = (await db_session.execute(sess_docs_stmt)).scalars().all()
    assert len(sess_docs) == 0


@pytest.mark.asyncio
async def test_ingest_triggers_oneshot_resolve_for_unverified_then_blocks_or_allows(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Calling ingest on 'unverified' item calls resolver.resolve_reference once, persists outcome, blocks/allows."""
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Unverified Resolve Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]
    sess_obj = await db_session.get(ResearchSessionModel, session_id)
    assert sess_obj is not None
    user_id = sess_obj.user_id

    src_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="source_unverified.pdf",
        title="Source Doc Unverified",
        content_hash="hash_src_unverified",
        file_size_bytes=1024,
        status="ready",
    )
    db_session.add(src_doc)
    await db_session.flush()

    ref_fail = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=1,
        raw_text="Unverified Paywalled Target",
        parsed_title="Unverified Paywalled Target",
        access_status="unverified",
        open_access_pdf_url=None,
    )
    ref_no_pdf = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=2,
        raw_text="Unverified No PDF Target",
        parsed_title="Unverified No PDF Target",
        access_status="unverified",
        open_access_pdf_url=None,
    )
    ref_succ = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=3,
        raw_text="Unverified OA Target",
        parsed_title="Unverified OA Target",
        access_status="unverified",
        open_access_pdf_url=None,
    )
    db_session.add_all([ref_fail, ref_no_pdf, ref_succ])
    await db_session.commit()

    resolver = MockAcademicResolver()
    resolver.register(
        "Unverified Paywalled Target",
        ResolvedAcademicReference(
            ref_index=1,
            raw_text="Unverified Paywalled Target",
            title="Unverified Paywalled Target",
            doi="10.1000/paywalled.1",
            landing_url="https://doi.org/10.1000/paywalled.1",
            access_status="paywalled",
            open_access_pdf_url=None,
            sources=["Crossref"],
        ),
    )
    resolver.register(
        "Unverified No PDF Target",
        ResolvedAcademicReference(
            ref_index=2,
            raw_text="Unverified No PDF Target",
            title="Unverified No PDF Target",
            doi=None,
            landing_url=None,
            access_status="no_public_pdf",
            open_access_pdf_url=None,
            sources=["Crossref"],
        ),
    )
    resolver.register(
        "Unverified OA Target",
        ResolvedAcademicReference(
            ref_index=3,
            raw_text="Unverified OA Target",
            title="Unverified OA Target",
            access_status="open_access_pdf",
            open_access_pdf_url="https://arxiv.org/pdf/2401.55555.pdf",
            sources=["arXiv"],
        ),
    )
    app.dependency_overrides[get_academic_resolver] = lambda: resolver

    # Crucial: Override get_db to mimic production behavior where exceptions trigger session.rollback()
    async def _production_like_get_db():
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise

    app.dependency_overrides[get_db] = _production_like_get_db

    try:
        # Case A: Fails resolution to find PDF -> 422 and persists reference to paywalled despite rollback
        res_fail = await async_client.post(
            f"/api/v1/sessions/{session_id}/references:ingest",
            headers=auth_headers,
            json={"document_id": str(src_doc.id), "ref_index": 1},
        )
        assert res_fail.status_code == 422
        err = res_fail.json().get("error") or res_fail.json().get("detail")
        assert err["code"] == "REFERENCE_NO_PUBLIC_PDF"

        await db_session.refresh(ref_fail)
        assert ref_fail.access_status == "paywalled"
        assert ref_fail.doi == "10.1000/paywalled.1"
        assert ref_fail.landing_url == "https://doi.org/10.1000/paywalled.1"
        assert ref_fail.open_access_pdf_url is None
        assert ref_fail.resolved_at is not None

        # Case B: Resolves to no_public_pdf -> 422 and persists no_public_pdf despite rollback
        res_no_pdf = await async_client.post(
            f"/api/v1/sessions/{session_id}/references:ingest",
            headers=auth_headers,
            json={"document_id": str(src_doc.id), "ref_index": 2},
        )
        assert res_no_pdf.status_code == 422
        err_no_pdf = res_no_pdf.json().get("error") or res_no_pdf.json().get("detail")
        assert err_no_pdf["code"] == "REFERENCE_NO_PUBLIC_PDF"

        await db_session.refresh(ref_no_pdf)
        assert ref_no_pdf.access_status == "no_public_pdf"
        assert ref_no_pdf.open_access_pdf_url is None
        assert ref_no_pdf.resolved_at is not None

        # Case C: Successfully discovers OA PDF -> 201 Created and persists open_access_pdf_url
        res_succ = await async_client.post(
            f"/api/v1/sessions/{session_id}/references:ingest",
            headers=auth_headers,
            json={"document_id": str(src_doc.id), "ref_index": 3},
        )
        assert res_succ.status_code == 201
        data = res_succ.json().get("data", res_succ.json())
        assert data["access_status"] == "open_access_pdf"

        await db_session.refresh(ref_succ)
        assert ref_succ.access_status == "open_access_pdf"
        assert ref_succ.open_access_pdf_url == "https://arxiv.org/pdf/2401.55555.pdf"
        assert ref_succ.resolved_at is not None
    finally:
        app.dependency_overrides.pop(get_academic_resolver, None)
        app.dependency_overrides.pop(get_db, None)


@pytest.mark.asyncio
async def test_toggle_star_blocked_for_no_pdf_but_allows_unstarring_existing(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /documents/{id}/references/{idx}:toggle-star blocks starring without PDF but unstars existing stub."""
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("star_guard_src.pdf", b"%PDF-1.4 " + (b"s" * 200), "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    src_doc_id = upload_res.json()["data"]["id"]
    src_doc = await db_session.get(DocumentModel, src_doc_id)
    assert src_doc is not None
    user_id = src_doc.user_id

    # 1. Reference without PDF and not starred
    ref_no_pdf = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=1,
        raw_text="No PDF Citation For Star Guard",
        parsed_title="No PDF Citation For Star Guard",
        access_status="no_public_pdf",
        open_access_pdf_url=None,
    )

    # 2. Reference linked to an existing starred legacy stub document (file_size_bytes == 0)
    legacy_stub = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="legacy_stub.pdf",
        title="Legacy Starred Stub",
        content_hash="hash_stub_legacy_1",
        file_size_bytes=0,
        status="abstract_only",
        access_status="paywalled",
        is_starred=True,
    )
    db_session.add(legacy_stub)
    await db_session.flush()

    ref_with_starred_stub = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=2,
        raw_text="Legacy Stub Citation",
        parsed_title="Legacy Starred Stub",
        access_status="paywalled",
        open_access_pdf_url=None,
        resolved_document_id=legacy_stub.id,
    )
    db_session.add_all([ref_no_pdf, ref_with_starred_stub])
    await db_session.commit()

    # Step 1: Starring ON a reference without public PDF MUST fail with 422
    star_on_res = await async_client.post(
        f"/api/v1/documents/{src_doc_id}/references/1:toggle-star",
        headers=auth_headers,
    )
    assert star_on_res.status_code == 422
    err = star_on_res.json().get("error") or star_on_res.json().get("detail")
    assert err["code"] == "REFERENCE_NO_PUBLIC_PDF"

    # Verify no new DocumentModel was created for ref 1
    await db_session.refresh(ref_no_pdf)
    assert ref_no_pdf.resolved_document_id is None

    # Step 2: Unstarring an already-starred legacy stub document MUST succeed
    unstar_res = await async_client.post(
        f"/api/v1/documents/{src_doc_id}/references/2:toggle-star",
        headers=auth_headers,
    )
    assert unstar_res.status_code == 200
    unstar_data = unstar_res.json()["data"]
    assert unstar_data["is_starred"] is False

    await db_session.refresh(legacy_stub)
    assert legacy_stub.is_starred is False

    # Step 3: Attempting to star that legacy stub ON again without a verifiable PDF MUST fail with 422
    re_star_res = await async_client.post(
        f"/api/v1/documents/{src_doc_id}/references/2:toggle-star",
        headers=auth_headers,
    )
    assert re_star_res.status_code == 422
    err_re = re_star_res.json().get("error") or re_star_res.json().get("detail")
    assert err_re["code"] == "REFERENCE_NO_PUBLIC_PDF"

    await db_session.refresh(legacy_stub)
    assert legacy_stub.is_starred is False


@pytest.mark.asyncio
async def test_tier2_download_failure_downgrades_reference_access_status(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """If ingest_reference_tier2_background fails to download PDF, ReferenceItemModel is downgraded."""
    upload_res = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("tier2_fail_src.pdf", b"%PDF-1.4 " + (b"t" * 200), "application/pdf")},
    )
    assert upload_res.status_code in (200, 201, 202)
    src_doc_id = upload_res.json()["data"]["id"]
    src_doc = await db_session.get(DocumentModel, src_doc_id)
    assert src_doc is not None
    user_id = src_doc.user_id

    # 1. Target doc created during Tier 1
    target_doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="target_paper.pdf",
        title="Broken OA Paper",
        content_hash="hash_target_broken",
        file_size_bytes=0,
        status="parsing",
        access_status="open_access_pdf",
    )
    db_session.add(target_doc)
    await db_session.flush()

    # 2. Linked reference items (one with DOI -> paywalled, one without DOI -> no_public_pdf)
    ref_with_doi = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=1,
        raw_text="Broken OA Paper with DOI",
        parsed_title="Broken OA Paper",
        doi="10.1000/broken.oa.1",
        access_status="open_access_pdf",
        open_access_pdf_url="https://broken-server.org/paper.pdf",
        resolved_document_id=target_doc.id,
    )
    ref_without_doi = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=src_doc.id,
        ref_index=2,
        raw_text="Broken OA Paper without DOI",
        parsed_title="Broken OA Paper without DOI",
        doi=None,
        landing_url=None,
        access_status="open_access_pdf",
        open_access_pdf_url="https://broken-server.org/paper2.pdf",
        resolved_document_id=target_doc.id,
    )
    db_session.add_all([ref_with_doi, ref_without_doi])
    await db_session.commit()

    class FailingDocService:
        async def ingest_pdf_from_url(self, url: str, db: AsyncSession) -> tuple[str, int] | None:
            # Simulate network 404 or non-PDF bytes
            return None

        async def parse_document_background(self, document_id, user_id):
            pass

    # Invoke tier 2 background with failing doc service
    await ingest_reference_tier2_background(
        document_id=target_doc.id,
        user_id=user_id,
        pdf_url="https://broken-server.org/paper.pdf",
        doc_service=FailingDocService(),  # type: ignore
        title="Broken OA Paper",
        db=db_session,
    )

    # Verify target document transitioned to abstract_only
    await db_session.refresh(target_doc)
    assert target_doc.status == "abstract_only"

    # Verify ref_with_doi had open_access_pdf_url cleared and downgraded to 'paywalled'
    await db_session.refresh(ref_with_doi)
    assert ref_with_doi.open_access_pdf_url is None
    assert ref_with_doi.access_status == "paywalled"

    # Verify ref_without_doi had open_access_pdf_url cleared and downgraded to 'no_public_pdf'
    await db_session.refresh(ref_without_doi)
    assert ref_without_doi.open_access_pdf_url is None
    assert ref_without_doi.access_status == "no_public_pdf"
