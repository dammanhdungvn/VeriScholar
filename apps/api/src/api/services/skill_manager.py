"""Modular Academic Skills Management Service.

Loads, caches, and formats markdown skills for dynamic prompt injection
into OpenAI Responses API and agentic workflows.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_TASK_SKILLS: dict[str, list[str]] = {
    "writing": [
        "academic_typography",
        "tables_and_figures",
        "bibtex_standard",
        "clsi_self_healing",
    ],
    "graph": [
        "literature_synthesis",
    ],
}


class SkillManagerService:
    """Manages discoverable markdown skills and dynamic prompt assembly."""

    def __init__(self, skills_dir: Path | str | None = None) -> None:
        """Initialize the skill manager with the specified or default skills root directory."""
        if skills_dir is not None:
            self._skills_dir = Path(skills_dir)
        else:
            self._skills_dir = Path(__file__).resolve().parent.parent / "skills"

        self._cache: dict[str, str] = {}
        self._index: dict[str, Path] | None = None

    def _build_index(self) -> dict[str, Path]:
        """Scan skills directory and build lookup index."""
        index: dict[str, Path] = {}
        if not self._skills_dir.exists() or not self._skills_dir.is_dir():
            logger.warning("Skills directory does not exist: %s", self._skills_dir)
            return index

        for path in self._skills_dir.rglob("*.md"):
            if not path.is_file():
                continue

            stem = path.stem.lower()
            index[stem] = path
            index[path.name.lower()] = path

            # Category / parent directory alias (e.g., 'typography' -> academic_typography.md)
            parent_name = path.parent.name.lower()
            if parent_name and parent_name not in index:
                index[parent_name] = path

            # Relative path without extension (e.g. 'typography/academic_typography')
            try:
                rel_path = str(path.relative_to(self._skills_dir).with_suffix("")).lower()
                index[rel_path] = path
            except ValueError:
                pass

        return index

    def _get_index(self) -> dict[str, Path]:
        """Return or lazily construct the lookup index."""
        if self._index is None:
            self._index = self._build_index()
        return self._index

    def get_skill(self, name: str) -> str | None:
        """Load a skill by name, alias, or file stem with in-memory caching.

        Args:
            name: The skill name, category, or file stem.

        Returns:
            The markdown content if found, or None.
        """
        if not name or not isinstance(name, str):
            return None

        clean_name = name.strip().lower()
        if not clean_name:
            return None

        # Check in-memory cache first
        if clean_name in self._cache:
            return self._cache[clean_name]

        index = self._get_index()
        path = index.get(clean_name)
        if path is None:
            # Try removing .md if present
            if clean_name.endswith(".md"):
                path = index.get(clean_name[:-3])

        if path is None or not path.exists():
            return None

        try:
            content = path.read_text(encoding="utf-8")
            self._cache[clean_name] = content
            # Also cache by stem and parent name for fast subsequent resolution
            self._cache[path.stem.lower()] = content
            self._cache[path.parent.name.lower()] = content
            return content
        except OSError as exc:
            logger.error("Failed to read skill file %s: %s", path, exc)
            return None

    def get_skills_for_task(
        self,
        task_type: str,
        requested_skills: list[str] | None = None,
    ) -> str:
        """Assemble structured prompt text with active specialized skills.

        Args:
            task_type: The task category (e.g. 'writing', 'graph').
            requested_skills: Optional explicit list of skill names to load.

        Returns:
            Formatted markdown prompt section containing active skills.
        """
        skill_names: list[str] = list(DEFAULT_TASK_SKILLS.get(task_type.lower(), []))

        if requested_skills:
            for skill_name in requested_skills:
                if skill_name and skill_name not in skill_names:
                    skill_names.append(skill_name)

        sections: list[str] = []
        for name in skill_names:
            content = self.get_skill(name)
            if content:
                sections.append(f"### Skill: {name}\n{content.strip()}")

        if not sections:
            return ""

        body = "\n\n".join(sections)
        return f"## ACTIVE SPECIALIZED SKILLS & CONSTRAINTS\n\n{body}"


# Module-level singleton instance
skill_manager = SkillManagerService()


def get_skill_manager() -> SkillManagerService:
    """Return the singleton instance of SkillManagerService."""
    return skill_manager
