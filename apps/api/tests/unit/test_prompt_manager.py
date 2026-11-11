"""Unit tests for PromptManager service with dynamic Langfuse sync and offline fallback."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from api.services.prompt_manager import (
    CompiledPrompt,
    PromptManager,
    get_prompt_manager,
)


@pytest.fixture
def mock_chat_prompt():
    """Mock Langfuse ChatPromptClient object."""
    prompt = MagicMock()
    prompt.name = "synthesis/cluster_dossier"
    prompt.version = 2
    prompt.config = {"model": "gpt-6-luna", "temperature": 0.2}

    def compile_fn(**kwargs):
        topic = kwargs.get("topic_name", "{{ topic_name }}")
        return [
            {"role": "system", "content": "You are a distinguished Professor of AI."},
            {
                "role": "user",
                "content": f"Topic: {topic}\nCluster ID: {kwargs.get('cluster_id', '')}",
            },
        ]

    prompt.compile.side_effect = compile_fn
    return prompt


@pytest.fixture
def mock_text_prompt():
    """Mock Langfuse TextPromptClient object."""
    prompt = MagicMock()
    prompt.name = "wiki/academic_explainer"
    prompt.version = 5
    prompt.config = {"model": "gpt-6-luna", "temperature": 0.1}

    def compile_fn(**kwargs):
        title = kwargs.get("title", "{{ title }}")
        return f"System instructions for {title}"

    prompt.compile.side_effect = compile_fn
    return prompt


class TestCompiledPromptDataclass:
    """Validate structure and typing of CompiledPrompt dataclass."""

    def test_compiled_prompt_fields(self):
        cp = CompiledPrompt(
            name="test/prompt",
            version="1.0.0",
            system_prompt="System instructions",
            user_prompt="User input",
            model_params={"temperature": 0.5},
            source="local_yaml",
        )
        assert cp.name == "test/prompt"
        assert cp.version == "1.0.0"
        assert cp.system_prompt == "System instructions"
        assert cp.user_prompt == "User input"
        assert cp.model_params == {"temperature": 0.5}
        assert cp.source == "local_yaml"

    def test_compiled_prompt_optional_user_prompt(self):
        cp = CompiledPrompt(
            name="test/prompt",
            version="1.0.0",
            system_prompt="System only",
            user_prompt=None,
            model_params={},
            source="langfuse",
        )
        assert cp.user_prompt is None
        assert cp.source == "langfuse"


class TestLocalYamlLoadingAndMustacheInterpolation:
    """Validate loading from local YAML files and Mustache template interpolation."""

    def test_load_all_standard_prompts(self):
        manager = PromptManager()
        standard_prompts = [
            "synthesis/cluster_dossier",
            "delta/technical_delta",
            "wiki/academic_explainer",
            "agents/socratic_agent",
            "extraction/graph_entities",
        ]
        for name in standard_prompts:
            compiled = manager.get_prompt(name)
            assert isinstance(compiled, CompiledPrompt)
            assert compiled.source == "local_yaml"
            assert compiled.name == name
            assert len(compiled.system_prompt) > 0
            assert "model" in compiled.model_params

    def test_load_prompt_with_yaml_extension_suffix(self):
        manager = PromptManager()
        compiled1 = manager.get_prompt("synthesis/cluster_dossier")
        compiled2 = manager.get_prompt("synthesis/cluster_dossier.yaml")
        assert compiled1.name == compiled2.name
        assert compiled1.system_prompt == compiled2.system_prompt

    def test_mustache_interpolation_provided_variables(self):
        manager = PromptManager()
        compiled = manager.get_prompt(
            "synthesis/cluster_dossier",
            variables={
                "topic_name": "Attention Mechanisms in Deep Learning",
                "cluster_id": "c-42",
                "doc_count": 10,
                "docs_text": "Vaswani et al. (2017)",
            },
        )
        assert compiled.user_prompt is not None
        assert "Topic: Attention Mechanisms in Deep Learning" in compiled.user_prompt
        assert "Cluster ID: c-42" in compiled.user_prompt
        assert "Analyzed Papers (10 papers):" in compiled.user_prompt
        assert "Vaswani et al. (2017)" in compiled.user_prompt

    def test_mustache_interpolation_missing_variable_preserves_token(self):
        manager = PromptManager()
        # Provide only some variables, leaving others missing
        compiled = manager.get_prompt(
            "synthesis/cluster_dossier",
            variables={"topic_name": "Self-Attention"},
        )
        assert compiled.user_prompt is not None
        assert "Topic: Self-Attention" in compiled.user_prompt
        # Missing variables should be preserved without crash
        assert (
            "{{ cluster_id }}" in compiled.user_prompt or "{{cluster_id}}" in compiled.user_prompt
        )

    def test_latex_backslashes_fidelity_not_corrupted(self, tmp_path: Path):
        """Ensure backslashes in formulas like \\mathcal{O}(N^2) or \\text{...} are not mangled."""
        prompt_file = tmp_path / "math_prompt.yaml"
        prompt_file.write_text(
            """
