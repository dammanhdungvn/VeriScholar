"""Tests for 7-domain canonical folder taxonomy, reorganization, and auto-seeded note sync."""

from __future__ import annotations

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.note import ResearchNoteModel
from api.db.models.user import UserModel
from api.scripts.seed_large_library import PAPERS_DATA
from api.services import folder_service as folder_svc_mod
from api.services.folder_service import (
    CANONICAL_DOMAIN_FOLDERS,
    FolderService,
    classify_paper_domain,
)
from api.services.landmark_papers_seeder import LANDMARK_PAPERS
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def test_classify_paper_domain_covers_known_misplacements() -> None:
    """Verify deterministic 7-domain classification across known misplacements and full catalog."""
    expected_cases = [
        ("Denoising Diffusion Probabilistic Models", None, "Computer Vision"),
        (
            "Learning Transferable Visual Models From Natural Language Supervision",
            None,
            "Computer Vision",
        ),
        ("CLIP", None, "Computer Vision"),
        (
            "FlashAttention-2: Faster Attention with Better Parallelism and Work Partitioning",
            None,
            "AI Systems",
        ),
        (
            "ZeRO: Memory Optimizations Toward Training Trillion Parameter Models",
            None,
            "AI Systems",
        ),
        (
            "Efficient Memory Management for Large Language Model Serving with PagedAttention",
            None,
            "AI Systems",
        ),
        ("Reconstructing Context", None, "AI Systems"),
        ("Self-Refine: Iterative Refinement with Self-Feedback", None, "LLMs"),
        ("Graph Attention Networks", None, "Graph ML"),
        (
            "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
            None,
            "RAG",
        ),
        ("MapReduce: Simplified Data Processing on Large Clusters", None, "Distributed Systems"),
        (
            "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?",
            None,
            "Software Engineering",
        ),
        # Cross-domain disambiguations
        (
            "GraphCodeBERT: Pre-training Code Representations with Data Flow",
            None,
            "Software Engineering",
        ),
        ("CodeLlama: Open Foundation Models for Code", None, "Software Engineering"),
        (
            "BLIP-2: Bootstrapping Language-Image Pre-training with Frozen Image Encoders and Large Language Models",
            None,
            "Computer Vision",
        ),
        ("Text and Code Embeddings by Contrastive Pre-Training", None, "RAG"),
        ("From Local to Global: A Graph RAG Approach to Query-Focused Summarization", None, "RAG"),
        ("QLoRA: Efficient Finetuning of Quantized LLMs", None, "LLMs"),
        ("X-Ray Vision Transformers for Medical Screening", "Computer Vision", "Computer Vision"),
        ("Ray: A Distributed Framework for Emerging AI Applications", None, "Distributed Systems"),
    ]
    for title, current_folder, expected in expected_cases:
        assert classify_paper_domain(title, current_folder) == expected, (
            f"Expected {expected!r} for {title!r}, got {classify_paper_domain(title, current_folder)!r}"
        )

    canonical_names = {entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS}
    for paper in PAPERS_DATA:
        domain = classify_paper_domain(paper["title"], paper["folder_name"])
        assert domain in canonical_names

    for paper in LANDMARK_PAPERS:
        domain = classify_paper_domain(paper["title"])
        assert domain in canonical_names


