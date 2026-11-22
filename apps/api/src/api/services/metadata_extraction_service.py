"""3-Tier Metadata Extraction Pipeline for academic literature.

Tiers:
1. Tier 1 (XMP/DocInfo): Embedded PDF metadata inspection via PyMuPDF (fitz) (< 10ms).
2. Tier 2 (Header Regex & API Lookup): arXiv ID / DOI regex matcher (< 150ms, 1.5s timeout).
3. Tier 3 (Fast LLM First-Page Fallback): Structured extraction via gpt-6-luna (~1.5s background).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any, Callable

import httpx
import pymupdf as fitz
from api.core.config import settings
from pydantic import BaseModel, Field

# Ensure fitz namespace compatibility without deprecation warning
sys.modules["fitz"] = fitz

logger = logging.getLogger(__name__)

ARXIV_REGEX = re.compile(r"arXiv:\s*([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?)", re.IGNORECASE)
DOI_REGEX = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", re.IGNORECASE)
YEAR_REGEX = re.compile(r"\b(19\d\d|20\d\d)\b")


class ExtractedMetadata(BaseModel):
    """Normalized paper metadata extracted from multi-tier pipeline."""

    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    publication_year: int | None = None
    arxiv_id: str | None = None
    doi: str | None = None
    tier_used: int = 1


class _HybridMethod:
    """Descriptor enabling an async method to be called on both class and instance."""

    def __init__(self, fn: Callable[..., Any]) -> None:
        self.fn = fn

    def __get__(self, obj: Any, objtype: type | None = None) -> Any:
        if obj is None:

            async def _class_call(*args: Any, **kwargs: Any) -> Any:
                assert objtype is not None
                inst = objtype()
                return await self.fn(inst, *args, **kwargs)

            return _class_call

        async def _inst_call(*args: Any, **kwargs: Any) -> Any:
            return await self.fn(obj, *args, **kwargs)

        return _inst_call


class MetadataExtractionService:
    """Service implementing 3-tier deterministic paper metadata extraction."""

    def __init__(
        self,
        openai_client: Any | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.openai_client = openai_client
        self._http_client = http_client

    async def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is not None:
            return self._http_client
        return httpx.AsyncClient(timeout=1.5)

    @_HybridMethod
    async def extract_paper_metadata(
        self,
        blob_bytes: bytes | list[bytes],
        filename: str = "",
    ) -> ExtractedMetadata:
        """Run 3-tier extraction: Tier 1 (XMP) -> Tier 2 (arXiv/DOI) -> Tier 3 (LLM fallback)."""
        raw_bytes = b"".join(blob_bytes) if isinstance(blob_bytes, (list, tuple)) else blob_bytes

        # 1. Tier 1: PDF XMP / DocInfo
        tier1_result = self._extract_tier1_doc_info(raw_bytes, filename)
        if tier1_result and tier1_result.title and tier1_result.authors:
            return tier1_result

        # 2. Tier 2: arXiv ID or DOI regex lookup
        tier2_result = await self._extract_tier2_arxiv_doi(raw_bytes, filename)
        if tier2_result and (tier2_result.authors or tier2_result.publication_year):
            if not tier2_result.title and tier1_result and tier1_result.title:
                tier2_result.title = tier1_result.title
            return tier2_result

        # 3. Tier 3: LLM first-page structured fallback
        tier3_result = await self._extract_tier3_llm(raw_bytes, filename)
        if tier3_result:
            return tier3_result

        # Default fallback
        fallback_title = self._clean_filename_title(filename)
        return ExtractedMetadata(
            title=fallback_title,
            authors=[],
            publication_year=tier1_result.publication_year if tier1_result else None,
            tier_used=3,
        )

    @_HybridMethod
    async def extract_sync_tiers(
        self,
        blob_bytes: bytes | list[bytes],
        filename: str = "",
    ) -> ExtractedMetadata:
        """Run Tier 1 & Tier 2 synchronously within upload request (< 150ms)."""
        raw_bytes = b"".join(blob_bytes) if isinstance(blob_bytes, (list, tuple)) else blob_bytes

        tier1_result = self._extract_tier1_doc_info(raw_bytes, filename)
        if tier1_result and tier1_result.title and tier1_result.authors:
            return tier1_result

        tier2_result = await self._extract_tier2_arxiv_doi(raw_bytes, filename)
        if tier2_result and (tier2_result.authors or tier2_result.publication_year):
            if not tier2_result.title and tier1_result and tier1_result.title:
                tier2_result.title = tier1_result.title
            return tier2_result

        title = (tier1_result.title if tier1_result and tier1_result.title else None) or (
            self._clean_filename_title(filename) if filename else None
        )
        return ExtractedMetadata(
            title=title,
            authors=tier1_result.authors if tier1_result and tier1_result.authors else [],
            publication_year=tier1_result.publication_year if tier1_result else None,
            tier_used=1 if (tier1_result and (tier1_result.title or tier1_result.authors)) else 0,
        )

    def _extract_tier1_doc_info(
        self,
        blob_bytes: bytes,
        filename: str = "",
    ) -> ExtractedMetadata | None:
        """Tier 1: Fast PyMuPDF embedded document metadata extraction."""
        try:
            doc = fitz.open(stream=blob_bytes, filetype="pdf")
        except Exception as exc:
            logger.debug("Failed opening PDF with fitz for Tier 1: %s", exc)
            return None

        try:
            meta = getattr(doc, "metadata", None) or {}
            raw_title = meta.get("title")
            raw_author = meta.get("author")
            creation_date = meta.get("creationDate") or meta.get("modDate") or ""

            # Clean title
            title: str | None = None
            if raw_title and isinstance(raw_title, str):
                cleaned = raw_title.strip()
                if cleaned.lower() not in ("untitled", "untitled document", "microsoft word"):
                    title = cleaned

            # Clean authors
            authors = self._parse_authors(raw_author)

            # Extract year from creationDate (e.g. D:20170612 or 2017)
            year = self._extract_year_from_date_str(str(creation_date))

            # If year missing from creationDate, attempt quick inspection of first page text
            if year is None:
                try:
                    if len(doc) > 0:
                        page_text = doc[0].get_text()
                        m_year = YEAR_REGEX.search(page_text)
                        if m_year:
                            year = int(m_year.group(1))
                except Exception:
                    pass

            if title or authors or year:
                return ExtractedMetadata(
                    title=title,
                    authors=authors,
                    publication_year=year,
                    tier_used=1,
                )
            return None
        finally:
            try:
                doc.close()
            except Exception:
                pass

    async def _extract_tier2_arxiv_doi(
        self,
        blob_bytes: bytes,
        filename: str = "",
    ) -> ExtractedMetadata | None:
        """Tier 2: Extract arXiv ID or DOI from first 2 pages and resolve via API."""
        try:
            doc = fitz.open(stream=blob_bytes, filetype="pdf")
        except Exception as exc:
            logger.debug("Failed opening PDF with fitz for Tier 2: %s", exc)
            return None

        pages_text = ""
        try:
            total_pages = len(doc)
            for i in range(min(total_pages, 2)):
                try:
                    pages_text += doc[i].get_text() + "\n"
                except Exception:
                    pass
        finally:
            try:
                doc.close()
            except Exception:
                pass

        if not pages_text.strip():
            return None

        # Check arXiv regex
        arxiv_match = ARXIV_REGEX.search(pages_text)
        if arxiv_match:
            raw_arxiv_id = arxiv_match.group(1)
            # Normalize e.g. 2305.18290v2 -> 2305.18290
            clean_arxiv_id = re.sub(r"v\d+$", "", raw_arxiv_id)
            try:
                resolved = await self._resolve_arxiv_id(clean_arxiv_id)
                if resolved:
                    resolved.tier_used = 2
                    return resolved
            except Exception as e:
                logger.warning("Error resolving arXiv ID %s: %s", clean_arxiv_id, e)

        # Check DOI regex
        doi_match = DOI_REGEX.search(pages_text)
        if doi_match:
            raw_doi = doi_match.group(1).rstrip(".,;)")
            try:
                resolved = await self._resolve_doi(raw_doi)
                if resolved:
                    resolved.tier_used = 2
                    return resolved
            except Exception as e:
                logger.warning("Error resolving DOI %s: %s", raw_doi, e)

        return None

    async def _resolve_arxiv_id(self, arxiv_id: str) -> ExtractedMetadata | None:
        """Resolve arXiv paper metadata from arXiv public API with 1.5s timeout."""
        url = f"https://export.arxiv.org/api/query?id_list={arxiv_id}"
        client = await self._get_http_client()
        should_close = self._http_client is None

        try:
            try:
                response = await asyncio.wait_for(client.get(url), timeout=1.5)
            except (asyncio.TimeoutError, httpx.TimeoutException):
                logger.warning("Timeout resolving arXiv ID: %s", arxiv_id)
                return None

            if response.status_code != 200:
                logger.warning(
                    "arXiv API returned status %d for %s", response.status_code, arxiv_id
                )
                return None

            root = ET.fromstring(response.content)
            entry = root.find("{http://www.w3.org/2005/Atom}entry")
            if entry is None:
                return None

            title_elem = entry.find("{http://www.w3.org/2005/Atom}title")
            title = None
            if title_elem is not None and title_elem.text:
                title = re.sub(r"\s+", " ", title_elem.text).strip()

            authors: list[str] = []
            for author_elem in entry.findall("{http://www.w3.org/2005/Atom}author"):
                name_elem = author_elem.find("{http://www.w3.org/2005/Atom}name")
                if name_elem is not None and name_elem.text:
                    authors.append(name_elem.text.strip())

            published_elem = entry.find("{http://www.w3.org/2005/Atom}published")
            year: int | None = None
            if published_elem is not None and published_elem.text:
                m_year = re.match(r"^(\d{4})", published_elem.text.strip())
                if m_year:
                    year = int(m_year.group(1))

            return ExtractedMetadata(
                title=title,
                authors=authors,
                publication_year=year,
                arxiv_id=arxiv_id,
                tier_used=2,
            )
        except Exception as exc:
            logger.warning("Failed parsing arXiv query response for %s: %s", arxiv_id, exc)
            return None
        finally:
            if should_close:
                await client.aclose()

    async def _resolve_doi(self, doi: str) -> ExtractedMetadata | None:
        """Resolve paper metadata from Crossref REST API with 1.5s timeout."""
        url = f"https://api.crossref.org/works/{doi}"
        headers = {"User-Agent": "VeriScholar/1.0 (mailto:scholar@verischolar.org)"}
        client = await self._get_http_client()
        should_close = self._http_client is None

        try:
            try:
                response = await asyncio.wait_for(client.get(url, headers=headers), timeout=1.5)
            except (asyncio.TimeoutError, httpx.TimeoutException):
                logger.warning("Timeout resolving DOI: %s", doi)
                return None

            if response.status_code != 200:
                logger.warning("Crossref API returned status %d for %s", response.status_code, doi)
                return None

            data = response.json()
            message = data.get("message", {})

            titles = message.get("title", [])
            title = titles[0].strip() if titles and isinstance(titles, list) else None

            authors: list[str] = []
            for a in message.get("author", []):
                given = a.get("given", "").strip()
                family = a.get("family", "").strip()
                name = f"{given} {family}".strip() if given else family
                if name:
                    authors.append(name)

            year: int | None = None
            published = message.get("published", {}).get("date-parts", [[]])
            if published and published[0]:
                try:
                    year = int(published[0][0])
                except Exception:
                    pass

            return ExtractedMetadata(
                title=title,
                authors=authors,
                publication_year=year,
                doi=doi,
                tier_used=2,
            )
        except Exception as exc:
            logger.warning("Failed parsing Crossref response for %s: %s", doi, exc)
            return None
        finally:
            if should_close:
                await client.aclose()

    async def _extract_tier3_llm(
        self,
        blob_bytes: bytes,
        filename: str = "",
    ) -> ExtractedMetadata | None:
        """Tier 3: Asynchronous LLM fallback via gpt-6-luna for first-page frontmatter."""
        try:
            doc = fitz.open(stream=blob_bytes, filetype="pdf")
            first_page_text = doc[0].get_text() if len(doc) > 0 else ""
        except Exception as exc:
            logger.debug("Failed extracting text for Tier 3: %s", exc)
            first_page_text = ""
        finally:
            try:
                doc.close()
            except Exception:
                pass

        truncated_text = first_page_text[:3200].strip()

        # Check if LLM client is available
        if self.openai_client is not None or (
            settings.OPENAI_API_KEY is not None and settings.ENVIRONMENT != "test"
        ):
            from api.services.ai_tracing_service import get_ai_tracing_service

            ai_tracing = get_ai_tracing_service()
            with ai_tracing.generation(
                name="ingestion.metadata_extract",
                model=settings.OPENAI_MODEL,
                input={"filename": filename, "text_chars": len(truncated_text)},
                metadata={"workspace": "ingestion", "feature": "metadata_tier3"},
            ) as meta_span:
                try:
                    res = await self._call_llm_structured_output(truncated_text, filename)
                    if res is not None:
                        meta_span.set_output(res.model_dump())
                        return res
                except Exception as e:
                    meta_span.mark_fallback(
                        reason=f"Tier 3 LLM metadata extraction failed: {e}",
                        error_code="METADATA_TIER3_FALLBACK",
                    )
                    logger.warning("Tier 3 LLM extraction failed: %s", e)

        # Rule-based fallback if no client or call failed
        return self._heuristic_fallback(truncated_text, filename)

    async def _call_llm_structured_output(
        self,
        text: str,
        filename: str = "",
    ) -> ExtractedMetadata | None:
        """Invoke canonical gpt-6-luna with JSON structured schema for metadata."""
        json_schema = {
            "name": "extracted_paper_metadata",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "authors": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "publication_year": {"type": ["integer", "null"]},
                },
                "required": ["title", "authors", "publication_year"],
                "additionalProperties": False,
            },
        }

        system_prompt = (
            "You are an academic paper metadata extractor. "
            "Extract the exact title, author names (as a list), and publication year "
            "from the paper's first page. "
            "Output strictly according to the JSON schema."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text or f"Filename: {filename}"},
        ]

        if self.openai_client is not None:
            chat_mod = getattr(self.openai_client, "chat", None)
            comp_mod = getattr(chat_mod, "completions", None) if chat_mod else None
            if comp_mod is not None:
                resp = await comp_mod.create(
                    model="gpt-6-luna",
                    messages=messages,
                    response_format={"type": "json_schema", "json_schema": json_schema},
                )
                raw_json = resp.choices[0].message.content
                data = json.loads(raw_json)
                return ExtractedMetadata(
                    title=data.get("title"),
                    authors=data.get("authors", []),
                    publication_year=data.get("publication_year"),
                    tier_used=3,
                )

        api_key = settings.OPENAI_API_KEY.get_secret_value() if settings.OPENAI_API_KEY else ""
        base_url = (settings.OPENAI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "gpt-6-luna",
            "messages": messages,
            "response_format": {"type": "json_schema", "json_schema": json_schema},
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
            if resp.status_code == 200:
                result_json = resp.json()
                raw_content = result_json["choices"][0]["message"]["content"]
                parsed = json.loads(raw_content)
                return ExtractedMetadata(
                    title=parsed.get("title"),
                    authors=parsed.get("authors", []),
                    publication_year=parsed.get("publication_year"),
                    tier_used=3,
                )
        return None

    def _heuristic_fallback(self, text: str, filename: str) -> ExtractedMetadata:
        """Offline rule-based fallback when LLM is unavailable."""
        title = self._clean_filename_title(filename)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if lines:
            prefix_filter = ("arxiv", "doi", "http", "issn", "isbn")
            first_candidate = next(
                (
                    line
                    for line in lines
                    if not line.lower().startswith(prefix_filter) and len(line) > 5
                ),
                None,
            )
            if first_candidate:
                title = first_candidate

        year: int | None = None
        m_year = YEAR_REGEX.search(text)
        if m_year:
            year = int(m_year.group(1))

        return ExtractedMetadata(
            title=title,
            authors=[],
            publication_year=year,
            tier_used=3,
        )

    @staticmethod
    def _parse_authors(raw_author: str | None) -> list[str]:
        """Parse author string into cleaned list of names."""
        if not raw_author:
            return []
        parts = re.split(r"[,;\n]|\s+and\s+", str(raw_author))
        authors: list[str] = []
        for p in parts:
            cleaned = p.strip()
            if (
                cleaned
                and len(cleaned) > 1
                and cleaned.lower() not in ("et al", "et al.", "unknown", "none", "anonymous")
            ):
                authors.append(cleaned)
        return authors

    @staticmethod
    def _extract_year_from_date_str(date_str: str) -> int | None:
        """Extract 4-digit year from PDF date format (e.g. D:20170612 or 2017-06-12)."""
        if not date_str:
            return None
        m = re.search(r"(?:D:)?(19\d\d|20\d\d)", date_str)
        if m:
            return int(m.group(1))
        return None

    @staticmethod
    def _clean_filename_title(filename: str) -> str:
        """Derive readable title fallback from filename."""
        clean = filename.removesuffix(".pdf").removesuffix(".PDF")
        clean = clean.replace("_", " ").replace("-", " ")
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean or "Untitled Document"
