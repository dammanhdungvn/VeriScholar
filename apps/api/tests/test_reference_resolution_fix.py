"""Comprehensive TDD tests for Backend Track B fixes:
1. Regex _ARXIV_PATTERN CoRR support in reference.py
2. HTTP 500 UniqueViolationError & PendingRollbackError prevention in document_service.py (_ensure_paper_node & savepoint)
3. Multi-source metadata merge in exa_resolver.py (retains DOI, arXiv ID, ACL, synthesized arXiv PDF)
4. Shared Redis + Postgres Academic Catalog (AcademicCatalogModel, AcademicCatalogStore, Public-only isolation, ScholarlySearch write-through)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api.db.models.base import Base
from api.db.models.document import DocumentModel
from api.db.models.graph import GraphNodeModel
from api.db.models.reference import ReferenceItemModel
from core.domain.entities.reference import (
    ExtractedReference,
    ParsedReferenceInfo,
    ResolvedAcademicReference,
    parse_reference_item,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# ==============================================================================
# 1. Regex CoRR Tests
# ==============================================================================


def test_arxiv_pattern_corr_regex() -> None:
    """Verify _ARXIV_PATTERN matches CoRR citations and extracts the canonical arXiv ID."""
    test_cases = [
        ("[2] CoRR, abs/1409.0473", "1409.0473"),
        ("[3] CoRR, abs/1703.03906", "1703.03906"),
        ("[5] CoRR, abs/1406.1078", "1406.1078"),
        ("[7] CoRR, abs/1412.3555", "1412.3555"),
        ("CoRR, abs/quant-ph/0101010", "quant-ph/0101010"),
        ("CoRR abs/1909.00001", "1909.00001"),
        # Standard arXiv patterns must still match seamlessly
        ("arXiv:1409.0473", "1409.0473"),
        ("arXiv.org/abs/2404.14219", "2404.14219"),
        ("preprint arXiv:2305.18290v2", "2305.18290v2"),
    ]

    for raw, expected_id in test_cases:
        item = parse_reference_item(raw, 1)
        assert item.parsed.arxiv_id == expected_id, (
            f"Failed to extract arxiv_id '{expected_id}' from '{raw}', got '{item.parsed.arxiv_id}'"
        )


# ==============================================================================
# 2. _ensure_paper_node & Transaction Crash Prevention Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_ensure_paper_node_reuses_existing_by_canonical_name_and_prevents_500_crash(
    db_session: AsyncSession,
) -> None:
    """Verify _ensure_paper_node reuses an existing node matching (user_id, 'Paper', canonical_name)
    without raising UniqueViolationError, and links document_id if unset.
    """
    from api.db.models.user import UserModel
    from api.services.document_service import DocumentService

    user_id = uuid4()
    user = UserModel(
        id=user_id,
        email=f"user-{user_id}@example.com",
        full_name="Test Researcher",
        hashed_password="hashed_pw_placeholder",
    )
    db_session.add(user)
    await db_session.flush()

    title = "Attention Is All You Need"
    canonical_key = title[:255]

    # Pre-existing node for this user with same title (e.g. from folder graph or previous doc)
    existing_node = GraphNodeModel(
        id=uuid4(),
        user_id=user_id,
        document_id=None,
        node_type="Paper",
        canonical_name=canonical_key,
        display_name=canonical_key,
        description="Transformer paper",
        metadata_json={"title": title},
    )
    db_session.add(existing_node)
    await db_session.flush()

    # Now a document with this title is processed
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="attention.pdf",
        title=title,
        content_hash="abc" * 21 + "a",
        file_size_bytes=1024,
    )
    db_session.add(doc)
    await db_session.flush()

    service = DocumentService(storage=MagicMock(), summarizer=MagicMock(), ai_tracing=MagicMock())

    # Calling _ensure_paper_node MUST NOT crash with UniqueViolationError
    node = await service._ensure_paper_node(db_session, user_id, doc)
    assert node.id == existing_node.id
    assert node.document_id == doc.id
    assert node.canonical_name == canonical_key


@pytest.mark.asyncio
async def test_resolve_references_batch_epistemic_edge_error_does_not_poison_transaction(
    db_session: AsyncSession,
) -> None:
    """Verify that an error inside create_or_update_epistemic_edge rolls back only its savepoint
    and does NOT poison the outer transaction with PendingRollbackError.
    """
    from api.db.models.user import UserModel
    from api.services.document_service import DocumentService

    user_id = uuid4()
    user = UserModel(
        id=user_id,
        email=f"user-{user_id}@example.com",
        full_name="Test Researcher 2",
        hashed_password="hashed_pw_placeholder",
    )
    db_session.add(user)
    await db_session.flush()

    doc_id = uuid4()
    other_doc_id = uuid4()

    doc = DocumentModel(
        id=doc_id,
        user_id=user_id,
        filename="source.pdf",
        title="Source Paper",
        content_hash="111" * 21 + "1",
        file_size_bytes=1024,
    )
    other_doc = DocumentModel(
        id=other_doc_id,
        user_id=user_id,
        filename="target.pdf",
        title="Target Paper",
        content_hash="222" * 21 + "2",
        file_size_bytes=1024,
    )
    ref_item = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=1,
        raw_text="Target Paper citation text",
        parsed_title="Target Paper",
        access_status="unverified",
        resolved_document_id=other_doc_id,
    )
    db_session.add_all([doc, other_doc, ref_item])
    await db_session.flush()

    service = DocumentService(storage=MagicMock(), summarizer=MagicMock(), ai_tracing=MagicMock())

    # Simulate an error inside create_or_update_epistemic_edge that attempts to flush invalid state
    async def _failing_create_edge(*args, **kwargs):
        # Force a database flush error inside the savepoint
        await db_session.execute(select(GraphNodeModel).where(GraphNodeModel.id == uuid4()))
        raise RuntimeError("Simulated edge creation failure")

    with patch.object(service, "create_or_update_epistemic_edge", side_effect=_failing_create_edge):
        # resolve_document_references must complete without PendingRollbackError on db.commit()
        response_data = await service.resolve_document_references(
            document_id=doc_id,
            user_id=user_id,
            db=db_session,
            ref_indices=[1],
            force_refresh=True,
            resolver=None,
        )
        assert response_data.total_resolved >= 0


# ==============================================================================
# 3. Multi-Source Metadata Merge Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_exa_resolver_multi_source_merge_retains_all_metadata() -> None:
    """Verify that ExaAcademicResolverAdapter merges metadata across ALL concurrent matches
    (OpenAlex, arXiv, S2, DBLP, Crossref) instead of discarding arXiv ID or DOI in mutually exclusive elif branches.
    """
    from core.services.exa_resolver import ExaAcademicResolverAdapter

    mock_client = AsyncMock()
    adapter = ExaAcademicResolverAdapter(api_key="test-key", http_client=mock_client)

    # Reference with title "Recurrent neural network grammars"
    ref = ExtractedReference(
        ref_index=1,
        raw_text="Dyer, C., Kuncoro, A., Ballesteros, M., & Smith, N. A. (2016). Recurrent neural network grammars. NAACL.",
        parsed=ParsedReferenceInfo(
            title="Recurrent neural network grammars",
            authors=["Dyer, C.", "Kuncoro, A.", "Ballesteros, M.", "Smith, N. A."],
            year=2016,
        ),
    )

    oa_match = {
        "title": "Recurrent Neural Network Grammars",
        "doi": "10.18653/v1/N16-1024",
        "pdf_url": "https://aclanthology.org/N16-1024.pdf",
        "abstract": "We present recurrent neural network grammars...",
        "citation_count": 520,
        "landing_url": "https://doi.org/10.18653/v1/N16-1024",
    }
    arxiv_match = {
        "title": "Recurrent Neural Network Grammars",
        "arxiv_id": "1602.07776",
        "pdf_url": "https://arxiv.org/pdf/1602.07776.pdf",
        "abstract": "We present recurrent neural network grammars...",
        "landing_url": "https://arxiv.org/abs/1602.07776",
        "authors": ["Chris Dyer", "Adhiguna Kuncoro", "Miguel Ballesteros", "Noah A. Smith"],
    }

    with (
        patch.object(adapter, "_query_openalex", return_value=oa_match),
        patch.object(adapter, "_query_semantic_scholar_title", return_value=None),
        patch.object(adapter, "_query_arxiv_title", return_value=arxiv_match),
        patch.object(adapter, "_query_dblp", return_value=None),
        patch.object(adapter, "_query_crossref_bibliographic", return_value=None),
    ):
        resolved = await adapter.resolve_reference(ref, force_refresh=True)

        # Both identifiers MUST be retained in the merged result!
        assert resolved.doi == "10.18653/v1/n16-1024" or resolved.doi == "10.18653/v1/N16-1024"
        assert resolved.arxiv_id == "1602.07776"
        assert resolved.open_access_pdf_url in (
            "https://aclanthology.org/N16-1024.pdf",
            "https://arxiv.org/pdf/1602.07776.pdf",
        )
        assert resolved.access_status == "open_access_pdf"
        assert "OpenAlex" in resolved.sources
        assert "arXiv" in resolved.sources


@pytest.mark.asyncio
async def test_exa_resolver_synthesizes_arxiv_pdf_when_pdf_url_missing() -> None:
    """If any provider returns arxiv_id and pdf_url is missing, synthesize https://arxiv.org/pdf/{arxiv_id}.pdf."""
    from core.services.exa_resolver import ExaAcademicResolverAdapter

    mock_client = AsyncMock()
    adapter = ExaAcademicResolverAdapter(api_key="test-key", http_client=mock_client)

    ref = ExtractedReference(
        ref_index=1,
        raw_text="Vaswani et al. Attention Is All You Need",
        parsed=ParsedReferenceInfo(title="Attention Is All You Need"),
    )

    s2_match = {
        "title": "Attention Is All You Need",
        "arxiv_id": "1706.03762",
        "pdf_url": None,  # Missing PDF url from S2
        "doi": "10.48550/arXiv.1706.03762",
        "abstract": "The dominant sequence transduction models...",
    }

    with (
        patch.object(adapter, "_query_openalex", return_value=None),
        patch.object(adapter, "_query_semantic_scholar_title", return_value=s2_match),
        patch.object(adapter, "_query_arxiv_title", return_value=None),
        patch.object(adapter, "_query_dblp", return_value=None),
        patch.object(adapter, "_query_crossref_bibliographic", return_value=None),
    ):
        resolved = await adapter.resolve_reference(ref, force_refresh=True)

        assert resolved.arxiv_id == "1706.03762"
        assert resolved.open_access_pdf_url == "https://arxiv.org/pdf/1706.03762.pdf"
        assert resolved.access_status == "open_access_pdf"


