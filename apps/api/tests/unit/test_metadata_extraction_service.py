"""Unit tests for 3-Tier Metadata Extraction Service."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from api.services.metadata_extraction_service import ExtractedMetadata, MetadataExtractionService


@pytest.mark.asyncio
async def test_extract_tier1_pdf_xmp_metadata():
    service = MetadataExtractionService()
    # Mock PDF bytes with title and author metadata
    pdf_bytes = b"%PDF-1.4 mock pdf header"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {
            "title": "Attention Is All You Need",
            "author": "Ashish Vaswani, Noam Shazeer",
            "creationDate": "D:20170612",
        }
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = "Attention Is All You Need\nAshish Vaswani\n2017"

        result = await service.extract_paper_metadata(pdf_bytes, "vaswani2017.pdf")
        assert result.title == "Attention Is All You Need"
        assert "Ashish Vaswani" in result.authors
        assert result.publication_year == 2017
        assert result.tier_used == 1


@pytest.mark.asyncio
async def test_extract_tier2_arxiv_regex():
    service = MetadataExtractionService()
    pdf_bytes = b"%PDF-1.4 mock"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {}
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = (
            "arXiv:2305.18290v2 [cs.LG] 12 Jun 2023\nDirect Preference Optimization"
        )

        with patch.object(service, "_resolve_arxiv_id", new_callable=AsyncMock) as mock_arxiv:
            mock_arxiv.return_value = ExtractedMetadata(
                title="Direct Preference Optimization",
                authors=["Rafael Rafailov", "Archit Sharma"],
                publication_year=2023,
                arxiv_id="2305.18290",
                tier_used=2,
            )
            result = await service.extract_paper_metadata(pdf_bytes, "paper.pdf")
            assert result.publication_year == 2023
            assert "Rafael Rafailov" in result.authors
            assert result.tier_used == 2


@pytest.mark.asyncio
async def test_extract_tier2_doi_regex():
    service = MetadataExtractionService()
    pdf_bytes = b"%PDF-1.4 mock"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {}
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = "doi: 10.1145/3318464.3389700\nProceedings of ACM SIGMOD"

        with patch.object(service, "_resolve_doi", new_callable=AsyncMock) as mock_doi:
            mock_doi.return_value = ExtractedMetadata(
                title="Accelerating Database Analytics",
                authors=["Jane Doe", "John Smith"],
                publication_year=2020,
                doi="10.1145/3318464.3389700",
                tier_used=2,
            )
            result = await service.extract_paper_metadata(pdf_bytes, "acm.pdf")
            assert result.title == "Accelerating Database Analytics"
            assert "Jane Doe" in result.authors
            assert result.publication_year == 2020
            assert result.tier_used == 2


@pytest.mark.asyncio
async def test_extract_tier3_llm_fallback():
    mock_openai = MagicMock()
    mock_resp = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = '{"title": "Deep Residual Learning", "authors": ["Kaiming He", "Xiangyu Zhang"], "publication_year": 2016}'
    mock_resp.choices = [mock_choice]
    mock_openai.chat.completions.create = AsyncMock(return_value=mock_resp)

    service = MetadataExtractionService(openai_client=mock_openai)
    pdf_bytes = b"%PDF-1.4 mock"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {}
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = (
            "Deep Residual Learning for Image Recognition\nKaiming He Xiangyu Zhang"
        )

        result = await service.extract_paper_metadata(pdf_bytes, "resnet.pdf")
        assert result.title == "Deep Residual Learning"
        assert "Kaiming He" in result.authors
        assert result.publication_year == 2016
        assert result.tier_used == 3


@pytest.mark.asyncio
async def test_extract_sync_tiers_returns_tier1_or_tier2_without_calling_llm():
    service = MetadataExtractionService()
    pdf_bytes = b"%PDF-1.4 mock"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {
            "title": "Language Models are Few-Shot Learners",
            "author": "Tom B. Brown, Benjamin Mann",
            "creationDate": "D:20200528",
        }
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = "Language Models are Few-Shot Learners"

        # Test both instance call and classmethod call
        result1 = await service.extract_sync_tiers(pdf_bytes, "gpt3.pdf")
        assert result1.title == "Language Models are Few-Shot Learners"
        assert "Tom B. Brown" in result1.authors
        assert result1.publication_year == 2020

        result2 = await MetadataExtractionService.extract_sync_tiers([pdf_bytes], "gpt3.pdf")
        assert result2.title == "Language Models are Few-Shot Learners"
        assert result2.publication_year == 2020


@pytest.mark.asyncio
async def test_extract_paper_metadata_graceful_malformed_pdf():
    service = MetadataExtractionService()
    # Completely corrupted bytes
    pdf_bytes = b"not a pdf at all"
    result = await service.extract_paper_metadata(pdf_bytes, "corrupted_paper.pdf")
    # Should not crash, falls back safely to filename
    assert result.title == "corrupted paper"
    assert result.authors == []
    assert result.publication_year is None


@pytest.mark.asyncio
async def test_resolve_arxiv_id_xml_parsing():
    xml_content = b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <title>Attention Is All You Need</title>
        <author><name>Ashish Vaswani</name></author>
        <author><name>Noam Shazeer</name></author>
        <published>2017-06-12T17:52:12Z</published>
      </entry>
    </feed>"""
    mock_client = AsyncMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.content = xml_content
    mock_client.get = AsyncMock(return_value=mock_resp)

    service = MetadataExtractionService(http_client=mock_client)
    res = await service._resolve_arxiv_id("1706.03762")
    assert res is not None
    assert res.title == "Attention Is All You Need"
    assert res.authors == ["Ashish Vaswani", "Noam Shazeer"]
    assert res.publication_year == 2017
    assert res.arxiv_id == "1706.03762"
    assert res.tier_used == 2


