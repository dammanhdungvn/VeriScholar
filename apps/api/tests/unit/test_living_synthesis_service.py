"""Unit tests for LivingSynthesisService and POST /api/v1/wiki/synthesis/cluster endpoint."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.user import UserModel
from api.db.models.wiki import WikiPageModel
from api.db.session import get_db
from api.deps import get_current_user
from api.main import app
from api.services.living_synthesis_service import LivingSynthesisService
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_generate_cluster_dossier():
    """Verify basic cluster synthesis generation matching task brief."""
    service = LivingSynthesisService()
    docs = [
        {"title": "Attention Is All You Need", "year": 2017, "abstract": "Self-attention..."},
        {"title": "FlashAttention", "year": 2022, "abstract": "Fast exact attention..."},
    ]
    with patch.object(service, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "synthesis_narrative_markdown": "# Evolution of Attention\nFrom 2017 to 2022...",
            "trade_off_matrix": [
                {
                    "paper_title": "Attention Is All You Need",
                    "year": 2017,
                    "core_mechanism": "Softmax",
                    "primary_advantage": "Parallelism",
                    "major_limitation": "O(N^2)",
                }
            ],
            "open_frontiers": ["SRAM memory bounds"],
        }
        res = await service.generate_cluster_dossier("cluster-1", "Attention", docs, db=AsyncMock())
        assert len(res["trade_off_matrix"]) == 1
        assert "Evolution" in res["synthesis_narrative_markdown"]
        assert res["cluster_id"] == "cluster-1"
        assert res["topic_name"] == "Attention"
        assert res["open_frontiers"] == ["SRAM memory bounds"]
        mock_llm.assert_awaited_once()


@pytest.mark.asyncio
async def test_living_synthesis_redis_caching():
    """Verify dossier caching in Redis with 24-hour TTL and hit on repeat requests."""
    mock_redis = AsyncMock()
    mock_redis.get.return_value = None  # Cache miss initially
    mock_redis.set = AsyncMock()

    service = LivingSynthesisService(redis_client=mock_redis)
    docs = [{"title": "Paper A", "year": 2024, "abstract": "Abstract A"}]

    with patch.object(service, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "synthesis_narrative_markdown": "# Synthesis A",
            "trade_off_matrix": [
                {
                    "paper_title": "Paper A",
                    "year": 2024,
                    "core_mechanism": "Linear",
                    "primary_advantage": "Speed",
                    "major_limitation": "Accuracy",
                }
            ],
            "open_frontiers": ["Generalization"],
        }

        # First call: Cache miss, calls LLM, saves to Redis
        res1 = await service.generate_cluster_dossier("community-0", "Transformers", docs, db=None)
        assert res1["synthesis_narrative_markdown"] == "# Synthesis A"
        assert mock_llm.call_count == 1
        assert mock_redis.set.call_count == 1
        # Verify 24h TTL (86400 seconds)
        _, kwargs = mock_redis.set.call_args
        assert kwargs.get("ex") == 86400

        # Second call: Cache hit from Redis
        mock_redis.get.return_value = json.dumps(res1)
        res2 = await service.generate_cluster_dossier("community-0", "Transformers", docs, db=None)
        assert res2["synthesis_narrative_markdown"] == "# Synthesis A"
        # LLM not called a second time
        assert mock_llm.call_count == 1


@pytest.mark.asyncio
async def test_living_synthesis_db_persistence():
    """Verify dossier is persisted to PostgreSQL as WikiPageModel(page_type='synthesis')."""
    service = LivingSynthesisService()
    docs = [{"title": "Foundational Model", "year": 2023, "abstract": "Foundation model overview"}]

    mock_db = AsyncMock()
    executed_entities: list[WikiPageModel] = []

    def mock_add(entity: WikiPageModel) -> None:
        executed_entities.append(entity)

    mock_db.add = MagicMock(side_effect=mock_add)

    class MockScalarResult:
        def scalar_one_or_none(self):
            return None

    mock_db.execute = AsyncMock(return_value=MockScalarResult())

    user_id = uuid4()
    with patch.object(service, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "synthesis_narrative_markdown": "# Foundation Models Synthesis\nDeep review...",
            "trade_off_matrix": [
                {
                    "paper_title": "Foundational Model",
                    "year": 2023,
                    "core_mechanism": "Transformer Decoder",
                    "primary_advantage": "Few-shot generalization",
                    "major_limitation": "Hallucination",
                }
            ],
            "open_frontiers": ["Factuality grounding"],
        }
        res = await service.generate_cluster_dossier(
            "cluster-foundations",
            "Foundation Models",
            docs,
            db=mock_db,
            user_id=user_id,
        )
        assert res["cluster_id"] == "cluster-foundations"
        assert len(executed_entities) == 1
        page = executed_entities[0]
        assert isinstance(page, WikiPageModel)
        assert page.page_type == "synthesis"
        assert page.user_id == user_id
        assert "synthesis-cluster-foundations" in page.slug
        assert page.title == "Synthesis: Foundation Models"
        assert "# Foundation Models Synthesis" in page.markdown_content
        mock_db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_synthesize_cluster_llm_uses_gpt_6_1_terra():
    """Verify canonical gpt-6.1-terra model is used for synthesis narrative."""
    mock_openai = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = json.dumps(
        {
            "synthesis_narrative_markdown": "# Canonical Synthesis\nTracing attention evolution...",
            "trade_off_matrix": [
                {
                    "paper_title": "Attention Paper",
                    "year": 2017,
                    "core_mechanism": "Self-Attention",
                    "primary_advantage": "Parallel Training",
                    "major_limitation": "Quadratic Memory",
                }
            ],
            "open_frontiers": ["Sub-quadratic attention without accuracy loss"],
        }
    )
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_openai.chat.completions.create = AsyncMock(return_value=mock_response)

    service = LivingSynthesisService(openai_client=mock_openai)
    docs = [{"title": "Attention Paper", "year": 2017, "abstract": "Scaled dot product"}]

    result = await service._synthesize_cluster_llm("cluster-0", "Attention", docs)
    assert result["synthesis_narrative_markdown"].startswith("# Canonical Synthesis")
    assert len(result["trade_off_matrix"]) == 1

    # Verify gpt-6.1-terra was passed
    mock_openai.chat.completions.create.assert_awaited_once()
    call_kwargs = mock_openai.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-6.1-terra"


@pytest.mark.asyncio
async def test_cluster_synthesis_endpoint_authenticated():
    """Verify POST /api/v1/wiki/synthesis/cluster returns expected payload."""
    user_id = uuid4()
    doc_id_1 = uuid4()
    doc_id_2 = uuid4()

    mock_user = UserModel(id=user_id, email="scholar@example.com", hashed_password="pw")

    doc1 = DocumentModel(
        id=doc_id_1,
        user_id=user_id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani"],
        publication_year=2017,
        file_size_bytes=1000,
        content_hash="h1",
        parsed_metadata={"abstract": "We propose the Transformer."},
    )
    doc2 = DocumentModel(
        id=doc_id_2,
        user_id=user_id,
        filename="flash.pdf",
        title="FlashAttention",
        authors=["Tri Dao"],
        publication_year=2022,
        file_size_bytes=1000,
        content_hash="h2",
        parsed_metadata={"abstract": "Fast exact attention."},
    )

    mock_db = AsyncMock()

    class MockScalarResult:
        def __init__(self, items):
            self._items = items

        def scalars(self):
            return self

        def all(self):
            return self._items

        def scalar_one_or_none(self):
            return None

    mock_db.execute = AsyncMock(return_value=MockScalarResult([doc1, doc2]))

    mock_service = LivingSynthesisService()
    with patch.object(mock_service, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "synthesis_narrative_markdown": "# Evolution of Attention Mechanisms\nComprehensive narrative...",
            "trade_off_matrix": [
                {
                    "paper_title": "Attention Is All You Need",
                    "year": 2017,
                    "core_mechanism": "Scaled Dot-Product Self-Attention",
                    "primary_advantage": "Full parallelization across sequence length",
                    "major_limitation": "O(N^2) memory ceiling",
                }
            ],
            "open_frontiers": ["Sub-quadratic associative recall without precision degradation"],
        }

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db
        from api.deps import get_living_synthesis_service

        app.dependency_overrides[get_living_synthesis_service] = lambda: mock_service

        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                payload = {
                    "cluster_id": "community-0",
                    "topic_name": "Attention Mechanisms & Foundation Models",
                    "document_ids": [str(doc_id_1), str(doc_id_2)],
                }
                resp = await client.post("/api/v1/wiki/synthesis/cluster", json=payload)
                assert resp.status_code == 200, resp.text
                data = resp.json()

                assert data["cluster_id"] == "community-0"
                assert data["topic_name"] == "Attention Mechanisms & Foundation Models"
                assert "Evolution of Attention Mechanisms" in data["synthesis_narrative_markdown"]
                assert len(data["trade_off_matrix"]) == 1
                assert (
                    data["trade_off_matrix"][0]["core_mechanism"]
                    == "Scaled Dot-Product Self-Attention"
                )
                assert len(data["open_frontiers"]) == 1
                assert "Sub-quadratic" in data["open_frontiers"][0]
        finally:
            app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_cluster_synthesis_endpoint_unauthorized():
    """Verify POST /api/v1/wiki/synthesis/cluster returns 401 without authentication."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.post(
            "/api/v1/wiki/synthesis/cluster",
            json={
                "cluster_id": "community-0",
                "topic_name": "Attention Mechanisms",
                "document_ids": [],
            },
        )
        assert resp.status_code == 401


