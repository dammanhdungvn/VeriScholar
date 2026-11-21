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
    _reference_matches_candidate,
    detect_acl,
    detect_openreview,
    query_crossref_bibliographic,
    query_dblp_by_title,
    query_semantic_scholar_by_title,
    query_unpaywall,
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
    assert resolved.access_status == "paywalled"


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


@pytest.mark.asyncio
async def test_acl_anthology_doi_resolution():
    """Verify legacy (10.3115/v1/d14-1179) and modern (10.18653/v1/2020.acl-main.37) ACL DOIs resolve to canonical ACL Anthology PDFs."""
    adapter = ExaAcademicResolverAdapter()

    ref_legacy = ExtractedReference(
        ref_index=9,
        raw_text="Cho et al. (2014). Learning phrase representations. doi:10.3115/v1/d14-1179",
        parsed=ParsedReferenceInfo(
            title="Learning phrase representations using rnn encoder-decoder for statistical machine translation",
            doi="10.3115/v1/d14-1179",
        ),
    )
    resolved_legacy = await adapter.resolve_reference(ref_legacy)
    assert resolved_legacy.open_access_pdf_url == "https://aclanthology.org/D14-1179.pdf"
    assert resolved_legacy.access_status == "open_access_pdf"
    assert "ACL Anthology" in resolved_legacy.sources

    ref_modern = ExtractedReference(
        ref_index=10,
        raw_text="Xu et al. (2020). Learning Source Phrase Representations. https://doi.org/10.18653/v1/2020.acl-main.37",
        parsed=ParsedReferenceInfo(
            title="Learning Source Phrase Representations for Neural Machine Translation",
            doi="10.18653/v1/2020.acl-main.37",
        ),
    )
    resolved_modern = await adapter.resolve_reference(ref_modern)
    assert resolved_modern.open_access_pdf_url == "https://aclanthology.org/2020.acl-main.37.pdf"
    assert resolved_modern.access_status == "open_access_pdf"


@pytest.mark.asyncio
async def test_openalex_doi_fallback_and_arxiv_title_fallback(monkeypatch: pytest.MonkeyPatch):
    """When Semantic Scholar returns 429, resolver falls back to OpenAlex by DOI and then arXiv Atom exact title match."""

    # Case A: OpenAlex DOI lookup resolves OA PDF + inverted abstract
    async def mock_get_openalex(self, url, *args, **kwargs):
        url_str = str(url)
        if "api.semanticscholar.org" in url_str:
            return httpx.Response(429, json={"message": "Rate limited"})
        if "api.openalex.org/works/https://doi.org/" in url_str:
            return httpx.Response(
                200,
                json={
                    "title": "Neural Attention Breakthrough",
                    "open_access": {"is_oa": True, "oa_url": "https://oa.example.org/paper.pdf"},
                    "best_oa_location": {
                        "pdf_url": "https://oa.example.org/paper.pdf",
                        "is_oa": True,
                    },
                    "ids": {"doi": "https://doi.org/10.1000/oa.2024.1"},
                    "abstract_inverted_index": {"OpenAlex": [0], "abstract": [1], "works.": [2]},
                    "cited_by_count": 128,
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_openalex)
    adapter = ExaAcademicResolverAdapter()
    ref_oa = ExtractedReference(
        ref_index=11,
        raw_text="Author (2024). Neural Attention Breakthrough. 10.1000/oa.2024.1",
        parsed=ParsedReferenceInfo(
            title="Neural Attention Breakthrough",
            doi="10.1000/oa.2024.1",
        ),
    )
    resolved_oa = await adapter.resolve_reference(ref_oa)
    assert resolved_oa.open_access_pdf_url == "https://oa.example.org/paper.pdf"
    assert resolved_oa.access_status == "open_access_pdf"
    assert resolved_oa.abstract == "OpenAlex abstract works."
    assert resolved_oa.citation_count == 128
    assert "OpenAlex" in resolved_oa.sources

    # Case B: DOI has no OA link anywhere -> arXiv exact title search resolves preprint PDF
    arxiv_atom_match = """<?xml version='1.0' encoding='UTF-8'?>
    <feed xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/" xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/1406.1078v3</id>
        <title>Learning Phrase Representations using RNN Encoder-Decoder for Statistical Machine Translation</title>
        <summary>In this paper, we propose a novel neural network model called RNN Encoder-Decoder.</summary>
        <published>2014-06-03T00:00:00Z</published>
        <author><name>Kyunghyun Cho</name></author>
        <link href="https://arxiv.org/pdf/1406.1078v3.pdf" rel="related" type="application/pdf" title="pdf"/>
      </entry>
    </feed>
    """

    async def mock_get_arxiv_title(self, url, *args, **kwargs):
        url_str = str(url)
        if "export.arxiv.org/api/query" in url_str:
            return httpx.Response(200, text=arxiv_atom_match)
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get_arxiv_title)
    ref_title = ExtractedReference(
        ref_index=12,
        raw_text="Kyunghyun Cho et al. Learning phrase representations using rnn encoder-decoder for statistical machine translation. EMNLP 2014.",
        parsed=ParsedReferenceInfo(
            title="Learning phrase representations using rnn encoder-decoder for statistical machine translation",
            authors=["Kyunghyun Cho"],
            year=2014,
            doi="10.5555/closed.2014.99",
        ),
    )
    resolved_title = await adapter.resolve_reference(ref_title)
    assert resolved_title.arxiv_id == "1406.1078v3"
    assert resolved_title.open_access_pdf_url == "https://arxiv.org/pdf/1406.1078v3.pdf"
    assert resolved_title.access_status == "open_access_pdf"
    assert "arXiv" in resolved_title.sources


