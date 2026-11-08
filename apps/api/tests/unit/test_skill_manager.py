"""Unit tests for SkillManagerService."""

from pathlib import Path

from api.services.skill_manager import SkillManagerService, get_skill_manager, skill_manager


def test_load_known_skill():
    """Verify that a known skill can be loaded by name and returns markdown content."""
    service = SkillManagerService()
    content = service.get_skill("academic_typography")
    assert content is not None
    assert len(content.strip()) > 0
    # Also verify alias / stem resolution
    content_by_alias = service.get_skill("typography")
    assert content_by_alias is not None
    assert content_by_alias == content


def test_load_unknown_skill_returns_none_or_fallback():
    """Verify that unknown skills return None without crashing."""
    service = SkillManagerService()
    assert service.get_skill("non_existent_skill_xyz") is None
    assert service.get_skill("") is None


def test_get_skills_for_task_writing():
    """Verify default skills for 'writing' task include typography, tables, bibtex, clsi."""
    service = SkillManagerService()
    prompt = service.get_skills_for_task("writing")
    assert "## ACTIVE SPECIALIZED SKILLS & CONSTRAINTS" in prompt
    assert "academic_typography" in prompt or "typography" in prompt
    assert "tables_and_figures" in prompt
    assert "bibtex_standard" in prompt
    assert "clsi_self_healing" in prompt
    assert "### Skill:" in prompt


def test_get_skills_for_task_graph():
    """Verify default skills for 'graph' task include literature_synthesis."""
    service = SkillManagerService()
    prompt = service.get_skills_for_task("graph")
    assert "## ACTIVE SPECIALIZED SKILLS & CONSTRAINTS" in prompt
    assert "literature_synthesis" in prompt
    assert "### Skill: literature_synthesis" in prompt


def test_custom_requested_skills(tmp_path: Path):
    """Verify requesting explicit custom skills appends them or overrides appropriately."""
    # Create a custom skill folder in tmp_path
    custom_dir = tmp_path / "custom"
    custom_dir.mkdir(parents=True)
    custom_skill_file = custom_dir / "quantum_mechanics.md"
    custom_skill_file.write_text(
        "# Quantum Mechanics\nAlways format bra-ket notation using \\braket{}."
    )

    service = SkillManagerService(skills_dir=tmp_path)
    prompt = service.get_skills_for_task(
        task_type="writing", requested_skills=["quantum_mechanics", "unknown_custom_skill"]
    )
    assert "## ACTIVE SPECIALIZED SKILLS & CONSTRAINTS" in prompt
    assert "quantum_mechanics" in prompt
    assert "Always format bra-ket notation" in prompt
    # Unknown skills should be ignored gracefully without breaking the prompt
    assert "unknown_custom_skill" not in prompt


def test_caching_behavior(tmp_path: Path):
    """Verify that skills are cached in memory after the first read."""
    skill_dir = tmp_path / "cache_test"
    skill_dir.mkdir(parents=True)
    skill_file = skill_dir / "caching_skill.md"
    skill_file.write_text("Initial Content")

    service = SkillManagerService(skills_dir=tmp_path)
    # First access loads from disk
    first_read = service.get_skill("caching_skill")
    assert first_read == "Initial Content"

    # Modify file on disk
    skill_file.write_text("Updated Content on Disk")

    # Second access must return cached content
    second_read = service.get_skill("caching_skill")
    assert second_read == "Initial Content"


def test_singleton_instances():
    """Verify module-level singleton instance and getter function."""
    assert skill_manager is not None
    assert isinstance(skill_manager, SkillManagerService)
    assert get_skill_manager() is skill_manager
