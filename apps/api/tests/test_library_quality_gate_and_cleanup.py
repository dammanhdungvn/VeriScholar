"""Tests for Library Quality Gate (validate_scholarly_pdf_quality) and Synthetic Seed Cleanup."""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import UUID, uuid4

import fitz
import httpx
import pytest
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.note import ResearchNoteModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from api.services.document_service import (
    SYNTHETIC_BOILERPLATE_SIGNATURE,
    validate_scholarly_pdf_quality,
)
from api.services.landmark_papers_seeder import generate_scholarly_pdf
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    return doc.tobytes()


async def _get_authenticated_user(
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> UserModel:
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user = await db_session.get(UserModel, UUID(claims["sub"]))
    assert user is not None
    return user


def test_validate_scholarly_pdf_quality_rejects_1_page_and_synthetic_boilerplate():
    synthetic_bytes = generate_scholarly_pdf("Dynamo Stub", ["Author"], "Short abstract.")
    with pytest.raises(HTTPException) as exc_info:
        validate_scholarly_pdf_quality(synthetic_bytes)
    assert exc_info.value.status_code == 422
    assert exc_info.value.detail["code"] == "DOCUMENT_QUALITY_REJECTED"

    one_page_real = _make_pdf_bytes(["A" * 2000])
    with pytest.raises(HTTPException) as exc_one_page:
        validate_scholarly_pdf_quality(one_page_real)
    assert exc_one_page.value.status_code == 422
    assert exc_one_page.value.detail["code"] == "DOCUMENT_QUALITY_REJECTED"


def test_validate_scholarly_pdf_quality_accepts_multi_page_scholarly_pdf():
    two_page_pdf = _make_pdf_bytes(["Introduction " * 150, "Methodology " * 150])
    pages, text = validate_scholarly_pdf_quality(two_page_pdf)
    assert pages == 2
    assert len("".join(text.split())) >= 1500


@pytest.mark.asyncio
async def test_open_reading_persistent_rejects_abstract_only_while_transient_succeeds(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/v1/discovery/open-reading rejects abstract_only or 1-page PDFs when is_persistent=True, but allows transient reading when is_persistent=False."""
    # 1. Persistent open-reading with abstract_only (no pdf_url) -> 422 DOCUMENT_QUALITY_REJECTED
    res_persistent_abstract = await async_client.post(
        "/api/v1/discovery/open-reading",
        headers=auth_headers,
        json={
            "title": "Abstract Only Discovery Paper",
            "authors": ["Alice Researcher"],
            "publication_year": 2024,
            "abstract": "Only an abstract is available.",
            "pdf_url": None,
            "is_persistent": True,
        },
    )
    assert res_persistent_abstract.status_code == 422
    err_body = res_persistent_abstract.json()
    err_detail = err_body.get("error") or err_body.get("detail")
    assert err_detail["code"] == "DOCUMENT_QUALITY_REJECTED"

    # 2. Transient open-reading (is_persistent=False) with abstract_only -> 201 Created
    res_transient_abstract = await async_client.post(
        "/api/v1/discovery/open-reading",
        headers=auth_headers,
        json={
            "title": "Abstract Only Discovery Paper",
            "authors": ["Alice Researcher"],
            "publication_year": 2024,
            "abstract": "Only an abstract is available.",
            "pdf_url": None,
            "is_persistent": False,
        },
    )
    assert res_transient_abstract.status_code == 201
    transient_data = res_transient_abstract.json()["data"]
    assert transient_data["status"] == "abstract_only"

    # 3. Persistent open-reading with 1-page synthetic PDF -> 422 DOCUMENT_QUALITY_REJECTED
    original_get = httpx.AsyncClient.get
    synthetic_pdf = generate_scholarly_pdf("Synthetic Discovery Paper", ["Bot"], "Stub abstract.")

    async def mock_get_synthetic(self, url, *args, **kwargs):
        if str(url).startswith("http://testserver") or not str(url).startswith("http"):
            return await original_get(self, url, *args, **kwargs)
        return httpx.Response(200, content=synthetic_pdf)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_synthetic)

    res_persistent_synthetic = await async_client.post(
        "/api/v1/discovery/open-reading",
        headers=auth_headers,
        json={
            "title": "Synthetic Discovery Paper",
            "authors": ["Bot"],
            "publication_year": 2024,
            "pdf_url": "https://example.org/synthetic.pdf",
            "is_persistent": True,
        },
    )
    assert res_persistent_synthetic.status_code == 422
    err_syn = res_persistent_synthetic.json().get("error") or res_persistent_synthetic.json().get(
        "detail"
    )
    assert err_syn["code"] == "DOCUMENT_QUALITY_REJECTED"

    # 4. Persistent open-reading with valid multi-page PDF -> 201 Created
    valid_pdf = _make_pdf_bytes(["Introduction " * 150, "Experiments " * 150])

    async def mock_get_valid(self, url, *args, **kwargs):
        if str(url).startswith("http://testserver") or not str(url).startswith("http"):
            return await original_get(self, url, *args, **kwargs)
        return httpx.Response(200, content=valid_pdf)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_valid)

    res_persistent_valid = await async_client.post(
        "/api/v1/discovery/open-reading",
        headers=auth_headers,
        json={
            "title": "Genuine Multi-Page Paper",
            "authors": ["Alice Researcher"],
            "publication_year": 2024,
            "pdf_url": "https://example.org/genuine_two_page.pdf",
            "is_persistent": True,
        },
    )
    assert res_persistent_valid.status_code == 201
    assert res_persistent_valid.json()["data"]["status"] == "parsing"


@pytest.mark.asyncio
async def test_toggle_star_rejects_abstract_only_document_promotion(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/v1/documents/{id}:toggle-star and /references/{idx}:toggle-star reject promoting abstract_only or 1-page documents into My Library."""
    user = await _get_authenticated_user(auth_headers, db_session)

    # 1. Transient abstract_only document cannot be promoted via :toggle-star
    abstract_doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="transient_abstract.pdf",
        title="Transient Abstract Only Paper",
        content_hash=f"hash_abs_{uuid4().hex[:12]}",
        file_size_bytes=0,
        page_count=0,
        chunk_count=0,
        status="abstract_only",
        access_status="abstract_only",
        is_persistent=False,
        is_starred=False,
    )
    # 2. Transient 1-page / 1-chunk stub document cannot be promoted via :toggle-star
    one_page_doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="transient_one_page.pdf",
        title="Transient One Page Stub",
        content_hash=f"hash_1p_{uuid4().hex[:12]}",
        file_size_bytes=900,
        page_count=1,
        chunk_count=1,
        status="completed",
        access_status="open_access_pdf",
        is_persistent=False,
        is_starred=False,
    )
    # 3. Valid multi-chunk document can be promoted via :toggle-star
    valid_doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="valid_multi_chunk.pdf",
        title="Valid Multi-Page Scholarly Paper",
        content_hash=f"hash_valid_{uuid4().hex[:12]}",
        file_size_bytes=45000,
        page_count=8,
        chunk_count=4,
        status="completed",
        access_status="open_access_pdf",
        is_persistent=False,
        is_starred=False,
    )
    db_session.add_all([abstract_doc, one_page_doc, valid_doc])
    await db_session.flush()

    ref_bad_pdf = ReferenceItemModel(
        id=uuid4(),
        user_id=user.id,
        document_id=valid_doc.id,
        ref_index=1,
        raw_text="Author (2024). One Page Reference Stub.",
        parsed_title="One Page Reference Stub",
        access_status="open_access_pdf",
        open_access_pdf_url="https://example.org/ref_one_page.pdf",
    )
    db_session.add(ref_bad_pdf)
    await db_session.commit()

    # Attempt promoting abstract_only doc -> 422 DOCUMENT_QUALITY_REJECTED
    res_abs = await async_client.post(
        f"/api/v1/documents/{abstract_doc.id}:toggle-star",
        headers=auth_headers,
        json={},
    )
    assert res_abs.status_code == 422
    err_abs = res_abs.json().get("error") or res_abs.json().get("detail")
    assert err_abs["code"] == "DOCUMENT_QUALITY_REJECTED"
    await db_session.refresh(abstract_doc)
    assert abstract_doc.is_persistent is False
    assert abstract_doc.is_starred is False

    # Attempt promoting 1-page / 1-chunk doc -> 422 DOCUMENT_QUALITY_REJECTED
    res_1p = await async_client.post(
        f"/api/v1/documents/{one_page_doc.id}:toggle-star",
        headers=auth_headers,
        json={},
    )
    assert res_1p.status_code == 422
    err_1p = res_1p.json().get("error") or res_1p.json().get("detail")
    assert err_1p["code"] == "DOCUMENT_QUALITY_REJECTED"
    await db_session.refresh(one_page_doc)
    assert one_page_doc.is_persistent is False
    assert one_page_doc.is_starred is False

    # Attempt starring reference whose OA PDF is a 1-page stub -> 422 DOCUMENT_QUALITY_REJECTED
    original_get = httpx.AsyncClient.get
    one_page_bytes = _make_pdf_bytes(["Short 1 page reference PDF"])

    async def mock_get_1p(self, url, *args, **kwargs):
        if str(url).startswith("http://testserver") or not str(url).startswith("http"):
            return await original_get(self, url, *args, **kwargs)
        return httpx.Response(200, content=one_page_bytes)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_1p)

    res_ref_star = await async_client.post(
        f"/api/v1/documents/{valid_doc.id}/references/1:toggle-star",
        headers=auth_headers,
    )
    assert res_ref_star.status_code == 422
    err_ref = res_ref_star.json().get("error") or res_ref_star.json().get("detail")
    assert err_ref["code"] == "DOCUMENT_QUALITY_REJECTED"

    # Promoting valid multi-chunk document succeeds -> 200 OK
    res_valid = await async_client.post(
        f"/api/v1/documents/{valid_doc.id}:toggle-star",
        headers=auth_headers,
        json={},
    )
    assert res_valid.status_code == 200
    await db_session.refresh(valid_doc)
    assert valid_doc.is_persistent is True
    assert valid_doc.is_starred is True


