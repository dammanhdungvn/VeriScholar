# ruff: noqa: E501
"""Academic Paper Metadata & Technical Delta Backfill Script.

Scans all DocumentModel records in the database where:
- authors is None or empty
- publication_year is None
- parsed_metadata.technical_delta is missing or incomplete

Populates missing authors and publication year via:
1. Tier 1 & Tier 2 MetadataExtractionService (CAS blob inspection & DOI/arXiv patterns)
2. Landmark Papers catalog lookup (PAPERS_DATA & LANDMARK_PAPERS)
Precomputes and persists 3-Point Technical Delta (inherited_foundation, breakthrough_delta, unsolved_bottleneck)
via TechnicalDeltaService (fast path / gpt-6-luna / heuristic fallback).

Usage:
    uv run python -m api.scripts.backfill_paper_deltas
    uv run python -m api.scripts.backfill_paper_deltas --dry-run
    uv run python -m api.scripts.backfill_paper_deltas --limit 10 --force-delta
"""

from __future__ import annotations

import argparse
import asyncio
import re
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from api.db.models.document import DocumentModel
from api.db.session import AsyncSessionLocal
from api.deps import get_storage
from api.scripts.seed_large_library import PAPERS_DATA
from api.services.landmark_papers_seeder import LANDMARK_PAPERS
from api.services.metadata_extraction_service import MetadataExtractionService
from api.services.technical_delta_service import TechnicalDeltaService

logger = structlog.get_logger("api.scripts.backfill_paper_deltas")


def normalize_title(title: str | None) -> str:
    """Normalize paper title or filename for fuzzy catalog matching."""
    if not title:
        return ""
    cleaned = title.lower().strip()
    if cleaned.endswith(".pdf"):
        cleaned = cleaned[:-4].strip()
    return re.sub(r"[^a-z0-9]", "", cleaned)


def build_catalog_lookup() -> dict[str, dict[str, Any]]:
    """Build normalized title/filename catalog lookup from authentic landmark datasets."""
    lookup: dict[str, dict[str, Any]] = {}

    for paper in LANDMARK_PAPERS:
        t = paper.get("title")
        if t:
            lookup[normalize_title(t)] = paper
        fn = paper.get("filename")
        if fn:
            lookup[normalize_title(fn)] = paper

    for paper in PAPERS_DATA:
        t = paper.get("title")
        if t:
            lookup[normalize_title(t)] = paper
            lookup[normalize_title(f"{t}.pdf")] = paper

    return lookup


def document_needs_backfill(
    doc: DocumentModel,
    force_delta: bool = False,
) -> tuple[bool, bool]:
    """Check if document requires metadata (authors/year) or technical delta backfill.

    Returns:
        tuple[needs_metadata, needs_delta]
    """
    needs_meta = doc.authors is None or len(doc.authors) == 0 or doc.publication_year is None

    meta = getattr(doc, "parsed_metadata", None)
    cached_delta = meta.get("technical_delta") if isinstance(meta, dict) else None
    needs_delta = (
        force_delta
        or not isinstance(cached_delta, dict)
        or not cached_delta.get("inherited_foundation")
        or not cached_delta.get("breakthrough_delta")
        or not cached_delta.get("unsolved_bottleneck")
    )
    return needs_meta, needs_delta


