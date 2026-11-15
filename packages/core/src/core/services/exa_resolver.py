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
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote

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
ACL_DOI_PATTERN = re.compile(
    r"10\.(?:3115|18653)/v1/((?:\d{4}\.[a-zA-Z0-9\-]+(?:\.\d+)?)|(?:[a-zA-Z]\d{2}-\d{4}))",
    re.IGNORECASE,
)


def _canonicalize_acl_id(raw_id: str) -> str:
    """Normalize ACL Anthology ID casing (LYY-NNNN uppercase prefix; YYYY.venue lowercase)."""
    cleaned = raw_id.strip().rstrip(".,;)>]/")
    if re.fullmatch(r"[a-zA-Z]\d{2}-\d{4}", cleaned):
        return cleaned[0].upper() + cleaned[1:]
    if re.fullmatch(r"\d{4}\.[a-zA-Z0-9\-]+(?:\.\d+)?", cleaned):
        return cleaned.lower()
    return cleaned


def detect_openreview(text: str) -> str | None:
    """Extract OpenReview paper identifier from URL or citation text."""
    if not text:
        return None
    m = OPENREVIEW_PATTERN.search(text)
    if m:
        return m.group(1)
    return None


def detect_acl(text: str) -> str | None:
    """Extract ACL Anthology identifier from URL, ACL DOI (10.3115/10.18653), or citation text."""
    if not text:
        return None
    urls = re.findall(r"https?://[^\s]+", text)
    if not urls and "aclanthology.org" in text:
        urls = [text.strip()]
    for u in urls:
        clean_u = u.rstrip(".,;)>]")
        m = ACL_ANTHOLOGY_PATTERN.search(clean_u)
        if m:
            return _canonicalize_acl_id(m.group(1))
    if "aclanthology.org" in text:
        m2 = re.search(
            r"aclanthology\.org/([a-zA-Z0-9_\.\-]+?)(?:\.pdf)?(?:/|[,\s\)\.\]]|$)",
            text,
        )
        if m2:
            return _canonicalize_acl_id(m2.group(1).rstrip("."))
    m_doi = ACL_DOI_PATTERN.search(text)
    if m_doi:
        return _canonicalize_acl_id(m_doi.group(1))
    return None


def resolve_open_access_pdf_url(url_or_text: str) -> tuple[str | None, str]:
    """Deterministically detect open-access PDF URL and access status from URL or raw text."""
    if not url_or_text:
        return None, "no_public_pdf"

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

    # 4. NeurIPS (proceedings.neurips.cc)
    if "proceedings.neurips.cc" in url_or_text:
        m_neurips = re.search(r"https?://proceedings\.neurips\.cc/[^\s\"'>]+", url_or_text)
        if m_neurips:
            raw_n_url = m_neurips.group(0).rstrip(".,;)>]")
            if "-Abstract.html" in raw_n_url:
                pdf_n = raw_n_url.replace("/hash/", "/file/").replace(
                    "-Abstract.html", "-Paper.pdf"
                )
                return pdf_n, "open_access_pdf"
            if "-Paper.pdf" in raw_n_url:
                return raw_n_url, "open_access_pdf"

    # 5. PMLR (proceedings.mlr.press)
    if "proceedings.mlr.press" in url_or_text:
        m_pmlr = re.search(
            r"https?://proceedings\.mlr\.press/(v\d+)/([^/\s\"'>]+?)(?:\.html|/|\.pdf|$)",
            url_or_text,
        )
        if m_pmlr:
            v, slug = m_pmlr.group(1), m_pmlr.group(2)
            clean_slug = re.sub(r"\.(html|pdf)$", "", slug)
            return (
                f"https://proceedings.mlr.press/{v}/{clean_slug}/{clean_slug}.pdf",
                "open_access_pdf",
            )

    # 6. Direct PDF URL
    urls = re.findall(r"https?://[^\s]+", url_or_text)
    for u in urls:
        clean_u = u.rstrip(".,;)>]")
        if clean_u.lower().endswith(".pdf"):
            return clean_u, "open_access_pdf"

    if url_or_text.strip().lower().endswith(".pdf"):
        return url_or_text.strip(), "open_access_pdf"

    return None, "no_public_pdf"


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
    """Query Semantic Scholar Graph API for open-access PDF, externalIds, and abstract."""
    if not doi:
        return None

    clean_doi = re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.IGNORECASE
    )
    url = (
        f"https://api.semanticscholar.org/graph/v1/paper/DOI:{clean_doi}"
        "?fields=openAccessPdf,isOpenAccess,abstract,externalIds"
    )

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
            ext_ids = data.get("externalIds") if isinstance(data.get("externalIds"), dict) else {}
            arxiv_ext = ext_ids.get("ArXiv")
            acl_ext = ext_ids.get("ACL")
            if not pdf_url and arxiv_ext:
                norm_ar = normalize_arxiv(str(arxiv_ext))
                if norm_ar:
                    pdf_url = f"https://arxiv.org/pdf/{norm_ar}.pdf"
            if not pdf_url and acl_ext:
                pdf_url = f"https://aclanthology.org/{_canonicalize_acl_id(str(acl_ext))}.pdf"
            abstract = data.get("abstract")
            return {
                "openAccessPdf": (
                    oa_dict
                    if isinstance(oa_dict, dict)
                    else ({"url": pdf_url} if pdf_url else None)
                ),
                "pdf_url": pdf_url,
                "arxiv_id": normalize_arxiv(str(arxiv_ext)) if arxiv_ext else None,
                "abstract": abstract,
                "isOpenAccess": data.get("isOpenAccess", False) or bool(pdf_url),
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


_TITLE_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "is",
        "of",
        "on",
        "or",
        "the",
        "to",
        "using",
        "via",
        "with",
    }
)


def _normalize_title_string(title: str) -> str:
    """Normalize paper title to lowercase alphanumeric space-separated words."""
    return " ".join(re.findall(r"[a-z0-9]+", (title or "").lower()))


def _normalize_title_tokens(title: str) -> set[str]:
    """Extract informative title tokens excluding generic stopwords."""
    words = re.findall(r"[a-z0-9]+", (title or "").lower())
    return {w for w in words if len(w) >= 2 and w not in _TITLE_STOPWORDS}


def _titles_match_strictly(expected_title: str, candidate_title: str) -> bool:
    """Verify two paper titles refer to the same paper (high precision to avoid wrong PDFs)."""
    norm_a = _normalize_title_string(expected_title)
    norm_b = _normalize_title_string(candidate_title)
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True
    tok_a = _normalize_title_tokens(expected_title)
    tok_b = _normalize_title_tokens(candidate_title)
    if not tok_a or not tok_b:
        return False
    if len(tok_a) < 3 or len(tok_b) < 3:
        return tok_a == tok_b
    jaccard = len(tok_a & tok_b) / len(tok_a | tok_b)
    return jaccard >= 0.82