@pytest.mark.asyncio
async def test_landing_url_promotion_neurips_and_pmlr():
    """Verify deterministic promotion of NeurIPS and PMLR landing URLs to canonical PDF URLs."""
    neurips_url = "https://proceedings.neurips.cc/paper/2016/hash/abc-Abstract.html"
    pmlr_url = "https://proceedings.mlr.press/v48/kaiser16.html"

    pdf_n, status_n = resolve_open_access_pdf_url(neurips_url)
    assert pdf_n == "https://proceedings.neurips.cc/paper/2016/file/abc-Paper.pdf"
    assert status_n == "open_access_pdf"

    pdf_p, status_p = resolve_open_access_pdf_url(pmlr_url)
    assert pdf_p == "https://proceedings.mlr.press/v48/kaiser16/kaiser16.pdf"
    assert status_p == "open_access_pdf"

    adapter = ExaAcademicResolverAdapter()
    ref_neurips = ExtractedReference(
        ref_index=13,
        raw_text=(
            "Kaiser & Bengio. (2016). Can active memory replace attention? "
            "https://proceedings.neurips.cc/paper/2016/hash/abc-Abstract.html"
        ),
        parsed=ParsedReferenceInfo(
            title="Can active memory replace attention?",
            authors=["Łukasz Kaiser", "Samy Bengio"],
            year=2016,
        ),
    )
    res_n = await adapter.resolve_reference(ref_neurips)
    assert (
        res_n.open_access_pdf_url == "https://proceedings.neurips.cc/paper/2016/file/abc-Paper.pdf"
    )
    assert res_n.access_status == "open_access_pdf"

    ref_pmlr = ExtractedReference(
        ref_index=14,
        raw_text=(
            "Kaiser et al. (2016). Neural GPUs learn algorithms. "
            "https://proceedings.mlr.press/v48/kaiser16.html"
        ),
        parsed=ParsedReferenceInfo(
            title="Neural GPUs learn algorithms",
            authors=["Łukasz Kaiser", "Ilya Sutskever"],
            year=2016,
        ),
    )
    res_p = await adapter.resolve_reference(ref_pmlr)
    assert res_p.open_access_pdf_url == "https://proceedings.mlr.press/v48/kaiser16/kaiser16.pdf"
    assert res_p.access_status == "open_access_pdf"


