"""Modular Academic Skills Management Service.

Loads, caches, and formats markdown skills for dynamic prompt injection
into OpenAI Responses API and agentic workflows.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

try:
    import yaml
except ImportError:
    yaml = None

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


@dataclass
class SkillMetadata:
    """Metadata describing a discoverable academic skill."""

    name: str
    command: str
    description: str
    category: str
    always_on: bool = False
    source: Literal["builtin", "workspace"] = "builtin"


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
        self._builtin_metadata: list[SkillMetadata] = []

    @staticmethod
    def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
        """Parse YAML frontmatter delimited by opening and closing '---'.

        Returns:
            (metadata_dict, body_text)
        """
        if not text:
            return {}, ""

        stripped = text.lstrip()
        if not stripped.startswith("---"):
            return {}, text

        parts = stripped.split("---", 2)
        if len(parts) < 3:
            return {}, text

        frontmatter_raw = parts[1].strip()
        body = parts[2].lstrip("\r\n")

        metadata: dict[str, Any] = {}
        if frontmatter_raw:
            if yaml is not None:
                try:
                    loaded = yaml.safe_load(frontmatter_raw)
                    if isinstance(loaded, dict):
                        metadata = loaded
                except Exception as exc:
                    logger.debug("yaml.safe_load failed on frontmatter: %s", exc)

            if not metadata:
                # Resilient fallback parser for minimal / malformed YAML
                for line in frontmatter_raw.splitlines():
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    match = re.match(r"^([a-zA-Z0-9_\-]+)\s*:\s*(.*)$", line)
                    if match:
                        k = match.group(1).strip()
                        v = match.group(2).strip()
                        if (v.startswith('"') and v.endswith('"')) or (
                            v.startswith("'") and v.endswith("'")
                        ):
                            v = v[1:-1]
                        if v.lower() == "true":
                            metadata[k] = True
                        elif v.lower() == "false":
                            metadata[k] = False
                        else:
                            metadata[k] = v

        return metadata, body

    def _build_index(self) -> dict[str, Path]:
        """Scan skills directory, build lookup index, and extract built-in metadata."""
        index: dict[str, Path] = {}
        self._builtin_metadata = []

        if not self._skills_dir.exists() or not self._skills_dir.is_dir():
            logger.warning("Skills directory does not exist: %s", self._skills_dir)
            return index

        for path in sorted(self._skills_dir.rglob("*.md")):
            if not path.is_file():
                continue

            content = ""
            try:
                content = path.read_text(encoding="utf-8")
            except OSError as exc:
                logger.warning("Failed to read skill file during indexing %s: %s", path, exc)
                continue

            meta_dict, _ = self._parse_frontmatter(content)
            name = str(meta_dict.get("name") or path.stem).strip().lower()
            cmd = str(meta_dict.get("command") or f"/{name.replace('_', '-')}")
            if not cmd.startswith("/"):
                cmd = f"/{cmd}"
            desc = str(meta_dict.get("description") or "").strip()
            raw_cat = meta_dict.get("category") or path.parent.name.lower() or "general"
            cat = str(raw_cat).strip().lower()
            always_on = bool(meta_dict.get("always_on", False))

            metadata = SkillMetadata(
                name=name,
                command=cmd,
                description=desc,
                category=cat,
                always_on=always_on,
                source="builtin",
            )
            self._builtin_metadata.append(metadata)

            stem = path.stem.lower()
            index[name] = path
            index[name.replace("_", "-")] = path
            index[name.replace("-", "_")] = path
            index[stem] = path
            index[stem.replace("_", "-")] = path
            index[stem.replace("-", "_")] = path
            index[cmd.lower()] = path
            index[cmd.lower().lstrip("/")] = path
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

    def _scan_workspace_skills(
        self, workspace_dir: Path | str | None
    ) -> list[tuple[SkillMetadata, str, Path]]:
        """Scan workspace_dir/.agents/skills for custom skills, rejecting escapes."""
        if workspace_dir is None:
            return []

        ws = Path(workspace_dir).resolve()
        if not ws.is_dir():
            return []

        agents_dir = ws / ".agents" / "skills"
        if not agents_dir.is_dir():
            return []

        results: list[tuple[SkillMetadata, str, Path]] = []
        for path in sorted(agents_dir.rglob("*.md")):
            try:
                resolved_path = path.resolve()
                if not resolved_path.is_file():
                    continue
                # Out-of-workspace symlink escape guard
                if not resolved_path.is_relative_to(ws):
                    logger.warning("Skipping skill symlink escaping workspace: %s", path)
                    continue
                content = resolved_path.read_text(encoding="utf-8")
            except (ValueError, RuntimeError, OSError) as exc:
                logger.warning("Failed to inspect workspace skill at %s: %s", path, exc)
                continue

            meta_dict, body = self._parse_frontmatter(content)
            name = str(meta_dict.get("name") or "").strip().lower()
            if not name:
                if resolved_path.name.lower() in ("skill.md", "readme.md"):
                    name = resolved_path.parent.name.lower()
                else:
                    name = resolved_path.stem.lower()

            cmd = str(meta_dict.get("command") or f"/{name.replace('_', '-')}")
            if not cmd.startswith("/"):
                cmd = f"/{cmd}"

            desc = str(meta_dict.get("description") or "").strip()
            cat = str(meta_dict.get("category") or "workspace").strip().lower()
            always_on = bool(meta_dict.get("always_on", False))

            metadata = SkillMetadata(
                name=name,
                command=cmd,
                description=desc,
                category=cat,
                always_on=always_on,
                source="workspace",
            )
            results.append((metadata, body, resolved_path))

        return results

    def get_skill(self, name: str, workspace_dir: Path | str | None = None) -> str | None:
        """Load a skill by name, alias, or file stem with layered workspace precedence.

        Args:
            name: The skill name, category, or file stem.
            workspace_dir: Optional workspace directory to check for custom .agents/skills
                overrides.

        Returns:
            The markdown body content if found, or None.
        """
        if not name or not isinstance(name, str):
            return None

        clean_name = name.strip().lower()
        if not clean_name:
            return None

        # 1. Check workspace overrides first if workspace_dir is provided
        if workspace_dir is not None:
            ws_skills = self._scan_workspace_skills(workspace_dir)
            for meta, body, path in ws_skills:
                matching_keys = {
                    meta.name.lower(),
                    meta.name.lower().replace("_", "-"),
                    meta.name.lower().replace("-", "_"),
                    meta.command.lower(),
                    meta.command.lower().lstrip("/"),
                    path.stem.lower(),
                    path.stem.lower().replace("_", "-"),
                    path.stem.lower().replace("-", "_"),
                    path.parent.name.lower(),
                }
                if clean_name in matching_keys:
                    return body

        # 2. Check in-memory cache for built-ins
        if clean_name in self._cache:
            return self._cache[clean_name]

        index = self._get_index()
        path = index.get(clean_name)
        if path is None:
            if clean_name.endswith(".md"):
                path = index.get(clean_name[:-3])
            if path is None:
                path = index.get(clean_name.replace("_", "-"))
            if path is None:
                path = index.get(clean_name.replace("-", "_"))

        if path is None or not path.exists():
            return None

        try:
            content = path.read_text(encoding="utf-8")
            meta, body = self._parse_frontmatter(content)
            self._cache[clean_name] = body
            self._cache[path.stem.lower()] = body
            self._cache[path.parent.name.lower()] = body
            if meta.get("name"):
                self._cache[str(meta["name"]).lower()] = body
            return body
        except OSError as exc:
            logger.error("Failed to read skill file %s: %s", path, exc)
            return None

    def list_skills(
        self,
        workspace_dir: Path | str | None = None,
        task_type: str = "writing",
    ) -> list[SkillMetadata]:
        """List discoverable skills for a given task type, layering workspace skills."""
        self._get_index()

        task = task_type.lower() if task_type else "writing"
        core_names = set(DEFAULT_TASK_SKILLS.get(task, []))

        # Filter built-ins based on task_type
        matched_builtins: list[SkillMetadata] = []
        for s in self._builtin_metadata:
            if task == "all":
                matched_builtins.append(s)
            elif s.name in core_names or s.category == "workflow":
                matched_builtins.append(s)
            elif s.category == task:
                matched_builtins.append(s)

        # Dictionary keyed by canonical lowercase name
        skills_map: dict[str, SkillMetadata] = {s.name.lower(): s for s in matched_builtins}

        # Layer workspace skills
        if workspace_dir is not None:
            ws_skills = self._scan_workspace_skills(workspace_dir)
            for ws_meta, _, _ in ws_skills:
                key = ws_meta.name.lower()
                matched_key = None
                for existing_k, existing_meta in skills_map.items():
                    cmd_match = existing_meta.command.lower() == ws_meta.command.lower()
                    if existing_k == key or cmd_match:
                        matched_key = existing_k
                        break
                if matched_key:
                    skills_map[matched_key] = ws_meta
                else:
                    skills_map[key] = ws_meta

        return list(skills_map.values())

    def format_skills_catalog(
        self,
        workspace_dir: Path | str | None = None,
        task_type: str = "writing",
    ) -> str:
        """Format on-demand skills catalog for progressive disclosure in agent prompts."""
        skills = self.list_skills(workspace_dir=workspace_dir, task_type=task_type)
        on_demand = [s for s in skills if not s.always_on]
        if not on_demand:
            on_demand = skills

        lines = ["## AVAILABLE SKILLS CATALOG (call load_skill on demand)"]
        for s in on_demand:
            desc = s.description.strip()
            lines.append(f"- `{s.command}` (`{s.name}`): {desc}")

        return "\n".join(lines)

    def get_skills_for_task(
        self,
        task_type: str,
        requested_skills: list[str] | None = None,
        workspace_dir: Path | str | None = None,
    ) -> str:
        """Assemble structured prompt text with active specialized skills.

        Args:
            task_type: The task category (e.g. 'writing', 'graph').
            requested_skills: Optional explicit list of skill names to load.
            workspace_dir: Optional workspace directory for draft-scoped skill overrides.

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
            content = self.get_skill(name, workspace_dir=workspace_dir)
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
