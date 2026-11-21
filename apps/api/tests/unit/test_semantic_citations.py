"""Unit tests for semantic [Cite:N|Label] citation contract and non-title fallback."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import yaml
from api.agents.socratic_agent import SocraticAgent
from api.schemas.session_chat import SessionChatMessageRequest
from api.services.session_chat_service import (
    SessionChatService,
    derive_citation_concept_name,
    enrich_citations_with_semantic_labels,
    parse_cite_tags,
)


def test_derive_citation_concept_name_never_falls_back_to_paper_title():
    # 1. Explicit section_title wins
    assert (
        derive_citation_concept_name(
            {
                "section_title": "3.2.1 Scaled Dot-Product Attention",
                "document_title": "Attention Is All You Need",
                "content": "Long paragraph...",
            },
            page_number=4,
        )
        == "Scaled Dot-Product Attention"
    )
    # 2. Short heading first line (<=50 chars, no trailing period) wins when no section_title
    assert (
        derive_citation_concept_name(
            {
                "document_title": "Attention Is All You Need",
                "content": "Hardware and Schedule\nWe trained our models on one machine with 8 P100 GPUs.",
            },
            page_number=7,
        )
        == "Hardware and Schedule"
    )
    # 3. Body prose (>50 chars or ends with period) falls back to "Page N", NEVER paper title
    assert (
        derive_citation_concept_name(
            {
                "document_title": "Attention Is All You Need",
                "content": "The dominant sequence transduction models are based on complex recurrent networks.",
            },
            page_number=1,
        )
        == "Page 1"
    )


def test_derive_citation_concept_name_handles_edge_cases():
    # Trailing period/colon/comma or purely digits should fall back to Page N
    assert (
        derive_citation_concept_name(
            {"document_title": "Paper Title", "content": "Short sentence."},
            page_number=3,
        )
        == "Page 3"
    )
    assert (
        derive_citation_concept_name(
            {"document_title": "Paper Title", "content": "12345\nBody text"},
            page_number=5,
        )
        == "Page 5"
    )
    # Long section_title trimmed to 40 chars
    assert (
        len(
            derive_citation_concept_name(
                {
                    "section_title": "4.2 Detailed Ablation Study Across Multiple Translation Benchmarks",
                    "document_title": "Paper Title",
                },
                page_number=9,
            )
        )
        <= 40
    )
    # Whitespace-only concept_name must not shadow section_title
    assert (
        derive_citation_concept_name(
            {
                "concept_name": "   ",
                "section_title": "3.2.1 Scaled Dot-Product Attention",
                "document_title": "Paper Title",
            },
            page_number=4,
        )
        == "Scaled Dot-Product Attention"
    )


def test_parse_cite_tags_handles_semantic_and_legacy_and_ignores_invalid():
    text = "Core idea [Cite:1|Core Idea] and legacy [Cite:2] plus [Cite:99|Fake]."
    assert parse_cite_tags(text) == [(1, "Core Idea"), (2, None), (99, "Fake")]
    assert parse_cite_tags("Case insensitive [cite:3|Training Speed]") == [(3, "Training Speed")]


def test_enrich_citations_with_semantic_labels_only_updates_grounded_indices():
    citations = [
        {"citation_id": "cit_1", "page_number": 1, "concept_name": "Page 1"},
        {"citation_id": "cit_2", "page_number": 8, "concept_name": "Page 8"},
    ]
    enriched = enrich_citations_with_semantic_labels(
        "Breakthrough [Cite:1|Core Idea] and speed [Cite:2|Training Speed] and ungrounded [Cite:99|Hallucinated].",
        citations,
    )
    assert [c["concept_name"] for c in enriched] == ["Core Idea", "Training Speed"]
    assert len(enriched) == 2
    # Non-mutating check
    assert [c["concept_name"] for c in citations] == ["Page 1", "Page 8"]


def test_socratic_prompt_instructs_semantic_pipe_format():
    prompt_path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "api"
        / "prompts"
        / "agents"
        / "socratic_agent.yaml"
    )
    data = yaml.safe_load(prompt_path.read_text(encoding="utf-8"))
    tmpl = data["system_template"]
    assert "[Cite:N|" in tmpl
    assert "2–4" in tmpl or "2-4" in tmpl


def test_socratic_agent_process_citations_uses_full_three_tier_fallback():
    agent = SocraticAgent(openai_client=MagicMock())
    citations: list[dict] = []
    tool_output = agent._process_and_register_citations(
        raw_chunks=[
            {
                "document_id": "doc-1",
                "document_title": "Attention Is All You Need",
                "section_title": "3.2.1 Scaled Dot-Product Attention",
                "page_number": 3,
                "content": "We call our particular attention Scaled Dot-Product Attention.",
                "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 3]],
            },
            {
                "document_id": "doc-1",
                "document_title": "Attention Is All You Need",
                "page_number": 7,
                "content": (
                    "Hardware and Schedule\n"
                    "We trained our models on one machine with 8 NVIDIA P100 GPUs."
                ),
                "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 7]],
            },
            {
                "document_id": "doc-1",
                "document_title": "Attention Is All You Need",
                "page_number": 4,
                "content": "Scaled dot-product attention computes dot products of queries and keys.",
                "bounding_boxes": [[0.1, 0.1, 0.9, 0.3, 4]],
            },
        ],
        all_citations=citations,
    )
    assert [c["concept_name"] for c in citations] == [
        "Scaled Dot-Product Attention",
        "Hardware and Schedule",
        "Page 4",
    ]
    assert "[Cite:N|Short Topic Label]" in tool_output


@pytest.mark.asyncio
async def test_stream_chat_persists_mixed_legacy_and_semantic_citations():
    mock_db = MagicMock()
    added_models = []
    mock_db.add = MagicMock(side_effect=lambda obj: added_models.append(obj))
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()

    service = SessionChatService(db=mock_db)

    with (
        patch.object(service, "_resolve_active_model_and_client") as mock_resolve,
        patch("api.agents.socratic_agent.SocraticAgent.execute_turn") as mock_agent_turn,
    ):
        mock_resolve.return_value = ("gpt-6-luna", MagicMock())

        async def fake_events(*args, **kwargs):
            yield {
                "type": "citations",
                "citations": [
                    {
                        "citation_id": "cit_1",
                        "document_id": "doc-1",
                        "document_title": "Attention Is All You Need",
                        "page_number": 1,
                        "bounding_boxes": [[0.1, 0.1, 0.8, 0.3, 1]],
                        "score": 0.9,
                        "snippet": "Legacy abstract...",
                        "concept_name": "Page 1",
                    },
                    {
                        "citation_id": "cit_2",
                        "document_id": "doc-1",
                        "document_title": "Attention Is All You Need",
                        "page_number": 8,
                        "bounding_boxes": [[0.1, 0.1, 0.8, 0.3, 8]],
                        "score": 0.85,
                        "snippet": "Training took 3.5 days...",
                        "concept_name": "Page 8",
                    },
                    {
                        "citation_id": "cit_3",
                        "document_id": "doc-1",
                        "document_title": "Attention Is All You Need",
                        "page_number": 9,
                        "bounding_boxes": [[0.1, 0.1, 0.8, 0.3, 9]],
                        "score": 0.8,
                        "snippet": "Unused chunk...",
                        "concept_name": "Page 9",
                    },
                ],
            }
            answer = "First point [Cite:1] and second point [Cite:2|Training Speed]."
            yield {"type": "token", "content": answer}
            yield {"type": "done", "full_content": answer}

        mock_agent_turn.side_effect = fake_events

        req = SessionChatMessageRequest(content="Tóm tắt tốc độ huấn luyện")
        async for _ in service.stream_chat(
            session_id=uuid4(),
            user_id=uuid4(),
            request=req,
            is_disconnected=AsyncMock(return_value=False),
        ):
            pass

    assert len(added_models) == 1
    persisted = added_models[0].citations
    assert [(c["citation_id"], c["concept_name"]) for c in persisted] == [
        ("cit_1", "Page 1"),
        ("cit_2", "Training Speed"),
    ]


@pytest.mark.asyncio
async def test_stream_chat_enriches_emitted_and_persisted_semantic_citations():
    import json

    mock_db = MagicMock()
    added_models = []
    mock_db.add = MagicMock(side_effect=lambda obj: added_models.append(obj))
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()

    service = SessionChatService(db=mock_db)

    with (
        patch.object(service, "_resolve_active_model_and_client") as mock_resolve,
        patch("api.agents.socratic_agent.SocraticAgent.execute_turn") as mock_agent_turn,
    ):
        mock_resolve.return_value = ("gpt-6-luna", MagicMock())

        async def fake_events(*args, **kwargs):
            yield {
                "type": "citations",
                "citations": [
                    {
                        "citation_id": "cit_1",
                        "document_id": "doc-1",
                        "document_title": "Attention Is All You Need",
                        "page_number": 3,
                        "bounding_boxes": [[0.1, 0.1, 0.8, 0.3, 3]],
                        "score": 0.9,
                        "snippet": "Multi-head attention...",
                        "concept_name": "Page 3",
                    }
                ],
            }
            yield {
                "type": "token",
                "content": "Cơ chế chính là multi-head attention [Cite:1|Multi-Head Attention].",
            }
            yield {
                "type": "done",
                "full_content": "Cơ chế chính là multi-head attention [Cite:1|Multi-Head Attention].",
            }

        mock_agent_turn.side_effect = fake_events

        req = SessionChatMessageRequest(content="Giải thích cơ chế attention")
        sse_lines = []
        async for raw in service.stream_chat(
            session_id=uuid4(),
            user_id=uuid4(),
            request=req,
            is_disconnected=AsyncMock(return_value=False),
        ):
            sse_lines.append(raw)

    citation_events = [
        json.loads(line[6:])
        for raw in sse_lines
        for line in raw.splitlines()
        if line.startswith("data: ") and line != "data: [DONE]"
    ]
    cit_payloads = [p["citations"] for p in citation_events if "citations" in p]
    assert len(cit_payloads) >= 1
    assert cit_payloads[-1][0]["concept_name"] == "Multi-Head Attention"
    assert len(added_models) == 1
    assert added_models[0].citations[0]["concept_name"] == "Multi-Head Attention"