def _clean_title_text(title: str | None) -> str:
    """Normalize text using NFKD, strip accents/ligatures, remove punctuation."""
    if not title:
        return ""
    norm = unicodedata.normalize("NFKD", title)
    ascii_text = norm.encode("ascii", "ignore").decode("utf-8").lower()
    return " ".join(re.findall(r"[a-z0-9]+", ascii_text))


def _title_informative_tokens(title: str | None) -> set[str]:
    cleaned = _clean_title_text(title)
    return {w for w in cleaned.split() if len(w) >= 2 and w not in _TITLE_STOPWORDS}


def _extract_surnames(authors: list[Any] | None) -> list[str]:
    """Extract normalized author surnames handling various string/dict formats."""
    if not authors:
        return []
    surnames: list[str] = []
    for a in authors:
        if isinstance(a, dict):
            if "family" in a and a["family"]:
                name = str(a["family"])
            else:
                name = a.get("name") or a.get("text") or a.get("author") or ""
        else:
            name = str(a)
        norm = unicodedata.normalize("NFKD", name)
        ascii_text = norm.encode("ascii", "ignore").decode("utf-8").lower().strip()
        if not ascii_text:
            continue
        if "," in ascii_text:
            surname = ascii_text.split(",")[0].strip()
        else:
            parts = ascii_text.split()
            surname = parts[-1].strip() if parts else ascii_text
        clean_surname = re.sub(r"[^a-z0-9]", "", surname)
        if clean_surname:
            surnames.append(clean_surname)
    return surnames


def _reference_matches_candidate(
    extracted_title: str | None,
    candidate_title: str | None,
    extracted_authors: list[str] | None = None,
    candidate_authors: list[Any] | None = None,
    extracted_year: int | None = None,
    candidate_year: int | None = None,
) -> bool:
    """Verify that a candidate academic item matches extracted reference metadata.

    Accepts exact match, Jaccard >= 0.85, or normalized prefix/main-title overlap >= 0.70
    verified by author surname match and publication year within ±1 when both present.
    """
    norm_ext = _clean_title_text(extracted_title)
    norm_cand = _clean_title_text(candidate_title)
    if not norm_ext or not norm_cand:
        return False

    tok_ext = _title_informative_tokens(extracted_title)
    tok_cand = _title_informative_tokens(candidate_title)

    exact_match = norm_ext == norm_cand

    jaccard = (
        len(tok_ext & tok_cand) / max(len(tok_ext | tok_cand), 1) if (tok_ext or tok_cand) else 0.0
    )
    jaccard_match = jaccard >= 0.85

    # Check main title (before subtitle delimiter like colon, dash, question mark)
    ext_main = re.split(r"[:\?–—\-]", extracted_title or "")[0]
    cand_main = re.split(r"[:\?–—\-]", candidate_title or "")[0]
    norm_ext_main = _clean_title_text(ext_main)
    norm_cand_main = _clean_title_text(cand_main)

    main_title_match = (
        bool(norm_ext_main and norm_cand_main)
        and (
            norm_ext_main == norm_cand_main
            or norm_ext == norm_cand_main
            or norm_cand == norm_ext_main
        )
        and len(norm_ext_main.split()) >= 2
    )

    # Prefix overlap check
    overlap_count = len(tok_ext & tok_cand)
    tok_overlap_ext = overlap_count / max(len(tok_ext), 1)
    tok_overlap_cand = overlap_count / max(len(tok_cand), 1)

    is_prefix = norm_cand.startswith(norm_ext) or norm_ext.startswith(norm_cand)
    prefix_overlap_match = is_prefix and (tok_overlap_ext >= 0.70 or tok_overlap_cand >= 0.70)

    title_matched = exact_match or jaccard_match or main_title_match or prefix_overlap_match
    if not title_matched:
        return False

    # Year validation: within ±1 when both years present
    if extracted_year is not None and candidate_year is not None:
        try:
            ey = int(extracted_year)
            cy = int(candidate_year)
            if abs(ey - cy) > 1:
                return False
        except (ValueError, TypeError):
            pass

    # Author validation: any extracted surname matches candidate surname
    ext_surnames = _extract_surnames(extracted_authors)
    cand_surnames = _extract_surnames(candidate_authors)

    if ext_surnames and cand_surnames:
        matched_author = False
        for es in ext_surnames:
            for cs in cand_surnames:
                if es == cs or (len(es) >= 4 and es in cs) or (len(cs) >= 4 and cs in es):
                    matched_author = True
                    break
            if matched_author:
                break
        if not matched_author:
            return False

    return True


def reconstruct_abstract_from_inverted_index(
    inverted_index: dict[str, list[int]] | None,
) -> str | None:
    """Reconstruct plain text abstract from OpenAlex abstract_inverted_index."""
    if not isinstance(inverted_index, dict) or not inverted_index:
        return None
    positions: list[tuple[int, str]] = []
    for word, idxs in inverted_index.items():
        if not isinstance(word, str) or not isinstance(idxs, list):
            continue
        for pos in idxs:
            if isinstance(pos, int):
                positions.append((pos, word))
    if not positions:
        return None
    positions.sort(key=lambda item: item[0])
    text = " ".join(word for _, word in positions).strip()
    return text or None


def _extract_openalex_pdf_and_arxiv(work: dict[str, Any]) -> tuple[str | None, str | None]:
    """Extract best open-access PDF URL and optional arXiv ID from an OpenAlex work payload."""
    arxiv_id: str | None = None
    ids = work.get("ids") if isinstance(work.get("ids"), dict) else {}
    raw_arxiv = ids.get("arxiv")
    if isinstance(raw_arxiv, str) and raw_arxiv.strip():
        m_ar = _ARXIV_PATTERN.search(raw_arxiv)
        if m_ar:
            arxiv_id = normalize_arxiv(m_ar.group(1))

    candidate_urls: list[str] = []
    best_oa = work.get("best_oa_location")
    if isinstance(best_oa, dict) and best_oa.get("pdf_url"):
        candidate_urls.append(str(best_oa["pdf_url"]))

    primary_loc = work.get("primary_location")
    if isinstance(primary_loc, dict) and primary_loc.get("pdf_url"):
        candidate_urls.append(str(primary_loc["pdf_url"]))

    for loc in work.get("locations") or []:
        if isinstance(loc, dict) and loc.get("is_oa") and loc.get("pdf_url"):
            candidate_urls.append(str(loc["pdf_url"]))

    oa_obj = work.get("open_access")
    if isinstance(oa_obj, dict) and oa_obj.get("is_oa") and oa_obj.get("oa_url"):
        oa_u = str(oa_obj["oa_url"])
        det_pdf, _ = resolve_open_access_pdf_url(oa_u)
        candidate_urls.append(det_pdf or oa_u)

    if arxiv_id:
        candidate_urls.append(f"https://arxiv.org/pdf/{arxiv_id}.pdf")

    for u in candidate_urls:
        clean_u = u.strip()
        if clean_u.lower().endswith(".pdf") or "arxiv.org/pdf/" in clean_u.lower():
            return clean_u, arxiv_id

    for u in candidate_urls:
        if u.strip():
            return u.strip(), arxiv_id

    return None, arxiv_id


