from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from api.services.living_synthesis_service import LivingSynthesisService


@pytest.mark.asyncio
async def test_cluster_synthesis_explainer_prompt_structure():
    mock_openai = MagicMock()
    mock_choices = [
        MagicMock(
            message=MagicMock(
                content=(
                    '{"synthesis_narrative_markdown": "## 1. Scientific Consensus & Active Debates\\n'
                    "All papers agree on attention mechanisms.\\n\\n"
                    "## 2. Evolutionary Trajectory & Milestones\\n"
                    "From RNNs to Transformers.\\n\\n"
                    "## 3. Executive Paradigm Takeaways\\n"
                    'Parallel training achieved.", '
                    '"trade_off_matrix": [{"paper_title": "Attention Is All You Need", "year": 2017, '
                    '"core_mechanism": "Multi-Head Attention", "primary_advantage": "O(1) sequential operations", '
                    '"major_limitation": "O(N^2) memory footprint"}], '
                    '"open_frontiers": ["Sub-quadratic attention"]}'
                )
            )
        )
    ]
    mock_openai.chat.completions.create = AsyncMock(return_value=MagicMock(choices=mock_choices))

    service = LivingSynthesisService(openai_client=mock_openai)
    sample_docs = [
        {
            "id": "doc-1",
            "title": "Attention Is All You Need",
            "year": 2017,
            "abstract": "The dominant sequence models are based on complex recurrent or convolutional neural networks...",
            "technical_delta": {
                "inherited_foundation": "Seq2Seq",
                "breakthrough_delta": "Self-attention",
                "unsolved_bottleneck": "Memory",
            },
        }
    ]

    result = await service.generate_cluster_dossier(
        cluster_id="cluster-attention",
        topic_name="Attention Mechanisms",
        docs=sample_docs,
    )

    assert "Scientific Consensus & Active Debates" in result["synthesis_narrative_markdown"]
    assert "Evolutionary Trajectory & Milestones" in result["synthesis_narrative_markdown"]
    assert len(result["trade_off_matrix"]) == 1
    assert result["trade_off_matrix"][0]["primary_advantage"] == "O(1) sequential operations"
    assert "Sub-quadratic attention" in result["open_frontiers"]

    # Verify that system_prompt enforces the Academic Explainer sections
    call_args = mock_openai.chat.completions.create.call_args
    assert call_args is not None
    messages = call_args.kwargs["messages"]
    system_prompt = next(m["content"] for m in messages if m["role"] == "system")
    assert "## 1. Scientific Consensus & Active Debates" in system_prompt
    assert "## 2. Evolutionary Trajectory & Milestones" in system_prompt
    assert "## 3. Executive Paradigm Takeaways" in system_prompt


def test_fallback_synthesis_explainer_structure():
    service = LivingSynthesisService()
    result = service._fallback_synthesis(
        cluster_id="cluster-fallback",
        topic_name="Attention Mechanisms",
        docs=[{"title": "Paper 1", "year": 2024}],
    )
    assert "## 1. Scientific Consensus & Active Debates" in result["synthesis_narrative_markdown"]
    assert "## 2. Evolutionary Trajectory & Milestones" in result["synthesis_narrative_markdown"]
    assert "## 3. Executive Paradigm Takeaways" in result["synthesis_narrative_markdown"]