def test_title_author_year_match_accepts_subtitles_and_rejects_mismatch():
    """_reference_matches_candidate accepts subtitles with matching author/year and rejects mismatches."""
    # Subtitle match with matching author & year
    assert (
        _reference_matches_candidate(
            extracted_title="Gradient flow in recurrent nets",
            candidate_title=(
                "Gradient flow in recurrent nets: the difficulty of learning long-term dependencies"
            ),
            extracted_authors=["Schmidhuber"],
            candidate_authors=["Jürgen Schmidhuber", "Sepp Hochreiter"],
            extracted_year=2001,
            candidate_year=2001,
        )
        is True
    )

    # Complete title mismatch
    assert (
        _reference_matches_candidate(
            extracted_title="Gradient flow in recurrent nets",
            candidate_title="Attention is all you need",
            extracted_authors=["Schmidhuber"],
            candidate_authors=["Jürgen Schmidhuber"],
            extracted_year=2001,
            candidate_year=2001,
        )
        is False
    )

    # Author mismatch
    assert (
        _reference_matches_candidate(
            extracted_title="Gradient flow in recurrent nets",
            candidate_title=(
                "Gradient flow in recurrent nets: the difficulty of learning long-term dependencies"
            ),
            extracted_authors=["Schmidhuber"],
            candidate_authors=["Ashish Vaswani", "Noam Shazeer"],
            extracted_year=2001,
            candidate_year=2001,
        )
        is False
    )

    # Year mismatch (> 1 year difference)
    assert (
        _reference_matches_candidate(
            extracted_title="Gradient flow in recurrent nets",
            candidate_title=(
                "Gradient flow in recurrent nets: the difficulty of learning long-term dependencies"
            ),
            extracted_authors=["Schmidhuber"],
            candidate_authors=["Jürgen Schmidhuber"],
            extracted_year=2001,
            candidate_year=2015,
        )
        is False
    )


