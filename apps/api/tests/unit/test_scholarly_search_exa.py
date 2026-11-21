import httpx
import pytest
from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter

SAMPLE_EXA_RESPONSE = {
    "results": [
        {
            "title": "High-Resolution Image Synthesis with Latent Diffusion Models",
            "url": "https://arxiv.org/abs/2112.10752",
            "publishedDate": "2022-04-13T00:00:00.000Z",
            "author": "Robin Rombach, Andreas Blattmann, Dominik Lorenz",
            "text": (
                "By decomposing the image formation process into a sequential application "
                "of denoising autoencoders, diffusion models (DMs) achieve state-of-the-art "
                "synthesis results on image data and beyond."
            ),
            "highlights": [
                "Latent diffusion models achieve state-of-the-art synthesis.",
                "Near-lossless latent space training enables efficient high-resolution generation.",
            ],
        },
        {
            "title": "Deep Residual Learning for Image Recognition",
            "url": "https://doi.org/10.1109/CVPR.2016.90",
            "publishedDate": "2016-06-27",
            "author": ["Kaiming He", "Xiangyu Zhang"],
            "text": (
                "Deeper neural networks are more difficult to train. We present a residual "
                "learning framework to ease the training of networks that are substantially "
                "deeper than those used previously."
            ),
            "highlights": ["We present a residual learning framework."],
        },
    ]
}

SAMPLE_ARXIV_DIFFUSION_ATOM = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/" xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2006.11239v2</id>
    <title>Denoising Diffusion Probabilistic Models</title>
    <summary>We present high quality image synthesis results using diffusion probabilistic models...</summary>
    <published>2020-06-19T00:00:00Z</published>
    <author><name>Jonathan Ho</name></author>
    <author><name>Ajay Jain</name></author>
    <author><name>Pieter Abbeel</name></author>
    <link href="https://arxiv.org/pdf/2006.11239.pdf" rel="related" type="application/pdf" title="pdf"/>
  </entry>
