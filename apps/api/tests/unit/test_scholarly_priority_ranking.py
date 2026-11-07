import pytest
from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter
from core.ports.scholarly_search import ScholarlyPaperSearchResult


@pytest.mark.asyncio
async def test_scholarly_ranking_exact_6_tier_hierarchy(monkeypatch: pytest.MonkeyPatch):
    """Verifies strict 6-tier priority hierarchy:
    Tier 1: Peer-Reviewed + arXiv Open Access PDF
    Tier 2: Peer-Reviewed + Publisher Open Access PDF
    Tier 3: High-Relevance arXiv Preprints (Open Access PDF)
    Tier 4: Peer-Reviewed Abstract-Only (Closed Access)
    Tier 5: General Open Access PDF (Unvetted)
    Tier 6: Blacklisted / Filtered Out (Junk, Blogs, Review summaries)
    """
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="mock-key")

    tier1_paper = ScholarlyPaperSearchResult(
        title="Attention Is All You Need",
        authors=["Vaswani et al."],
        publication_year=2017,
        venue="NeurIPS 2017",
        doi="10.48550/arXiv.1706.03762",
        arxiv_id="1706.03762",
        abstract="The dominant sequence transduction models are based on complex recurrent or convolutional neural networks. We propose the Transformer, based solely on attention mechanisms.",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/1706.03762.pdf",
        is_peer_reviewed=True,
    )

    tier2_paper = ScholarlyPaperSearchResult(
        title="Deep Residual Learning for Image Recognition",
        authors=["He et al."],
        publication_year=2016,
        venue="CVPR 2016",
        doi="10.1109/CVPR.2016.90",
        arxiv_id=None,
        abstract="Deeper neural networks are more difficult to train. We present a residual learning framework to ease the training of networks that are substantially deeper than those used previously.",
        access_status="open_access_pdf",
        pdf_url="https://ieeexplore.ieee.org/stamp/stamp.jsp?arnumber=7780459",
        is_peer_reviewed=True,
    )

    tier3_paper = ScholarlyPaperSearchResult(
        title="A Transformer with Stack Attention",
        authors=["Li et al."],
        publication_year=2024,
        venue="arXiv",
        doi="10.48550/arXiv.2405.04515",
        arxiv_id="2405.04515",
        abstract="Natural languages are believed to be context sensitive. We explore stack attention mechanisms for transformer networks.",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2405.04515.pdf",
        is_peer_reviewed=False,
    )

    tier4_paper = ScholarlyPaperSearchResult(
        title="A general theoretical paradigm for preference learning",
        authors=["Vance et al."],
        publication_year=2024,
        venue="Nature Machine Intelligence",
        doi="10.1038/s42256-024-00800-x",
        arxiv_id=None,
        abstract="Preference optimization has become the standard technique for aligning modern artificial intelligence models. Here we present a rigorous theoretical paradigm.",
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=True,
    )

    tier5_paper = ScholarlyPaperSearchResult(
        title="Survey of Attention Variants on Web Platforms",
        authors=["Unknown Author"],
        publication_year=2023,
        venue="Technical Report",
        doi=None,
        arxiv_id=None,
        abstract="This comprehensive technical report surveys open access implementations of attention variants across various open source web platforms and benchmark datasets.",
        access_status="open_access_pdf",
        pdf_url="https://example-university.edu/papers/attention_survey.pdf",
        is_peer_reviewed=False,
    )

    tier6_blog = ScholarlyPaperSearchResult(
        title="Reviews: Attention is All you Need",
        authors=["Blogger"],
        publication_year=2024,
        venue="Web Blog",
        doi=None,
        arxiv_id=None,
        abstract="Short summary note of the attention paper.",
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=False,
    )

    tier6_junk = ScholarlyPaperSearchResult(
        title="Random unverified note",
        authors=[],
        publication_year=None,
        venue=None,
        doi=None,
        arxiv_id=None,
        abstract="Tiny note",
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=False,
    )

    # Mock candidate sources returning these mixed items
    async def mock_search_exa(query: str, limit: int = 10, **kwargs):
        return [tier6_blog, tier6_junk, tier5_paper, tier2_paper]

    async def mock_search_arxiv(query: str, limit: int = 10, *args, **kwargs):
        return [tier3_paper]

    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv, raising=False)
    monkeypatch.setattr(adapter, "_match_curated_papers", lambda q: [tier1_paper, tier4_paper])

    results = await adapter.search("Attention", limit=10)

    # 1. Tier 6 junk and blogs must be filtered out completely
    titles = [p.title for p in results]
    assert "Reviews: Attention is All you Need" not in titles
    assert "Random unverified note" not in titles

    # 2. Results must match strict tier order: Tier 1 -> Tier 2 -> Tier 3 -> Tier 4 -> Tier 5
    assert results[0].title == "Attention Is All You Need"  # Tier 1
    assert results[1].title == "Deep Residual Learning for Image Recognition"  # Tier 2
    assert results[2].title == "A Transformer with Stack Attention"  # Tier 3
    assert results[3].title == "A general theoretical paradigm for preference learning"  # Tier 4
    assert results[4].title == "Survey of Attention Variants on Web Platforms"  # Tier 5