@pytest.mark.asyncio
async def test_resolve_doi_json_parsing():
    json_data = {
        "message": {
            "title": ["Deep Residual Learning for Image Recognition"],
            "author": [
                {"given": "Kaiming", "family": "He"},
                {"given": "Xiangyu", "family": "Zhang"},
            ],
            "published": {"date-parts": [[2016, 6, 27]]},
        }
    }
    mock_client = AsyncMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json = MagicMock(return_value=json_data)
    mock_client.get = AsyncMock(return_value=mock_resp)

    service = MetadataExtractionService(http_client=mock_client)
    res = await service._resolve_doi("10.1109/CVPR.2016.90")
    assert res is not None
    assert res.title == "Deep Residual Learning for Image Recognition"
    assert res.authors == ["Kaiming He", "Xiangyu Zhang"]
    assert res.publication_year == 2016
    assert res.doi == "10.1109/CVPR.2016.90"
    assert res.tier_used == 2


@pytest.mark.asyncio
async def test_resolve_timeout_falls_back_gracefully():
    import asyncio

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=asyncio.TimeoutError())

    service = MetadataExtractionService(http_client=mock_client)
    res_arxiv = await service._resolve_arxiv_id("2305.18290")
    assert res_arxiv is None

    res_doi = await service._resolve_doi("10.1145/12345")
    assert res_doi is None


@pytest.mark.asyncio
async def test_extract_tier3_llm_null_response_falls_back_to_heuristics():
    """Verify that when _call_llm_structured_output returns None (e.g. rate limit),
    _extract_tier3_llm falls through to heuristic extraction rather than returning None.
    """
    mock_openai = MagicMock()
    service = MetadataExtractionService(openai_client=mock_openai)

    pdf_bytes = b"%PDF-1.4 mock"
    with patch("fitz.open") as mock_fitz:
        doc_mock = mock_fitz.return_value
        doc_mock.metadata = {}
        doc_mock.__len__.return_value = 1
        page_mock = doc_mock.__getitem__.return_value
        page_mock.get_text.return_value = (
            "Scalable Deep Learning with Modern Transformers\nPublished in 2024"
        )

        with patch.object(
            service, "_call_llm_structured_output", new_callable=AsyncMock
        ) as mock_llm:
            mock_llm.return_value = None  # Simulate LLM failure/rate-limit

            result = await service.extract_paper_metadata(pdf_bytes, "scalable_transformers.pdf")
            assert result is not None
            assert result.title == "Scalable Deep Learning with Modern Transformers"
            assert result.publication_year == 2024
            assert result.tier_used == 3
