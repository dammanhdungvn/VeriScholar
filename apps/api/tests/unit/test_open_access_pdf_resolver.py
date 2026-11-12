"""Unit tests for Multi-Source Open-Access PDF Resolver (Free-First).

Complies with VeriScholar PRD §3.3:
- Deterministic OpenReview regex resolution (/forum?id=... -> /pdf?id=...)
- Deterministic ACL Anthology regex resolution (aclanthology.org/{id} -> aclanthology.org/{id}.pdf)
- Semantic Scholar Open Access API with abstract retrieval
- ScholarlySearchAdapter _parse_exa_item integration
"""

from __future__ import annotations

import httpx
import pytest
from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter
from core.domain.entities.reference import ExtractedReference, ParsedReferenceInfo
from core.services.exa_resolver import (
    ExaAcademicResolverAdapter,
    InMemoryAcademicResolverAdapter,
    detect_acl,
    detect_openreview,
    resolve_open_access_pdf_url,
)


@pytest.mark.asyncio
async def test_openreview_url_resolution():
    """Verify https://openreview.net/forum?id=kXZvL89 maps to https://openreview.net/pdf?id=kXZvL89 with access_status='open_access_pdf'."""
    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=1,
        raw_text="Vaswani et al. Attention is all you need. https://openreview.net/forum?id=kXZvL89",
        parsed=ParsedReferenceInfo(title="Attention is all you need"),
    )
    resolved = await adapter.resolve_reference(ref)
    assert resolved.open_access_pdf_url == "https://openreview.net/pdf?id=kXZvL89"
    assert resolved.access_status == "open_access_pdf"
    assert "OpenReview" in resolved.sources

    # Direct helper validation
    pdf_url, access_status = resolve_open_access_pdf_url("https://openreview.net/forum?id=kXZvL89")
    assert pdf_url == "https://openreview.net/pdf?id=kXZvL89"
    assert access_status == "open_access_pdf"
    assert detect_openreview("https://openreview.net/forum?id=kXZvL89") == "kXZvL89"


@pytest.mark.asyncio
async def test_acl_anthology_url_resolution():
    """Verify https://aclanthology.org/2020.acl-main.1 maps to https://aclanthology.org/2020.acl-main.1.pdf with access_status='open_access_pdf'."""
    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=2,
        raw_text="Smith et al. (2020). ACL Anthology study. https://aclanthology.org/2020.acl-main.1",
        parsed=ParsedReferenceInfo(title="ACL Anthology study"),
    )
    resolved = await adapter.resolve_reference(ref)
    assert resolved.open_access_pdf_url == "https://aclanthology.org/2020.acl-main.1.pdf"
    assert resolved.access_status == "open_access_pdf"
    assert "ACL Anthology" in resolved.sources

    # Direct helper validation
    pdf_url, access_status = resolve_open_access_pdf_url("https://aclanthology.org/2020.acl-main.1")
    assert pdf_url == "https://aclanthology.org/2020.acl-main.1.pdf"
    assert access_status == "open_access_pdf"
    assert detect_acl("https://aclanthology.org/2020.acl-main.1") == "2020.acl-main.1"