@pytest.mark.asyncio
async def test_scholarly_deduplication_preserves_curated_peer_reviewed(
    monkeypatch: pytest.MonkeyPatch,
):
    """Verifies that an unvetted/incomplete Exa result does not shadow or overwrite
    a high-quality curated peer-reviewed paper with the same title."""
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="mock-key")

    low_quality_exa = ScholarlyPaperSearchResult(
        title="Attention Is All You Need",
        authors=["Vaswani"],
        publication_year=2017,
        venue=None,
        doi=None,
        arxiv_id=None,
        abstract="Short snippet from blog or web crawler.",
        access_status="open_access_pdf",
        pdf_url="https://pdfs.semanticscholar.org/random.pdf",
        is_peer_reviewed=False,
    )

    async def mock_search_exa(query: str, limit: int = 10, **kwargs):
        return [low_quality_exa]

    async def mock_search_arxiv(query: str, limit: int = 10, *args, **kwargs):
        return []

    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv, raising=False)

    results = await adapter.search("Attention Is All You Need", limit=5)

    assert len(results) >= 1
    top = results[0]
    assert top.title == "Attention Is All You Need"
    # Must preserve the peer-reviewed status, venue, and official arXiv ID
    assert top.is_peer_reviewed is True
    assert top.venue == "NeurIPS 2017"
    assert top.arxiv_id == "1706.03762"
    assert top.pdf_url == "https://arxiv.org/pdf/1706.03762.pdf"


@pytest.mark.asyncio
async def test_scholarly_deduplication_merges_arxiv_pdf_with_peer_reviewed_metadata(
    monkeypatch: pytest.MonkeyPatch,
):
    """Verifies that when an arXiv candidate (having open access PDF) is merged with a
    subsequent peer-reviewed metadata record (lacking PDF), the resulting paper preserves
    both the peer-reviewed status AND the open access PDF URL, promoting it to Tier 1."""
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="mock-key")

    arxiv_candidate = ScholarlyPaperSearchResult(
        title="Emergent Abilities of Large Language Models",
        authors=["Jason Wei"],
        publication_year=2022,
        venue="arXiv",
        doi=None,
        arxiv_id="2206.07682",
        abstract="Large language models exhibit emergent abilities that are not present in smaller models.",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2206.07682.pdf",
        is_peer_reviewed=False,
    )

    peer_reviewed_exa = ScholarlyPaperSearchResult(
        title="Emergent Abilities of Large Language Models",
        authors=["Jason Wei", "Yi Tay", "Rishi Bommasani"],
        publication_year=2022,
        venue="Transactions on Machine Learning Research",
        doi="10.48550/arXiv.2206.07682",
        arxiv_id="2206.07682",
        abstract="Large language models exhibit emergent abilities that are not present in smaller models.",
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=True,
    )

    async def mock_search_arxiv(query: str, limit: int = 10, *args, **kwargs):
        return [arxiv_candidate]

    async def mock_search_exa(query: str, limit: int = 10, **kwargs):
        return [peer_reviewed_exa]

    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv, raising=False)
    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)

    results = await adapter.search("Emergent Abilities of Large Language Models", limit=5)

    assert len(results) == 1
    top = results[0]
    assert top.title == "Emergent Abilities of Large Language Models"
    assert top.is_peer_reviewed is True
    assert top.venue == "Transactions on Machine Learning Research"
    assert top.arxiv_id == "2206.07682"
    # PDF URL and open_access_pdf status must NOT be dropped!
    assert top.pdf_url == "https://arxiv.org/pdf/2206.07682.pdf"
    assert top.access_status == "open_access_pdf"
    assert adapter._get_tier(top) == 1


