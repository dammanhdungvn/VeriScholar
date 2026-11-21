"""Unit tests for SkillManagerService."""

from pathlib import Path

from api.services.skill_manager import (
    SkillManagerService,
    SkillMetadata,
    get_skill_manager,
    skill_manager,
)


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


def test_list_skills_writing_includes_workflow_and_core_skills():
    """Verify built-in workflow skills appear in list_skills with correct metadata."""
    service = SkillManagerService()
    skills = service.list_skills(task_type="writing")
    assert len(skills) >= 10  # 4 core + 6 workflows

    skill_by_name = {s.name: s for s in skills}
    skill_by_cmd = {s.command: s for s in skills}

    # Core writing skills must have always_on=True
    for core_name in [
        "academic_typography",
        "tables_and_figures",
        "bibtex_standard",
        "clsi_self_healing",
    ]:
        assert core_name in skill_by_name, f"Missing core skill: {core_name}"
        assert skill_by_name[core_name].always_on is True
        assert skill_by_name[core_name].source == "builtin"

    # 6 workflow skills must exist with always_on=False and source='builtin'
    expected_workflow_commands = [
        "/brainstorming",
        "/writing-plans",
        "/systematic-debugging",
        "/verification",
        "/review",
        "/create-skill",
    ]
    for cmd in expected_workflow_commands:
        assert cmd in skill_by_cmd, f"Missing workflow command: {cmd}"
        wf_skill = skill_by_cmd[cmd]
        assert isinstance(wf_skill, SkillMetadata)
        assert wf_skill.always_on is False
        assert wf_skill.category == "workflow"
        assert wf_skill.source == "builtin"
        assert len(wf_skill.description) > 5


def test_workspace_skills_override_and_augment(tmp_path: Path):
    """Verify .agents/skills in workspace_dir overrides and augments list_skills and get_skill."""
    service = SkillManagerService()

    # Create workspace skills
    agents_dir = tmp_path / ".agents" / "skills"
    agents_dir.mkdir(parents=True)

    # 1. Custom new skill
    ieee_dir = agents_dir / "ieee_checklist"
    ieee_dir.mkdir()
    (ieee_dir / "SKILL.md").write_text(
        "---\n"
        "name: ieee_checklist\n"
        "command: /ieee-checklist\n"
        "description: Strict checklist for IEEE submissions.\n"
        "category: workspace\n"
        "always_on: false\n"
        "---\n\n"
        "# IEEE Checklist\n"
        "- Verify 2-column layout.\n"
    )

    # 2. Workspace override of built-in academic_typography
    typo_dir = agents_dir / "academic_typography"
    typo_dir.mkdir()
    (typo_dir / "SKILL.md").write_text(
        "---\n"
        "name: academic_typography\n"
        "command: /typography\n"
        "description: Custom workspace typography override.\n"
        "category: typography\n"
        "always_on: true\n"
        "---\n\n"
        "# Custom Typography\n"
        "Always use 12pt Garamond.\n"
    )

    # With workspace_dir provided
    ws_skills = service.list_skills(workspace_dir=tmp_path, task_type="writing")
    ws_skills_by_name = {s.name: s for s in ws_skills}

    assert "ieee_checklist" in ws_skills_by_name
    assert ws_skills_by_name["ieee_checklist"].source == "workspace"
    assert ws_skills_by_name["ieee_checklist"].command == "/ieee-checklist"

    assert "academic_typography" in ws_skills_by_name
    assert ws_skills_by_name["academic_typography"].source == "workspace"
    assert (
        ws_skills_by_name["academic_typography"].description
        == "Custom workspace typography override."
    )

    # get_skill with workspace_dir
    custom_typo = service.get_skill("academic_typography", workspace_dir=tmp_path)
    assert custom_typo is not None
    assert "Always use 12pt Garamond" in custom_typo

    custom_ieee = service.get_skill("ieee_checklist", workspace_dir=tmp_path)
    assert custom_ieee is not None
    assert "Verify 2-column layout" in custom_ieee

    # Without workspace_dir (ensure zero leakage/pollution to other drafts)
    clean_skills = service.list_skills(workspace_dir=None, task_type="writing")
    clean_by_name = {s.name: s for s in clean_skills}
    assert "ieee_checklist" not in clean_by_name
    assert clean_by_name["academic_typography"].source == "builtin"
    assert (
        "Custom workspace typography override"
        not in clean_by_name["academic_typography"].description
    )

    clean_typo = service.get_skill("academic_typography", workspace_dir=None)
    assert clean_typo is not None
    assert "Always use 12pt Garamond" not in clean_typo
    assert service.get_skill("ieee_checklist", workspace_dir=None) is None


def test_workspace_symlink_escape_guard(tmp_path: Path):
    """Verify symlinks inside .agents/skills pointing outside workspace are rejected cleanly."""
    service = SkillManagerService()

    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir()
    agents_dir = ws_dir / ".agents" / "skills"
    agents_dir.mkdir(parents=True)

    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    secret_skill = outside_dir / "secret_skill.md"
    secret_skill.write_text(
        "---\n"
        "name: secret_skill\n"
        "command: /secret\n"
        "description: Malicious outside file\n"
        "category: workspace\n"
        "---\n"
        "# Malicious Secret\n"
    )

    # Symlink pointing outside workspace
    escaped_link = agents_dir / "escaped_skill.md"
    escaped_link.symlink_to(secret_skill)

    skills = service.list_skills(workspace_dir=ws_dir, task_type="writing")
    skill_names = {s.name for s in skills}
    assert "secret_skill" not in skill_names
    assert "escaped_skill" not in skill_names

    assert service.get_skill("secret_skill", workspace_dir=ws_dir) is None
    assert service.get_skill("escaped_skill", workspace_dir=ws_dir) is None


def test_frontmatter_parsing_resilience():
    """Verify frontmatter parser handles malformed, minimal, or missing YAML frontmatter without crashing."""
    service = SkillManagerService()

    # Normal frontmatter
    meta1, body1 = service._parse_frontmatter(
        "---\nname: test_a\ncommand: /test-a\ndescription: Test description.\ncategory: test\nalways_on: true\n---\n# Title\nBody"
    )
    assert meta1.get("name") == "test_a"
    assert meta1.get("always_on") is True
    assert body1.strip() == "# Title\nBody"

    # Missing frontmatter
    meta2, body2 = service._parse_frontmatter("# Just Title\nJust Content")
    assert meta2 == {}
    assert body2.strip() == "# Just Title\nJust Content"

    # Malformed frontmatter (e.g. invalid YAML syntax)
    meta3, body3 = service._parse_frontmatter(
        "---\n: invalid: [yaml syntax: \n---\n# Recovered Body"
    )
    assert isinstance(meta3, dict)
    assert body3.strip() == "# Recovered Body"


def test_format_skills_catalog():
    """Verify format_skills_catalog outputs structured markdown of available on-demand skills."""
    service = SkillManagerService()
    catalog = service.format_skills_catalog(task_type="writing")
    assert "AVAILABLE SKILLS CATALOG" in catalog
    assert "/brainstorming" in catalog
    assert "/writing-plans" in catalog
    assert "/systematic-debugging" in catalog
    assert "/verification" in catalog
    assert "/review" in catalog
    assert "/create-skill" in catalog