def _extract_openalex_authors(cand: dict[str, Any]) -> list[str]:
    """Extract author display names from OpenAlex candidate work."""
    cand_authors: list[str] = []
    for auth_ship in cand.get("authorships") or []:
        if isinstance(auth_ship, dict):
            author_obj = auth_ship.get("author") or {}
            if isinstance(author_obj, dict) and author_obj.get("display_name"):
                cand_authors.append(str(author_obj["display_name"]))
            elif auth_ship.get("raw_author_name"):
                cand_authors.append(str(auth_ship["raw_author_name"]))
        elif isinstance(auth_ship, str):
            cand_authors.append(auth_ship)
    if not cand_authors:
        for a in cand.get("authors") or []:
            if isinstance(a, dict):
                cand_authors.append(a.get("name") or a.get("display_name") or a.get("text") or "")
            elif isinstance(a, str):
                cand_authors.append(a)
    return [a for a in cand_authors if a]


async def query_openalex_work(
    doi: str | None = None,
    title: str | None = None,
    authors: list[str] | None = None,
    year: int | None = None,
    client: httpx.AsyncClient | None = None,
    timeout: float = 10.0,
) -> dict[str, Any] | None:
    """Query free OpenAlex Works API by DOI or title/author/year match for OA PDF & abstract."""
    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    headers = {"User-Agent": "VeriScholar/1.0 (Academic Research Platform)"}

    try:
        work: dict[str, Any] | None = None
        if doi:
            clean_doi = normalize_doi(doi)
            if clean_doi:
                url = f"https://api.openalex.org/works/https://doi.org/{clean_doi}"
                resp = await active_client.get(url, headers=headers)
                if resp.status_code == 200 and "json" in resp.headers.get("content-type", "json"):
                    payload = resp.json()
                    if isinstance(payload, dict) and (
                        "best_oa_location" in payload
                        or "open_access" in payload
                        or "locations" in payload
                    ):
                        work = payload

        if work is None and title and len(title.split()) >= 2:
            search_url = f"https://api.openalex.org/works?search={quote(title.strip())}&per-page=5"
            resp = await active_client.get(search_url, headers=headers)
            candidates: list[dict[str, Any]] = []
            if resp.status_code == 200 and "json" in resp.headers.get("content-type", "json"):
                payload = resp.json()
                if isinstance(payload, dict) and isinstance(payload.get("results"), list):
                    candidates = payload["results"]

            for cand in candidates:
                if not isinstance(cand, dict):
                    continue
                cand_title = str(cand.get("title") or "")
                cand_authors = _extract_openalex_authors(cand)
                cand_year = cand.get("publication_year") or cand.get("year")
                if _reference_matches_candidate(
                    title,
                    cand_title,
                    authors,
                    cand_authors,
                    year,
                    cand_year,
                ) or (not authors and not year and _titles_match_strictly(title, cand_title)):
                    work = cand
                    break

            # Fallback query: search={title} {first_author} {year} when exact title search misses
            if work is None and (authors or year):
                first_author = ""
                if authors:
                    surnames = _extract_surnames(authors)
                    first_author = surnames[0] if surnames else authors[0].strip().split()[-1]

                fb_parts = [title.strip()]
                if first_author:
                    fb_parts.append(first_author)
                if year:
                    fb_parts.append(str(year))
                fb_query = " ".join(fb_parts)

                if fb_query != title.strip():
                    fb_url = f"https://api.openalex.org/works?search={quote(fb_query)}&per-page=5"
                    resp_fb = await active_client.get(fb_url, headers=headers)
                    if resp_fb.status_code == 200 and "json" in resp_fb.headers.get(
                        "content-type", "json"
                    ):
                        payload_fb = resp_fb.json()
                        fb_candidates = (
                            payload_fb.get("results")
                            if isinstance(payload_fb, dict)
                            and isinstance(payload_fb.get("results"), list)
                            else []
                        )
                        for cand in fb_candidates:
                            if not isinstance(cand, dict):
                                continue
                            cand_title = str(cand.get("title") or "")
                            cand_authors = _extract_openalex_authors(cand)
                            cand_year = cand.get("publication_year") or cand.get("year")
                            if _reference_matches_candidate(
                                title,
                                cand_title,
                                authors,
                                cand_authors,
                                year,
                                cand_year,
                            ):
                                work = cand
                                break

        if work is None:
            return None

        pdf_url, arxiv_id = _extract_openalex_pdf_and_arxiv(work)
        abstract = reconstruct_abstract_from_inverted_index(work.get("abstract_inverted_index"))
        ids_obj = work.get("ids") if isinstance(work.get("ids"), dict) else {}
        raw_doi = work.get("doi") or ids_obj.get("doi")
        resolved_doi = (
            normalize_doi(str(raw_doi)) if isinstance(raw_doi, str) and raw_doi.strip() else doi
        )
        return {
            "title": work.get("title"),
            "pdf_url": pdf_url,
            "arxiv_id": arxiv_id,
            "doi": resolved_doi,
            "abstract": abstract,
            "citation_count": work.get("cited_by_count"),
            "landing_url": (work.get("primary_location") or {}).get("landing_page_url")
            or (f"https://doi.org/{resolved_doi}" if resolved_doi else None),
        }
    except Exception as exc:
        logger.debug("OpenAlex query failed: %s", exc)
        return None
    finally:
        if should_close:
            await active_client.aclose()