@pytest.mark.asyncio
async def test_cache_first_check_skips_postgres_queries():
    """Verify that a cache hit on document_ids returns without executing Postgres DB queries."""
    mock_redis = AsyncMock()
    cached_payload = {
        "cluster_id": "cluster-quick",
        "topic_name": "Quick Topic",
        "synthesis_narrative_markdown": "# Fast Cached Narrative",
        "trade_off_matrix": [],
        "open_frontiers": [],
    }
    mock_redis.get.return_value = json.dumps(cached_payload)

    service = LivingSynthesisService(redis_client=mock_redis)
    mock_db = AsyncMock()

    res = await service.generate_cluster_dossier(
        cluster_id="cluster-quick",
        topic_name="Quick Topic",
        document_ids=["doc-uuid-1", "doc-uuid-2"],
        db=mock_db,
        user_id=uuid4(),
    )

    assert res["synthesis_narrative_markdown"] == "# Fast Cached Narrative"
    # Postgres query must not have been executed on cache hit
    mock_db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_shared_in_memory_cache_across_instances():
    """Verify shared in-memory fallback cache persists across separate service instances."""
    LivingSynthesisService.clear_shared_cache()

    service1 = LivingSynthesisService(redis_client=None, redis_url="")
    docs = [{"title": "Shared Paper", "year": 2024, "abstract": "Shared abstract"}]

    with patch.object(service1, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm1:
        mock_llm1.return_value = {
            "synthesis_narrative_markdown": "# Shared In-Memory Dossier",
            "trade_off_matrix": [],
            "open_frontiers": ["Shared Frontier"],
        }
        res1 = await service1.generate_cluster_dossier("cluster-shared", "Shared Topic", docs=docs)
        assert res1["synthesis_narrative_markdown"] == "# Shared In-Memory Dossier"
        mock_llm1.assert_awaited_once()

    # Second instance simulating subsequent request
    service2 = LivingSynthesisService(redis_client=None, redis_url="")
    with patch.object(service2, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm2:
        res2 = await service2.generate_cluster_dossier("cluster-shared", "Shared Topic", docs=docs)
        assert res2["synthesis_narrative_markdown"] == "# Shared In-Memory Dossier"
        # LLM must not be called again
        mock_llm2.assert_not_called()


def test_fallback_synthesis_robust_year_parsing():
    """Verify _fallback_synthesis parses alphanumeric and malformed years without ValueError."""
    service = LivingSynthesisService()
    docs = [
        {"title": "Paper 2024b", "year": "2024b"},
        {"title": "Paper Circa", "year": "circa 2021"},
        {"title": "Paper None", "year": None},
        {"title": "Paper Int", "year": 2023},
    ]
    res = service._fallback_synthesis("cluster-fallback", "Robust Year Parsing", docs)
    matrix = res["trade_off_matrix"]
    assert len(matrix) == 4
    assert matrix[0]["year"] == 2024
    assert matrix[1]["year"] == 2021
    assert matrix[2]["year"] is None
    assert matrix[3]["year"] == 2023


@pytest.mark.asyncio
async def test_skips_db_persistence_when_user_id_is_none():
    """Verify DB persistence is skipped when user_id is None, avoiding random uuid4."""
    service = LivingSynthesisService()
    mock_db = AsyncMock()
    docs = [{"title": "No User Paper", "year": 2024, "abstract": "Sample"}]

    with patch.object(service, "_synthesize_cluster_llm", new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "synthesis_narrative_markdown": "# No User Narrative",
            "trade_off_matrix": [],
            "open_frontiers": [],
        }
        res = await service.generate_cluster_dossier(
            "cluster-nouser",
            "No User Topic",
            docs=docs,
            db=mock_db,
            user_id=None,
        )
        assert res["cluster_id"] == "cluster-nouser"
        mock_db.add.assert_not_called()
        mock_db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_in_memory_cache_bounded_at_200_items():
    """Verify in-memory fallback cache is capped at 200 items, evicting oldest keys."""
    LivingSynthesisService.clear_shared_cache()
    service = LivingSynthesisService(redis_client=None, redis_url="")

    for i in range(205):
        await service._set_cached_dossier(f"key-{i}", {"index": i})

    assert len(service._in_memory_cache) == 200
    for i in range(5):
        assert f"key-{i}" not in service._in_memory_cache
    for i in range(5, 205):
        assert f"key-{i}" in service._in_memory_cache