@pytest.mark.asyncio
async def test_cascade_resolves_via_s2_match_when_openalex_misses(monkeypatch: pytest.MonkeyPatch):
    """When OpenAlex misses, Semantic Scholar /paper/search/match resolves the open-access PDF."""

    async def mock_get(self, url, *args, **kwargs):
        url_str = str(url)
        if "api.openalex.org" in url_str:
            return httpx.Response(200, json={"results": []})
        if "api.semanticscholar.org/graph/v1/paper/search/match" in url_str:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "paperId": "s2_match_123",
                            "title": (
                                "Gradient flow in recurrent nets: the difficulty of learning "
                                "long-term dependencies"
                            ),
                            "authors": [{"name": "Jürgen Schmidhuber"}],
                            "year": 2001,
                            "openAccessPdf": {
                                "url": "https://s2.example.org/gradient_flow.pdf",
                                "status": "HYBRID",
                            },
                            "abstract": "We analyze gradient flow in recurrent neural networks.",
                            "citationCount": 350,
                            "externalIds": {"DOI": "10.1109/gradient.2001"},
                        }
                    ]
                },
            )
        if "export.arxiv.org" in url_str:
            return httpx.Response(200, text="<feed></feed>")
        if "dblp.org" in url_str:
            return httpx.Response(200, json={"result": {"hits": {}}})
        if "api.crossref.org" in url_str:
            return httpx.Response(200, json={"message": {"items": []}})
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=15,
        raw_text="Schmidhuber (2001). Gradient flow in recurrent nets.",
        parsed=ParsedReferenceInfo(
            title="Gradient flow in recurrent nets",
            authors=["Schmidhuber"],
            year=2001,
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert resolved.open_access_pdf_url == "https://s2.example.org/gradient_flow.pdf"
    assert resolved.access_status == "open_access_pdf"
    assert "Semantic Scholar" in resolved.sources
    assert resolved.citation_count == 350
    assert resolved.abstract == "We analyze gradient flow in recurrent neural networks."


@pytest.mark.asyncio
async def test_cascade_crossref_bibliog_unlocks_unpaywall_and_isolates_429(
    monkeypatch: pytest.MonkeyPatch,
):
    """Semantic Scholar 429 is isolated; Crossref discovers canonical DOI, Unpaywall provides PDF."""

    async def mock_get(self, url, *args, **kwargs):
        url_str = str(url)
        if "api.semanticscholar.org" in url_str:
            return httpx.Response(429, json={"message": "Too Many Requests"})
        if "api.openalex.org" in url_str:
            return httpx.Response(200, json={"results": []})
        if "export.arxiv.org" in url_str:
            return httpx.Response(200, text="<feed></feed>")
        if "dblp.org" in url_str:
            return httpx.Response(200, json={"result": {"hits": {}}})
        if "api.crossref.org" in url_str:
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "message": {
                        "items": [
                            {
                                "DOI": "10.1007/3-540-44668-0_13",
                                "title": [
                                    "Gradient Flow in Recurrent Nets: the Difficulty of "
                                    "Learning Long-Term Dependencies"
                                ],
                                "author": [{"family": "Schmidhuber", "given": "Jürgen"}],
                                "published": {"date-parts": [[2001]]},
                            }
                        ]
                    },
                },
            )
        if "api.unpaywall.org" in url_str:
            return httpx.Response(
                200,
                json={
                    "doi": "10.1007/3-540-44668-0_13",
                    "is_oa": True,
                    "best_oa_location": {
                        "url_for_pdf": "https://unpaywall.example.org/gradient_flow.pdf",
                        "url": "https://unpaywall.example.org/landing",
                    },
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=16,
        raw_text="Schmidhuber (2001). Gradient flow in recurrent nets.",
        parsed=ParsedReferenceInfo(
            title="Gradient flow in recurrent nets",
            authors=["Schmidhuber"],
            year=2001,
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert resolved.open_access_pdf_url == "https://unpaywall.example.org/gradient_flow.pdf"
    assert resolved.access_status == "open_access_pdf"
    assert "Unpaywall" in resolved.sources
    assert resolved.doi == "10.1007/3-540-44668-0_13"


@pytest.mark.asyncio
async def test_cascade_resolves_via_dblp_when_others_miss(monkeypatch: pytest.MonkeyPatch):
    """When other sources miss, DBLP publication with NeurIPS/arXiv ee URL resolves to PDF."""

    async def mock_get(self, url, *args, **kwargs):
        url_str = str(url)
        if "api.semanticscholar.org" in url_str:
            return httpx.Response(404)
        if "api.openalex.org" in url_str:
            return httpx.Response(200, json={"results": []})
        if "export.arxiv.org" in url_str:
            return httpx.Response(200, text="<feed></feed>")
        if "api.crossref.org" in url_str:
            return httpx.Response(200, json={"message": {"items": []}})
        if "dblp.org/search/publ/api" in url_str:
            return httpx.Response(
                200,
                json={
                    "result": {
                        "hits": {
                            "hit": [
                                {
                                    "info": {
                                        "title": "Can Active Memory Replace Attention?",
                                        "authors": {
                                            "author": [
                                                {"text": "Lukasz Kaiser"},
                                                {"text": "Samy Bengio"},
                                            ]
                                        },
                                        "year": "2016",
                                        "ee": (
                                            "https://proceedings.neurips.cc/paper/2016/hash/"
                                            "abc-Abstract.html"
                                        ),
                                    }
                                }
                            ]
                        }
                    }
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=17,
        raw_text="Kaiser & Bengio (2016). Can active memory replace attention?",
        parsed=ParsedReferenceInfo(
            title="Can active memory replace attention?",
            authors=["Lukasz Kaiser", "Samy Bengio"],
            year=2016,
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert (
        resolved.open_access_pdf_url
        == "https://proceedings.neurips.cc/paper/2016/file/abc-Paper.pdf"
    )
    assert resolved.access_status == "open_access_pdf"
    assert "DBLP" in resolved.sources


@pytest.mark.asyncio
async def test_resolve_reference_force_refresh_bypasses_cache():
    """Verify force_refresh=True re-resolves even when reference is already cached."""
    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=18,
        raw_text="Vaswani et al. Attention is all you need. arXiv:1706.03762",
        parsed=ParsedReferenceInfo(title="Attention is all you need", arxiv_id="1706.03762"),
    )
    res1 = await adapter.resolve_reference(ref)
    assert res1.access_status == "open_access_pdf"

    cached = adapter.cache.get_by_reference(ref)
    assert cached is not None
    cached.title = "Mutated Title In Cache"
    adapter.cache.set(cached, is_public=True)

    res_cached = await adapter.resolve_reference(ref, force_refresh=False)
    assert res_cached.title == "Mutated Title In Cache"

    res_fresh = await adapter.resolve_reference(ref, force_refresh=True)
    assert res_fresh.title == "Attention is all you need"


@pytest.mark.asyncio
async def test_query_helpers_smoke():
    """Verify provider query helpers are directly callable with safe defaults."""
    assert await query_unpaywall("") is None
    assert await query_semantic_scholar_by_title("") is None
    assert await query_crossref_bibliographic("") is None
    assert await query_dblp_by_title("") is None


@pytest.mark.asyncio
async def test_cascade_resolves_via_openalex_fallback_when_s2_misses(
    monkeypatch: pytest.MonkeyPatch,
):
    """When Semantic Scholar misses and OpenAlex exact title search is empty, OpenAlex title+author+year fallback resolves the OA PDF."""
    called_fallback = False

    async def mock_get(self, url, *args, **kwargs):
        nonlocal called_fallback
        url_str = str(url)
        # S2 misses
        if "api.semanticscholar.org" in url_str:
            return httpx.Response(404, json={"message": "Not found"})
        # OpenAlex exact title search returns empty
        if (
            "api.openalex.org/works?search=Deep%20Residual%20Learning%20for%20Image%20Recognition&"
            in url_str
        ):
            return httpx.Response(200, json={"results": []})
        # OpenAlex fallback query with title + first author surname + year
        if (
            "api.openalex.org/works?search=" in url_str
            and "he" in url_str.lower()
            and "2016" in url_str
        ):
            called_fallback = True
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Deep Residual Learning for Image Recognition",
                            "publication_year": 2016,
                            "authorships": [
                                {"author": {"display_name": "Kaiming He"}},
                                {"author": {"display_name": "Xiangyu Zhang"}},
                            ],
                            "open_access": {
                                "is_oa": True,
                                "oa_url": "https://openalex.example.org/resnet.pdf",
                            },
                            "best_oa_location": {
                                "pdf_url": "https://openalex.example.org/resnet.pdf",
                                "is_oa": True,
                            },
                            "ids": {
                                "doi": "https://doi.org/10.1109/cvpr.2016.90",
                            },
                            "abstract_inverted_index": {
                                "Deeper": [0],
                                "neural": [1],
                                "networks": [2],
                            },
                            "cited_by_count": 150000,
                            "primary_location": {
                                "landing_page_url": "https://doi.org/10.1109/cvpr.2016.90",
                            },
                        }
                    ]
                },
            )
        if "export.arxiv.org" in url_str:
            return httpx.Response(200, text="<feed></feed>")
        if "dblp.org" in url_str:
            return httpx.Response(200, json={"result": {"hits": {}}})
        if "api.crossref.org" in url_str:
            return httpx.Response(200, json={"message": {"items": []}})
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    adapter = ExaAcademicResolverAdapter()
    ref = ExtractedReference(
        ref_index=19,
        raw_text="He et al. (2016). Deep Residual Learning for Image Recognition.",
        parsed=ParsedReferenceInfo(
            title="Deep Residual Learning for Image Recognition",
            authors=["Kaiming He", "Xiangyu Zhang"],
            year=2016,
        ),
    )
    resolved = await adapter.resolve_reference(ref)
    assert called_fallback is True
    assert resolved.open_access_pdf_url == "https://openalex.example.org/resnet.pdf"
    assert resolved.access_status == "open_access_pdf"
    assert "OpenAlex" in resolved.sources
    assert resolved.doi == "10.1109/cvpr.2016.90"
    assert resolved.citation_count == 150000
    assert resolved.abstract == "Deeper neural networks"