async def query_arxiv_by_title(
    title: str,
    authors: list[str] | None = None,
    client: httpx.AsyncClient | None = None,
    timeout: float = 10.0,
) -> dict[str, Any] | None:
    """Query arXiv Atom API by exact title match to recover open-access preprint PDFs."""
    clean_title = " ".join((title or "").replace('"', " ").split())
    if len(clean_title.split()) < 3:
        return None

    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    try:
        resp = await active_client.get(
            "https://export.arxiv.org/api/query",
            params={"search_query": f'ti:"{clean_title}"', "start": 0, "max_results": 5},
        )
        if (resp.status_code != 200 or "<entry>" not in resp.text) and len(
            clean_title.split()
        ) <= 8:
            # Fallback without quotes if strict quote search returned 0 results
            resp = await active_client.get(
                "https://export.arxiv.org/api/query",
                params={"search_query": f"ti:{clean_title}", "start": 0, "max_results": 5},
            )

        if resp.status_code != 200 or "<entry>" not in resp.text:
            return None

        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        first_author_last = ""
        if authors:
            surnames = _extract_surnames(authors)
            first_author_last = surnames[0] if surnames else authors[0].strip().split()[-1].lower()

        for entry in root.findall("atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            cand_title = " ".join((title_el.text or "").split()) if title_el is not None else ""
            if not _titles_match_strictly(
                clean_title, cand_title
            ) and not _reference_matches_candidate(clean_title, cand_title, authors=authors):
                continue

            entry_authors = []
            for author_el in entry.findall("atom:author", ns):
                name_el = author_el.find("atom:name", ns)
                if name_el is not None and name_el.text:
                    entry_authors.append(name_el.text.strip())

            # Optional author last-name guard when both sides provide authors
            if (
                first_author_last
                and entry_authors
                and _normalize_title_string(clean_title) != _normalize_title_string(cand_title)
            ):
                if not any(first_author_last in a.lower() for a in entry_authors):
                    continue

            id_el = entry.find("atom:id", ns)
            raw_id = id_el.text.strip() if id_el is not None and id_el.text else ""
            arxiv_id = normalize_arxiv(raw_id.split("/abs/")[-1]) if "/abs/" in raw_id else None
            if not arxiv_id:
                continue

            pdf_url = None
            for link in entry.findall("atom:link", ns):
                if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                    pdf_url = link.get("href")
                    break
            if not pdf_url:
                pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
            elif not pdf_url.endswith(".pdf") and "arxiv.org/pdf/" in pdf_url:
                pdf_url = f"{pdf_url}.pdf"

            summary_el = entry.find("atom:summary", ns)
            abstract = " ".join((summary_el.text or "").split()) if summary_el is not None else None
            return {
                "arxiv_id": arxiv_id,
                "pdf_url": pdf_url,
                "abstract": abstract,
                "landing_url": f"https://arxiv.org/abs/{arxiv_id}",
                "authors": entry_authors,
            }
        return None
    except Exception as exc:
        logger.debug("arXiv title lookup failed for '%s': %s", clean_title[:60], exc)
        return None
    finally:
        if should_close:
            await active_client.aclose()


async def query_unpaywall(
    doi: str,
    client: httpx.AsyncClient | None = None,
    timeout: float = 8.0,
) -> dict[str, Any] | None:
    """Query Unpaywall REST API for open-access PDF location."""
    if not doi:
        return None
    clean_doi = normalize_doi(doi)
    if not clean_doi:
        return None

    email = os.getenv("UNPAYWALL_EMAIL", "scholar@verischolar.org")
    url = f"https://api.unpaywall.org/v2/{clean_doi}?email={email}"

    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    try:
        resp = await active_client.get(url)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, dict):
                best_oa = data.get("best_oa_location")
                pdf_url = None
                if isinstance(best_oa, dict):
                    pdf_url = best_oa.get("url_for_pdf")
                    if not pdf_url and str(best_oa.get("url", "")).lower().endswith(".pdf"):
                        pdf_url = best_oa.get("url")
                if not pdf_url:
                    for loc in data.get("oa_locations") or []:
                        if isinstance(loc, dict) and loc.get("url_for_pdf"):
                            pdf_url = loc.get("url_for_pdf")
                            break
                return {
                    "doi": clean_doi,
                    "is_oa": data.get("is_oa", False) or bool(pdf_url),
                    "best_oa_location": best_oa,
                    "pdf_url": pdf_url,
                    "title": data.get("title"),
                    "landing_url": (
                        (best_oa.get("url") if isinstance(best_oa, dict) else None)
                        or f"https://doi.org/{clean_doi}"
                    ),
                }
        return None
    except Exception as exc:
        logger.debug("Unpaywall query failed for DOI '%s': %s", clean_doi, exc)
        return None
    finally:
        if should_close:
            await active_client.aclose()


async def query_semantic_scholar_by_title(
    title: str,
    authors: list[str] | None = None,
    year: int | None = None,
    client: httpx.AsyncClient | None = None,
    timeout: float = 8.0,
) -> dict[str, Any] | None:
    """Query Semantic Scholar Graph API by title match (/paper/search/match and /paper/search)."""
    if not title or len(title.strip().split()) < 2:
        return None

    clean_title = title.strip()
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY") or os.getenv("S2_API_KEY")
    headers = {"x-api-key": api_key} if api_key else {}
    fields = "title,authors,year,openAccessPdf,isOpenAccess,abstract,externalIds,citationCount"

    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    try:
        # 1. Try /paper/search/match
        match_url = (
            f"https://api.semanticscholar.org/graph/v1/paper/search/match"
            f"?query={quote(clean_title)}&fields={fields}"
        )
        resp = await active_client.get(match_url, headers=headers)
        candidates: list[dict[str, Any]] = []
        if resp.status_code == 200:
            payload = resp.json()
            if isinstance(payload, dict):
                if isinstance(payload.get("data"), list):
                    candidates.extend(payload["data"])
                elif "title" in payload or "openAccessPdf" in payload:
                    candidates.append(payload)

        # 2. If match empty or 404, fallback to /paper/search
        if not candidates and resp.status_code not in (429, 500, 502, 503):
            search_url = (
                f"https://api.semanticscholar.org/graph/v1/paper/search"
                f"?query={quote(clean_title)}&limit=5&fields={fields}"
            )
            resp_search = await active_client.get(search_url, headers=headers)
            if resp_search.status_code == 200:
                payload_search = resp_search.json()
                if isinstance(payload_search, dict) and isinstance(
                    payload_search.get("data"), list
                ):
                    candidates.extend(payload_search["data"])

        for cand in candidates:
            if not isinstance(cand, dict):
                continue
            cand_title = str(cand.get("title") or "")
            cand_authors = [
                a.get("name") if isinstance(a, dict) else str(a) for a in cand.get("authors") or []
            ]
            cand_year = cand.get("year")
            if _reference_matches_candidate(
                clean_title,
                cand_title,
                authors,
                cand_authors,
                year,
                cand_year,
            ):
                oa_dict = cand.get("openAccessPdf")
                pdf_url = oa_dict.get("url") if isinstance(oa_dict, dict) else None
                ext_ids = (
                    cand.get("externalIds") if isinstance(cand.get("externalIds"), dict) else {}
                )
                arxiv_ext = ext_ids.get("ArXiv")
                acl_ext = ext_ids.get("ACL")
                doi_ext = ext_ids.get("DOI")
                if not pdf_url and arxiv_ext:
                    norm_ar = normalize_arxiv(str(arxiv_ext))
                    if norm_ar:
                        pdf_url = f"https://arxiv.org/pdf/{norm_ar}.pdf"
                if not pdf_url and acl_ext:
                    pdf_url = f"https://aclanthology.org/{_canonicalize_acl_id(str(acl_ext))}.pdf"

                return {
                    "title": cand_title,
                    "pdf_url": pdf_url,
                    "openAccessPdf": oa_dict,
                    "arxiv_id": normalize_arxiv(str(arxiv_ext)) if arxiv_ext else None,
                    "doi": normalize_doi(str(doi_ext)) if doi_ext else None,
                    "abstract": cand.get("abstract"),
                    "citation_count": cand.get("citationCount"),
                    "year": cand_year,
                    "authors": cand_authors,
                    "isOpenAccess": cand.get("isOpenAccess", False) or bool(pdf_url),
                }
        return None
    except Exception as exc:
        logger.debug("Semantic Scholar title search failed for '%s': %s", clean_title[:50], exc)
        return None
    finally:
        if should_close:
            await active_client.aclose()


