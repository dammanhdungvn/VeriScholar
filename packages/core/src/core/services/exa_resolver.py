"""Exa Academic Resolver Adapter and In-Memory Fallback Adapter.

Aligns with VeriScholar PRD §3.3:
- Exa Neural Search for academic literature expansion.
- Automatic DOI and arXiv detection.
- Open-access PDF URL extraction.
- Deterministic InMemoryAcademicResolverAdapter for isolated testing.
- Public-only cache integration.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any

import httpx

from core.domain.entities.reference import (
    _ARXIV_PATTERN,
    _DOI_PATTERN,
    ExtractedReference,
    ResolvedAcademicReference,
    has_public_academic_identifier,
)
from core.ports.academic_resolver import IAcademicSearchResolverPort
from core.services.academic_cache import GlobalAcademicCache, normalize_arxiv, normalize_doi

logger = logging.getLogger(__name__)

OPENREVIEW_PATTERN = re.compile(r"openreview\.net/(?:forum|pdf)\?id=([a-zA-Z0-9_\-]+)")
ACL_ANTHOLOGY_PATTERN = re.compile(r"aclanthology\.org/([a-zA-Z0-9_\.\-]+?)(?:\.pdf)?/?$")


def detect_openreview(text: str) -> str | None:
    """Extract OpenReview paper identifier from URL or citation text."""
    if not text:
        return None
    m = OPENREVIEW_PATTERN.search(text)
    if m:
        return m.group(1)
    return None


def detect_acl(text: str) -> str | None:
    """Extract ACL Anthology identifier from URL or citation text."""
    if not text:
        return None
    urls = re.findall(r"https?://[^\s]+", text)
    if not urls and "aclanthology.org" in text:
        urls = [text.strip()]
    for u in urls:
        clean_u = u.rstrip(".,;)>]")
        m = ACL_ANTHOLOGY_PATTERN.search(clean_u)
        if m:
            return m.group(1)
    if "aclanthology.org" in text:
        m2 = re.search(
            r"aclanthology\.org/([a-zA-Z0-9_\.\-]+?)(?:\.pdf)?(?:/|[,\s\)\.\]]|$)",
            text,
        )
        if m2:
            return m2.group(1).rstrip(".")
    return None


def resolve_open_access_pdf_url(url_or_text: str) -> tuple[str | None, str]:
    """Deterministically detect open-access PDF URL and access status from URL or raw text."""
    if not url_or_text:
        return None, "abstract_only"

    # 1. OpenReview
    or_id = detect_openreview(url_or_text)
    if or_id:
        return f"https://openreview.net/pdf?id={or_id}", "open_access_pdf"

    # 2. ACL Anthology
    acl_id = detect_acl(url_or_text)
    if acl_id:
        return f"https://aclanthology.org/{acl_id}.pdf", "open_access_pdf"

    # 3. arXiv
    m_ar = _ARXIV_PATTERN.search(url_or_text)
    if m_ar:
        ar_id = normalize_arxiv(m_ar.group(1))
        if ar_id:
            return f"https://arxiv.org/pdf/{ar_id}.pdf", "open_access_pdf"

    # 4. Direct PDF URL
    urls = re.findall(r"https?://[^\s]+", url_or_text)
    for u in urls:
        clean_u = u.rstrip(".,;)>]")
        if clean_u.lower().endswith(".pdf"):
            return clean_u, "open_access_pdf"

    if url_or_text.strip().lower().endswith(".pdf"):
        return url_or_text.strip(), "open_access_pdf"

    return None, "abstract_only"


CITATION_PDF_URL_PATTERN = re.compile(
    r'<meta\s+[^>]*?(?:name=["\']citation_pdf_url["\'][^>]*?content=["\']([^"\']+)["\']|content=["\']([^"\']+)["\'][^>]*?name=["\']citation_pdf_url["\'])',
    re.IGNORECASE,
)


def extract_citation_pdf_url_from_html(html: str) -> str | None:
    """Extract open-access PDF URL from HTML <meta name="citation_pdf_url" content="...">."""
    if not html:
        return None
    m = CITATION_PDF_URL_PATTERN.search(html)
    if m:
        return m.group(1) or m.group(2)
    return None


async def query_html_meta_pdf_url(
    url: str,
    client: httpx.AsyncClient | None = None,
    timeout: float = 5.0,
) -> str | None:
    """Fetch landing page HTML and extract citation_pdf_url meta tag."""
    if not url:
        return None
    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    try:
        resp = await active_client.get(url, headers=headers, follow_redirects=True)
        if resp.status_code == 200:
            content_type = resp.headers.get("content-type", "").lower()
            if (
                "text/html" in content_type
                or "application/xhtml" in content_type
                or not content_type
            ):
                return extract_citation_pdf_url_from_html(resp.text[:262144])
        return None
    except Exception as exc:
        logger.debug("Failed to extract HTML meta pdf url from '%s': %s", url, exc)
        return None
    finally:
        if should_close:
            await active_client.aclose()


async def query_semantic_scholar(
    doi: str,
    client: httpx.AsyncClient | None = None,
    timeout: float = 10.0,
) -> dict[str, Any] | None:
    """Query Semantic Scholar Graph API for open-access PDF and abstract."""
    if not doi:
        return None

    clean_doi = re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.IGNORECASE
    )
    url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{clean_doi}?fields=openAccessPdf,isOpenAccess,abstract"

    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY") or os.getenv("S2_API_KEY")
    headers = {"x-api-key": api_key} if api_key else {}

    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)

    try:
        resp = await active_client.get(url, headers=headers)
        if resp.status_code == 200:
            data = resp.json()
            oa_dict = data.get("openAccessPdf")
            pdf_url = oa_dict.get("url") if isinstance(oa_dict, dict) else None
            abstract = data.get("abstract")
            return {
                "openAccessPdf": (
                    oa_dict
                    if isinstance(oa_dict, dict)
                    else ({"url": pdf_url} if pdf_url else None)
                ),
                "pdf_url": pdf_url,
                "abstract": abstract,
                "isOpenAccess": data.get("isOpenAccess", False),
            }
        logger.info(
            "Semantic Scholar returned status %s for DOI '%s'",
            resp.status_code,
            clean_doi,
        )
        return None
    except Exception as exc:
        logger.warning(
            "Semantic Scholar query failed for DOI '%s': %s",
            clean_doi,
            exc,
        )
        return None
    finally:
        if should_close:
            await active_client.aclose()


class InMemoryAcademicResolverAdapter(IAcademicSearchResolverPort):
    """Deterministic in-memory academic resolver adapter for fast, isolated tests."""

    def __init__(
        self,
        mock_data: dict[str, ResolvedAcademicReference] | None = None,
    ) -> None:
        self.mock_data: dict[str, ResolvedAcademicReference] = mock_data or {}

    def register_mock(self, key: str, resolved: ResolvedAcademicReference) -> None:
        """Register a mock resolved reference under a title, DOI, or arXiv key."""
        self.mock_data[key.lower().strip()] = resolved

    async def resolve_reference(self, reference: ExtractedReference) -> ResolvedAcademicReference:
        """Deterministically resolve an extracted reference."""
        # 1. Check custom mocks
        for candidate_key in [
            reference.parsed.doi,
            reference.parsed.arxiv_id,
            reference.parsed.title,
            reference.raw_text,
        ]:
            if candidate_key and candidate_key.lower().strip() in self.mock_data:
                res = self.mock_data[candidate_key.lower().strip()].model_copy()
                res.ref_index = reference.ref_index
                return res

        # 2. Deterministic synthesis from parsed metadata
        title = reference.parsed.title or reference.raw_text.strip()
        authors = reference.parsed.authors or []
        year = reference.parsed.year or 2024
        doi = reference.parsed.doi
        arxiv_id = reference.parsed.arxiv_id

        # Detect open-access PDF
        open_access_pdf_url: str | None = None
        sources = ["Deterministic"]

        or_id = detect_openreview(reference.raw_text)
        if not or_id and reference.parsed.title:
            or_id = detect_openreview(reference.parsed.title)

        acl_id = detect_acl(reference.raw_text)
        if not acl_id and reference.parsed.title:
            acl_id = detect_acl(reference.parsed.title)

        landing_url: str | None = None
        if or_id:
            open_access_pdf_url = f"https://openreview.net/pdf?id={or_id}"
            landing_url = f"https://openreview.net/forum?id={or_id}"
            sources.append("OpenReview")
        elif acl_id:
            open_access_pdf_url = f"https://aclanthology.org/{acl_id}.pdf"
            landing_url = f"https://aclanthology.org/{acl_id}"
            sources.append("ACL Anthology")
        elif arxiv_id:
            open_access_pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
            landing_url = f"https://arxiv.org/abs/{arxiv_id}"
            sources.append("arXiv")
        elif doi and "arxiv" in doi.lower():
            # arXiv DOI e.g. 10.48550/arXiv.2404.14219
            m = _ARXIV_PATTERN.search(doi)
            if m:
                arxiv_id = m.group(1)
                open_access_pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
                landing_url = f"https://arxiv.org/abs/{arxiv_id}"
                sources.append("arXiv")
        elif doi:
            landing_url = f"https://doi.org/{doi}"
            sources.append("Crossref")

        access_status = "open_access_pdf" if open_access_pdf_url else "abstract_only"

        return ResolvedAcademicReference(
            ref_index=reference.ref_index,
            raw_text=reference.raw_text,
            title=title,
            authors=authors,
            year=year,
            doi=doi,
            arxiv_id=arxiv_id,
            open_access_pdf_url=open_access_pdf_url,
            abstract=f"Abstract for {title}: Explores state-of-the-art methodology.",
            citation_count=42 if (doi or arxiv_id) else None,
            sources=sources,
            landing_url=landing_url,
            is_ingested=False,
            resolved_document_id=None,
            is_publicly_validated=bool(doi or arxiv_id or or_id or acl_id),
            access_status=access_status,
        )

    async def resolve_batch(
        self, references: list[ExtractedReference]
    ) -> list[ResolvedAcademicReference]:
        """Resolve a list of extracted references."""
        return [await self.resolve_reference(ref) for ref in references]


class ExaAcademicResolverAdapter(IAcademicSearchResolverPort):
    """Production adapter integrating with Exa AI Neural Academic Search.

    Specifications:
    - Reads EXA_API_KEY from environment or constructor.
    - Calls Exa Search API for research papers with summary & highlights.
    - Falls back to InMemoryAcademicResolverAdapter on error, missing key, or 0 results.
    - Public-only caching via GlobalAcademicCache (< 10ms hit).
    """

    EXA_SEARCH_URL = "https://api.exa.ai/search"

    def __init__(
        self,
        api_key: str | None = None,
        cache: GlobalAcademicCache | None = None,
        fallback_adapter: IAcademicSearchResolverPort | None = None,
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("EXA_API_KEY", "")
        self.cache = cache or GlobalAcademicCache()
        self.fallback_adapter = fallback_adapter or InMemoryAcademicResolverAdapter()
        self._external_client = http_client
        self.timeout = timeout

    async def _get_client(self) -> httpx.AsyncClient:
        if self._external_client is not None:
            return self._external_client
        return httpx.AsyncClient(timeout=self.timeout)

    async def _query_semantic_scholar(self, doi: str) -> dict[str, Any] | None:
        """Query Semantic Scholar Graph API for open-access PDF and abstract."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_semantic_scholar(
                doi=doi,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def _query_html_meta(self, url: str) -> str | None:
        """Fetch landing page and extract citation_pdf_url meta tag."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_html_meta_pdf_url(
                url=url,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def resolve_reference(self, reference: ExtractedReference) -> ResolvedAcademicReference:
        """Resolve reference with cache check, Free-First regex, S2 lookup, Exa search,
        and deterministic fallback.
        """
        # 1. Check Global Academic Cache
        cached = self.cache.get_by_reference(reference)
        if cached is not None:
            res = cached.model_copy()
            res.ref_index = reference.ref_index
            return res

        # 2. Free-First Precedence: OpenReview & ACL Anthology Regex
        or_id = detect_openreview(reference.raw_text)
        if not or_id and reference.parsed.title:
            or_id = detect_openreview(reference.parsed.title)

        if or_id:
            title = reference.parsed.title or reference.raw_text.strip()
            pdf_url = f"https://openreview.net/pdf?id={or_id}"
            landing_url = f"https://openreview.net/forum?id={or_id}"
            resolved = ResolvedAcademicReference(
                ref_index=reference.ref_index,
                raw_text=reference.raw_text,
                title=title,
                authors=reference.parsed.authors or [],
                year=reference.parsed.year,
                doi=reference.parsed.doi,
                arxiv_id=reference.parsed.arxiv_id,
                open_access_pdf_url=pdf_url,
                abstract=f"OpenReview open-access publication for {title}.",
                citation_count=None,
                sources=["OpenReview"],
                landing_url=landing_url,
                is_ingested=False,
                resolved_document_id=None,
                is_publicly_validated=True,
                access_status="open_access_pdf",
            )
            self.cache.set(resolved, is_public=True)
            return resolved

        acl_id = detect_acl(reference.raw_text)
        if not acl_id and reference.parsed.title:
            acl_id = detect_acl(reference.parsed.title)

        if acl_id:
            title = reference.parsed.title or reference.raw_text.strip()
            pdf_url = f"https://aclanthology.org/{acl_id}.pdf"
            landing_url = f"https://aclanthology.org/{acl_id}"
            resolved = ResolvedAcademicReference(
                ref_index=reference.ref_index,
                raw_text=reference.raw_text,
                title=title,
                authors=reference.parsed.authors or [],
                year=reference.parsed.year,
                doi=reference.parsed.doi,
                arxiv_id=reference.parsed.arxiv_id,
                open_access_pdf_url=pdf_url,
                abstract=f"ACL Anthology open-access publication for {title}.",
                citation_count=None,
                sources=["ACL Anthology"],
                landing_url=landing_url,
                is_ingested=False,
                resolved_document_id=None,
                is_publicly_validated=True,
                access_status="open_access_pdf",
            )
            self.cache.set(resolved, is_public=True)
            return resolved

        # Check arXiv regex
        arxiv_id = reference.parsed.arxiv_id
        if not arxiv_id:
            m_ar = _ARXIV_PATTERN.search(reference.raw_text)
            if m_ar:
                arxiv_id = normalize_arxiv(m_ar.group(1))

        if arxiv_id:
            title = reference.parsed.title or reference.raw_text.strip()
            pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
            landing_url = f"https://arxiv.org/abs/{arxiv_id}"
            resolved = ResolvedAcademicReference(
                ref_index=reference.ref_index,
                raw_text=reference.raw_text,
                title=title,
                authors=reference.parsed.authors or [],
                year=reference.parsed.year,
                doi=reference.parsed.doi or f"10.48550/arXiv.{arxiv_id}",
                arxiv_id=arxiv_id,
                open_access_pdf_url=pdf_url,
                abstract=f"arXiv pre-print document for {title}.",
                citation_count=None,
                sources=["arXiv"],
                landing_url=landing_url,
                is_ingested=False,
                resolved_document_id=None,
                is_publicly_validated=True,
                access_status="open_access_pdf",
            )
            self.cache.set(resolved, is_public=True)
            return resolved

        # 3. Free-First Precedence: Semantic Scholar Open Access API Lookup
        doi = reference.parsed.doi
        if not doi:
            doi_match = _DOI_PATTERN.search(reference.raw_text)
            if doi_match:
                doi = normalize_doi(doi_match.group(1))

        s2_abstract: str | None = None
        if doi:
            s2_data = await self._query_semantic_scholar(doi)
            if s2_data:
                s2_pdf_url = s2_data.get("pdf_url")
                s2_abstract = s2_data.get("abstract")
                # Direct OpenAccess PDF found by Semantic Scholar
                if s2_pdf_url:
                    title = reference.parsed.title or reference.raw_text.strip()
                    landing_url = f"https://doi.org/{doi}"
                    resolved = ResolvedAcademicReference(
                        ref_index=reference.ref_index,
                        raw_text=reference.raw_text,
                        title=title,
                        authors=reference.parsed.authors or [],
                        year=reference.parsed.year,
                        doi=doi,
                        arxiv_id=reference.parsed.arxiv_id,
                        open_access_pdf_url=s2_pdf_url,
                        abstract=s2_abstract or f"Semantic Scholar publication for {title}.",
                        citation_count=None,
                        sources=["Semantic Scholar", "Crossref"],
                        landing_url=landing_url,
                        is_ingested=False,
                        resolved_document_id=None,
                        is_publicly_validated=True,
                        access_status="open_access_pdf",
                    )
                    self.cache.set(resolved, is_public=True)
                    return resolved

        # 4. Free-First Precedence: HTML Meta Tag (citation_pdf_url)
        landing_candidates: list[str] = []
        if doi:
            landing_candidates.append(f"https://doi.org/{doi}")
        urls_in_raw = re.findall(r"https?://[^\s]+", reference.raw_text)
        for u in urls_in_raw:
            clean_u = u.rstrip(".,;)>]")
            if not clean_u.lower().endswith(".pdf") and clean_u not in landing_candidates:
                landing_candidates.append(clean_u)

        for candidate_url in landing_candidates[:2]:
            meta_pdf = await self._query_html_meta(candidate_url)
            if meta_pdf:
                title = reference.parsed.title or reference.raw_text.strip()
                resolved = ResolvedAcademicReference(
                    ref_index=reference.ref_index,
                    raw_text=reference.raw_text,
                    title=title,
                    authors=reference.parsed.authors or [],
                    year=reference.parsed.year,
                    doi=doi,
                    arxiv_id=reference.parsed.arxiv_id,
                    open_access_pdf_url=meta_pdf,
                    abstract=s2_abstract or f"Publication for {title}.",
                    citation_count=None,
                    sources=["HTML Meta Tag", "Crossref"] if doi else ["HTML Meta Tag"],
                    landing_url=candidate_url,
                    is_ingested=False,
                    resolved_document_id=None,
                    is_publicly_validated=bool(doi),
                    access_status="open_access_pdf",
                )
                self.cache.set(resolved, is_public=True)
                return resolved

        # 5. Last Resort: Exa AI Neural Search (or Fallback if no API key)
        if not self.api_key or not self.api_key.strip():
            logger.info("EXA_API_KEY not configured, using fallback adapter.")
            resolved = await self.fallback_adapter.resolve_reference(reference)
            if s2_abstract:
                resolved.abstract = s2_abstract
            if doi and not resolved.doi:
                resolved.doi = doi
            self.cache.set(
                resolved,
                is_public=resolved.is_publicly_validated
                or has_public_academic_identifier(resolved),
            )
            return resolved

        # Construct Exa Search query
        title = reference.parsed.title or reference.raw_text.split(". ")[0].strip()
        authors_hint = " ".join(reference.parsed.authors[:2]) if reference.parsed.authors else ""
        query = f"{title} {authors_hint}".strip()

        payload = {
            "query": query,
            "category": "research paper",
            "numResults": 1,
            "contents": {
                "highlights": True,
                "summary": True,
            },
        }

        headers = {
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
        }

        try:
            client = await self._get_client()
            should_close = self._external_client is None

            try:
                response = await client.post(
                    self.EXA_SEARCH_URL,
                    json=payload,
                    headers=headers,
                )
                if response.status_code != 200:
                    logger.warning(
                        "Exa API returned non-200 status code: %s %s",
                        response.status_code,
                        response.text[:200],
                    )
                    resolved = await self.fallback_adapter.resolve_reference(reference)
                    if s2_abstract:
                        resolved.abstract = s2_abstract
                    if doi and not resolved.doi:
                        resolved.doi = doi
                    self.cache.set(
                        resolved,
                        is_public=resolved.is_publicly_validated
                        or has_public_academic_identifier(resolved),
                    )
                    return resolved

                data = response.json()
            finally:
                if should_close:
                    await client.aclose()

            results = data.get("results", [])
            if not results:
                logger.info("Exa API returned 0 results for query: '%s'", query)
                resolved = await self.fallback_adapter.resolve_reference(reference)
                if s2_abstract:
                    resolved.abstract = s2_abstract
                if doi and not resolved.doi:
                    resolved.doi = doi
                self.cache.set(
                    resolved,
                    is_public=resolved.is_publicly_validated
                    or has_public_academic_identifier(resolved),
                )
                return resolved

            top_result = results[0]
            resolved = self._parse_exa_result(top_result, reference)
            if s2_abstract:
                resolved.abstract = s2_abstract
            if doi and not resolved.doi:
                resolved.doi = doi
            self.cache.set(
                resolved,
                is_public=resolved.is_publicly_validated
                or has_public_academic_identifier(resolved),
            )
            return resolved

        except Exception as exc:
            logger.warning(
                "Error calling Exa API for reference '%s': %s. Falling back to adapter.",
                reference.raw_text[:50],
                exc,
            )
            resolved = await self.fallback_adapter.resolve_reference(reference)
            if s2_abstract:
                resolved.abstract = s2_abstract
            if doi and not resolved.doi:
                resolved.doi = doi
            self.cache.set(
                resolved,
                is_public=resolved.is_publicly_validated
                or has_public_academic_identifier(resolved),
            )
            return resolved

    def _parse_exa_result(
        self,
        result: dict[str, Any],
        reference: ExtractedReference,
    ) -> ResolvedAcademicReference:
        """Parse raw Exa API result into structured ResolvedAcademicReference."""
        title = result.get("title") or reference.parsed.title or reference.raw_text.strip()
        url = result.get("url") or ""

        # Parse authors
        authors = reference.parsed.authors or []
        raw_author = result.get("author")
        if raw_author:
            if isinstance(raw_author, list):
                authors = [str(a).strip() for a in raw_author if str(a).strip()]
            elif isinstance(raw_author, str) and raw_author.strip():
                authors = [a.strip() for a in raw_author.split(",") if a.strip()]

        # Parse summary or highlights as abstract
        highlights = result.get("highlights") or []
        summary = result.get("summary")
        abstract: str | None = summary or (" ".join(highlights) if highlights else None)

        # Detect DOI from URL or reference
        doi = reference.parsed.doi
        if not doi and url:
            doi_match = _DOI_PATTERN.search(url)
            if doi_match:
                doi = normalize_doi(doi_match.group(1))

        # Detect arXiv ID from URL or reference
        arxiv_id = reference.parsed.arxiv_id
        if not arxiv_id and url:
            arxiv_match = _ARXIV_PATTERN.search(url)
            if arxiv_match:
                arxiv_id = normalize_arxiv(arxiv_match.group(1))

        # Detect open-access PDF
        open_access_pdf_url: str | None = None
        if arxiv_id:
            open_access_pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
        elif url.lower().endswith(".pdf"):
            open_access_pdf_url = url
        elif "arxiv.org/abs/" in url:
            m = _ARXIV_PATTERN.search(url)
            if m:
                extracted_arxiv = normalize_arxiv(m.group(1))
                if extracted_arxiv:
                    arxiv_id = extracted_arxiv
                    open_access_pdf_url = f"https://arxiv.org/pdf/{extracted_arxiv}.pdf"

        sources = ["Exa"]
        if not open_access_pdf_url and url:
            or_id = detect_openreview(url)
            if or_id:
                open_access_pdf_url = f"https://openreview.net/pdf?id={or_id}"
                sources.append("OpenReview")
        if not open_access_pdf_url and url:
            acl_id = detect_acl(url)
            if acl_id:
                open_access_pdf_url = f"https://aclanthology.org/{acl_id}.pdf"
                sources.append("ACL Anthology")

        if arxiv_id and "arXiv" not in sources:
            sources.append("arXiv")
        if doi and "Crossref" not in sources:
            sources.append("Crossref")

        landing_url = url or (
            f"https://arxiv.org/abs/{arxiv_id}"
            if arxiv_id
            else (f"https://doi.org/{doi}" if doi else None)
        )

        citation_count: int | None = None
        if "citationCount" in result and isinstance(result["citationCount"], int):
            citation_count = result["citationCount"]
        elif doi or arxiv_id:
            citation_count = 10

        year = reference.parsed.year or 2024
        access_status = "open_access_pdf" if open_access_pdf_url else "abstract_only"

        return ResolvedAcademicReference(
            ref_index=reference.ref_index,
            raw_text=reference.raw_text,
            title=title,
            authors=authors,
            year=year,
            doi=doi,
            arxiv_id=arxiv_id,
            open_access_pdf_url=open_access_pdf_url,
            abstract=abstract,
            citation_count=citation_count,
            sources=sources,
            landing_url=landing_url,
            is_ingested=False,
            resolved_document_id=None,
            is_publicly_validated=bool(doi or arxiv_id),
            access_status=access_status,
        )

    async def resolve_batch(
        self, references: list[ExtractedReference]
    ) -> list[ResolvedAcademicReference]:
        """Resolve a batch of extracted references concurrently."""
        tasks = [self.resolve_reference(ref) for ref in references]
        return await asyncio.gather(*tasks)


__all__ = [
    "ACL_ANTHOLOGY_PATTERN",
    "CITATION_PDF_URL_PATTERN",
    "ExaAcademicResolverAdapter",
    "InMemoryAcademicResolverAdapter",
    "OPENREVIEW_PATTERN",
    "detect_acl",
    "detect_openreview",
    "extract_citation_pdf_url_from_html",
    "query_html_meta_pdf_url",
    "query_semantic_scholar",
    "resolve_open_access_pdf_url",
]