@pytest.mark.asyncio
async def test_cleanup_purges_synthetic_docs_orphan_graph_papers_and_preserves_manual_user_notes_as_detached(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """cleanup_synthetic_library_for_user deletes synthetic docs, auto-seeded notes, and orphan Paper graph nodes while preserving manual user notes with is_source_detached=True and document_id=None."""
    from apps.api.scripts.cleanup_synthetic_library import cleanup_synthetic_library_for_user

    user = UserModel(
        id=uuid4(),
        email=f"cleanup.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Cleanup Scholar",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.flush()

    # 1. Synthetic seeded document with 1 chunk containing SYNTHETIC_BOILERPLATE_SIGNATURE
    synthetic_doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="Dynamo.pdf",
        title="Dynamo: Amazon's Highly Available Key-value Store",
        content_hash=f"hash_syn_{uuid4().hex[:12]}",
        file_size_bytes=1620,
        page_count=1,
        chunk_count=1,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=True,
    )
    # 2. Genuine multi-page scholarly document
    real_doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="Attention Is All You Need.pdf",
        title="Attention Is All You Need",
        content_hash=f"hash_real_{uuid4().hex[:12]}",
        file_size_bytes=2215244,
        page_count=15,
        chunk_count=3,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=True,
    )
    db_session.add_all([synthetic_doc, real_doc])
    await db_session.flush()

    syn_chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=user.id,
        document_id=synthetic_doc.id,
        chunk_index=0,
        page_number=1,
        content=(
            f"Dynamo abstract. {SYNTHETIC_BOILERPLATE_SIGNATURE} to the field of distributed systems."
        ),
        bounding_boxes=[[72.0, 712.0, 540.0, 760.0]],
        token_count=25,
    )
    real_chunks = [
        DocumentChunkModel(
            id=uuid4(),
            user_id=user.id,
            document_id=real_doc.id,
            chunk_index=idx,
            page_number=idx + 1,
            content=f"Genuine multi-page Transformer section {idx + 1} " * 40,
            bounding_boxes=[[72.0, 100.0, 540.0, 400.0]],
            token_count=200,
        )
        for idx in range(3)
    ]
    db_session.add(syn_chunk)
    db_session.add_all(real_chunks)
    await db_session.flush()

    # Session linking synthetic_doc
    session_obj = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Reading Dynamo",
        active_document_id=synthetic_doc.id,
    )
    db_session.add(session_obj)
    await db_session.flush()
    sess_doc = SessionDocumentModel(
        session_id=session_obj.id,
        document_id=synthetic_doc.id,
    )
    db_session.add(sess_doc)

    # Notes on synthetic_doc: one auto-seeded, one manual user note
    auto_seeded_note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=synthetic_doc.id,
        chunk_id=syn_chunk.id,
        selected_text="Auto-seeded Dynamo highlight",
        bounding_boxes=[[0.1, 0.1, 0.9, 0.2, 1]],
        page_number=1,
        user_note="Auto-seeded note to delete",
        tags=["auto-seeded", "distributed-systems"],
        frozen_snapshot={"document_id": str(synthetic_doc.id), "page_number": 1},
        is_source_detached=False,
        version=1,
    )
    manual_user_note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=synthetic_doc.id,
        chunk_id=syn_chunk.id,
        selected_text="Consistent hashing with virtual nodes",
        bounding_boxes=[[0.1, 0.3, 0.8, 0.4, 1]],
        page_number=1,
        user_note="My important manual research insight on Dynamo partitioning",
        tags=["partitioning", "quorum"],
        frozen_snapshot={
            "document_id": str(synthetic_doc.id),
            "document_title": synthetic_doc.title,
            "page_number": 1,
        },
        is_source_detached=False,
        version=1,
    )
    real_doc_note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=real_doc.id,
        chunk_id=real_chunks[0].id,
        selected_text="Scaled Dot-Product Attention",
        bounding_boxes=[[0.1, 0.2, 0.8, 0.3, 1]],
        page_number=1,
        user_note="Keep this note linked to real doc",
        tags=["attention"],
        frozen_snapshot={"document_id": str(real_doc.id), "page_number": 1},
        is_source_detached=False,
        version=1,
    )
    db_session.add_all([auto_seeded_note, manual_user_note, real_doc_note])
    await db_session.flush()

    # Graph nodes: synthetic paper node, orphan Paper node (document_id=None), and real paper node
    syn_node = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=synthetic_doc.id,
        node_type="Paper",
        canonical_name="dynamo",
        display_name=synthetic_doc.title,
    )
    orphan_paper_node = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=None,
        node_type="Paper",
        canonical_name="orphan citation stub",
        display_name="Orphan Citation Stub",
    )
    real_node = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=real_doc.id,
        node_type="Paper",
        canonical_name="attention is all you need",
        display_name=real_doc.title,
    )
    db_session.add_all([syn_node, orphan_paper_node, real_node])
    await db_session.flush()

    edge_syn_to_real = GraphEdgeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=synthetic_doc.id,
        source_node_id=syn_node.id,
        target_node_id=real_node.id,
        edge_type="CITES",
    )
    edge_orphan_to_real = GraphEdgeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=None,
        source_node_id=orphan_paper_node.id,
        target_node_id=real_node.id,
        edge_type="CITES",
    )
    db_session.add_all([edge_syn_to_real, edge_orphan_to_real])
    await db_session.commit()

    # Execute cleanup
    report = await cleanup_synthetic_library_for_user(
        db_session,
        user.id,
        execute=True,
        ingest_data_papers=False,
    )
    assert report["purged_documents"] == 1
    assert report["auto_seeded_notes_deleted"] == 1
    assert report["manual_notes_detached"] == 1

    # Verify synthetic_doc is deleted and real_doc remains
    remaining_docs = list(
        (await db_session.execute(select(DocumentModel).where(DocumentModel.user_id == user.id)))
        .scalars()
        .all()
    )
    assert [d.id for d in remaining_docs] == [real_doc.id]

    # Verify auto-seeded note was deleted, while manual user note was preserved & detached
    assert await db_session.get(ResearchNoteModel, auto_seeded_note.id) is None

    detached_note = await db_session.get(ResearchNoteModel, manual_user_note.id)
    assert detached_note is not None
    assert detached_note.is_source_detached is True
    assert detached_note.document_id is None
    assert detached_note.user_note == "My important manual research insight on Dynamo partitioning"

    kept_real_note = await db_session.get(ResearchNoteModel, real_doc_note.id)
    assert kept_real_note is not None
    assert kept_real_note.is_source_detached is False
    assert kept_real_note.document_id == real_doc.id

    # Verify synthetic graph node, orphan Paper node, and incident edges are deleted
    remaining_nodes = list(
        (await db_session.execute(select(GraphNodeModel).where(GraphNodeModel.user_id == user.id)))
        .scalars()
        .all()
    )
    assert [n.id for n in remaining_nodes] == [real_node.id]

    remaining_edges = list(
        (await db_session.execute(select(GraphEdgeModel).where(GraphEdgeModel.user_id == user.id)))
        .scalars()
        .all()
    )
    assert remaining_edges == []

    # Verify SessionDocumentModel link for synthetic_doc is deleted
    remaining_sess_docs = list(
        (
            await db_session.execute(
                select(SessionDocumentModel).where(
                    SessionDocumentModel.session_id == session_obj.id
                )
            )
        )
        .scalars()
        .all()
    )
    assert remaining_sess_docs == []


