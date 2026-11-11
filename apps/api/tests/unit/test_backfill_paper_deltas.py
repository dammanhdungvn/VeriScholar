"""Unit tests for backfill_paper_deltas script."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.scripts.backfill_paper_deltas import (
    backfill_documents,
    build_catalog_lookup,
    document_needs_backfill,
    normalize_title,
)


def test_normalize_title() -> None:
    assert normalize_title("Attention Is All You Need.pdf") == "attentionisallyouneed"
    assert (
        normalize_title("  BERT: Pre-training of Deep Bidirectional Transformers!  ")
        == "bertpretrainingofdeepbidirectionaltransformers"
    )
    assert normalize_title("") == ""
    assert normalize_title(None) == ""


def test_build_catalog_lookup() -> None:
    lookup = build_catalog_lookup()
    assert "attentionisallyouneed" in lookup
    entry = lookup["attentionisallyouneed"]
    assert "Ashish Vaswani" in entry["authors"]
    assert entry["publication_year"] == 2017


def test_document_needs_backfill() -> None:
    doc_empty = DocumentModel(
        id=uuid4(),
        title="Unknown Paper",
        filename="unknown.pdf",
        authors=[],
        publication_year=None,
        parsed_metadata=None,
    )
    needs_meta, needs_delta = document_needs_backfill(doc_empty)
    assert needs_meta is True
    assert needs_delta is True

    doc_complete = DocumentModel(
        id=uuid4(),
        title="Complete Paper",
        filename="complete.pdf",
        authors=["Alice", "Bob"],
        publication_year=2024,
        parsed_metadata={
            "technical_delta": {
                "inherited_foundation": "F",
                "breakthrough_delta": "D",
                "unsolved_bottleneck": "B",
            }
        },
    )
    needs_meta, needs_delta = document_needs_backfill(doc_complete)
    assert needs_meta is False
    assert needs_delta is False

    # Force delta flag overrides cached delta check
    _, forced_delta = document_needs_backfill(doc_complete, force_delta=True)
    assert forced_delta is True


@pytest.mark.asyncio
async def test_backfill_documents_populates_missing_metadata_and_delta() -> None:
    doc_missing = DocumentModel(
        id=uuid4(),
        title="Attention Is All You Need",
        filename="Attention Is All You Need.pdf",
        authors=None,
        publication_year=None,
        content_hash="mock_hash_123",
        parsed_metadata=None,
    )
    doc_complete = DocumentModel(
        id=uuid4(),
        title="Complete Paper",
        filename="complete.pdf",
        authors=["Vaswani"],
        publication_year=2017,
        content_hash="mock_hash_456",
        parsed_metadata={
            "technical_delta": {
                "inherited_foundation": "Recurrent Models",
                "breakthrough_delta": "Self-attention mechanism",
                "unsolved_bottleneck": "Quadratic memory scaling",
            }
        },
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [doc_missing, doc_complete]
    mock_res = MagicMock()
    mock_res.scalars.return_value = mock_scalars
    mock_db.execute.return_value = mock_res

    mock_delta_service = AsyncMock()
    mock_delta_service.get_technical_delta_for_document.return_value = {
        "technical_delta": {
            "inherited_foundation": "RNNs",
            "breakthrough_delta": "Self-Attention",
            "unsolved_bottleneck": "Memory",
        }
    }

    stats = await backfill_documents(
        mock_db,
        delta_service=mock_delta_service,
    )

    assert stats["scanned"] == 2
    assert stats["authors_updated"] == 1
    assert stats["year_updated"] == 1
    assert stats["delta_computed"] == 1
    assert stats["skipped"] == 1

    # Verify doc_missing was populated
    assert doc_missing.authors is not None
    assert "Ashish Vaswani" in doc_missing.authors
    assert doc_missing.publication_year == 2017
    mock_delta_service.get_technical_delta_for_document.assert_awaited_once_with(
        doc_missing, db=mock_db
    )


@pytest.mark.asyncio
async def test_backfill_documents_dry_run_does_not_commit() -> None:
    doc_missing = DocumentModel(
        id=uuid4(),
        title="Language Models are Few-Shot Learners",
        filename="gpt3.pdf",
        authors=[],
        publication_year=None,
        content_hash="hash_gpt3",
        parsed_metadata=None,
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [doc_missing]
    mock_res = MagicMock()
    mock_res.scalars.return_value = mock_scalars
    mock_db.execute.return_value = mock_res

    mock_delta_service = AsyncMock()
    mock_delta_service.get_technical_delta_for_document.return_value = {
        "technical_delta": {
            "inherited_foundation": "A",
            "breakthrough_delta": "B",
            "unsolved_bottleneck": "C",
        }
    }

    stats = await backfill_documents(
        mock_db,
        dry_run=True,
        delta_service=mock_delta_service,
    )

    assert stats["scanned"] == 1
    assert stats["authors_updated"] == 1
    assert stats["year_updated"] == 1
    assert stats["delta_computed"] == 1

    # In dry_run, db is passed as None to get_technical_delta_for_document
    mock_delta_service.get_technical_delta_for_document.assert_awaited_once_with(
        doc_missing, db=None
    )
    mock_db.commit.assert_not_called()