name: "math/test"
version: "1.0.0"
model_params:
  model: "gpt-6-luna"
system_template: |
  Theoretical bottleneck: $\\mathcal{O}(N^2)$ memory and \\text{gradient explosion}.
  Variable: {{ math_var }}
user_template: |
  Formula: {{ user_formula }}
""",
            encoding="utf-8",
        )

        manager = PromptManager(prompts_dir=tmp_path)
        compiled = manager.get_prompt(
            "math_prompt",
            variables={
                "math_var": "\\mathbf{W}_Q \\in \\mathbb{R}^{d \\times d}",
                "user_formula": "\\sum_{i=1}^N x_i",
            },
        )

        assert r"$\mathcal{O}(N^2)$ memory and \text{gradient explosion}." in compiled.system_prompt
        assert r"\mathbf{W}_Q \in \mathbb{R}^{d \times d}" in compiled.system_prompt
        assert compiled.user_prompt is not None
        assert r"Formula: \sum_{i=1}^N x_i" in compiled.user_prompt


class TestLangfuseSyncAndFallback:
    """Validate dynamic fetching from Langfuse with fallback to local YAML."""

    def test_langfuse_chat_prompt_success(self, mock_chat_prompt):
        mock_client = MagicMock()
        mock_client.get_prompt.return_value = mock_chat_prompt

        manager = PromptManager(langfuse_client=mock_client)
        compiled = manager.get_prompt(
            "synthesis/cluster_dossier",
            label="staging",
            variables={"topic_name": "Diffusion Models", "cluster_id": "c-99"},
        )

        assert compiled.source == "langfuse"
        assert compiled.name == "synthesis/cluster_dossier"
        assert compiled.version == "2"
        assert compiled.system_prompt == "You are a distinguished Professor of AI."
        assert compiled.user_prompt == "Topic: Diffusion Models\nCluster ID: c-99"
        assert compiled.model_params == {"model": "gpt-6-luna", "temperature": 0.2}
        mock_client.get_prompt.assert_called_once_with(
            name="synthesis/cluster_dossier",
            label="staging",
            cache_ttl_seconds=60,
        )

    def test_langfuse_text_prompt_success(self, mock_text_prompt):
        mock_client = MagicMock()
        mock_client.get_prompt.return_value = mock_text_prompt

        manager = PromptManager(langfuse_client=mock_client)
        compiled = manager.get_prompt(
            "wiki/academic_explainer",
            variables={"title": "Mamba State Space Models"},
        )

        assert compiled.source == "langfuse"
        assert compiled.version == "5"
        assert "System instructions for Mamba State Space Models" in compiled.system_prompt
        assert compiled.user_prompt is None

    def test_langfuse_error_falls_back_to_local_yaml(self):
        mock_client = MagicMock()
        mock_client.get_prompt.side_effect = ConnectionError("Langfuse service unreachable")

        manager = PromptManager(langfuse_client=mock_client)
        compiled = manager.get_prompt("synthesis/cluster_dossier")

        assert compiled.source == "local_yaml"
        assert compiled.name == "synthesis/cluster_dossier"
        assert compiled.version == "1.0.0"
        mock_client.get_prompt.assert_called_once()

    def test_langfuse_error_with_fallback_false_raises_exception(self):
        mock_client = MagicMock()
        mock_client.get_prompt.side_effect = ConnectionError("Langfuse service unreachable")

        manager = PromptManager(langfuse_client=mock_client)
        with pytest.raises(ConnectionError, match="Langfuse service unreachable"):
            manager.get_prompt("synthesis/cluster_dossier", fallback_to_local=False)

    def test_langfuse_not_configured_with_fallback_false_raises(self):
        manager = PromptManager(langfuse_client=None)
        # In test environment, client is None
        with pytest.raises(RuntimeError, match="Langfuse is not configured"):
            manager.get_prompt("synthesis/cluster_dossier", fallback_to_local=False)


class TestInMemoryCachingWithTTL:
    """Validate in-memory caching and TTL expiration behavior."""

    def test_cache_hit_returns_cached_prompt(self, mock_chat_prompt):
        mock_client = MagicMock()
        mock_client.get_prompt.return_value = mock_chat_prompt

        manager = PromptManager(cache_ttl_seconds=60, langfuse_client=mock_client)

        first = manager.get_prompt("synthesis/cluster_dossier", variables={"topic_name": "A"})
        second = manager.get_prompt("synthesis/cluster_dossier", variables={"topic_name": "A"})

        assert first is second
        assert mock_client.get_prompt.call_count == 1

    def test_cache_miss_on_different_variables(self, mock_chat_prompt):
        mock_client = MagicMock()
        mock_client.get_prompt.return_value = mock_chat_prompt

        manager = PromptManager(cache_ttl_seconds=60, langfuse_client=mock_client)

        first = manager.get_prompt("synthesis/cluster_dossier", variables={"topic_name": "A"})
        second = manager.get_prompt("synthesis/cluster_dossier", variables={"topic_name": "B"})

        assert first is not second
        assert first.user_prompt != second.user_prompt

    def test_clear_cache_forces_reload(self, mock_chat_prompt):
        mock_client = MagicMock()
        mock_client.get_prompt.return_value = mock_chat_prompt

        manager = PromptManager(cache_ttl_seconds=60, langfuse_client=mock_client)

        manager.get_prompt("synthesis/cluster_dossier")
        assert mock_client.get_prompt.call_count == 1

        manager.clear_cache()
        manager.get_prompt("synthesis/cluster_dossier")
        assert mock_client.get_prompt.call_count == 2

    def test_cache_ttl_expiration(self, monkeypatch, mock_chat_prompt):
        mock_client = MagicMock()
        mock_client.get_prompt.return_value = mock_chat_prompt

        current_time = 1000.0

        def fake_monotonic():
            return current_time

        monkeypatch.setattr(time, "monotonic", fake_monotonic)

        manager = PromptManager(cache_ttl_seconds=30, langfuse_client=mock_client)

        # Initial fetch
        manager.get_prompt("synthesis/cluster_dossier")
        assert mock_client.get_prompt.call_count == 1

        # Advance within TTL
        current_time = 1020.0
        manager.get_prompt("synthesis/cluster_dossier")
        assert mock_client.get_prompt.call_count == 1

        # Advance past TTL
        current_time = 1035.0
        manager.get_prompt("synthesis/cluster_dossier")
        assert mock_client.get_prompt.call_count == 2


class TestErrorHandlingAndSingleton:
    """Validate error handling for non-existent prompts and singleton access."""

    def test_nonexistent_prompt_raises_filenotfound(self):
        manager = PromptManager()
        with pytest.raises(FileNotFoundError, match="non_existent_prompt_xyz"):
            manager.get_prompt("non_existent_prompt_xyz")

    def test_singleton_get_prompt_manager(self):
        m1 = get_prompt_manager()
        m2 = get_prompt_manager()
        assert m1 is m2
        assert isinstance(m1, PromptManager)