@pytest.mark.asyncio
async def test_reorganize_canonical_folders_and_sync_notes(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify folder upsert, persistent-only doc reassignment, legacy cleanup, and note sync."""
    inv_spy = AsyncMock()
    monkeypatch.setattr(folder_svc_mod, "invalidate_user_graph_cache", inv_spy)

    user = UserModel(
        id=uuid4(),
        email=f"reorg.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Test Scholar",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.flush()

    legacy_ai_folder = FolderModel(
        id=uuid4(),
        user_id=user.id,
        name="Artificial Intelligence & Foundation Models",
        color="#6366f1",
    )
    legacy_eng_folder = FolderModel(
        id=uuid4(),
        user_id=user.id,
        name="AI Engineer",
        color="#6366f1",
    )
    db_session.add_all([legacy_ai_folder, legacy_eng_folder])
    await db_session.flush()

    doc_llm = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=legacy_ai_folder.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=1024,
        status="ready",
        is_persistent=True,
    )
    doc_cv = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=legacy_ai_folder.id,
        filename="ddpm.pdf",
        title="Denoising Diffusion Probabilistic Models",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=2048,
        status="ready",
        is_persistent=True,
    )
    doc_session = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        folder_id=None,
        filename="ephemeral_session.pdf",
        title="Denoising Diffusion Probabilistic Models",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=512,
        status="ready",
        is_persistent=False,
    )
    db_session.add_all([doc_llm, doc_cv, doc_session])
    await db_session.flush()

    auto_note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_cv.id,
        selected_text="Diffusion probabilistic models reverse a gradual noising Markov chain.",
        bounding_boxes=[[0.1, 0.1, 0.9, 0.2, 1]],
        page_number=1,
        user_note="Key excerpt from Denoising Diffusion Probabilistic Models (2020)",
        tags=[
            "auto-seeded",
            "artificial-intelligence-foundation-models",
            "denoising",
            "diffusion",
        ],
        frozen_snapshot={
            "document_id": str(doc_cv.id),
            "document_title": "Denoising Diffusion Probabilistic Models",
            "folder_id": str(legacy_ai_folder.id),
            "page_number": 1,
        },
        is_source_detached=False,
        version=1,
    )
    manual_note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc_cv.id,
        selected_text="Manual user highlight.",
        bounding_boxes=[[0.1, 0.3, 0.8, 0.4, 1]],
        page_number=2,
        user_note="Personal memo",
        tags=["custom-tag", "artificial-intelligence-foundation-models"],
        frozen_snapshot={
            "document_id": str(doc_cv.id),
            "folder_id": str(legacy_ai_folder.id),
            "page_number": 2,
        },
        is_source_detached=False,
        version=1,
    )
    db_session.add_all([auto_note, manual_note])
    await db_session.commit()

    svc = FolderService(db_session)
    summary = await svc.reorganize_canonical_folders(user.id)

    assert summary["folders_upserted"] == 7
    assert summary["documents_reassigned"] == 2
    assert summary["legacy_folders_deleted"] == 2
    assert summary["notes_updated"] == 1

    folders = list(
        (await db_session.execute(select(FolderModel).where(FolderModel.user_id == user.id)))
        .scalars()
        .all()
    )
    folder_by_name = {f.name: f for f in folders}
    assert set(folder_by_name.keys()) == {entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS}
    for entry in CANONICAL_DOMAIN_FOLDERS:
        folder = folder_by_name[entry["name"]]
        assert folder.color == entry["color"]
        assert folder.parent_id is None

    await db_session.refresh(doc_llm)
    await db_session.refresh(doc_cv)
    await db_session.refresh(doc_session)
    assert doc_llm.folder_id == folder_by_name["LLMs"].id
    assert doc_cv.folder_id == folder_by_name["Computer Vision"].id
    assert doc_session.folder_id is None

    await db_session.refresh(auto_note)
    await db_session.refresh(manual_note)
    assert auto_note.frozen_snapshot["folder_id"] == str(folder_by_name["Computer Vision"].id)
    assert auto_note.tags == ["auto-seeded", "computer-vision", "denoising", "diffusion"]
    assert manual_note.frozen_snapshot["folder_id"] == str(legacy_ai_folder.id)
    assert manual_note.tags == ["custom-tag", "artificial-intelligence-foundation-models"]

    inv_spy.assert_awaited_once_with(user.id)

    # Idempotency check: second run performs zero reassignments, deletions, or note updates
    second_summary = await svc.reorganize_canonical_folders(user.id)
    assert second_summary["folders_upserted"] == 7
    assert second_summary["documents_reassigned"] == 0
    assert second_summary["legacy_folders_deleted"] == 0
    assert second_summary["notes_updated"] == 0
