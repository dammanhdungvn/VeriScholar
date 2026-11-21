"""Shared public academic catalog table for caching verified public literature across all users."""

from __future__ import annotations

from api.db.models.base import IdentifiableTimestampedModel
from api.db.models.document import JSONType
from sqlalchemy import Boolean, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column


class AcademicCatalogModel(IdentifiableTimestampedModel):
    """Shared public academic catalog table caching verified public literature across all users.

    Strict Public-Only Cache Isolation Invariant:
    - Only public literature with standard identifier (DOI or arXiv ID) can be stored.
    - Private user drafts and unverified references must NOT enter this table.
    """

    __tablename__ = "academic_catalog_entries"

    doi: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    arxiv_id: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    normalized_title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    authors: Mapped[list[str] | None] = mapped_column(JSONType, nullable=True)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pdf_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    landing_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    citation_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sources: Mapped[list[str] | None] = mapped_column(JSONType, nullable=True)
    access_status: Mapped[str] = mapped_column(
        String(32), default="open_access_pdf", nullable=False
    )
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        Index("idx_academic_catalog_doi", "doi"),
        Index("idx_academic_catalog_arxiv", "arxiv_id"),
        Index("idx_academic_catalog_norm_title", "normalized_title"),
    )


__all__ = ["AcademicCatalogModel"]