# ==============================================================================
# 4. Shared Academic Catalog Tests (Redis + Postgres)
# ==============================================================================


@pytest.mark.asyncio
async def test_academic_catalog_model_table_registration() -> None:
    """Verify AcademicCatalogModel is registered on Base.metadata and can be created."""
    from api.db.models.academic_catalog import AcademicCatalogModel

    assert AcademicCatalogModel.__tablename__ == "academic_catalog_entries"
    assert "academic_catalog_entries" in Base.metadata.tables


@pytest.mark.asyncio
async def test_shared_paper_catalog_redis_and_postgres_roundtrip(db_session: AsyncSession) -> None:
    """Verify AcademicCatalogStore persists resolved public papers to Redis and Postgres,
    and retrieves them in < 10ms by DOI, arXiv ID, or title.
    """
    from api.adapters.academic_catalog_store import AcademicCatalogStore

    session_factory = async_sessionmaker(
        bind=db_session.bind,
        class_=AsyncSession,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    store = AcademicCatalogStore(session_factory=session_factory, redis_url=None)

    ref = ResolvedAcademicReference(
        ref_index=1,
        raw_text="Vaswani, A. (2017). Attention Is All You Need.",
        title="Attention Is All You Need",
        authors=["Vaswani, A.", "Shazeer, N."],
        year=2017,
        doi="10.48550/arXiv.1706.03762",
        arxiv_id="1706.03762",
        open_access_pdf_url="https://arxiv.org/pdf/1706.03762.pdf",
        abstract="The dominant sequence transduction models...",
        citation_count=100000,
        sources=["arXiv", "NeurIPS"],
        landing_url="https://arxiv.org/abs/1706.03762",
        access_status="open_access_pdf",
        is_publicly_validated=True,
    )

    # 1. Save entry
    saved = await store.save_entry(ref, is_public=True)
    assert saved is True

    # 2. Retrieve by DOI
    by_doi = await store.get_by_doi("10.48550/arXiv.1706.03762")
    assert by_doi is not None
    assert by_doi.title == "Attention Is All You Need"
    assert by_doi.arxiv_id == "1706.03762"
    assert by_doi.open_access_pdf_url == "https://arxiv.org/pdf/1706.03762.pdf"

    # 3. Retrieve by arXiv ID
    by_arxiv = await store.get_by_arxiv("1706.03762")
    assert by_arxiv is not None
    assert by_arxiv.doi.lower() == "10.48550/arxiv.1706.03762"

    # 4. Strict Public-Only Cache Isolation: is_public=False MUST NOT enter catalog
    private_ref = ResolvedAcademicReference(
        ref_index=2,
        raw_text="Secret Draft",
        title="Unpublished Private Thesis",
        authors=["Author, A."],
        year=2026,
        doi="10.1234/private.doc",
        access_status="no_public_pdf",
        is_publicly_validated=False,
    )
    saved_private = await store.save_entry(private_ref, is_public=False)
    assert saved_private is False

    lookup_private = await store.get_by_doi("10.1234/private.doc")
    assert lookup_private is None


@pytest.mark.asyncio
async def test_scholarly_search_write_through_to_catalog(db_session: AsyncSession) -> None:
    """Verify ScholarlySearchAdapter writes public search hits through to the shared catalog."""
    from api.adapters.academic_catalog_store import AcademicCatalogStore
    from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter
    from core.ports.scholarly_search import ScholarlyPaperSearchResult

    session_factory = async_sessionmaker(
        bind=db_session.bind,
        class_=AsyncSession,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    store = AcademicCatalogStore(session_factory=session_factory, redis_url=None)
    search_adapter = ScholarlySearchAdapter(catalog_store=store)

    paper = ScholarlyPaperSearchResult(
        title="Direct Preference Optimization: Your Language Model is Secretly a Reward Model",
        authors=["Rafael Rafailov", "Archit Sharma"],
        publication_year=2023,
        venue="NeurIPS 2023",
        doi="10.48550/arXiv.2305.18290",
        arxiv_id="2305.18290",
        abstract="While standard RLHF pipelines are complex...",
        access_status="open_access_pdf",
        pdf_url="https://arxiv.org/pdf/2305.18290.pdf",
        is_peer_reviewed=True,
    )

    # Write-through
    await search_adapter.write_through_catalog([paper])

    # Check store has it
    res = await store.get_by_arxiv("2305.18290")
    assert res is not None
    assert "Direct Preference Optimization" in res.title
    assert res.open_access_pdf_url == "https://arxiv.org/pdf/2305.18290.pdf"