async def backfill_documents(
    db: AsyncSession,
    *,
    limit: int | None = None,
    force_delta: bool = False,
    dry_run: bool = False,
    user_id: UUID | None = None,
    delta_service: TechnicalDeltaService | None = None,
) -> dict[str, int]:
    """Execute backfill loop across candidate documents in PostgreSQL.

    Args:
        db: Active AsyncSession.
        limit: Optional maximum number of documents to process.
        force_delta: Force regeneration of technical delta even if cached.
        dry_run: Simulate operations without committing to DB.
        user_id: Optional filter for a specific user's library.
        delta_service: Optional injected TechnicalDeltaService.

    Returns:
        Summary dict containing counts of scanned and updated entities.
    """
    storage = get_storage()
    catalog_lookup = build_catalog_lookup()
    service = delta_service or TechnicalDeltaService()

    stmt = select(DocumentModel).order_by(DocumentModel.created_at.desc())
    if user_id is not None:
        stmt = stmt.where(DocumentModel.user_id == user_id)
    if limit is not None:
        stmt = stmt.limit(limit)

    res = await db.execute(stmt)
    documents = list(res.scalars().all())

    stats = {
        "scanned": len(documents),
        "authors_updated": 0,
        "year_updated": 0,
        "delta_computed": 0,
        "skipped": 0,
    }

    logger.info("backfill_starting", candidate_count=len(documents), dry_run=dry_run)

    for doc in documents:
        needs_meta, needs_delta = document_needs_backfill(doc, force_delta=force_delta)

        if not needs_meta and not needs_delta:
            stats["skipped"] += 1
            continue

        updated_authors = False
        updated_year = False

        if needs_meta:
            # 1. Tier 1 & Tier 2: Extract from physical blob or filename
            blob_bytes = b""
            if getattr(doc, "content_hash", None):
                try:
                    blob_bytes = await storage.read_blob(doc.content_hash)
                except Exception as exc:
                    logger.debug("backfill_read_blob_skipped", doc_id=str(doc.id), error=str(exc))

            if blob_bytes or getattr(doc, "filename", None):
                try:
                    extracted = await MetadataExtractionService.extract_paper_metadata(
                        blob_bytes, filename=doc.filename or ""
                    )
                    if (not doc.authors or len(doc.authors) == 0) and extracted.authors:
                        doc.authors = extracted.authors
                        updated_authors = True
                    if doc.publication_year is None and extracted.publication_year:
                        doc.publication_year = extracted.publication_year
                        updated_year = True
                    if not doc.title and extracted.title:
                        doc.title = extracted.title
                    if not doc.doi and extracted.doi:
                        doc.doi = extracted.doi
                except Exception as exc:
                    logger.warning("metadata_extraction_failed", doc_id=str(doc.id), error=str(exc))

            # 2. Authentic Landmark catalog lookup fallback
            if not doc.authors or len(doc.authors) == 0 or doc.publication_year is None:
                norm_title = normalize_title(getattr(doc, "title", None))
                norm_fn = normalize_title(getattr(doc, "filename", None))
                matched = catalog_lookup.get(norm_title) or catalog_lookup.get(norm_fn)

                if matched:
                    if (not doc.authors or len(doc.authors) == 0) and matched.get("authors"):
                        doc.authors = list(matched["authors"])
                        updated_authors = True
                    if doc.publication_year is None and matched.get("publication_year"):
                        doc.publication_year = int(matched["publication_year"])
                        updated_year = True
                    if not doc.doi and matched.get("doi"):
                        doc.doi = str(matched["doi"])

            if updated_authors:
                stats["authors_updated"] += 1
            if updated_year:
                stats["year_updated"] += 1

        # Decouple metadata persistence from delta generation
        if (updated_authors or updated_year) and not dry_run:
            try:
                flag_modified(doc, "authors")
            except Exception:
                pass
            db.add(doc)
            await db.commit()

        if needs_delta:
            if force_delta and isinstance(getattr(doc, "parsed_metadata", None), dict):
                doc.parsed_metadata.pop("technical_delta", None)
            # Precompute and persist technical delta
            if not dry_run:
                # get_technical_delta_for_document commits to db if db is provided
                await service.get_technical_delta_for_document(doc, db=db)
            else:
                await service.get_technical_delta_for_document(doc, db=None)
            stats["delta_computed"] += 1

        logger.info(
            "document_backfilled",
            doc_id=str(doc.id),
            title=getattr(doc, "title", "Untitled"),
            authors_updated=updated_authors,
            year_updated=updated_year,
            delta_computed=needs_delta,
        )

    logger.info("backfill_finished", **stats)
    return stats


async def main() -> None:
    """CLI runner for deterministic paper delta and metadata backfilling."""
    parser = argparse.ArgumentParser(
        description="Backfill missing authors, publication year, and 3-point technical deltas."
    )
    parser.add_argument("--limit", type=int, default=None, help="Maximum documents to process.")
    parser.add_argument(
        "--force-delta", action="store_true", help="Force technical delta recomputation."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Simulate without committing to PostgreSQL."
    )
    args = parser.parse_args()

    async with AsyncSessionLocal() as session:
        stats = await backfill_documents(
            session,
            limit=args.limit,
            force_delta=args.force_delta,
            dry_run=args.dry_run,
        )
        print(f"Backfill Completed: {stats}")


if __name__ == "__main__":
    asyncio.run(main())
