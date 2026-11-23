#!/usr/bin/env python3
"""One-shot idempotent cleanup utility for purging synthetic 1-page boilerplate library rows.

Usage:
    uv run python apps/api/scripts/cleanup_synthetic_library.py --dry-run
    uv run python apps/api/scripts/cleanup_synthetic_library.py --execute --ingest-data-papers
    uv run python apps/api/scripts/cleanup_synthetic_library.py --execute --email dev@example.com
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from pathlib import Path
from uuid import UUID, uuid4

# Ensure monorepo api and core packages are on sys.path when executed directly
REPO_ROOT = Path(__file__).resolve().parents[3]
API_SRC = REPO_ROOT / "apps" / "api" / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for path_entry in (API_SRC, CORE_SRC):
    if str(path_entry) not in sys.path:
        sys.path.insert(0, str(path_entry))

from api.adapters.chunk_extractor import PyMuPDFChunkExtractor  # noqa: E402
from api.core.config import settings  # noqa: E402
from api.db.models.blob import DocumentStorageBlobModel  # noqa: E402
from api.db.models.chunk import DocumentChunkModel  # noqa: E402
from api.db.models.document import DocumentModel  # noqa: E402
from api.db.models.folder import FolderModel  # noqa: E402
from api.db.models.graph import GraphEdgeModel, GraphNodeModel  # noqa: E402
from api.db.models.note import ResearchNoteModel  # noqa: E402
from api.db.models.reference import ReferenceItemModel  # noqa: E402
from api.db.models.session import ResearchSessionModel, SessionDocumentModel  # noqa: E402
from api.db.models.summary import DocumentSummaryModel  # noqa: E402
from api.db.models.user import UserModel  # noqa: E402
from api.db.session import AsyncSessionLocal  # noqa: E402
from api.scripts.seed_large_library import PAPERS_DATA  # noqa: E402
from api.services.document_service import (  # noqa: E402
    SYNTHETIC_BOILERPLATE_SIGNATURE,
    validate_scholarly_pdf_quality,
)
from api.services.folder_service import classify_paper_domain  # noqa: E402
from api.services.graph_cache_service import get_graph_cache_service  # noqa: E402
from api.services.landmark_papers_seeder import LANDMARK_PAPERS  # noqa: E402
from api.services.metadata_extraction_service import MetadataExtractionService  # noqa: E402
from sqlalchemy import delete, or_, select, update  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

SEEDED_TITLES_LOWER: set[str] = {
    str(entry["title"]).strip().lower()
    for entry in (*LANDMARK_PAPERS, *PAPERS_DATA)
    if entry.get("title")
}
SEEDED_ABSTRACTS_LOWER: set[str] = {
    str(entry["abstract"]).strip().lower()
    for entry in (*LANDMARK_PAPERS, *PAPERS_DATA)
    if entry.get("abstract")
}


def _ensure_cas_blob(content_bytes: bytes, blobs_dir: Path) -> tuple[str, str, int]:
    """Save binary PDF bytes into CAS layout storage/blobs/{h[:2]}/{h[2:4]}/{h}."""
    content_hash = hashlib.sha256(content_bytes).hexdigest()
    storage_subpath = Path(content_hash[:2]) / content_hash[2:4] / content_hash
    target_path = blobs_dir / storage_subpath
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if not target_path.exists():
        target_path.write_bytes(content_bytes)
    return content_hash, str(storage_subpath), len(content_bytes)


def _is_synthetic_document(
    doc: DocumentModel,
    chunk_texts: list[str],
    blobs_dir: Path,
) -> bool:
    """Return True if a document is a synthetic 1-page/1-chunk seeded stub."""
    sig_lower = SYNTHETIC_BOILERPLATE_SIGNATURE.lower()
    for text in chunk_texts:
        if sig_lower in (text or "").lower():
            return True

    # Check physical blob on disk if content_hash is available and file is small
    if doc.content_hash and (doc.file_size_bytes or 0) < 20000:
        blob_path = blobs_dir / doc.content_hash[:2] / doc.content_hash[2:4] / doc.content_hash
        if blob_path.exists():
            try:
                raw_bytes = blob_path.read_bytes()
                if SYNTHETIC_BOILERPLATE_SIGNATURE.encode("latin1") in raw_bytes:
                    return True
            except Exception:
                pass

    effective_chunk_count = max(doc.chunk_count or 0, len(chunk_texts))
    if effective_chunk_count <= 1:
        title_lower = (doc.title or "").strip().lower()
        is_one_page = doc.page_count is not None and doc.page_count <= 1
        if is_one_page or (doc.file_size_bytes or 0) < 5000:
            return True
        if title_lower in SEEDED_TITLES_LOWER and (doc.file_size_bytes or 0) < 50000:
            return True
        for text in chunk_texts:
            cleaned = (text or "").strip().lower()
            if any(abs_text in cleaned for abs_text in SEEDED_ABSTRACTS_LOWER):
                return True

    return False


async def cleanup_synthetic_library_for_user(
    db: AsyncSession,
    user_id: UUID,
    *,
    execute: bool = False,
    ingest_data_papers: bool = False,
) -> dict[str, int]:
    """Identify and purge synthetic seeded papers, orphan graph nodes, and auto-seeded notes.

    Manual user notes on purged synthetic papers are preserved with ``is_source_detached = True``
    and ``document_id = None``.
    """
    blobs_dir = Path(settings.STORAGE_DIR)
    docs = list(
        (await db.execute(select(DocumentModel).where(DocumentModel.user_id == user_id)))
        .scalars()
        .all()
    )

    chunks_by_doc: dict[UUID, list[str]] = {d.id: [] for d in docs}
    if docs:
        doc_ids = [d.id for d in docs]
        chunk_rows = (
            await db.execute(
                select(DocumentChunkModel.document_id, DocumentChunkModel.content)
                .where(DocumentChunkModel.document_id.in_(doc_ids))
                .order_by(DocumentChunkModel.chunk_index.asc())
            )
        ).all()
        for d_id, c_text in chunk_rows:
            if d_id in chunks_by_doc:
                chunks_by_doc[d_id].append(c_text or "")

    synthetic_docs = [
        d for d in docs if _is_synthetic_document(d, chunks_by_doc.get(d.id, []), blobs_dir)
    ]
    synthetic_doc_ids = [d.id for d in synthetic_docs]
    synthetic_doc_id_set = set(synthetic_doc_ids)
    valid_remaining_doc_ids = {d.id for d in docs if d.id not in synthetic_doc_id_set}

    # 1. Inspect ResearchNoteModel rows on synthetic docs
    auto_seeded_notes: list[ResearchNoteModel] = []
    manual_notes: list[ResearchNoteModel] = []
    if synthetic_doc_ids:
        notes_on_synthetic = list(
            (
                await db.execute(
                    select(ResearchNoteModel).where(
                        ResearchNoteModel.user_id == user_id,
                        ResearchNoteModel.document_id.in_(synthetic_doc_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        for note in notes_on_synthetic:
            tags = note.tags or []
            if "auto-seeded" in tags:
                auto_seeded_notes.append(note)
            else:
                manual_notes.append(note)

    # 2. Inspect GraphNodeModel rows (for synthetic docs + orphan Paper nodes)
    all_user_nodes = list(
        (await db.execute(select(GraphNodeModel).where(GraphNodeModel.user_id == user_id)))
        .scalars()
        .all()
    )
    nodes_to_delete: list[GraphNodeModel] = []
    orphan_paper_nodes_count = 0
    for node in all_user_nodes:
        if node.document_id in synthetic_doc_id_set:
            nodes_to_delete.append(node)
        elif node.node_type == "Paper" and (
            node.document_id is None or node.document_id not in valid_remaining_doc_ids
        ):
            nodes_to_delete.append(node)
            orphan_paper_nodes_count += 1

    node_ids_to_delete = [n.id for n in nodes_to_delete]
    node_id_set = set(node_ids_to_delete)

    # 3. Inspect incident GraphEdgeModel rows
    all_user_edges = list(
        (await db.execute(select(GraphEdgeModel).where(GraphEdgeModel.user_id == user_id)))
        .scalars()
        .all()
    )
    edges_to_delete = [
        e
        for e in all_user_edges
        if (e.document_id in synthetic_doc_id_set)
        or (e.source_node_id in node_id_set)
        or (e.target_node_id in node_id_set)
    ]
    edge_ids_to_delete = [e.id for e in edges_to_delete]

    # 4. Inspect SessionDocumentModel links
    session_docs_to_delete: list[SessionDocumentModel] = []
    if synthetic_doc_ids:
        session_docs_to_delete = list(
            (
                await db.execute(
                    select(SessionDocumentModel).where(
                        SessionDocumentModel.document_id.in_(synthetic_doc_ids)
                    )
                )
            )
            .scalars()
            .all()
        )

    ingested_count = 0

    if execute:
        # Delete auto-seeded notes and detach manual user notes
        for note in auto_seeded_notes:
            await db.delete(note)

        doc_title_by_id = {d.id: d.title for d in synthetic_docs}
        for note in manual_notes:
            snapshot = dict(note.frozen_snapshot or {})
            if note.document_id and "document_title" not in snapshot:
                snapshot["document_title"] = doc_title_by_id.get(note.document_id) or ""
            note.frozen_snapshot = snapshot
            note.is_source_detached = True
            note.document_id = None
            note.chunk_id = None
            db.add(note)
        await db.flush()

        # Delete incident graph edges & graph nodes
        if edge_ids_to_delete:
            await db.execute(
                delete(GraphEdgeModel).where(GraphEdgeModel.id.in_(edge_ids_to_delete))
            )
        if node_ids_to_delete:
            await db.execute(
                delete(GraphNodeModel).where(GraphNodeModel.id.in_(node_ids_to_delete))
            )

        # Clean up synthetic document relations and delete synthetic DocumentModel rows
        if synthetic_doc_ids:
            await db.execute(
                update(ResearchSessionModel)
                .where(ResearchSessionModel.active_document_id.in_(synthetic_doc_ids))
                .values(active_document_id=None)
            )
            await db.execute(
                update(ReferenceItemModel)
                .where(ReferenceItemModel.resolved_document_id.in_(synthetic_doc_ids))
                .values(resolved_document_id=None)
            )
            await db.execute(
                delete(ReferenceItemModel).where(
                    ReferenceItemModel.document_id.in_(synthetic_doc_ids)
                )
            )
            await db.execute(
                delete(DocumentSummaryModel).where(
                    DocumentSummaryModel.document_id.in_(synthetic_doc_ids)
                )
            )
            await db.execute(
                delete(DocumentChunkModel).where(
                    DocumentChunkModel.document_id.in_(synthetic_doc_ids)
                )
            )
            await db.execute(
                delete(SessionDocumentModel).where(
                    SessionDocumentModel.document_id.in_(synthetic_doc_ids)
                )
            )
            await db.execute(delete(DocumentModel).where(DocumentModel.id.in_(synthetic_doc_ids)))

        await db.flush()

        # Optionally ingest real PDFs from data/papers/*.pdf not yet in the user's library
        if ingest_data_papers:
            ingested_count = await _ingest_real_data_papers(db, user_id, blobs_dir)

        await db.commit()
        await get_graph_cache_service().invalidate_user_graph(user_id)
    elif ingest_data_papers:
        ingested_count = await _count_un_ingested_data_papers(db, user_id, valid_remaining_doc_ids)

    return {
        "purged_documents": len(synthetic_doc_ids),
        "synthetic_documents_deleted": len(synthetic_doc_ids),
        "auto_seeded_notes_deleted": len(auto_seeded_notes),
        "purged_auto_seeded_notes": len(auto_seeded_notes),
        "manual_notes_detached": len(manual_notes),
        "detached_manual_notes": len(manual_notes),
        "graph_nodes_deleted": len(node_ids_to_delete),
        "purged_graph_nodes": len(node_ids_to_delete),
        "orphan_paper_nodes_deleted": orphan_paper_nodes_count,
        "purged_orphan_paper_nodes": orphan_paper_nodes_count,
        "graph_edges_deleted": len(edge_ids_to_delete),
        "purged_graph_edges": len(edge_ids_to_delete),
        "session_documents_deleted": len(session_docs_to_delete),
        "ingested_data_papers": ingested_count,
        "data_papers_ingested": ingested_count,
    }


async def _count_un_ingested_data_papers(
    db: AsyncSession,
    user_id: UUID,
    valid_doc_ids: set[UUID],
) -> int:
    papers_dir = REPO_ROOT / "data" / "papers"
    if not papers_dir.exists():
        return 0

    remaining_docs = list(
        (
            await db.execute(
                select(DocumentModel).where(
                    DocumentModel.user_id == user_id,
                    DocumentModel.id.in_(valid_doc_ids) if valid_doc_ids else False,
                )
            )
        )
        .scalars()
        .all()
    )
    existing_hashes = {d.content_hash for d in remaining_docs}
    existing_titles = {(d.title or "").strip().lower() for d in remaining_docs}

    count = 0
    for pdf_path in sorted(papers_dir.glob("*.pdf")):
        pdf_bytes = pdf_path.read_bytes()
        try:
            validate_scholarly_pdf_quality(pdf_bytes)
        except Exception:
            continue
        chash = hashlib.sha256(pdf_bytes).hexdigest()
        if chash in existing_hashes or pdf_path.stem.strip().lower() in existing_titles:
            continue
        count += 1
    return count


async def _ingest_real_data_papers(
    db: AsyncSession,
    user_id: UUID,
    blobs_dir: Path,
) -> int:
    """Ingest genuine multi-page PDFs from data/papers/*.pdf not yet in the user's library."""
    papers_dir = REPO_ROOT / "data" / "papers"
    if not papers_dir.exists():
        return 0

    blobs_dir.mkdir(parents=True, exist_ok=True)
    remaining_docs = list(
        (
            await db.execute(
                select(DocumentModel).where(
                    DocumentModel.user_id == user_id,
                    DocumentModel.is_persistent.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    existing_hashes = {d.content_hash for d in remaining_docs}
    existing_titles = {(d.title or "").strip().lower() for d in remaining_docs}

    user_folders = list(
        (await db.execute(select(FolderModel).where(FolderModel.user_id == user_id)))
        .scalars()
        .all()
    )
    folder_by_name = {f.name: f.id for f in user_folders}

    extractor = PyMuPDFChunkExtractor()
    ingested = 0

    for pdf_path in sorted(papers_dir.glob("*.pdf")):
        pdf_bytes = pdf_path.read_bytes()
        try:
            page_count, _ = validate_scholarly_pdf_quality(pdf_bytes)
        except Exception:
            continue

        chash, spath, fsize = _ensure_cas_blob(pdf_bytes, blobs_dir)
        stem_title = pdf_path.stem.strip()
        if chash in existing_hashes or stem_title.lower() in existing_titles:
            continue

        blob = (
            await db.execute(
                select(DocumentStorageBlobModel).where(
                    DocumentStorageBlobModel.content_hash == chash
                )
            )
        ).scalar_one_or_none()
        if blob is None:
            blob = DocumentStorageBlobModel(
                id=uuid4(),
                content_hash=chash,
                storage_path=spath,
                file_size_bytes=fsize,
                ref_count=1,
                status="ready",
            )
            db.add(blob)
            await db.flush()
        else:
            blob.ref_count += 1

        try:
            meta = await MetadataExtractionService.extract_sync_tiers(
                [pdf_bytes], filename=pdf_path.name
            )
        except Exception:
            meta = None

        doc_title = meta.title if (meta and meta.title) else stem_title
        doc_authors = meta.authors if (meta and meta.authors) else None
        doc_year = meta.publication_year if meta else None
        doc_doi = meta.doi if meta else None
        domain_name = classify_paper_domain(doc_title)
        target_folder_id = folder_by_name.get(domain_name)

        doc_id = uuid4()
        extracted_chunks = extractor.extract_chunks(pdf_bytes, doc_id, 512, 50)
        new_doc = DocumentModel(
            id=doc_id,
            user_id=user_id,
            blob_id=blob.id,
            folder_id=target_folder_id,
            filename=pdf_path.name,
            title=doc_title,
            authors=doc_authors,
            publication_year=doc_year,
            doi=doc_doi,
            content_hash=chash,
            file_size_bytes=fsize,
            page_count=page_count,
            chunk_count=len(extracted_chunks),
            status="completed",
            stage="completed",
            progress=100,
            is_persistent=True,
            access_status="open_access_pdf",
        )
        db.add(new_doc)
        await db.flush()

        for ec in extracted_chunks:
            db.add(
                DocumentChunkModel(
                    id=ec.id,
                    user_id=user_id,
                    document_id=doc_id,
                    chunk_index=ec.chunk_index,
                    page_number=ec.page_number,
                    content=ec.content,
                    bounding_boxes=ec.bounding_boxes_raw,
                    token_count=ec.token_count,
                )
            )
        await db.flush()

        # Ensure a canonical Paper node exists in graph_nodes for this genuine document
        existing_node = (
            (
                await db.execute(
                    select(GraphNodeModel).where(
                        GraphNodeModel.user_id == user_id,
                        GraphNodeModel.node_type == "Paper",
                        or_(
                            GraphNodeModel.document_id == doc_id,
                            GraphNodeModel.canonical_name == doc_title.lower(),
                        ),
                    )
                )
            )
            .scalars()
            .first()
        )
        if existing_node is None:
            db.add(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=user_id,
                    document_id=doc_id,
                    node_type="Paper",
                    canonical_name=doc_title.lower()[:255],
                    display_name=doc_title[:255],
                    metadata_json={
                        "group": "paper",
                        "year": doc_year,
                        "authors": doc_authors or [],
                        "folder_id": str(target_folder_id) if target_folder_id else None,
                        "folder_name": domain_name,
                    },
                )
            )
            await db.flush()

        existing_hashes.add(chash)
        existing_titles.add(doc_title.lower())
        ingested += 1

    return ingested


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Purge synthetic 1-page boilerplate library rows and orphan Paper graph nodes."
    )
    parser.add_argument(
        "--email",
        default=None,
        help="Optional target user email (if omitted, cleans up all users in the database).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview synthetic cleanup counts without modifying the database.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute the cleanup transaction in the database.",
    )
    parser.add_argument(
        "--ingest-data-papers",
        action="store_true",
        help="Ingest genuine multi-page PDFs from data/papers/*.pdf missing from the library.",
    )
    args = parser.parse_args()
    should_execute = bool(args.execute and not args.dry_run)

    async with AsyncSessionLocal() as session:
        if args.email:
            users = list(
                (await session.execute(select(UserModel).where(UserModel.email == args.email)))
                .scalars()
                .all()
            )
        else:
            users = list((await session.execute(select(UserModel))).scalars().all())

        for user in users:
            report = await cleanup_synthetic_library_for_user(
                session,
                user.id,
                execute=should_execute,
                ingest_data_papers=args.ingest_data_papers,
            )
            print(
                {
                    "mode": "execute" if should_execute else "dry_run",
                    "user_email": user.email,
                    "user_id": str(user.id),
                    **report,
                }
            )


if __name__ == "__main__":
    asyncio.run(main())