@pytest.mark.asyncio
async def test_scholarly_tier6_candidates_are_filtered_out(monkeypatch: pytest.MonkeyPatch):
    """Verifies that candidates categorized under Tier 6 (e.g. non-peer-reviewed abstract-only
    or unvetted web PDFs with abstract < 150 chars or missing authors) are excluded from final results."""
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key="mock-key")

    tier6_candidate1 = ScholarlyPaperSearchResult(
        title="Unverified Web Note on Optimization",
        authors=[],  # Missing authors -> fails Tier 5
        publication_year=2023,
        venue="Web",
        doi=None,
        arxiv_id=None,
        abstract="A short blog note about Adam optimizer." * 5,  # > 150 chars but no author
        access_status="open_access_pdf",
        pdf_url="https://personalblog.org/opt.pdf",
        is_peer_reviewed=False,
    )

    tier6_candidate2 = ScholarlyPaperSearchResult(
        title="Short Abstract Web Scraping",
        authors=["John Doe"],
        publication_year=2024,
        venue="Web",
        doi=None,
        arxiv_id=None,
        abstract="Very short abstract.",  # < 150 chars -> fails Tier 5
        access_status="open_access_pdf",
        pdf_url="https://randomweb.org/short.pdf",
        is_peer_reviewed=False,
    )

    tier6_candidate3 = ScholarlyPaperSearchResult(
        title="Closed Access Unreviewed Note",
        authors=["John Doe"],
        publication_year=2024,
        venue="Web",
        doi=None,
        arxiv_id=None,
        abstract="A valid length abstract for an unreviewed note without any PDF link." * 4,
        access_status="abstract_only",
        pdf_url=None,
        is_peer_reviewed=False,
    )

    async def mock_search_arxiv(query: str, limit: int = 10, *args, **kwargs):
        return []

    async def mock_search_exa(query: str, limit: int = 10, **kwargs):
        return [tier6_candidate1, tier6_candidate2, tier6_candidate3]

    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv, raising=False)
    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)

    results = await adapter.search("optimization", limit=5)
    # None of the Tier 6 candidates should leak into the final results
    for p in results:
        assert adapter._get_tier(p) < 6


@pytest.mark.asyncio
async def test_scholarly_tier3_relevance_beats_newest_year(monkeypatch: pytest.MonkeyPatch):
    """In Tier 3 (arXiv preprints), papers with higher title relevance must rank
    above newly published irrelevant/tangential papers, terminating blind 'year desc' ordering."""
    adapter = ScholarlySearchAdapter(timeout_seconds=5.0, exa_api_key=None)

    tangential_2024 = ScholarlyPaperSearchResult(
        title="A Transformer with Stack Attention in Cellular Networks",
        authors=["Alice"],
        publication_year=2024,
        venue="arXiv",
        doi="10.48550/arXiv.2405.00001",
        arxiv_id="2405.00001",
        abstract="We investigate cellular networks and wireless channels with stack attention.",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2405.00001.pdf",
        is_peer_reviewed=False,
    )

    highly_relevant_2020 = ScholarlyPaperSearchResult(
        title="Attention Mechanism in Deep Learning: A Survey",
        authors=["Bob"],
        publication_year=2020,
        venue="arXiv",
        doi="10.48550/arXiv.2001.00002",
        arxiv_id="2001.00002",
        abstract="A thorough survey on attention mechanisms across deep learning paradigms.",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2001.00002.pdf",
        is_peer_reviewed=False,
    )

    async def mock_search_arxiv(query: str, limit: int = 10, *args, **kwargs):
        return [tangential_2024, highly_relevant_2020]

    async def mock_search_exa(query: str, limit: int = 10, *args, **kwargs):
        return []

    monkeypatch.setattr(adapter, "_search_arxiv_api", mock_search_arxiv, raising=False)
    monkeypatch.setattr(adapter, "_search_exa", mock_search_exa)
    monkeypatch.setattr(adapter, "_match_curated_papers", lambda q: [])

    results = await adapter.search("Attention Mechanism Survey", limit=5)

    assert len(results) == 2
    # The 2020 survey has high title overlap with query 'Attention Mechanism Survey'
    # so it must beat the 2024 cellular network paper despite being older
    assert results[0].title == "Attention Mechanism in Deep Learning: A Survey"
    assert results[1].title == "A Transformer with Stack Attention in Cellular Networks"
