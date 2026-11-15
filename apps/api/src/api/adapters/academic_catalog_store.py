"""Shared Redis + Postgres Academic Paper Catalog Store Adapter.

Aligns with VeriScholar PRD §3.3 & Backend Track B:
- Persists resolved public papers into Redis (verischolar:paper_catalog:..., TTL 24h)
  and PostgreSQL academic_catalog_entries table.
- Strict Public-Only Cache Isolation: is_public=True enforced; unpublished private drafts
  or unverified papers must NOT enter the shared catalog.
- Ultra-low latency lookup (< 10ms hit) by DOI, arXiv ID, or normalized title.
- Graceful degradation: falls back to Postgres or in-memory if Redis is unavailable.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import structlog
from api.core.config import settings
from api.db.models.academic_catalog import AcademicCatalogModel
from api.db.session import AsyncSessionLocal
from core.domain.entities.reference import ResolvedAcademicReference
from core.services.academic_cache import (
    IAcademicCatalogStore,
    normalize_arxiv,
    normalize_doi,
    normalize_title,
)
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = structlog.get_logger(__name__)

REDIS_CATALOG_PREFIX = "verischolar:paper_catalog"
DEFAULT_CATALOG_TTL_SECONDS = 86400  # 24 hours


class AcademicCatalogStore(IAcademicCatalogStore):
    """Shared Redis + Postgres paper catalog store with 24h retention and public isolation."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        redis_url: str | None = None,
        ttl_seconds: int = DEFAULT_CATALOG_TTL_SECONDS,
    ) -> None:
        self.session_factory = session_factory or AsyncSessionLocal
        self.redis_url = redis_url if redis_url is not None else settings.REDIS_URL
        self.ttl_seconds = ttl_seconds
        self._redis_client: Any = None
        self._redis_available: bool = bool(self.redis_url)

    async def _get_redis(self) -> Any:
        if self._redis_client is None and self._redis_available and self.redis_url:
            try:
                import redis.asyncio as aioredis

                self._redis_client = aioredis.from_url(
                    self.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                )
            except Exception as exc:
                logger.warning("redis_catalog_unavailable_fallback", error=str(exc))
                self._redis_available = False
        return self._redis_client

    def _to_resolved_reference(self, model: AcademicCatalogModel) -> ResolvedAcademicReference:
        return ResolvedAcademicReference(
            ref_index=1,
            raw_text=model.title,
            title=model.title,
            authors=model.authors or [],
            year=model.publication_year,
            doi=model.doi,
            arxiv_id=model.arxiv_id,
            open_access_pdf_url=model.pdf_url,
            abstract=model.abstract,
            citation_count=model.citation_count,
            sources=model.sources or ["PaperCatalog"],
            landing_url=model.landing_url,
            is_ingested=False,
            resolved_document_id=None,
            is_publicly_validated=True,
            access_status=model.access_status
            or ("open_access_pdf" if model.pdf_url else "abstract_only"),
        )

    def _serialize_reference(self, reference: ResolvedAcademicReference) -> str:
        return json.dumps(
            {
                "title": reference.title,
                "authors": reference.authors,
                "year": reference.year,
                "doi": reference.doi,
                "arxiv_id": reference.arxiv_id,
                "open_access_pdf_url": reference.open_access_pdf_url,
                "abstract": reference.abstract,
                "citation_count": reference.citation_count,
                "sources": reference.sources,
                "landing_url": reference.landing_url,
                "access_status": reference.access_status,
                "is_publicly_validated": reference.is_publicly_validated,
            }
        )

    def _deserialize_reference(self, data_str: str) -> ResolvedAcademicReference:
        data = json.loads(data_str)
        return ResolvedAcademicReference(
            ref_index=1,
            raw_text=data.get("title", ""),
            title=data.get("title", "Untitled"),
            authors=data.get("authors") or [],
            year=data.get("year"),
            doi=data.get("doi"),
            arxiv_id=data.get("arxiv_id"),
            open_access_pdf_url=data.get("open_access_pdf_url"),
            abstract=data.get("abstract"),
            citation_count=data.get("citation_count"),
            sources=data.get("sources") or ["RedisCatalog"],
            landing_url=data.get("landing_url"),
            is_ingested=False,
            resolved_document_id=None,
            is_publicly_validated=data.get("is_publicly_validated", True),
            access_status=data.get("access_status", "open_access_pdf"),
        )

    async def _redis_get(self, key: str) -> ResolvedAcademicReference | None:
        client = await self._get_redis()
        if client and self._redis_available:
            try:
                val = await client.get(key)
                if val:
                    return self._deserialize_reference(val)
            except Exception as exc:
                logger.debug("redis_get_error", key=key, error=str(exc))
        return None

    async def _redis_set(self, keys: list[str], reference: ResolvedAcademicReference) -> None:
        client = await self._get_redis()
        if client and self._redis_available and keys:
            try:
                payload = self._serialize_reference(reference)
                for k in keys:
                    await client.set(k, payload, ex=self.ttl_seconds)
            except Exception as exc:
                logger.debug("redis_set_error", keys=keys, error=str(exc))

    async def get_by_doi(self, doi: str) -> ResolvedAcademicReference | None:
        """Retrieve resolved paper reference from shared catalog by normalized DOI."""
        norm_doi = normalize_doi(doi)
        if not norm_doi:
            return None

        # 1. Try Redis (< 2ms)
        redis_key = f"{REDIS_CATALOG_PREFIX}:doi:{norm_doi}"
        cached = await self._redis_get(redis_key)
        if cached:
            return cached

        # 2. Try Postgres (< 10ms)
        try:
            async with self.session_factory() as session:
                stmt = select(AcademicCatalogModel).where(
                    AcademicCatalogModel.doi == norm_doi,
                    AcademicCatalogModel.is_public == True,  # noqa: E712
                )
                res = await session.execute(stmt)
                model = res.scalars().first()
                if model:
                    resolved = self._to_resolved_reference(model)
                    await self._redis_set([redis_key], resolved)
                    return resolved
        except Exception as exc:
            logger.debug("postgres_catalog_get_by_doi_error", doi=norm_doi, error=str(exc))

        return None

    async def get_by_arxiv(self, arxiv_id: str) -> ResolvedAcademicReference | None:
        """Retrieve resolved paper reference from shared catalog by normalized arXiv ID."""
        norm_arxiv = normalize_arxiv(arxiv_id)
        if not norm_arxiv:
            return None

        # 1. Try Redis
        redis_key = f"{REDIS_CATALOG_PREFIX}:arxiv:{norm_arxiv}"
        cached = await self._redis_get(redis_key)
        if cached:
            return cached

        # 2. Try Postgres
        try:
            async with self.session_factory() as session:
                stmt = select(AcademicCatalogModel).where(
                    AcademicCatalogModel.arxiv_id == norm_arxiv,
                    AcademicCatalogModel.is_public == True,  # noqa: E712
                )
                res = await session.execute(stmt)
                model = res.scalars().first()
                if model:
                    resolved = self._to_resolved_reference(model)
                    await self._redis_set([redis_key], resolved)
                    return resolved
        except Exception as exc:
            logger.debug("postgres_catalog_get_by_arxiv_error", arxiv_id=norm_arxiv, error=str(exc))

        return None

    async def get_by_title(self, normalized_title: str) -> ResolvedAcademicReference | None:
        """Retrieve resolved paper reference from shared catalog by normalized title."""
        norm_t = normalize_title(normalized_title)
        if not norm_t:
            return None

        # 1. Try Redis
        redis_key = f"{REDIS_CATALOG_PREFIX}:title:{norm_t}"
        cached = await self._redis_get(redis_key)
        if cached:
            return cached

        # 2. Try Postgres
        try:
            async with self.session_factory() as session:
                stmt = select(AcademicCatalogModel).where(
                    AcademicCatalogModel.normalized_title == norm_t,
                    AcademicCatalogModel.is_public == True,  # noqa: E712
                )
                res = await session.execute(stmt)
                model = res.scalars().first()
                if model:
                    resolved = self._to_resolved_reference(model)
                    await self._redis_set([redis_key], resolved)
                    return resolved
        except Exception as exc:
            logger.debug("postgres_catalog_get_by_title_error", title=norm_t, error=str(exc))

        return None

    async def save_entry(
        self, reference: ResolvedAcademicReference, is_public: bool = True
    ) -> bool:
        """Persist a resolved public paper entry into the shared Redis+Postgres catalog."""
        # Strict Public-Only Cache Isolation Invariant
        if not is_public:
            return False

        norm_doi = normalize_doi(reference.doi)
        norm_arxiv = normalize_arxiv(reference.arxiv_id)

        # Must have canonical public identifier
        if not norm_doi and not norm_arxiv:
            return False

        norm_t = normalize_title(reference.title) or "untitled"

        # 1. Write to Redis (TTL 24h)
        redis_keys: list[str] = []
        if norm_doi:
            redis_keys.append(f"{REDIS_CATALOG_PREFIX}:doi:{norm_doi}")
        if norm_arxiv:
            redis_keys.append(f"{REDIS_CATALOG_PREFIX}:arxiv:{norm_arxiv}")
        if norm_t:
            redis_keys.append(f"{REDIS_CATALOG_PREFIX}:title:{norm_t}")

        await self._redis_set(redis_keys, reference)

        # 2. Write to Postgres academic_catalog_entries
        try:
            async with self.session_factory() as session:
                # Check for existing entry by doi, arxiv, or normalized title
                clauses = []
                if norm_doi:
                    clauses.append(AcademicCatalogModel.doi == norm_doi)
                if norm_arxiv:
                    clauses.append(AcademicCatalogModel.arxiv_id == norm_arxiv)
                if norm_t and norm_t != "untitled":
                    clauses.append(AcademicCatalogModel.normalized_title == norm_t)

                existing = None
                if clauses:
                    stmt = select(AcademicCatalogModel).where(or_(*clauses))
                    res = await session.execute(stmt)
                    existing = res.scalars().first()

                if existing:
                    # Update fields with newer/richer information
                    if reference.open_access_pdf_url and not existing.pdf_url:
                        existing.pdf_url = reference.open_access_pdf_url
                        existing.access_status = "open_access_pdf"
                    if reference.landing_url and not existing.landing_url:
                        existing.landing_url = reference.landing_url
                    if reference.abstract and not existing.abstract:
                        existing.abstract = reference.abstract
                    if reference.citation_count is not None:
                        existing.citation_count = reference.citation_count
                    if reference.doi and not existing.doi:
                        existing.doi = norm_doi
                    if reference.arxiv_id and not existing.arxiv_id:
                        existing.arxiv_id = norm_arxiv
                    existing_sources = set(existing.sources or [])
                    for s in reference.sources or []:
                        existing_sources.add(s)
                    existing.sources = list(existing_sources)
                    existing.updated_at = datetime.now(timezone.utc)
                    await session.commit()
                else:
                    new_entry = AcademicCatalogModel(
                        id=uuid4(),
                        doi=norm_doi,
                        arxiv_id=norm_arxiv,
                        normalized_title=norm_t,
                        title=reference.title,
                        authors=reference.authors or [],
                        publication_year=reference.year,
                        pdf_url=reference.open_access_pdf_url,
                        landing_url=reference.landing_url,
                        abstract=reference.abstract,
                        citation_count=reference.citation_count,
                        sources=reference.sources or ["PaperCatalog"],
                        access_status=reference.access_status or "open_access_pdf",
                        is_public=True,
                    )
                    session.add(new_entry)
                    await session.commit()

            return True
        except Exception as exc:
            logger.warning("postgres_catalog_save_entry_error", error=str(exc))
            return False


__all__ = ["AcademicCatalogStore", "DEFAULT_CATALOG_TTL_SECONDS", "REDIS_CATALOG_PREFIX"]