</feed>
"""


@pytest.mark.asyncio
async def test_search_exa_success_parses_results(monkeypatch: pytest.MonkeyPatch):
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0)

    captured_request = {}

    async def mock_post(self, url, *args, **kwargs):
        captured_request["url"] = str(url)
        captured_request["headers"] = kwargs.get("headers", {})
        captured_request["json"] = kwargs.get("json", {})
        return httpx.Response(200, json=SAMPLE_EXA_RESPONSE)

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    results = await adapter._search_exa(
        query="diffusion models",
        limit=5,
        api_key="test-exa-key-12345",
    )

    # 1. Verify HTTP request contract
    assert captured_request["url"] == "https://api.exa.ai/search"
    assert captured_request["headers"].get("x-api-key") == "test-exa-key-12345"
    assert captured_request["headers"].get("Content-Type") == "application/json"
    payload = captured_request["json"]
    assert payload["query"] == "diffusion models"
    assert payload["numResults"] == 5
    assert payload["type"] == "neural"
    assert payload["useAutoprompt"] is True
    assert payload["category"] == "research paper"

    # 2. Verify parsed entities
    assert len(results) == 2

    # Item 1: arXiv paper
    p1 = results[0]
    assert p1.title == "High-Resolution Image Synthesis with Latent Diffusion Models"
    assert p1.authors == ["Robin Rombach", "Andreas Blattmann", "Dominik Lorenz"]
    assert p1.publication_year == 2022
    assert p1.arxiv_id == "2112.10752"
    assert p1.pdf_url == "https://arxiv.org/pdf/2112.10752.pdf"
    assert p1.access_status == "open_access_pdf"
    assert p1.is_peer_reviewed is False
    assert "By decomposing the image formation process" in (p1.abstract or "")

    # Item 2: IEEE DOI paper
    p2 = results[1]
    assert p2.title == "Deep Residual Learning for Image Recognition"
    assert p2.authors == ["Kaiming He", "Xiangyu Zhang"]
    assert p2.publication_year == 2016
    assert p2.doi == "10.1109/CVPR.2016.90"
    assert p2.is_peer_reviewed is True
    assert p2.access_status == "abstract_only"
    assert p2.pdf_url is None
    assert "Deeper neural networks are more difficult" in (p2.abstract or "")


@pytest.mark.asyncio
async def test_search_exa_missing_api_key_returns_empty(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    try:
        from api.core.config import settings

        monkeypatch.setattr(settings, "EXA_API_KEY", None)
    except Exception:
        pass
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key=None)

    called = False

    async def mock_post(self, url, *args, **kwargs):
        nonlocal called
        called = True
        return httpx.Response(200, json=SAMPLE_EXA_RESPONSE)

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    results = await adapter._search_exa("diffusion models", limit=5)
    assert results == []
    assert not called


@pytest.mark.asyncio
async def test_search_exa_http_error_falls_back_gracefully(monkeypatch: pytest.MonkeyPatch):
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")

    # 1. Connection Timeout
    async def mock_post_timeout(self, url, *args, **kwargs):
        raise httpx.ConnectTimeout("Exa upstream timed out")

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post_timeout)
    results_timeout = await adapter._search_exa("diffusion models", limit=5)
    assert results_timeout == []

    # 2. HTTP 500 Server Error
    async def mock_post_500(self, url, *args, **kwargs):
        return httpx.Response(500, text="Internal Server Error")

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post_500)
    results_500 = await adapter._search_exa("diffusion models", limit=5)
    assert results_500 == []


@pytest.mark.asyncio
async def test_search_integrates_exa_and_arxiv(monkeypatch: pytest.MonkeyPatch):
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")

    # Mock Exa POST
    async def mock_post(self, url, *args, **kwargs):
        if "exa.ai" in str(url):
            return httpx.Response(200, json=SAMPLE_EXA_RESPONSE)
        return httpx.Response(404)

    # Mock arXiv GET
    async def mock_get(self, url, *args, **kwargs):
        if "arxiv.org" in str(url):
            return httpx.Response(200, text=SAMPLE_ARXIV_DIFFUSION_ATOM)
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    results = await adapter.search("diffusion models", limit=5)

    assert len(results) >= 2
    titles = [r.title for r in results]
    assert "High-Resolution Image Synthesis with Latent Diffusion Models" in titles
    assert "Denoising Diffusion Probabilistic Models" in titles

    # Open-access arXiv PDFs should rank before abstract-only entries
    assert results[0].access_status == "open_access_pdf"
    assert results[-1].title == "Deep Residual Learning for Image Recognition"


@pytest.mark.asyncio
async def test_search_papers_executes_exa_and_arxiv_concurrently_via_gather(
    monkeypatch: pytest.MonkeyPatch,
):
    import asyncio

    from core.ports.scholarly_search import ScholarlyPaperSearchResult

    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")
    gather_called = False
    original_gather = asyncio.gather

    async def spy_gather(*coros, **kwargs):
        nonlocal gather_called
        if len(coros) == 2 and kwargs.get("return_exceptions") is True:
            gather_called = True
        return await original_gather(*coros, **kwargs)

    async def mock_search_exa(query: str, limit: int = 10, api_key: str | None = None):
        await asyncio.sleep(0.01)
        return [
            ScholarlyPaperSearchResult(
                title="Exa Concurrent Diffusion Paper",
                authors=["Alice"],
                publication_year=2024,
                venue="NeurIPS",
                doi="10.1000/neurips.2024.1",
                arxiv_id="2401.00001",
                abstract="A detailed study of concurrent diffusion models with theoretical guarantees and empirical validation across benchmarks.",
                access_status="open_access_pdf",
                pdf_url="https://arxiv.org/pdf/2401.00001.pdf",
                is_peer_reviewed=True,
            )
        ]

    async def mock_search_arxiv_api(
        clean_query: str,
        limit: int = 10,
        year_from: int | None = None,
        open_access_only: bool = False,
        **kwargs,
    ):
        await asyncio.sleep(0.01)
        return [
            ScholarlyPaperSearchResult(
                title="ArXiv Concurrent Diffusion Paper",
                authors=["Bob"],
                publication_year=2023,
                venue="arXiv",
                doi="10.48550/arXiv.2301.00002",
                arxiv_id="2301.00002",
                abstract="An arXiv preprint investigating diffusion architectures for fast sampling in high dimensional spaces.",
                access_status="open_access_pdf",
                pdf_url="https://arxiv.org/pdf/2301.00002.pdf",
                is_peer_reviewed=False,
            )
        ]

    monkeypatch.setattr(asyncio, "gather", spy_gather)
    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv_api, raising=False)

    results = await adapter.search_papers("concurrent diffusion models", limit=5)

    assert gather_called is True
    assert len(results) == 2
    assert results[0].title == "Exa Concurrent Diffusion Paper"
    assert results[1].title == "ArXiv Concurrent Diffusion Paper"


@pytest.mark.asyncio
async def test_search_papers_ranks_open_access_peer_reviewed_first(
    monkeypatch: pytest.MonkeyPatch,
):
    from core.ports.scholarly_search import ScholarlyPaperSearchResult

    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")

    async def mock_search_exa(query: str, limit: int = 10, api_key: str | None = None):
        return [
            ScholarlyPaperSearchResult(
                title="Graph Neural Networks Abstract Only Peer Reviewed",
                authors=["Author 1"],
                publication_year=2024,
                venue="Nature",
                doi="10.1038/s41586-024-00001-1",
                arxiv_id=None,
                abstract="Peer reviewed paper in Nature but without an open access PDF link available for direct reading.",
                access_status="abstract_only",
                pdf_url=None,
                is_peer_reviewed=True,
            ),
            ScholarlyPaperSearchResult(
                title="Graph Neural Networks Preprint With PDF",
                authors=["Author 2"],
                publication_year=2024,
                venue="arXiv",
                doi="10.48550/arXiv.2402.00002",
                arxiv_id="2402.00002",
                abstract="Open access preprint with direct arXiv PDF but not yet peer reviewed in a conference or journal.",
                access_status="open_access_pdf",
                pdf_url="https://arxiv.org/pdf/2402.00002.pdf",
                is_peer_reviewed=False,
            ),
            ScholarlyPaperSearchResult(
                title="Graph Neural Networks Peer Reviewed With Open Access PDF",
                authors=["Author 3"],
                publication_year=2023,
                venue="ICML 2023",
                doi="10.5555/icml.2023.100",
                arxiv_id="2306.00100",
                abstract="Both peer reviewed at ICML and providing a direct open access PDF link for immediate verification.",
                access_status="open_access_pdf",
                pdf_url="https://arxiv.org/pdf/2306.00100.pdf",
                is_peer_reviewed=True,
            ),
        ]

    async def mock_search_arxiv_api(*args, **kwargs):
        return []

    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv_api, raising=False)

    results = await adapter.search_papers("Graph Neural Networks", limit=10)

    assert [r.title for r in results] == [
        "Graph Neural Networks Peer Reviewed With Open Access PDF",
        "Graph Neural Networks Preprint With PDF",
        "Graph Neural Networks Abstract Only Peer Reviewed",
    ]


@pytest.mark.asyncio
async def test_search_papers_ranks_arxiv_pdf_above_generic_open_access_pdf(
    monkeypatch: pytest.MonkeyPatch,
):
    from core.ports.scholarly_search import ScholarlyPaperSearchResult

    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")

    async def mock_search_exa(query: str, limit: int = 10, api_key: str | None = None):
        return [
            ScholarlyPaperSearchResult(
                title="Quantum Error Correction Generic Open Access PDF",
                authors=["Author A"],
                publication_year=2024,
                venue="IEEE Quantum",
                doi="10.1109/TQE.2024.111",
                arxiv_id=None,
                abstract="Open access peer reviewed paper hosted on generic publisher domain without arXiv identifier.",
                access_status="open_access_pdf",
                pdf_url="https://ieeexplore.ieee.org/stamp/111.pdf",
                is_peer_reviewed=True,
            ),
            ScholarlyPaperSearchResult(
                title="Quantum Error Correction ArXiv Open Access PDF",
                authors=["Author B"],
                publication_year=2024,
                venue="IEEE Quantum",
                doi="10.1109/TQE.2024.222",
                arxiv_id="2403.00222",
                abstract="Open access peer reviewed paper with direct arxiv.org PDF link for reliable zero-to-reading ingestion.",
                access_status="open_access_pdf",
                pdf_url="https://arxiv.org/pdf/2403.00222.pdf",
                is_peer_reviewed=True,
            ),
        ]

    async def mock_search_arxiv_api(*args, **kwargs):
        return []

    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv_api, raising=False)

    results = await adapter.search_papers("Quantum Error Correction", limit=10)

    assert [r.title for r in results] == [
        "Quantum Error Correction ArXiv Open Access PDF",
        "Quantum Error Correction Generic Open Access PDF",
    ]


@pytest.mark.asyncio
async def test_search_papers_filters_unverified_junk_entries(
    monkeypatch: pytest.MonkeyPatch,
):
    from core.ports.scholarly_search import ScholarlyPaperSearchResult

    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")

    async def mock_search_exa(query: str, limit: int = 10, api_key: str | None = None):
        return [
            ScholarlyPaperSearchResult(
                title="Sparse Autoencoders Junk Blog Post",
                authors=[],
                publication_year=2024,
                venue=None,
                doi=None,
                arxiv_id=None,
                abstract="Short stub.",
                access_status="abstract_only",
                pdf_url=None,
                is_peer_reviewed=False,
            ),
            ScholarlyPaperSearchResult(
                title="Sparse Autoencoders for Mechanistic Interpretability",
                authors=["Chris Olah"],
                publication_year=2024,
                venue="arXiv",
                doi="10.48550/arXiv.2405.12345",
                arxiv_id="2405.12345",
                abstract="We train sparse autoencoders on language model activations to extract monosemantic features reliably.",
                access_status="open_access_pdf",
                pdf_url="https://arxiv.org/pdf/2405.12345.pdf",
                is_peer_reviewed=False,
            ),
        ]

    async def mock_search_arxiv_api(*args, **kwargs):
        return []

    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv_api, raising=False)

    results = await adapter.search_papers("Sparse Autoencoders", limit=10)

    assert len(results) == 1
    assert results[0].title == "Sparse Autoencoders for Mechanistic Interpretability"


@pytest.mark.asyncio
async def test_search_papers_hits_ttl_cache_on_repeated_queries(
    monkeypatch: pytest.MonkeyPatch,
):
    from core.ports.scholarly_search import ScholarlyPaperSearchResult

    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")
    exa_calls = 0
    arxiv_calls = 0

    async def mock_search_exa(query: str, limit: int = 10, api_key: str | None = None):
        nonlocal exa_calls
        exa_calls += 1
        return [
            ScholarlyPaperSearchResult(
                title="Cached State Space Models Paper",
                authors=["Albert Gu", "Tri Dao"],
                publication_year=2024,
                venue="COLM",
                doi="10.1000/colm.2024.1",
                arxiv_id="2312.00752",
                abstract="Linear-time sequence modeling with selective state spaces achieving strong language modeling performance.",
                access_status="open_access_pdf",
                pdf_url="https://arxiv.org/pdf/2312.00752.pdf",
                is_peer_reviewed=True,
            )
        ]

    async def mock_search_arxiv_api(*args, **kwargs):
        nonlocal arxiv_calls
        arxiv_calls += 1
        return []

    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv_api, raising=False)

    first = await adapter.search_papers("State Space Models", limit=5)
    second = await adapter.search_papers("  state space models  ", limit=5)

    assert len(first) == 1
    assert len(second) == 1
    assert first[0].title == "Cached State Space Models Paper"
    assert second[0].title == "Cached State Space Models Paper"
    assert exa_calls == 1
    assert arxiv_calls == 1


@pytest.mark.asyncio
async def test_scholarly_search_integrates_openalex_and_enriches_acl_doi(
    monkeypatch: pytest.MonkeyPatch,
):
    """Verify OpenAlex parsing and ACL DOI enrichment during search."""
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="test-key")

    acl_exa_item = {
        "title": "Learning Source Phrase Representations for Neural Machine Translation",
        "url": "https://doi.org/10.18653/v1/2020.acl-main.37",
        "author": "Hongfei Xu, Josef van Genabith",
        "publishedDate": "2020-07-01",
        "text": "Neural machine translation phrase study.",
    }
    parsed_acl = ScholarlySearchAdapter._parse_exa_item(acl_exa_item)
    assert parsed_acl is not None
    assert parsed_acl.doi == "10.18653/v1/2020.acl-main.37"
    assert parsed_acl.pdf_url == "https://aclanthology.org/2020.acl-main.37.pdf"
    assert parsed_acl.access_status == "open_access_pdf"

    sample_openalex_payload = {
        "results": [
            {
                "title": "Empirical Evaluation of Gated Recurrent Neural Networks on Sequence Modeling",
                "publication_year": 2014,
                "doi": "https://doi.org/10.48550/arxiv.1412.3555",
                "cited_by_count": 4500,
                "ids": {"arxiv": "https://arxiv.org/abs/1412.3555"},
                "open_access": {"is_oa": True, "oa_url": "https://arxiv.org/pdf/1412.3555.pdf"},
                "best_oa_location": {
                    "pdf_url": "https://arxiv.org/pdf/1412.3555.pdf",
                    "source": {"display_name": "arXiv"},
                },
                "authorships": [
                    {"author": {"display_name": "Junyoung Chung"}},
                    {"author": {"display_name": "Caglar Gulcehre"}},
                ],
                "abstract_inverted_index": {
                    "We": [0],
                    "compare": [1],
                    "gated": [2],
                    "recurrent": [3],
                    "units.": [4],
                },
            }
        ]
    }

    async def mock_get(self, url, *args, **kwargs):
        if "api.openalex.org/works" in str(url):
            return httpx.Response(200, json=sample_openalex_payload)
        return httpx.Response(404)

    async def mock_search_exa(*args, **kwargs):
        return []

    async def mock_search_arxiv(*args, **kwargs):
        return []

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)
    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv, raising=False)

    results = await adapter.search(
        "Empirical Evaluation of Gated Recurrent Neural Networks", limit=5
    )
    assert len(results) >= 1
    top = results[0]
    assert (
        top.title == "Empirical Evaluation of Gated Recurrent Neural Networks on Sequence Modeling"
    )
    assert top.pdf_url == "https://arxiv.org/pdf/1412.3555.pdf"
    assert top.access_status == "open_access_pdf"
    assert top.citation_count == 4500
    assert top.abstract == "We compare gated recurrent units."