@pytest.mark.asyncio
async def test_semantic_scholar_open_access_lookup(monkeypatch: pytest.MonkeyPatch):
    """Mock Semantic Scholar response with openAccessPdf and abstract, asserting PDF and structured abstract extraction."""
    mock_payload = {
        "paperId": "s2_paper_12345",
        "openAccessPdf": {"url": "https://example.com/paper.pdf"},
        "abstract": "This paper introduces...",
        "isOpenAccess": True,
    }

    async def mock_get(self, url, *args, **kwargs):
        assert "api.semanticscholar.org/graph/v1/paper/DOI:" in str(url)
        return httpx.Response(200, json=mock_payload)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=3,
        raw_text="Taylor et al. (2022). Deep Bio. 10.1016/j.cell.2022.01.001",
        parsed=ParsedReferenceInfo(
            title="Deep Bio",
            doi="10.1016/j.cell.2022.01.001",
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert resolved.open_access_pdf_url == "https://example.com/paper.pdf"
    assert resolved.abstract == "This paper introduces..."
    assert resolved.access_status == "open_access_pdf"
    assert "Semantic Scholar" in resolved.sources

    # Direct adapter helper query
    s2_data = await adapter._query_semantic_scholar("10.1016/j.cell.2022.01.001")
    assert s2_data is not None
    assert s2_data.get("openAccessPdf", {}).get("url") == "https://example.com/paper.pdf"
    assert s2_data.get("abstract") == "This paper introduces..."


@pytest.mark.asyncio
async def test_semantic_scholar_abstract_only_when_no_pdf(monkeypatch: pytest.MonkeyPatch):
    """Verify that when Semantic Scholar returns an abstract without an open-access PDF, status is abstract_only."""
    mock_payload = {
        "paperId": "s2_paper_paywalled",
        "openAccessPdf": None,
        "abstract": "Proprietary method without open PDF.",
        "isOpenAccess": False,
    }

    async def mock_get(self, url, *args, **kwargs):
        return httpx.Response(200, json=mock_payload)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=4,
        raw_text="Closed Author (2021). Closed Study. 10.1038/nature.2021.001",
        parsed=ParsedReferenceInfo(
            title="Closed Study",
            doi="10.1038/nature.2021.001",
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert resolved.open_access_pdf_url is None
    assert resolved.abstract == "Proprietary method without open PDF."
    assert resolved.access_status == "abstract_only"


@pytest.mark.asyncio
async def test_scholarly_search_adapter_parse_exa_item_multi_source():
    """Verify ScholarlySearchAdapter._parse_exa_item recognizes OpenReview, ACL Anthology, and Semantic Scholar."""
    # 1. OpenReview item
    or_item = {
        "title": "OpenReview Groundbreaking Work",
        "url": "https://openreview.net/forum?id=abc123XYZ",
        "author": "Alice Researcher",
        "publishedDate": "2023-05-01",
        "text": "OpenReview summary text",
    }
    parsed_or = ScholarlySearchAdapter._parse_exa_item(or_item)
    assert parsed_or is not None
    assert parsed_or.pdf_url == "https://openreview.net/pdf?id=abc123XYZ"
    assert parsed_or.access_status == "open_access_pdf"

    # 2. ACL Anthology item
    acl_item = {
        "title": "ACL Groundbreaking Work",
        "url": "https://aclanthology.org/2021.acl-long.42",
        "author": "Bob Researcher",
        "publishedDate": "2021-08-01",
        "text": "ACL summary text",
    }
    parsed_acl = ScholarlySearchAdapter._parse_exa_item(acl_item)
    assert parsed_acl is not None
    assert parsed_acl.pdf_url == "https://aclanthology.org/2021.acl-long.42.pdf"
    assert parsed_acl.access_status == "open_access_pdf"

    # 3. Semantic Scholar item with openAccessPdf dict
    s2_item = {
        "title": "Semantic Scholar OA Work",
        "url": "https://www.semanticscholar.org/paper/12345",
        "author": "Charlie Researcher",
        "publishedDate": "2022-01-01",
        "text": "S2 summary text",
        "openAccessPdf": {"url": "https://cdn.example.org/s2-paper.pdf"},
    }
    parsed_s2 = ScholarlySearchAdapter._parse_exa_item(s2_item)
    assert parsed_s2 is not None
    assert parsed_s2.pdf_url == "https://cdn.example.org/s2-paper.pdf"
    assert parsed_s2.access_status == "open_access_pdf"


@pytest.mark.asyncio
async def test_in_memory_resolver_handles_openreview_and_acl():
    """Verify InMemoryAcademicResolverAdapter supports OpenReview and ACL regex resolution."""
    adapter = InMemoryAcademicResolverAdapter()
    ref_or = ExtractedReference(
        ref_index=5,
        raw_text="Paper at https://openreview.net/forum?id=fast_in_memory_123",
        parsed=ParsedReferenceInfo(title="Fast In-Memory OR Paper"),
    )
    resolved_or = await adapter.resolve_reference(ref_or)
    assert resolved_or.open_access_pdf_url == "https://openreview.net/pdf?id=fast_in_memory_123"
    assert resolved_or.access_status == "open_access_pdf"

    ref_acl = ExtractedReference(
        ref_index=6,
        raw_text="Paper at https://aclanthology.org/2023.emnlp-main.99",
        parsed=ParsedReferenceInfo(title="Fast In-Memory ACL Paper"),
    )
    resolved_acl = await adapter.resolve_reference(ref_acl)
    assert resolved_acl.open_access_pdf_url == "https://aclanthology.org/2023.emnlp-main.99.pdf"
    assert resolved_acl.access_status == "open_access_pdf"


@pytest.mark.asyncio
async def test_html_meta_tag_pdf_url_resolution(monkeypatch: pytest.MonkeyPatch):
    """Verify HTML meta tag extraction (<meta name='citation_pdf_url' content='...'>) takes precedence before Exa AI."""
    from core.services.exa_resolver import extract_citation_pdf_url_from_html

    html_sample = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Publisher Landing Page</title>
        <meta name="citation_title" content="Publisher Landmark Paper">
        <meta name="citation_pdf_url" content="https://publisher.com/downloads/landmark.pdf">
    </head>
    <body><h1>Content</h1></body>
    </html>
    """
    assert (
        extract_citation_pdf_url_from_html(html_sample)
        == "https://publisher.com/downloads/landmark.pdf"
    )

    async def mock_get(self, url, *args, **kwargs):
        url_str = str(url)
        if "api.semanticscholar.org" in url_str:
            return httpx.Response(404, json={})
        return httpx.Response(
            200,
            text=html_sample,
            headers={"content-type": "text/html; charset=utf-8"},
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=7,
        raw_text="Publisher Study (2023). 10.1000/publisher.2023.01",
        parsed=ParsedReferenceInfo(
            title="Publisher Landmark Paper",
            doi="10.1000/publisher.2023.01",
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert resolved.open_access_pdf_url == "https://publisher.com/downloads/landmark.pdf"
    assert resolved.access_status == "open_access_pdf"
    assert "HTML Meta Tag" in resolved.sources


@pytest.mark.asyncio
async def test_semantic_scholar_abstract_falls_back_to_exa_when_configured(
    monkeypatch: pytest.MonkeyPatch,
):
    """Verify that when S2 returns only an abstract and openAccessPdf is None, Exa AI is queried as last resort."""
    s2_payload = {
        "paperId": "s2_only_abstract",
        "openAccessPdf": None,
        "abstract": "S2 discovered structured abstract.",
        "isOpenAccess": False,
    }

    async def mock_get(self, url, *args, **kwargs):
        url_str = str(url)
        if "api.semanticscholar.org" in url_str:
            return httpx.Response(200, json=s2_payload)
        return httpx.Response(404, text="Not Found")

    exa_called = False

    async def mock_post(self, url, *args, **kwargs):
        nonlocal exa_called
        exa_called = True
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Frontier Discovery Paper",
                        "url": "https://arxiv.org/abs/2301.99999",
                        "publishedDate": "2023-01-01",
                        "summary": "Exa summary text.",
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)
    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    adapter = ExaAcademicResolverAdapter(api_key="test-exa-key")
    ref = ExtractedReference(
        ref_index=8,
        raw_text="Author et al. (2023). Frontier Discovery Paper. 10.1000/frontier.2023.01",
        parsed=ParsedReferenceInfo(
            title="Frontier Discovery Paper",
            doi="10.1000/frontier.2023.01",
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert exa_called is True
    assert resolved.open_access_pdf_url == "https://arxiv.org/pdf/2301.99999.pdf"
    assert resolved.access_status == "open_access_pdf"
    assert resolved.arxiv_id == "2301.99999"
    assert "Exa" in resolved.sources
