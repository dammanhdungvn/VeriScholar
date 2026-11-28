"""Tests for real landmark arXiv paper ingestion and account recovery script."""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

import fitz
import pytest
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.db.models.user import UserModel
from api.services.folder_service import CANONICAL_DOMAIN_FOLDERS
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _make_pdf_bytes(pages: list[str], *, title: str | None = None) -> bytes:
    """Create a real PyMuPDF multi-page PDF byte payload for testing."""
    doc = fitz.open()
    if title:
        doc.set_metadata({"title": title})
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    return doc.tobytes()


def _make_valid_scholarly_pdf(paper_title: str, topic_seed: str) -> bytes:
    """Create a multi-page scholarly PDF passing validate_scholarly_pdf_quality()."""
    page1 = (
        f"{paper_title}\n\nAbstract\n"
        + f"This paper investigates {topic_seed} in modern deep learning architectures. " * 25
    )
    page2 = (
        f"Section 2: Methodology for {paper_title}\n"
        + f"We formalize the theoretical and empirical evaluation of {topic_seed} across benchmarks. "
        * 25
    )
    page3 = (
        f"Section 3: Experimental Results for {paper_title}\n"
        + f"Across standard datasets, {topic_seed} demonstrates strong generalization and efficiency. "
        * 25
    )
    return _make_pdf_bytes([page1, page2, page3], title=paper_title)