@pytest.mark.asyncio
async def test_upload_document_persistent_rejects_1_page_while_session_upload_succeeds(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Direct persistent upload (session_id=None) rejects 1-page PDFs with 422, while transient session upload succeeds."""
    one_page_pdf = _make_pdf_bytes(["Short 1-page PDF content " * 80])

    # 1. Direct upload to My Library (session_id=None) -> 422 DOCUMENT_QUALITY_REJECTED
    res_direct = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("one_page_direct.pdf", one_page_pdf, "application/pdf")},
    )
    assert res_direct.status_code == 422
    err_direct = res_direct.json().get("error") or res_direct.json().get("detail")
    assert err_direct["code"] == "DOCUMENT_QUALITY_REJECTED"

    # 2. Upload into a transient reading session -> 202 Accepted
    sess_res = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Transient Upload Session"},
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["data"]["id"]

    res_session = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={"session_id": session_id},
        files={"file": ("one_page_session.pdf", one_page_pdf, "application/pdf")},
    )
    assert res_session.status_code == 202
    assert res_session.json()["data"]["is_persistent"] is False


@pytest.mark.asyncio
async def test_production_environment_blocks_legacy_stub_bypass_and_local_zero_chunk_star(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Outside ENVIRONMENT='test', corrupt/truncated %PDF- or test filenames never bypass quality gate, and __local__ without blob/chunks >= 2 is rejected."""
    from api.core.config import settings

    user = await _get_authenticated_user(auth_headers, db_session)

    # 1. Production upload of truncated %PDF- or test filename -> 422 DOCUMENT_QUALITY_REJECTED
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    truncated_pdf = b"%PDF-1.4 truncated corrupt payload without eof or pages"
    res_truncated = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("grounding_test.pdf", truncated_pdf, "application/pdf")},
    )
    assert res_truncated.status_code == 422
    err_trunc = res_truncated.json().get("error") or res_truncated.json().get("detail")
    assert err_trunc["code"] == "DOCUMENT_QUALITY_REJECTED"

    # 2. __local__ reference doc without blob and chunk_count == 0 -> 422 DOCUMENT_QUALITY_REJECTED
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    valid_src = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="src_parent.pdf",
        title="Valid Parent Paper",
        content_hash=f"hash_src_{uuid4().hex[:12]}",
        file_size_bytes=50000,
        page_count=6,
        chunk_count=4,
        status="completed",
        access_status="open_access_pdf",
    )
    local_no_blob_no_chunks = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="ghost_local.pdf",
        title="Ghost Local Doc Without Blob Or Chunks",
        content_hash=f"hash_ghost_{uuid4().hex[:12]}",
        file_size_bytes=12345,
        page_count=None,
        chunk_count=0,
        status="completed",
        access_status="open_access_pdf",
        is_starred=False,
    )
    db_session.add_all([valid_src, local_no_blob_no_chunks])
    await db_session.flush()

    ref_ghost = ReferenceItemModel(
        id=uuid4(),
        user_id=user.id,
        document_id=valid_src.id,
        ref_index=1,
        raw_text="Ghost Author (2024). Ghost Local Doc Without Blob Or Chunks.",
        parsed_title="Ghost Local Doc Without Blob Or Chunks",
        access_status="open_access_pdf",
        resolved_document_id=local_no_blob_no_chunks.id,
    )
    db_session.add(ref_ghost)
    await db_session.commit()

    res_ghost_star = await async_client.post(
        f"/api/v1/documents/{valid_src.id}/references/1:toggle-star",
        headers=auth_headers,
    )
    assert res_ghost_star.status_code == 422
    err_ghost = res_ghost_star.json().get("error") or res_ghost_star.json().get("detail")
    assert err_ghost["code"] == "DOCUMENT_QUALITY_REJECTED"