async def query_crossref_bibliographic(
    query: str,
    title: str | None = None,
    authors: list[str] | None = None,
    year: int | None = None,
    client: httpx.AsyncClient | None = None,
    timeout: float = 8.0,
) -> dict[str, Any] | None:
    """Query Crossref Works API with bibliographic query to discover canonical DOI."""
    query_term = (query or title or "").strip()
    if not query_term:
        return None

    match_title = title or query_term
    url = "https://api.crossref.org/works"
    params = {"query.bibliographic": query_term, "rows": 5}
    headers = {"User-Agent": "VeriScholar/1.0 (mailto:scholar@verischolar.org)"}

    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    try:
        resp = await active_client.get(url, params=params, headers=headers)
        if resp.status_code == 200:
            payload = resp.json()
            items = (payload.get("message") or {}).get("items") or []
            for item in items:
                if not isinstance(item, dict):
                    continue
                cand_titles = item.get("title") or []
                cand_title = (
                    cand_titles[0]
                    if isinstance(cand_titles, list) and cand_titles
                    else str(cand_titles)
                )
                cand_authors = []
                for a in item.get("author") or []:
                    if isinstance(a, dict):
                        cand_authors.append(a.get("family") or a.get("name") or "")
                cand_year = None
                pub_parts = (item.get("published") or item.get("created") or {}).get("date-parts")
                if pub_parts and isinstance(pub_parts, list) and pub_parts[0]:
                    try:
                        cand_year = int(pub_parts[0][0])
                    except (ValueError, TypeError):
                        pass

                if _reference_matches_candidate(
                    match_title,
                    cand_title,
                    authors,
                    cand_authors,
                    year,
                    cand_year,
                ):
                    raw_doi = item.get("DOI")
                    clean_doi = normalize_doi(str(raw_doi)) if raw_doi else None
                    pdf_url = None
                    for link in item.get("link") or []:
                        if isinstance(link, dict) and link.get("content-type") == "application/pdf":
                            pdf_url = link.get("URL")
                            break

                    return {
                        "doi": clean_doi,
                        "title": cand_title,
                        "pdf_url": pdf_url,
                        "authors": cand_authors,
                        "year": cand_year,
                        "landing_url": f"https://doi.org/{clean_doi}" if clean_doi else None,
                    }
        return None
    except Exception as exc:
        logger.debug("Crossref bibliographic query failed: %s", exc)
        return None
    finally:
        if should_close:
            await active_client.aclose()