@pytest.mark.asyncio
async def test_recover_promotes_real_non_persistent_docs_and_deduplicates(
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Promotes real >=50-chunk non-persistent docs, deduplicates redundant copies with FK repointing, purges auto-seeded notes, and keeps manual notes."""
    from apps.api.scripts import ingest_landmark_arxiv_papers as script_mod

    # Isolate local data/papers directory with 1 genuine multi-page PDF and 1 invalid 1-page PDF
    local_papers_dir = tmp_path / "papers"
    local_papers_dir.mkdir(parents=True, exist_ok=True)
    (local_papers_dir / "Reconstructing Context.pdf").write_bytes(
        _make_valid_scholarly_pdf("Reconstructing Context", "advanced chunking strategies for RAG")
    )
    (local_papers_dir / "Broken One Page.pdf").write_bytes(
        _make_pdf_bytes(["Too short single page."])
    )
    monkeypatch.setattr(script_mod, "DATA_PAPERS_DIR", local_papers_dir)

    user = UserModel(
        id=uuid4(),
        email=f"recover.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Recovery Scholar",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.flush()

    attention_hash = "a" * 64
    canonical_attention = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="Attention Is All You Need.pdf",
        title="Attention Is All You Need",
        content_hash=attention_hash,
        file_size_bytes=2_215_244,
        page_count=15,
        chunk_count=72,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=True,
    )
    dup_attention_1 = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="Attention_dup_1.pdf",
        title="Attention Is All You Need",
        content_hash=attention_hash,
        file_size_bytes=2_215_244,
        page_count=15,
        chunk_count=72,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=False,
    )
    dup_attention_2 = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="Attention_dup_2.pdf",
        title="Attention Is All You Need",
        content_hash=attention_hash,
        file_size_bytes=2_215_244,
        page_count=15,
        chunk_count=72,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=False,
    )
    resnet_non_persistent = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="Deep Residual Learning.pdf",
        title="Deep Residual Learning for Image Recognition",
        content_hash="b" * 64,
        file_size_bytes=1_850_000,
        page_count=12,
        chunk_count=80,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=False,
        folder_id=None,
    )
    fake_one_chunk = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="Fake Short Doc.pdf",
        title="Fake Short Doc",
        content_hash="c" * 64,
        file_size_bytes=1_200,
        page_count=1,
        chunk_count=1,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=False,
    )
    db_session.add_all(
        [
            canonical_attention,
            dup_attention_1,
            dup_attention_2,
            resnet_non_persistent,
            fake_one_chunk,
        ]
    )
    await db_session.flush()

    # Link dup_attention_1 and dup_attention_2 to sessions to verify FK repointing without PK collision
    session_with_dup = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Attention Reading Session",
        active_document_id=dup_attention_1.id,
    )
    session_with_both = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Session With Canonical And Dup",
        active_document_id=canonical_attention.id,
    )
    db_session.add_all([session_with_dup, session_with_both])
    await db_session.flush()

    db_session.add_all(
        [
            SessionDocumentModel(session_id=session_with_dup.id, document_id=dup_attention_1.id),
            SessionDocumentModel(
                session_id=session_with_both.id, document_id=canonical_attention.id
            ),
            SessionDocumentModel(session_id=session_with_both.id, document_id=dup_attention_2.id),
        ]
    )

    auto_note_1 = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=canonical_attention.id,
        selected_text="Auto-seeded excerpt 1",
        bounding_boxes=[[0.1, 0.1, 0.9, 0.2, 1]],
        page_number=1,
        user_note="Key excerpt from Attention Is All You Need",
        tags=["auto-seeded", "llms"],
        frozen_snapshot={"document_id": str(canonical_attention.id), "page_number": 1},
        is_source_detached=False,
        version=1,
    )
    auto_note_2 = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=dup_attention_1.id,
        selected_text="Auto-seeded excerpt 2",
        bounding_boxes=[[0.1, 0.2, 0.9, 0.3, 1]],
        page_number=2,
        user_note="Placeholder auto-seeded note",
        tags=["auto-seeded"],
        frozen_snapshot={"document_id": str(dup_attention_1.id), "page_number": 2},
        is_source_detached=False,
        version=1,
    )
    manual_note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=dup_attention_1.id,
        selected_text="Scaled Dot-Product Attention divides by sqrt(d_k)",
        bounding_boxes=[[0.1, 0.4, 0.9, 0.5, 4]],
        page_number=4,
        user_note="Prevents softmax saturation when d_k is large.",
        tags=["attention"],
        frozen_snapshot={"document_id": str(dup_attention_1.id), "page_number": 4},
        is_source_detached=False,
        version=1,
    )
    db_session.add_all([auto_note_1, auto_note_2, manual_note])
    await db_session.commit()

    blobs_dir = tmp_path / "blobs"
    report = await script_mod.recover_and_ingest_for_user(
        db_session,
        user.id,
        blobs_dir=blobs_dir,
        execute=True,
        download_arxiv=False,
    )

    assert report["promoted_documents"] == 1
    assert report["deduplicated_documents"] == 2
    assert report["purged_auto_seeded_notes"] == 2
    assert report["ingested_data_papers"] == 1
    assert report["ingested_arxiv"] == 0

    # 7 canonical folders exist
    folders = list(
        (await db_session.execute(select(FolderModel).where(FolderModel.user_id == user.id)))
        .scalars()
        .all()
    )
    folder_names = {f.name for f in folders}
    expected_canonical_names = {entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS}
    assert expected_canonical_names.issubset(folder_names)
    folder_by_id = {f.id: f for f in folders}

    # Deep Residual Learning was promoted to persistent with a valid canonical folder_id
    refreshed_resnet = await db_session.get(DocumentModel, resnet_non_persistent.id)
    assert refreshed_resnet is not None
    assert refreshed_resnet.is_persistent is True
    assert refreshed_resnet.folder_id is not None
    assert refreshed_resnet.folder_id in folder_by_id
    assert folder_by_id[refreshed_resnet.folder_id].name == "Computer Vision"

    # Duplicate non-persistent rows are deleted
    assert await db_session.get(DocumentModel, dup_attention_1.id) is None
    assert await db_session.get(DocumentModel, dup_attention_2.id) is None
    assert await db_session.get(DocumentModel, canonical_attention.id) is not None

    # Fake 1-chunk non-persistent doc remains non-persistent
    refreshed_fake = await db_session.get(DocumentModel, fake_one_chunk.id)
    assert refreshed_fake is not None
    assert refreshed_fake.is_persistent is False

    # Auto-seeded notes deleted; manual note preserved and repointed to canonical_attention.id
    assert await db_session.get(ResearchNoteModel, auto_note_1.id) is None
    assert await db_session.get(ResearchNoteModel, auto_note_2.id) is None
    refreshed_manual = await db_session.get(ResearchNoteModel, manual_note.id)
    assert refreshed_manual is not None
    assert refreshed_manual.document_id == canonical_attention.id
    assert refreshed_manual.user_note == "Prevents softmax saturation when d_k is large."

    # Session FK repointed cleanly without PK conflicts
    refreshed_session = await db_session.get(ResearchSessionModel, session_with_dup.id)
    assert refreshed_session is not None
    assert refreshed_session.active_document_id == canonical_attention.id

    sess_docs_1 = list(
        (
            await db_session.execute(
                select(SessionDocumentModel).where(
                    SessionDocumentModel.session_id == session_with_dup.id
                )
            )
        )
        .scalars()
        .all()
    )
    assert [sd.document_id for sd in sess_docs_1] == [canonical_attention.id]

    sess_docs_2 = list(
        (
            await db_session.execute(
                select(SessionDocumentModel).where(
                    SessionDocumentModel.session_id == session_with_both.id
                )
            )
        )
        .scalars()
        .all()
    )
    assert [sd.document_id for sd in sess_docs_2] == [canonical_attention.id]


@pytest.mark.asyncio
async def test_arxiv_ingestion_is_idempotent_and_tolerates_single_fetch_failure(
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mock fetcher returns valid PDFs for 2 arXiv IDs and None for 1 -> run 1 ingests 2/fails 1, run 2 ingests 0 duplicates."""
    from apps.api.scripts import ingest_landmark_arxiv_papers as script_mod

    # Isolate local data/papers directory
    empty_papers_dir = tmp_path / "empty_papers"
    empty_papers_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(script_mod, "DATA_PAPERS_DIR", empty_papers_dir)

    test_landmarks = [
        {
            "arxiv_id": "1810.04805",
            "title": "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
            "domain_hint": "LLMs",
        },
        {
            "arxiv_id": "2005.11401",
            "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
            "domain_hint": "RAG",
        },
        {
            "arxiv_id": "2205.14135",
            "title": "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness",
            "domain_hint": "AI Systems",
        },
    ]
    monkeypatch.setattr(script_mod, "CURATED_ARXIV_LANDMARKS", test_landmarks)

    pdf_by_id: dict[str, bytes | None] = {
        "1810.04805": _make_valid_scholarly_pdf(
            "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
            "masked language modeling and bidirectional transformers",
        ),
        "2005.11401": _make_valid_scholarly_pdf(
            "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
            "dense passage retrieval paired with sequence-to-sequence generation",
        ),
        "2205.14135": None,  # Simulated timeout / network failure
    }

    fetched_calls: list[str] = []

    async def mock_fetcher(arxiv_id: str) -> bytes | None:
        fetched_calls.append(arxiv_id)
        return pdf_by_id.get(arxiv_id)

    user = UserModel(
        id=uuid4(),
        email=f"arxiv.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="ArXiv Scholar",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.commit()

    blobs_dir = tmp_path / "blobs"

    # First run: ingests 2 valid papers, tolerates 1 failed fetch
    report_first = await script_mod.recover_and_ingest_for_user(
        db_session,
        user.id,
        blobs_dir=blobs_dir,
        execute=True,
        download_arxiv=True,
        fetcher=mock_fetcher,
    )
    assert report_first["ingested_arxiv"] == 2
    assert report_first["failed_arxiv"] == 1

    persisted_docs = list(
        (
            await db_session.execute(
                select(DocumentModel).where(
                    DocumentModel.user_id == user.id,
                    DocumentModel.is_persistent.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(persisted_docs) == 2
    for doc in persisted_docs:
        assert doc.folder_id is not None
        assert doc.page_count is not None and doc.page_count >= 2
        assert doc.chunk_count >= 1
        blob_path = blobs_dir / doc.content_hash[:2] / doc.content_hash[2:4] / doc.content_hash
        assert blob_path.exists()
        chunks = list(
            (
                await db_session.execute(
                    select(DocumentChunkModel).where(DocumentChunkModel.document_id == doc.id)
                )
            )
            .scalars()
            .all()
        )
        assert len(chunks) == doc.chunk_count

    # Second run: idempotent, ingests 0 duplicates, skips >= 2 existing
    fetched_calls.clear()
    report_second = await script_mod.recover_and_ingest_for_user(
        db_session,
        user.id,
        blobs_dir=blobs_dir,
        execute=True,
        download_arxiv=True,
        fetcher=mock_fetcher,
    )
    assert report_second["ingested_arxiv"] == 0
    assert report_second["skipped_existing"] >= 2
    assert report_second["failed_arxiv"] == 1
    # Already-present arXiv IDs should not be re-fetched
    assert fetched_calls == ["2205.14135"]

    persisted_docs_after = list(
        (
            await db_session.execute(
                select(DocumentModel).where(
                    DocumentModel.user_id == user.id,
                    DocumentModel.is_persistent.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(persisted_docs_after) == 2


@pytest.mark.asyncio
async def test_curated_landmarks_catalog_quality_gate_and_dry_run(
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifies exact 14 curated arXiv IDs, quality gate rejecting 1-page PDFs, and non-mutating dry-run."""
    from apps.api.scripts import ingest_landmark_arxiv_papers as script_mod

    expected_ids = {
        "1810.04805",
        "2005.14165",
        "2106.09685",
        "2201.11903",
        "2305.18290",
        "2005.11401",
        "2310.11511",
        "2010.11929",
        "2006.11239",
        "2103.00020",
        "2205.14135",
        "2309.06180",
        "1707.06347",
        "2210.03629",
    }
    assert len(script_mod.CURATED_ARXIV_LANDMARKS) >= 90
    assert expected_ids.issubset(
        {entry["arxiv_id"] for entry in script_mod.CURATED_ARXIV_LANDMARKS}
    )
    for entry in script_mod.CURATED_ARXIV_LANDMARKS:
        assert entry["title"].strip()
        assert entry["domain_hint"].strip()

    empty_papers_dir = tmp_path / "empty_papers"
    empty_papers_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(script_mod, "DATA_PAPERS_DIR", empty_papers_dir)
    monkeypatch.setattr(
        script_mod,
        "CURATED_ARXIV_LANDMARKS",
        [
            {
                "arxiv_id": "1810.04805",
                "title": "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
                "domain_hint": "LLMs",
            }
        ],
    )

    user = UserModel(
        id=uuid4(),
        email=f"dryrun.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="DryRun Scholar",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.flush()

    auto_note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=None,
        selected_text="Auto-seeded note",
        bounding_boxes=[[0.1, 0.1, 0.5, 0.2, 1]],
        page_number=1,
        user_note="Placeholder",
        tags=["auto-seeded"],
        frozen_snapshot={},
        is_source_detached=True,
        version=1,
    )
    db_session.add(auto_note)
    await db_session.commit()

    # Dry-run must NOT mutate DB or call network
    called = False

    async def should_not_fetch(_arxiv_id: str) -> bytes | None:
        nonlocal called
        called = True
        return _make_pdf_bytes(["Single page stub"])

    dry_report = await script_mod.recover_and_ingest_for_user(
        db_session,
        user.id,
        blobs_dir=tmp_path / "blobs_dry",
        execute=False,
        download_arxiv=True,
        fetcher=should_not_fetch,
    )
    assert called is False
    assert dry_report["purged_auto_seeded_notes"] == 1
    assert await db_session.get(ResearchNoteModel, auto_note.id) is not None
    assert not (tmp_path / "blobs_dry").exists()

    # Execute with 1-page stub returned by fetcher -> rejected by validate_scholarly_pdf_quality
    async def stub_fetcher(_arxiv_id: str) -> bytes | None:
        return _make_pdf_bytes(["Only one page stub content"])

    stub_report = await script_mod.recover_and_ingest_for_user(
        db_session,
        user.id,
        blobs_dir=tmp_path / "blobs_stub",
        execute=True,
        download_arxiv=True,
        fetcher=stub_fetcher,
    )
    assert stub_report["ingested_arxiv"] == 0
    assert stub_report["failed_arxiv"] == 1
    docs = list(
        (await db_session.execute(select(DocumentModel).where(DocumentModel.user_id == user.id)))
        .scalars()
        .all()
    )
    assert docs == []


@pytest.mark.asyncio
async def test_default_arxiv_fetcher_handles_success_non_200_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_default_arxiv_fetcher returns bytes on 200 and None on non-200 or network error."""
    import httpx

    from apps.api.scripts import ingest_landmark_arxiv_papers as script_mod

    seen_headers: dict[str, str] = {}

    async def mock_get_ok(self, url, *args, **kwargs):
        seen_headers.update(dict(self.headers))
        return httpx.Response(200, content=b"%PDF-1.7 mock")

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_ok)
    ok_bytes = await script_mod._default_arxiv_fetcher("1810.04805")
    assert ok_bytes == b"%PDF-1.7 mock"
    assert "VeriScholar" in seen_headers.get("user-agent", "")

    async def mock_get_404(self, url, *args, **kwargs):
        return httpx.Response(404, content=b"Not Found")

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_404)
    assert await script_mod._default_arxiv_fetcher("1810.04805") is None

    async def mock_get_timeout(self, url, *args, **kwargs):
        raise httpx.ReadTimeout("simulated timeout")

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_timeout)
    assert await script_mod._default_arxiv_fetcher("1810.04805") is None


def test_chunk_extractor_strips_nul_bytes_from_pdf_text() -> None:
    """PyMuPDFChunkExtractor strips 0x00 NUL bytes so PostgreSQL UTF8 inserts never fail."""
    from api.adapters.chunk_extractor import PyMuPDFChunkExtractor

    pdf_bytes = _make_valid_scholarly_pdf(
        "FlashAttention\x00 IO-Aware Attention",
        "memory-efficient\x00 tiling for transformers",
    )
    chunks = PyMuPDFChunkExtractor().extract_chunks(pdf_bytes, uuid4(), 512, 50)
    assert len(chunks) > 0
    assert all("\x00" not in chunk.content for chunk in chunks)
