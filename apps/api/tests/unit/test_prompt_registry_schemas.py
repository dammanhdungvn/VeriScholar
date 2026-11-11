"""Unit tests for YAML prompt registry schema validation and content fidelity."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

PROMPTS_ROOT = Path(__file__).resolve().parents[2] / "src" / "api" / "prompts"

EXPECTED_PROMPTS = [
    "synthesis/cluster_dossier.yaml",
    "delta/technical_delta.yaml",
    "wiki/academic_explainer.yaml",
    "agents/socratic_agent.yaml",
    "extraction/graph_entities.yaml",
]


def _load_prompt_yaml(rel_path: str) -> dict:
    file_path = PROMPTS_ROOT / rel_path
    assert file_path.is_file(), f"Missing expected prompt file: {rel_path}"
    with open(file_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    assert isinstance(data, dict), f"Prompt {rel_path} must be a YAML dictionary"
    return data


def test_prompt_files_exist_and_are_valid_yaml():
    """Verify all 5 standard YAML prompt definitions exist with complete metadata schemas."""
    for rel_path in EXPECTED_PROMPTS:
        data = _load_prompt_yaml(rel_path)

        # 1. Metadata attributes
        assert "name" in data, f"Prompt {rel_path} missing 'name'"
        assert isinstance(data["name"], str) and len(data["name"]) > 0

        assert "version" in data, f"Prompt {rel_path} missing 'version'"
        assert isinstance(data["version"], str)

        assert "model_params" in data, f"Prompt {rel_path} missing 'model_params'"
        assert isinstance(data["model_params"], dict)
        assert "model" in data["model_params"]

        assert "system_template" in data, f"Prompt {rel_path} missing 'system_template'"
        assert isinstance(data["system_template"], str) and len(data["system_template"]) > 20

        assert "user_template" in data, f"Prompt {rel_path} missing 'user_template'"
        assert isinstance(data["user_template"], str)

        assert "input_variables" in data, f"Prompt {rel_path} missing 'input_variables'"
        assert isinstance(data["input_variables"], list)

        # 2. Mustache variable safety
        mustache_vars = set(
            re.findall(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", data["user_template"])
            + re.findall(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", data["system_template"])
        )
        declared_vars = set(data["input_variables"])
        assert mustache_vars.issubset(declared_vars), (
            f"Prompt {rel_path} template uses undeclared variables: {mustache_vars - declared_vars}"
        )


def test_synthesis_cluster_dossier_content():
    """Verify synthesis/cluster_dossier prompt adheres to 3-section academic dossier schema."""
    data = _load_prompt_yaml("synthesis/cluster_dossier.yaml")
    assert data["name"] == "synthesis/cluster_dossier"

    system_tmpl = data["system_template"]
    # Required core sections
    assert "1. Scientific Consensus & Active Debates" in system_tmpl
    assert "2. Evolutionary Trajectory & Milestones" in system_tmpl
    assert "3. Executive Paradigm Takeaways" in system_tmpl

    # KaTeX math guidance present
    assert "KaTeX" in system_tmpl or "$" in system_tmpl

    # No raw wikilink brackets [[...]] allowed in narrative
    assert "[[" not in system_tmpl

    # Technical keywords preserved
    for kw in ["Transformer", "Attention", "KV-Cache", "LoRA"]:
        assert kw in system_tmpl

    # User template variables
    user_tmpl = data["user_template"]
    for var in ["topic_name", "cluster_id", "doc_count", "docs_text"]:
        assert f"{{{{ {var} }}}}" in user_tmpl or f"{{{{{var}}}}}" in user_tmpl
        assert var in data["input_variables"]


def test_delta_technical_delta_content():
    """Verify delta/technical_delta prompt enforces 3-point delta extraction with complexity."""
    data = _load_prompt_yaml("delta/technical_delta.yaml")
    assert data["name"] == "delta/technical_delta"

    system_tmpl = data["system_template"]
    assert "inherited_foundation" in system_tmpl
    assert "breakthrough_delta" in system_tmpl
    assert "unsolved_bottleneck" in system_tmpl

    # Preserves key CS keywords
    for kw in ["Transformer", "Attention"]:
        assert kw in system_tmpl

    # User template variables
    user_tmpl = data["user_template"]
    for var in ["title", "year", "abstract", "first_chunk"]:
        assert f"{{{{ {var} }}}}" in user_tmpl or f"{{{{{var}}}}}" in user_tmpl
        assert var in data["input_variables"]


def test_wiki_academic_explainer_content():
    """Verify wiki/academic_explainer prompt defines 5-part academic explainer structure."""
    data = _load_prompt_yaml("wiki/academic_explainer.yaml")
    assert data["name"] == "wiki/academic_explainer"

    system_tmpl = data["system_template"]
    assert "1-Minute Takeaway" in system_tmpl
    assert "1. Context & The Broken Past" in system_tmpl
    assert "2. Core Mechanism & Intuition" in system_tmpl
    assert "3. The Technical Delta: What Actually Changed" in system_tmpl
    assert "4. Honest Limitations & Failure Modes" in system_tmpl
    assert "5. Connections & Lineage" in system_tmpl

    # User template variables
    assert "title" in data["input_variables"]


def test_agents_socratic_agent_content():
    """Verify agents/socratic_agent prompt enforces Socratic persona and citation rules."""
    data = _load_prompt_yaml("agents/socratic_agent.yaml")
    assert data["name"] == "agents/socratic_agent"

    system_tmpl = data["system_template"]
    assert "VeriScholar Socratic Assistant" in system_tmpl
    assert "[Cite:N]" in system_tmpl
    assert "retrieve_paper_evidence" in system_tmpl

    assert "user_query" in data["input_variables"]


def test_extraction_graph_entities_content():
    """Verify extraction/graph_entities prompt specifies entities and relationship types."""
    data = _load_prompt_yaml("extraction/graph_entities.yaml")
    assert data["name"] == "extraction/graph_entities"

    system_tmpl = data["system_template"]
    for entity in ["Paper", "Method", "Dataset", "MetricResult", "Concept", "Formula"]:
        assert entity in system_tmpl

    for relation in [
        "PROPOSES",
        "EVALUATED_ON",
        "ACHIEVES",
        "CITES",
        "REQUIRES",
        "DERIVES_FROM",
        "SOLVES_BOTTLENECK",
        "DEFINED_IN",
    ]:
        assert relation in system_tmpl

    assert "text" in data["input_variables"]