async def query_dblp_by_title(
    title: str,
    authors: list[str] | None = None,
    year: int | None = None,
    client: httpx.AsyncClient | None = None,
    timeout: float = 8.0,
) -> dict[str, Any] | None:
    """Query DBLP publication API to discover preprint/open-access ee URLs."""
    if not title or len(title.strip().split()) < 2:
        return None

    clean_title = title.strip()
    url = f"https://dblp.org/search/publ/api?q={quote(clean_title)}&format=json&h=5"
    headers = {"User-Agent": "VeriScholar/1.0 (mailto:scholar@verischolar.org)"}

    should_close = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    try:
        resp = await active_client.get(url, headers=headers)
        if resp.status_code == 200:
            payload = resp.json()
            hits_obj = (payload.get("result") or {}).get("hits") or {}
            hit_list = hits_obj.get("hit") or []
            if isinstance(hit_list, dict):
                hit_list = [hit_list]

            for h in hit_list:
                if not isinstance(h, dict):
                    continue
                info = h.get("info") or {}
                raw_cand_title = str(info.get("title") or "").rstrip(".")
                cand_authors = []
                raw_auth = (info.get("authors") or {}).get("author") or []
                if isinstance(raw_auth, dict):
                    raw_auth = [raw_auth]
                elif isinstance(raw_auth, str):
                    raw_auth = [{"text": raw_auth}]
                for a in raw_auth:
                    if isinstance(a, dict):
                        cand_authors.append(a.get("text") or a.get("@text") or "")
                    else:
                        cand_authors.append(str(a))

                cand_year = None
                raw_year = info.get("year")
                if raw_year:
                    try:
                        cand_year = int(raw_year)
                    except (ValueError, TypeError):
                        pass

                if _reference_matches_candidate(
                    clean_title,
                    raw_cand_title,
                    authors,
                    cand_authors,
                    year,
                    cand_year,
                ):
                    raw_ee = info.get("ee") or []
                    ee_list = [raw_ee] if isinstance(raw_ee, str) else list(raw_ee)
                    pdf_url = None
                    first_ee = ee_list[0] if ee_list else None
                    for ee in ee_list:
                        if isinstance(ee, str):
                            det_pdf, _ = resolve_open_access_pdf_url(ee)
                            if det_pdf:
                                pdf_url = det_pdf
                                break

                    raw_doi = info.get("doi")
                    if not raw_doi and first_ee and "doi.org/" in str(first_ee):
                        m_doi = _DOI_PATTERN.search(str(first_ee))
                        if m_doi:
                            raw_doi = m_doi.group(1)

                    return {
                        "title": raw_cand_title,
                        "pdf_url": pdf_url,
                        "doi": normalize_doi(str(raw_doi)) if raw_doi else None,
                        "landing_url": (
                            first_ee or (f"https://doi.org/{raw_doi}" if raw_doi else None)
                        ),
                        "ee": ee_list,
                        "year": cand_year,
                        "authors": cand_authors,
                    }
        return None
    except Exception as exc:
        logger.debug("DBLP query failed for '%s': %s", clean_title[:50], exc)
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
        if not acl_id and reference.parsed.doi:
            acl_id = detect_acl(reference.parsed.doi)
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

    async def _query_openalex(
        self,
        doi: str | None = None,
        title: str | None = None,
        authors: list[str] | None = None,
        year: int | None = None,
    ) -> dict[str, Any] | None:
        """Query OpenAlex Works API for OA PDF and abstract."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_openalex_work(
                doi=doi,
                title=title,
                authors=authors,
                year=year,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def _query_arxiv_title(
        self, title: str, authors: list[str] | None = None
    ) -> dict[str, Any] | None:
        """Query arXiv Atom API by exact title match."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_arxiv_by_title(
                title=title,
                authors=authors,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def _query_unpaywall(self, doi: str) -> dict[str, Any] | None:
        """Query Unpaywall REST API for open-access PDF location."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_unpaywall(
                doi=doi,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def _query_semantic_scholar_title(
        self,
        title: str,
        authors: list[str] | None = None,
        year: int | None = None,
    ) -> dict[str, Any] | None:
        """Query Semantic Scholar Graph API by title match."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_semantic_scholar_by_title(
                title=title,
                authors=authors,
                year=year,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def _query_crossref_bibliographic(
        self,
        query: str,
        title: str | None = None,
        authors: list[str] | None = None,
        year: int | None = None,
    ) -> dict[str, Any] | None:
        """Query Crossref Works API with bibliographic query."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_crossref_bibliographic(
                query=query,
                title=title,
                authors=authors,
                year=year,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def _query_dblp(
        self,
        title: str,
        authors: list[str] | None = None,
        year: int | None = None,
    ) -> dict[str, Any] | None:
        """Query DBLP publication API to discover preprint/open-access ee URLs."""
        client = await self._get_client()
        should_close = self._external_client is None
        try:
            return await query_dblp_by_title(
                title=title,
                authors=authors,
                year=year,
                client=client,
                timeout=self.timeout,
            )
        finally:
            if should_close:
                await client.aclose()

    async def resolve_reference(
        self, reference: ExtractedReference, force_refresh: bool = False
    ) -> ResolvedAcademicReference:
        """Resolve reference via multi-source cascade: Cache -> Deterministic Regex / URL
        -> DOI Lookups (Semantic Scholar, Unpaywall, OpenAlex)
        -> Title Search Fan-out (OpenAlex, S2 Match, arXiv, DBLP, Crossref)
        -> DOI Chaining -> HTML Meta -> Exa Search -> Deterministic Fallback.
        """
        # 1. Check Global Academic Cache (respect force_refresh)
        if not force_refresh:
            cached = await self.cache.get_by_reference_async(reference)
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
        if not acl_id and reference.parsed.doi:
            acl_id = detect_acl(reference.parsed.doi)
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

        # Check deterministic NeurIPS, PMLR, or direct PDF URL from raw text
        det_pdf, _ = resolve_open_access_pdf_url(reference.raw_text)
        if not det_pdf and reference.parsed.title:
            det_pdf, _ = resolve_open_access_pdf_url(reference.parsed.title)

        if det_pdf:
            title = reference.parsed.title or reference.raw_text.strip()
            sources = []
            if "neurips.cc" in det_pdf:
                sources.append("NeurIPS")
            elif "mlr.press" in det_pdf:
                sources.append("PMLR")
            else:
                sources.append("Direct URL")

            m_u = re.search(r"https?://[^\s]+", reference.raw_text)
            landing_url = m_u.group(0).rstrip(".,;)>]") if m_u else None

            resolved = ResolvedAcademicReference(
                ref_index=reference.ref_index,
                raw_text=reference.raw_text,
                title=title,
                authors=reference.parsed.authors or [],
                year=reference.parsed.year,
                doi=reference.parsed.doi,
                arxiv_id=reference.parsed.arxiv_id,
                open_access_pdf_url=det_pdf,
                abstract=f"Open-access publication for {title}.",
                citation_count=None,
                sources=sources,
                landing_url=landing_url,
                is_ingested=False,
                resolved_document_id=None,
                is_publicly_validated=True,
                access_status="open_access_pdf",
            )
            self.cache.set(resolved, is_public=True)
            return resolved

        # arXiv regex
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

        # 3. DOI-anchored lookups
        doi = reference.parsed.doi
        if not doi:
            doi_match = _DOI_PATTERN.search(reference.raw_text)
            if doi_match:
                doi = normalize_doi(doi_match.group(1))

        best_abstract: str | None = None
        best_citation_count: int | None = None
        s2_abstract: str | None = None
        oa_abstract: str | None = None

        client = await self._get_client()
        should_close = self._external_client is None

        try:
            if doi:
                # 3a. Semantic Scholar lookup by DOI first
                s2_data = None
                try:
                    s2_data = await query_semantic_scholar(
                        doi=doi, client=client, timeout=self.timeout
                    )
                except Exception as exc:
                    logger.debug("S2 DOI query failed: %s", exc)

                if s2_data:
                    s2_abstract = s2_data.get("abstract")
                    best_abstract = s2_abstract
                    s2_pdf_url = s2_data.get("pdf_url")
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
                            arxiv_id=reference.parsed.arxiv_id or s2_data.get("arxiv_id"),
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

                # 3b. Unpaywall and OpenAlex concurrently by DOI
                async def _safe_unpaywall_doi(d: str) -> dict[str, Any] | None:
                    try:
                        return await query_unpaywall(doi=d, client=client, timeout=self.timeout)
                    except Exception as e:
                        logger.debug("DOI Unpaywall query failed: %s", e)
                        return None

                async def _safe_openalex_doi(d: str) -> dict[str, Any] | None:
                    try:
                        return await query_openalex_work(doi=d, client=client, timeout=self.timeout)
                    except Exception as e:
                        logger.debug("DOI OpenAlex query failed: %s", e)
                        return None

                unp_data, oa_data = await asyncio.gather(
                    _safe_unpaywall_doi(doi),
                    _safe_openalex_doi(doi),
                )

                if oa_data:
                    oa_abstract = oa_data.get("abstract")
                    best_abstract = best_abstract or oa_abstract
                    if oa_data.get("citation_count") is not None:
                        best_citation_count = oa_data.get("citation_count")

                doi_pdf_url = None
                doi_source = None
                if unp_data and unp_data.get("pdf_url"):
                    doi_pdf_url = unp_data["pdf_url"]
                    doi_source = "Unpaywall"
                elif oa_data and oa_data.get("pdf_url"):
                    doi_pdf_url = oa_data["pdf_url"]
                    doi_source = "OpenAlex"

                if doi_pdf_url:
                    title = (
                        reference.parsed.title
                        or (oa_data.get("title") if oa_data else None)
                        or (unp_data.get("title") if unp_data else None)
                        or reference.raw_text.strip()
                    )
                    landing_url = f"https://doi.org/{doi}"
                    sources = [doi_source, "Crossref"] if doi_source else ["Crossref"]
                    resolved = ResolvedAcademicReference(
                        ref_index=reference.ref_index,
                        raw_text=reference.raw_text,
                        title=title,
                        authors=reference.parsed.authors or [],
                        year=reference.parsed.year,
                        doi=doi,
                        arxiv_id=(
                            reference.parsed.arxiv_id
                            or (oa_data.get("arxiv_id") if oa_data else None)
                        ),
                        open_access_pdf_url=doi_pdf_url,
                        abstract=best_abstract or f"Publication for {title}.",
                        citation_count=best_citation_count,
                        sources=sources,
                        landing_url=landing_url,
                        is_ingested=False,
                        resolved_document_id=None,
                        is_publicly_validated=True,
                        access_status="open_access_pdf",
                    )
                    self.cache.set(resolved, is_public=True)
                    return resolved

            # 4. Multi-Source Metadata Searches (fan out when still missing open_access_pdf_url)
            search_title = reference.parsed.title or reference.raw_text.split(". ")[0].strip()
            if search_title and len(search_title.split()) >= 2:
                sem = asyncio.Semaphore(5)

                async def _search_oa() -> dict[str, Any] | None:
                    async with sem:
                        try:
                            return await self._query_openalex(
                                title=search_title,
                                authors=reference.parsed.authors,
                                year=reference.parsed.year,
                            )
                        except Exception as e:
                            logger.debug("OpenAlex title search failed: %s", e)
                            return None

                async def _search_s2() -> dict[str, Any] | None:
                    async with sem:
                        try:
                            return await self._query_semantic_scholar_title(
                                title=search_title,
                                authors=reference.parsed.authors,
                                year=reference.parsed.year,
                            )
                        except Exception as e:
                            logger.debug("S2 title match failed: %s", e)
                            return None

                async def _search_arxiv() -> dict[str, Any] | None:
                    async with sem:
                        try:
                            return await self._query_arxiv_title(
                                title=search_title,
                                authors=reference.parsed.authors,
                            )
                        except Exception as e:
                            logger.debug("arXiv title search failed: %s", e)
                            return None

                async def _search_dblp() -> dict[str, Any] | None:
                    async with sem:
                        try:
                            return await self._query_dblp(
                                title=search_title,
                                authors=reference.parsed.authors,
                                year=reference.parsed.year,
                            )
                        except Exception as e:
                            logger.debug("DBLP title search failed: %s", e)
                            return None

                async def _search_crossref() -> dict[str, Any] | None:
                    async with sem:
                        try:
                            return await self._query_crossref_bibliographic(
                                query=reference.raw_text,
                                title=search_title,
                                authors=reference.parsed.authors,
                                year=reference.parsed.year,
                            )
                        except Exception as e:
                            logger.debug("Crossref title search failed: %s", e)
                            return None

                oa_res, s2_match, arxiv_match, dblp_data, crossref_data = await asyncio.gather(
                    _search_oa(),
                    _search_s2(),
                    _search_arxiv(),
                    _search_dblp(),
                    _search_crossref(),
                )

                found_pdf: str | None = None
                found_doi: str | None = doi
                found_arxiv: str | None = reference.parsed.arxiv_id
                found_landing: str | None = None
                found_authors = list(reference.parsed.authors or [])
                found_year = reference.parsed.year
                found_title = reference.parsed.title
                sources: list[str] = []

                candidate_providers = [
                    ("Semantic Scholar", s2_match),
                    ("OpenAlex", oa_res),
                    ("arXiv", arxiv_match),
                    ("DBLP", dblp_data),
                    ("Crossref", crossref_data),
                ]

                # Merge metadata across ALL concurrent matches
                for src_name, match_dict in candidate_providers:
                    if not match_dict:
                        continue
                    if src_name not in sources:
                        sources.append(src_name)

                    # Merge DOI
                    cand_doi = normalize_doi(match_dict.get("doi"))
                    if cand_doi and not found_doi:
                        found_doi = cand_doi

                    # Merge arXiv ID
                    cand_arxiv = normalize_arxiv(match_dict.get("arxiv_id"))
                    if cand_arxiv and not found_arxiv:
                        found_arxiv = cand_arxiv

                    # Merge PDF URL (prioritize first available open access PDF)
                    cand_pdf = match_dict.get("pdf_url")
                    if cand_pdf and not found_pdf:
                        found_pdf = cand_pdf

                    # Merge landing URL
                    cand_landing = match_dict.get("landing_url")
                    if cand_landing and not found_landing:
                        found_landing = cand_landing

                    # Merge abstract
                    cand_abstract = match_dict.get("abstract")
                    if cand_abstract and not best_abstract:
                        best_abstract = cand_abstract

                    # Merge citation count
                    cand_citations = match_dict.get("citation_count")
                    if cand_citations is not None and best_citation_count is None:
                        best_citation_count = cand_citations

                    # Merge authors
                    cand_authors = match_dict.get("authors")
                    if cand_authors and not found_authors:
                        found_authors = list(cand_authors)

                    # Merge year
                    cand_year = match_dict.get("year")
                    if cand_year and not found_year:
                        found_year = cand_year

                    # Merge title
                    cand_title = match_dict.get("title")
                    if cand_title and not found_title:
                        found_title = cand_title

                # If still no PDF, but Crossref / DBLP / OpenAlex found a new DOI,
                # chain into Unpaywall + S2 DOI
                if not found_pdf and found_doi and found_doi != doi:
                    unp_chain, s2_chain = await asyncio.gather(
                        query_unpaywall(doi=found_doi, client=client, timeout=self.timeout),
                        query_semantic_scholar(doi=found_doi, client=client, timeout=self.timeout),
                    )
                    if unp_chain and unp_chain.get("pdf_url") and not found_pdf:
                        found_pdf = unp_chain["pdf_url"]
                        if "Unpaywall" not in sources:
                            sources.append("Unpaywall")
                    if s2_chain:
                        if s2_chain.get("pdf_url") and not found_pdf:
                            found_pdf = s2_chain["pdf_url"]
                            if "Semantic Scholar" not in sources:
                                sources.append("Semantic Scholar")
                        if s2_chain.get("arxiv_id") and not found_arxiv:
                            found_arxiv = normalize_arxiv(s2_chain["arxiv_id"])
                        if s2_chain.get("abstract") and not best_abstract:
                            best_abstract = s2_chain["abstract"]

                # If any provider returns arxiv_id and pdf_url is missing,
                # synthesize the canonical arXiv PDF URL.
                if found_arxiv:
                    norm_ar = normalize_arxiv(found_arxiv)
                    if norm_ar:
                        found_arxiv = norm_ar
                        if not found_pdf:
                            found_pdf = f"https://arxiv.org/pdf/{norm_ar}.pdf"
                            if "arXiv" not in sources:
                                sources.append("arXiv")

                # If any provider returned ACL DOI and pdf_url is still missing, synthesize ACL PDF
                if not found_pdf and found_doi:
                    acl_id = detect_acl(found_doi)
                    if acl_id:
                        found_pdf = f"https://aclanthology.org/{acl_id}.pdf"
                        if "ACL Anthology" not in sources:
                            sources.append("ACL Anthology")

                if found_pdf:
                    title = found_title or reference.parsed.title or reference.raw_text.strip()
                    if found_doi and "Crossref" not in sources:
                        sources.append("Crossref")
                    if found_landing is None:
                        found_landing = (
                            f"https://arxiv.org/abs/{found_arxiv}"
                            if found_arxiv
                            else (f"https://doi.org/{found_doi}" if found_doi else None)
                        )
                    access_status = "open_access_pdf"
                    resolved = ResolvedAcademicReference(
                        ref_index=reference.ref_index,
                        raw_text=reference.raw_text,
                        title=title,
                        authors=found_authors,
                        year=found_year,
                        doi=found_doi,
                        arxiv_id=found_arxiv,
                        open_access_pdf_url=found_pdf,
                        abstract=best_abstract or f"Open-access publication for {title}.",
                        citation_count=best_citation_count,
                        sources=sources,
                        landing_url=found_landing,
                        is_ingested=False,
                        resolved_document_id=None,
                        is_publicly_validated=bool(found_doi or found_arxiv),
                        access_status=access_status,
                    )
                    self.cache.set(resolved, is_public=True)
                    return resolved

                if not doi:
                    doi = found_doi

            # 5. Free-First Precedence: HTML Meta Tag (citation_pdf_url)
            landing_candidates: list[str] = []
            if doi:
                landing_candidates.append(f"https://doi.org/{doi}")
            urls_in_raw = re.findall(r"https?://[^\s]+", reference.raw_text)
            for u in urls_in_raw:
                clean_u = u.rstrip(".,;)>]")
                if not clean_u.lower().endswith(".pdf") and clean_u not in landing_candidates:
                    landing_candidates.append(clean_u)

            for candidate_url in landing_candidates[:2]:
                try:
                    meta_pdf = await query_html_meta_pdf_url(
                        url=candidate_url, client=client, timeout=self.timeout
                    )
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
                            abstract=best_abstract or f"Publication for {title}.",
                            citation_count=best_citation_count,
                            sources=["HTML Meta Tag", "Crossref"] if doi else ["HTML Meta Tag"],
                            landing_url=candidate_url,
                            is_ingested=False,
                            resolved_document_id=None,
                            is_publicly_validated=bool(doi),
                            access_status="open_access_pdf",
                        )
                        self.cache.set(resolved, is_public=True)
                        return resolved
                except Exception as exc:
                    logger.debug("HTML meta probe failed for '%s': %s", candidate_url, exc)

            # 6. Exa AI Neural Search or Fallback Adapter
            if not self.api_key or not self.api_key.strip():
                logger.info("EXA_API_KEY not configured, using fallback adapter.")
                resolved = await self.fallback_adapter.resolve_reference(reference)
                if best_abstract:
                    resolved.abstract = best_abstract
                if doi and not resolved.doi:
                    resolved.doi = doi
                if best_citation_count is not None and resolved.citation_count is None:
                    resolved.citation_count = best_citation_count
                if resolved.open_access_pdf_url:
                    resolved.access_status = "open_access_pdf"
                elif resolved.doi or resolved.landing_url:
                    resolved.access_status = "paywalled"
                else:
                    resolved.access_status = "no_public_pdf"
                self.cache.set(
                    resolved,
                    is_public=resolved.is_publicly_validated
                    or has_public_academic_identifier(resolved),
                )
                return resolved

            # Exa Neural Search call
            title = reference.parsed.title or reference.raw_text.split(". ")[0].strip()
            authors_hint = (
                " ".join(reference.parsed.authors[:2]) if reference.parsed.authors else ""
            )
            query = f"{title} {authors_hint}".strip()
            payload = {
                "query": query,
                "category": "research paper",
                "numResults": 1,
                "contents": {"highlights": True, "summary": True},
            }
            headers = {"x-api-key": self.api_key, "Content-Type": "application/json"}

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
                    if best_abstract:
                        resolved.abstract = best_abstract
                    if doi and not resolved.doi:
                        resolved.doi = doi
                    if resolved.open_access_pdf_url:
                        resolved.access_status = "open_access_pdf"
                    elif resolved.doi or resolved.landing_url:
                        resolved.access_status = "paywalled"
                    else:
                        resolved.access_status = "no_public_pdf"
                    self.cache.set(
                        resolved,
                        is_public=resolved.is_publicly_validated
                        or has_public_academic_identifier(resolved),
                    )
                    return resolved

                data = response.json()
            except Exception as exc:
                logger.warning("Error calling Exa API: %s. Falling back to adapter.", exc)
                resolved = await self.fallback_adapter.resolve_reference(reference)
                if best_abstract:
                    resolved.abstract = best_abstract
                if doi and not resolved.doi:
                    resolved.doi = doi
                if resolved.open_access_pdf_url:
                    resolved.access_status = "open_access_pdf"
                elif resolved.doi or resolved.landing_url:
                    resolved.access_status = "paywalled"
                else:
                    resolved.access_status = "no_public_pdf"
                self.cache.set(
                    resolved,
                    is_public=resolved.is_publicly_validated
                    or has_public_academic_identifier(resolved),
                )
                return resolved

            results = data.get("results", [])
            if not results:
                logger.info("Exa API returned 0 results for query: '%s'", query)
                resolved = await self.fallback_adapter.resolve_reference(reference)
                if best_abstract:
                    resolved.abstract = best_abstract
                if doi and not resolved.doi:
                    resolved.doi = doi
                if resolved.open_access_pdf_url:
                    resolved.access_status = "open_access_pdf"
                elif resolved.doi or resolved.landing_url:
                    resolved.access_status = "paywalled"
                else:
                    resolved.access_status = "no_public_pdf"
                self.cache.set(
                    resolved,
                    is_public=resolved.is_publicly_validated
                    or has_public_academic_identifier(resolved),
                )
                return resolved

            top_result = results[0]
            if reference.parsed.title and len(reference.parsed.title.split()) >= 3:
                matched_exa = None
                for cand_res in results:
                    cand_title = str(cand_res.get("title") or "")
                    if _titles_match_strictly(reference.parsed.title, cand_title):
                        matched_exa = cand_res
                        break
                if matched_exa is None:
                    resolved = await self.fallback_adapter.resolve_reference(reference)
                    if best_abstract:
                        resolved.abstract = best_abstract
                    if doi and not resolved.doi:
                        resolved.doi = doi
                    if resolved.open_access_pdf_url:
                        resolved.access_status = "open_access_pdf"
                    elif resolved.doi or resolved.landing_url:
                        resolved.access_status = "paywalled"
                    else:
                        resolved.access_status = "no_public_pdf"
                    self.cache.set(
                        resolved,
                        is_public=resolved.is_publicly_validated
                        or has_public_academic_identifier(resolved),
                    )
                    return resolved
                top_result = matched_exa

            resolved = self._parse_exa_result(top_result, reference)
            if best_abstract:
                resolved.abstract = best_abstract
            if doi and not resolved.doi:
                resolved.doi = doi
            if resolved.open_access_pdf_url:
                resolved.access_status = "open_access_pdf"
            elif resolved.doi or resolved.landing_url:
                resolved.access_status = "paywalled"
            else:
                resolved.access_status = "no_public_pdf"
            self.cache.set(
                resolved,
                is_public=resolved.is_publicly_validated
                or has_public_academic_identifier(resolved),
            )
            return resolved

        finally:
            if should_close:
                await client.aclose()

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
        self, references: list[ExtractedReference], force_refresh: bool = False
    ) -> list[ResolvedAcademicReference]:
        """Resolve a batch of extracted references concurrently."""
        tasks = [self.resolve_reference(ref, force_refresh=force_refresh) for ref in references]
        return await asyncio.gather(*tasks)


__all__ = [
    "ACL_ANTHOLOGY_PATTERN",
    "CITATION_PDF_URL_PATTERN",
    "ExaAcademicResolverAdapter",
    "InMemoryAcademicResolverAdapter",
    "OPENREVIEW_PATTERN",
    "_reference_matches_candidate",
    "detect_acl",
    "detect_openreview",
    "extract_citation_pdf_url_from_html",
    "query_arxiv_by_title",
    "query_crossref_bibliographic",
    "query_dblp_by_title",
    "query_html_meta_pdf_url",
    "query_openalex_work",
    "query_semantic_scholar",
    "query_semantic_scholar_by_title",
    "query_unpaywall",
    "reconstruct_abstract_from_inverted_index",
    "resolve_open_access_pdf_url",
]
