"""ReAct sandbox filesystem actuators, compiler tools, coding tools, and shell execution."""

from __future__ import annotations

import asyncio
import difflib
import inspect
import os
import re
import shutil
import signal
import time
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable
from uuid import UUID, uuid4

import structlog
from core.services.latex_log_parser import LatexDiagnostic, LatexLogParser

if TYPE_CHECKING:
    from api.services.clsi_latex_compiler import CLSILatexCompiler

logger = structlog.get_logger(__name__)

BUILD_ARTIFACT_SUFFIXES: tuple[str, ...] = (
    ".aux",
    ".log",
    ".fls",
    ".fdb_latexmk",
    ".synctex.gz",
    ".synctex",
    ".toc",
    ".out",
    ".nav",
    ".snm",
    ".vrb",
    ".bbl",
    ".blg",
    ".pdf",
)

FORBIDDEN_COMMAND_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bsudo\b", re.IGNORECASE),
    re.compile(r"\bsu\b", re.IGNORECASE),
    re.compile(
        r"\brm\s+(?:-[a-zA-Z0-9_-]+\s+)*"
        r"(?:/|/\*|/(?:home|var|usr|etc|bin|lib|opt|root|boot|dev|proc|sys|tmp)\b)",
        re.IGNORECASE,
    ),
    re.compile(r"\brm\s+.*--no-preserve-root\b", re.IGNORECASE),
    re.compile(r"(?:\.\./|(?:^|[\s/\"';|&])\.\.(?:[\s/\"';|&]|$))"),
    re.compile(r"/etc/(?:passwd|shadow|sudoers|hosts)?", re.IGNORECASE),
    re.compile(r"~/\.ssh", re.IGNORECASE),
    re.compile(r"\.env\b", re.IGNORECASE),
    re.compile(r"\bchmod\s+777\s+/", re.IGNORECASE),
    re.compile(r"\bmkfs\b", re.IGNORECASE),
    re.compile(r"\bdd\s+if=", re.IGNORECASE),
    re.compile(r"/root\b", re.IGNORECASE),
]

SANDBOX_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Read file contents or a specific line range from the LaTeX sandbox workspace."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": (
                            "Relative file path inside the workspace "
                            "(e.g., 'main.tex', 'sections/intro.tex')."
                        ),
                    },
                    "start_line": {
                        "type": "integer",
                        "description": "Optional 1-based start line number.",
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "Optional 1-based end line number (inclusive).",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": (
                "Write or overwrite a file in the LaTeX workspace, creating parent directories."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": (
                            "Relative file path in workspace (e.g., 'sections/results.tex')."
                        ),
                    },
                    "content": {
                        "type": "string",
                        "description": "Full text content to write to the file.",
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file_block",
            "description": "Replace an exact block of text within a file with replacement text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative file path to edit.",
                    },
                    "target_block": {
                        "type": "string",
                        "description": (
                            "Exact text block to replace (must match characters and whitespace)."
                        ),
                    },
                    "replacement_block": {
                        "type": "string",
                        "description": "New replacement text block.",
                    },
                },
                "required": ["path", "target_block", "replacement_block"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": (
                "Delete a non-root file in the workspace (main.tex cannot be deleted)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative file path inside the workspace to delete.",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_directory",
            "description": (
                "Create a directory (and any missing parent directories) "
                "inside the LaTeX workspace."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": (
                            "Relative directory path inside the workspace (e.g., 'figures/sub')."
                        ),
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_entry",
            "description": (
                "Move or rename a file or directory within the workspace "
                "(main.tex cannot be moved or overwritten, and directories "
                "cannot be moved into themselves)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "old_path": {
                        "type": "string",
                        "description": (
                            "Relative source file or directory path inside the workspace."
                        ),
                    },
                    "new_path": {
                        "type": "string",
                        "description": (
                            "Relative destination file or directory path inside the workspace."
                        ),
                    },
                },
                "required": ["old_path", "new_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_entry",
            "description": (
                "Delete a file or recursively delete a directory in the workspace "
                "(main.tex and workspace root cannot be deleted)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": (
                            "Relative file or directory path inside the workspace to delete."
                        ),
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "List files and subdirectories in the LaTeX sandbox workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": (
                            "Subdirectory path to list (default is '.' for workspace root)."
                        ),
                        "default": ".",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_files",
            "description": (
                "Find files matching a glob pattern across subdirectories in the workspace."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": (
                            "Glob pattern to match (e.g. '*.tex', '*.bib', '*'). Defaults to '*'."
                        ),
                        "default": "*",
                    },
                    "directory": {
                        "type": "string",
                        "description": (
                            "Subdirectory to search within (defaults to workspace root '.')."
                        ),
                        "default": ".",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep_search",
            "description": (
                "Search for text or regex pattern across files in the workspace, "
                "skipping binary files."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search string or regex pattern to search for.",
                    },
                    "path": {
                        "type": "string",
                        "description": "File or directory path to search within (defaults to '.').",
                        "default": ".",
                    },
                    "is_regex": {
                        "type": "boolean",
                        "description": "Whether query is a regular expression (defaults to False).",
                        "default": False,
                    },
                    "case_sensitive": {
                        "type": "boolean",
                        "description": "Whether the search is case-sensitive (defaults to False).",
                        "default": False,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_sandbox_command",
            "description": (
                "Execute a shell command inside the isolated workspace subprocess "
                "and track file changes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Bash command to execute inside workspace directory.",
                    },
                    "description": {
                        "type": "string",
                        "description": (
                            "Optional brief human-readable description of what the command does."
                        ),
                    },
                    "timeout_seconds": {
                        "type": "integer",
                        "description": (
                            "Maximum execution time in seconds (clamped to 1-60s, default 30)."
                        ),
                        "default": 30,
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_latex_compiler",
            "description": (
                "Compile LaTeX project with latexmk/CLSI compiler to generate PDF and logs."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "engine": {
                        "type": "string",
                        "description": "LaTeX engine to use: 'auto', 'pdflatex', or 'xelatex'.",
                        "default": "auto",
                    },
                    "synctex": {
                        "type": "boolean",
                        "description": "Whether to generate SyncTeX coordinate mapping.",
                        "default": True,
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_compiler_log",
            "description": (
                "Inspect LaTeX compiler diagnostic output with optional severity filtering."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filter": {
                        "type": "string",
                        "description": "Filtering criteria: 'all', 'errors_only', or 'warnings'.",
                        "enum": ["all", "errors_only", "warnings"],
                        "default": "all",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_bibtex_keys",
            "description": (
                "Search and list BibTeX entries in references.bib and workspace .bib files, "
                "matching across citation key, title, author, year, and venue."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Search query matching key, title, author, year, or venue. "
                            "Leave empty to list all."
                        ),
                        "default": "",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_library_evidence",
            "description": (
                "Query scholarly research evidence and citations from the research library."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Semantic query or concept to find evidence, claims, or citations."
                        ),
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_arxiv_live",
            "description": (
                "Search arXiv live for external papers and BibTeX entries ONLY when "
                "query_library_evidence returns empty results."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": ("Academic search query, paper title, author, or arXiv ID."),
                    },
                },
                "required": ["query"],
            },
        },
    },
]


RESPONSES_SANDBOX_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": tool["function"]["name"],
        "description": tool["function"]["description"],
        "parameters": tool["function"]["parameters"],
    }
    for tool in SANDBOX_TOOL_DEFINITIONS
]


def get_responses_tool_definitions() -> list[dict[str, Any]]:
    """Return all 16 sandbox tool definitions conforming to flat OpenAI Responses API format."""
    return RESPONSES_SANDBOX_TOOL_DEFINITIONS


def get_chat_completions_tool_definitions() -> list[dict[str, Any]]:
    """Return all 16 sandbox tool definitions conforming to nested Chat Completions format."""
    return SANDBOX_TOOL_DEFINITIONS


def get_openai_tool_definitions(flat: bool = True) -> list[dict[str, Any]]:
    """Return all 16 sandbox tool definitions (flat by default for Responses API)."""
    return RESPONSES_SANDBOX_TOOL_DEFINITIONS if flat else SANDBOX_TOOL_DEFINITIONS


class SandboxWorkspace:
    """Manages an isolated LaTeX workspace sandbox with actuators, coding tools, and compiler."""

    def __init__(
        self,
        workspace_dir: Path | str,
        compiler: CLSILatexCompiler | None = None,
        evidence_retriever: Callable[[str], Any] | None = None,
        draft_id: UUID | None = None,
    ) -> None:
        self.workspace_dir = Path(workspace_dir).resolve()
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.compiler = compiler
        self.evidence_retriever = evidence_retriever
        self.draft_id = draft_id
        self.last_compiler_log: str = ""
        self.last_compiler_result: dict[str, Any] | None = None

    def _resolve_safe_path(self, relative_path: str | Path) -> Path:
        """Resolve a path safely, strictly enforcing containment within the workspace directory.

        Prevents directory traversal (e.g. '../'), symlink escapes, or out-of-sandbox access.
        """
        if not relative_path or str(relative_path).strip() in ("", "."):
            return self.workspace_dir

        raw_str = str(relative_path).strip()
        if "\x00" in raw_str:
            raise ValueError("Null bytes are not permitted in file paths.")

        raw_path = Path(raw_str)
        if raw_path.is_absolute():
            resolved = raw_path.resolve()
        else:
            resolved = (self.workspace_dir / raw_path).resolve()

        try:
            resolved.relative_to(self.workspace_dir)
        except ValueError:
            raise PermissionError(
                f"Access denied: Path '{relative_path}' escapes sandbox workspace."
            )
        return resolved

    def _is_safe_workspace_file(self, file_path: Path) -> bool:
        """Check that a file strictly resolves inside workspace_dir, rejecting escaping symlinks."""
        try:
            resolved = file_path.resolve()
            return resolved.is_file() and resolved.is_relative_to(self.workspace_dir)
        except (OSError, ValueError):
            return False

    def _is_binary_file(self, file_path: Path) -> bool:
        """Check if a file appears to be binary by inspecting initial bytes."""
        try:
            with file_path.open("rb") as f:
                chunk = f.read(1024)
            if b"\x00" in chunk:
                return True
            chunk.decode("utf-8")
            return False
        except (UnicodeDecodeError, OSError):
            return True

    def _snapshot_workspace_files(self) -> dict[str, tuple[int, int]]:
        """Return a map of relative POSIX path -> (mtime_ns, size) excluding build noise."""
        ignored_dirs = {".git", ".texmf-var", "output", "cache"}
        snapshot: dict[str, tuple[int, int]] = {}

        if not self.workspace_dir.exists():
            return snapshot

        for p in self.workspace_dir.rglob("*"):
            if not self._is_safe_workspace_file(p):
                continue
            rel = p.relative_to(self.workspace_dir)
            if any(part in ignored_dirs for part in rel.parts[:-1]):
                continue
            if p.name.lower().endswith(BUILD_ARTIFACT_SUFFIXES):
                continue
            try:
                st = p.stat()
                snapshot[str(rel).replace("\\", "/")] = (st.st_mtime_ns, st.st_size)
            except OSError:
                continue

        return snapshot

    def _build_safe_subprocess_env(self) -> dict[str, str]:
        """Build a scrubbed child environment stripping all secrets and credentials."""
        safe_allowlist = {
            "PATH",
            "VIRTUAL_ENV",
            "LD_LIBRARY_PATH",
            "TERM",
            "SHELL",
            "USER",
        }
        safe_env: dict[str, str] = {}
        for k in safe_allowlist:
            if k in os.environ:
                safe_env[k] = os.environ[k]

        safe_env["LANG"] = "C.UTF-8"
        safe_env["LC_ALL"] = "C.UTF-8"
        safe_env["HOME"] = str(self.workspace_dir)
        safe_env["TEXMFVAR"] = str(self.workspace_dir / ".texmf-var")

        forbidden_substrings = (
            "KEY",
            "SECRET",
            "TOKEN",
            "DATABASE",
            "PASSWORD",
            "AUTH",
            "OPENAI",
            "LANGFUSE",
            "AWS",
        )
        for k in list(safe_env.keys()):
            if any(sub in k.upper() for sub in forbidden_substrings):
                del safe_env[k]

        return safe_env

    def _collect_workspace_assets(self) -> list[dict[str, Any]]:
        """Collect auxiliary and nested workspace files for multi-file LaTeX compilation."""
        excluded_dirs = {".git", ".texmf-var", "output", "cache"}
        assets: list[dict[str, Any]] = []

        if not self.workspace_dir.exists():
            return assets

        for item in sorted(self.workspace_dir.rglob("*")):
            if not self._is_safe_workspace_file(item):
                continue
            rel_path = item.relative_to(self.workspace_dir)
            rel_str = str(rel_path).replace("\\", "/")
            if rel_str == "main.tex":
                continue
            parts = rel_path.parts
            if any(p in excluded_dirs for p in parts[:-1]):
                continue
            if item.name.lower().endswith(BUILD_ARTIFACT_SUFFIXES):
                continue
            assets.append(
                {
                    "filename": rel_str,
                    "storage_path": str(item),
                }
            )
        return assets

    def read_file(
        self,
        path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> dict[str, Any]:
        """Read full file contents or a specific 1-indexed line range."""
        try:
            target = self._resolve_safe_path(path)
            if not target.exists():
                return {"success": False, "error": f"File not found: '{path}'."}
            if target.is_dir():
                return {"success": False, "error": f"Path is a directory, not a file: '{path}'."}

            content = target.read_text(encoding="utf-8", errors="replace")
            lines = content.splitlines()
            total_lines = len(lines)

            if start_line is not None or end_line is not None:
                s = max(1, start_line if start_line is not None else 1)
                e = min(total_lines, end_line if end_line is not None else total_lines)
                if s > total_lines or s > e:
                    selected_content = ""
                else:
                    selected_content = "\n".join(lines[s - 1 : e])

                return {
                    "success": True,
                    "path": path,
                    "content": selected_content,
                    "total_lines": total_lines,
                    "start_line": s,
                    "end_line": e,
                }

            return {
                "success": True,
                "path": path,
                "content": content,
                "total_lines": total_lines,
                "start_line": 1 if total_lines > 0 else 0,
                "end_line": total_lines,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def write_file(self, path: str, content: str) -> dict[str, Any]:
        """Write or overwrite a file in the workspace, automatically creating subdirectories."""
        try:
            target = self._resolve_safe_path(path)
            if target.is_dir():
                return {"success": False, "error": f"Path is a directory, not a file: '{path}'."}

            action = "edited" if target.exists() else "created"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return {
                "success": True,
                "path": path,
                "bytes_written": len(content.encode("utf-8")),
                "action": action,
                "total_lines": len(content.splitlines()),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    @staticmethod
    def _find_closest_block_matches(
        file_lines: list[str],
        target_lines: list[str],
        min_ratio: float = 0.55,
        max_candidates: int = 3,
        max_excerpt_lines: int = 6,
    ) -> list[str]:
        """Return up to max_candidates formatted excerpts of closest sliding windows."""
        if not file_lines or not target_lines:
            return []

        stripped_file_lines = [line.rstrip("\r\n") for line in file_lines]
        norm_file_lines = [line.strip() for line in stripped_file_lines]
        norm_target_text = "\n".join(line.strip() for line in target_lines)
        if not norm_target_text:
            return []

        window_size = max(1, min(len(target_lines), len(stripped_file_lines)))
        scored: list[tuple[float, int]] = []
        for idx in range(len(stripped_file_lines) - window_size + 1):
            window_text = "\n".join(norm_file_lines[idx : idx + window_size])
            if not window_text:
                continue
            matcher = difflib.SequenceMatcher(None, norm_target_text, window_text)
            if matcher.quick_ratio() < min_ratio:
                continue
            ratio = matcher.ratio()
            if ratio >= min_ratio:
                scored.append((ratio, idx))

        if not scored:
            return []

        scored.sort(key=lambda item: (-item[0], item[1]))
        selected: list[tuple[float, int]] = []
        for ratio, idx in scored:
            if any(
                not (idx + window_size <= s_idx or idx >= s_idx + window_size)
                for _, s_idx in selected
            ):
                continue
            selected.append((ratio, idx))
            if len(selected) >= max_candidates:
                break

        formatted: list[str] = []
        for ratio, start_idx in selected:
            display_count = min(window_size, max_excerpt_lines)
            start_ln = start_idx + 1
            end_ln = start_idx + display_count
            header = (
                f"- Line {start_ln} (similarity {ratio:.2f}):"
                if start_ln == end_ln
                else f"- Lines {start_ln}-{end_ln} (similarity {ratio:.2f}):"
            )
            excerpt_rows = [
                f"  {start_idx + offset + 1}: {stripped_file_lines[start_idx + offset]}"
                for offset in range(display_count)
            ]
            if window_size > max_excerpt_lines:
                excerpt_rows.append("  ...")
            formatted.append("\n".join([header, *excerpt_rows]))

        return formatted

    def edit_file_block(
        self,
        path: str,
        target_block: str,
        replacement_block: str,
    ) -> dict[str, Any]:
        """Replace a unique block of text with ambiguity guard and whitespace fallback."""
        try:
            target = self._resolve_safe_path(path)
            if not target.exists():
                return {"success": False, "error": f"File not found: '{path}'."}
            if target.is_dir():
                return {"success": False, "error": f"Path is a directory: '{path}'."}
            if not target_block:
                return {"success": False, "error": "target_block must not be empty."}

            content = target.read_text(encoding="utf-8")
            exact_count = content.count(target_block)

            if exact_count == 1:
                idx = content.find(target_block)
                start_line = content[:idx].count("\n") + 1
                rep_lines = replacement_block.splitlines()
                rep_line_count = len(rep_lines) if rep_lines else (1 if replacement_block else 0)
                end_line = start_line + max(0, rep_line_count - 1)

                new_content = content[:idx] + replacement_block + content[idx + len(target_block) :]
                target.write_text(new_content, encoding="utf-8")
                return {
                    "success": True,
                    "path": path,
                    "message": f"Successfully replaced target block in '{path}'.",
                    "match_mode": "exact",
                    "start_line": start_line,
                    "end_line": end_line,
                    "total_lines": len(new_content.splitlines()),
                }

            if exact_count > 1:
                match_lines: list[int] = []
                search_start = 0
                while True:
                    pos = content.find(target_block, search_start)
                    if pos == -1:
                        break
                    match_lines.append(content[:pos].count("\n") + 1)
                    search_start = pos + len(target_block)
                lines_desc = ", ".join(f"line {ln}" for ln in match_lines)
                return {
                    "success": False,
                    "error": (
                        f"Ambiguous target_block in '{path}': matched {exact_count} occurrences "
                        f"at {lines_desc}. Include more surrounding context lines to make the "
                        "match unique."
                    ),
                    "match_lines": match_lines,
                }

            # Fallback: unique line-trimmed whitespace comparison
            file_lines = content.splitlines(keepends=True)
            target_lines = target_block.splitlines()
            if target_lines:
                norm_target = [line.strip() for line in target_lines]
                window_size = len(target_lines)
                norm_matches: list[int] = []
                for idx in range(len(file_lines) - window_size + 1):
                    window = file_lines[idx : idx + window_size]
                    if [line.strip() for line in window] == norm_target:
                        norm_matches.append(idx)

                if len(norm_matches) == 1:
                    match_idx = norm_matches[0]
                    last_matched_line = file_lines[match_idx + window_size - 1]
                    if last_matched_line.endswith("\r\n"):
                        line_ending = "\r\n"
                    elif last_matched_line.endswith("\n"):
                        line_ending = "\n"
                    else:
                        line_ending = ""

                    if replacement_block == "":
                        replacement_text = ""
                    elif line_ending and not replacement_block.endswith(("\n", "\r\n")):
                        replacement_text = replacement_block + line_ending
                    else:
                        replacement_text = replacement_block

                    new_content = (
                        "".join(file_lines[:match_idx])
                        + replacement_text
                        + "".join(file_lines[match_idx + window_size :])
                    )
                    target.write_text(new_content, encoding="utf-8")

                    start_line = match_idx + 1
                    rep_lines = replacement_block.splitlines()
                    rep_line_count = (
                        len(rep_lines) if rep_lines else (1 if replacement_block else 0)
                    )
                    end_line = start_line + max(0, rep_line_count - 1)
                    return {
                        "success": True,
                        "path": path,
                        "message": (
                            f"Successfully replaced target block in '{path}' "
                            "(matched with normalized whitespace)."
                        ),
                        "match_mode": "normalized_whitespace",
                        "start_line": start_line,
                        "end_line": end_line,
                        "total_lines": len(new_content.splitlines()),
                    }

                if len(norm_matches) > 1:
                    match_lines = [idx + 1 for idx in norm_matches]
                    lines_desc = ", ".join(f"line {ln}" for ln in match_lines)
                    return {
                        "success": False,
                        "error": (
                            f"Ambiguous target_block in '{path}' (normalized whitespace): "
                            f"matched {len(norm_matches)} occurrences at {lines_desc}. "
                            "Include more surrounding context lines to make the match unique."
                        ),
                        "match_lines": match_lines,
                    }

            closest_candidates = self._find_closest_block_matches(
                file_lines=file_lines,
                target_lines=target_lines,
                min_ratio=0.55,
                max_candidates=3,
                max_excerpt_lines=6,
            )
            if closest_candidates:
                excerpts_text = "\n".join(closest_candidates)
                return {
                    "success": False,
                    "error": (
                        f"Target block not found in '{path}'. Closest matching lines:\n"
                        f"{excerpts_text}"
                    ),
                }

            return {
                "success": False,
                "error": (
                    f"Target block not found in '{path}'. "
                    "Ensure exact character and whitespace match."
                ),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def delete_file(self, path: str) -> dict[str, Any]:
        """Delete a non-root file in the workspace, protecting main.tex and verifying boundaries."""
        try:
            target = self._resolve_safe_path(path)
            if not target.exists():
                return {"success": False, "error": f"File not found: '{path}'."}
            if target.is_dir():
                return {"success": False, "error": f"Path is a directory, not a file: '{path}'."}

            if target == (self.workspace_dir / "main.tex"):
                return {
                    "success": False,
                    "error": (
                        "Deleting 'main.tex' is prohibited as it is the project root entrypoint."
                    ),
                }

            target.unlink()
            return {
                "success": True,
                "path": path,
                "message": f"Successfully deleted file '{path}'.",
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def create_directory(self, path: str) -> dict[str, Any]:
        """Create a directory (and missing parent directories) safely inside the workspace."""
        try:
            if not isinstance(path, str) or not path.strip():
                return {"success": False, "error": "Directory path must not be empty."}

            target = self._resolve_safe_path(path)
            if target.exists() and not target.is_dir():
                return {
                    "success": False,
                    "error": f"Path already exists and is a file: '{path}'.",
                }

            rel = target.relative_to(self.workspace_dir)
            created_dirs: list[str] = []
            cur = self.workspace_dir
            for part in rel.parts:
                cur = cur / part
                if cur.exists() and not cur.is_dir():
                    cur_rel = cur.relative_to(self.workspace_dir).as_posix()
                    return {
                        "success": False,
                        "error": f"Parent path '{cur_rel}' is a file, not a directory.",
                    }
                if not cur.exists():
                    created_dirs.append(cur.relative_to(self.workspace_dir).as_posix())

            target.mkdir(parents=True, exist_ok=True)
            rel_str = str(rel).replace("\\", "/") if target != self.workspace_dir else "."
            return {
                "success": True,
                "path": rel_str,
                "created_dirs": created_dirs,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def move_entry(self, old_path: str, new_path: str) -> dict[str, Any]:
        """Move or rename a file or directory safely within the workspace."""
        try:
            if (
                not isinstance(old_path, str)
                or not isinstance(new_path, str)
                or not old_path.strip()
                or not new_path.strip()
            ):
                return {
                    "success": False,
                    "error": "Both old_path and new_path must be non-empty.",
                }

            old_target = self._resolve_safe_path(old_path)
            new_target = self._resolve_safe_path(new_path)

            if old_target == self.workspace_dir:
                return {
                    "success": False,
                    "error": "Moving the workspace root directory is prohibited.",
                }
            if new_target == self.workspace_dir:
                return {
                    "success": False,
                    "error": "Cannot move an entry onto the workspace root directory.",
                }

            main_tex = self.workspace_dir / "main.tex"
            if old_target == main_tex:
                return {
                    "success": False,
                    "error": (
                        "Moving 'main.tex' is prohibited as it is the project root entrypoint."
                    ),
                }
            if new_target == main_tex:
                return {
                    "success": False,
                    "error": (
                        "Overwriting 'main.tex' is prohibited as it is the project root entrypoint."
                    ),
                }

            if not old_target.exists():
                return {"success": False, "error": f"Source path not found: '{old_path}'."}

            if new_target == old_target or (
                old_target.is_dir() and new_target.is_relative_to(old_target)
            ):
                return {
                    "success": False,
                    "error": (
                        f"Cannot move '{old_path}' into itself or its descendant '{new_path}'."
                    ),
                }

            if new_target.exists() or new_target.is_symlink():
                return {
                    "success": False,
                    "error": f"Destination already exists: '{new_path}'.",
                }

            # Verify no ancestor of new_target is an existing regular file before creating dirs
            cur = self.workspace_dir
            for part in new_target.parent.relative_to(self.workspace_dir).parts:
                cur = cur / part
                if cur.exists() and not cur.is_dir():
                    cur_rel = cur.relative_to(self.workspace_dir).as_posix()
                    return {
                        "success": False,
                        "error": f"Destination parent '{cur_rel}' is a file, not a directory.",
                    }

            is_dir = old_target.is_dir()
            old_rel = str(old_target.relative_to(self.workspace_dir)).replace("\\", "/")
            new_rel = str(new_target.relative_to(self.workspace_dir)).replace("\\", "/")

            if is_dir:
                rel_subpaths = [
                    p.relative_to(old_target)
                    for p in sorted(old_target.rglob("*"))
                    if self._is_safe_workspace_file(p)
                ]
                deleted_files = [
                    str((old_target / sub).relative_to(self.workspace_dir)).replace("\\", "/")
                    for sub in rel_subpaths
                ]
                created_files = [
                    str((new_target / sub).relative_to(self.workspace_dir)).replace("\\", "/")
                    for sub in rel_subpaths
                ]
            else:
                deleted_files = [old_rel]
                created_files = [new_rel]

            new_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old_target), str(new_target))

            return {
                "success": True,
                "old_path": old_rel,
                "new_path": new_rel,
                "is_dir": is_dir,
                "created_files": created_files,
                "deleted_files": deleted_files,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def delete_entry(self, path: str) -> dict[str, Any]:
        """Delete a file or recursively delete a directory safely inside the workspace."""
        try:
            if not isinstance(path, str) or not path.strip():
                return {"success": False, "error": "Entry path must not be empty."}
            target = self._resolve_safe_path(path)
            if target == self.workspace_dir:
                return {
                    "success": False,
                    "error": "Deleting the workspace root directory is prohibited.",
                }
            if target == (self.workspace_dir / "main.tex"):
                return {
                    "success": False,
                    "error": (
                        "Deleting 'main.tex' is prohibited as it is the project root entrypoint."
                    ),
                }
            if not target.exists():
                return {"success": False, "error": f"Path not found: '{path}'."}

            rel_str = str(target.relative_to(self.workspace_dir)).replace("\\", "/")
            if target.is_dir():
                deleted_files = [
                    str(p.relative_to(self.workspace_dir)).replace("\\", "/")
                    for p in sorted(target.rglob("*"))
                    if self._is_safe_workspace_file(p)
                ]
                shutil.rmtree(target)
                is_dir = True
            else:
                deleted_files = [rel_str]
                target.unlink()
                is_dir = False

            return {
                "success": True,
                "path": rel_str,
                "is_dir": is_dir,
                "deleted_files": deleted_files,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def list_directory(self, path: str = ".") -> dict[str, Any]:
        """List files and subdirectories in the LaTeX sandbox workspace."""
        try:
            target = self._resolve_safe_path(path)
            if not target.exists():
                return {"success": False, "error": f"Directory not found: '{path}'."}
            if not target.is_dir():
                return {"success": False, "error": f"Path is not a directory: '{path}'."}

            entries: list[dict[str, Any]] = []
            for item in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                try:
                    resolved = item.resolve()
                    if not resolved.is_relative_to(self.workspace_dir):
                        continue
                except (OSError, ValueError):
                    continue
                rel = item.relative_to(self.workspace_dir)
                entry_info: dict[str, Any] = {
                    "name": item.name,
                    "path": str(rel),
                    "type": "directory" if item.is_dir() else "file",
                }
                if item.is_file():
                    try:
                        entry_info["size"] = item.stat().st_size
                    except OSError:
                        entry_info["size"] = 0
                entries.append(entry_info)

            return {
                "success": True,
                "path": path,
                "entries": entries,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def find_files(self, pattern: str = "*", directory: str = ".") -> dict[str, Any]:
        """Find files matching a glob pattern across subdirectories in the workspace."""
        try:
            target_dir = self._resolve_safe_path(directory)
            if not target_dir.exists():
                return {"success": False, "error": f"Directory not found: '{directory}'."}
            if not target_dir.is_dir():
                return {"success": False, "error": f"Path is not a directory: '{directory}'."}

            ignored_dirs = {".git", ".texmf-var", "output", "cache"}
            matches: list[dict[str, Any]] = []
            for item in sorted(target_dir.rglob(pattern)):
                if not self._is_safe_workspace_file(item):
                    continue
                try:
                    rel = item.relative_to(self.workspace_dir)
                except ValueError:
                    continue
                if rel.name in ignored_dirs:
                    continue
                if any(p in ignored_dirs or p.startswith(".") for p in rel.parts[:-1]):
                    continue
                rel_path = str(rel).replace("\\", "/")
                try:
                    size = item.stat().st_size
                except OSError:
                    size = 0
                matches.append(
                    {
                        "path": rel_path,
                        "name": item.name,
                        "size": size,
                    }
                )

            return {
                "success": True,
                "pattern": pattern,
                "directory": directory,
                "matches": matches,
                "total_matches": len(matches),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc), "matches": []}

    def grep_search(
        self,
        query: str,
        path: str = ".",
        is_regex: bool = False,
        case_sensitive: bool = False,
    ) -> dict[str, Any]:
        """Search for text or regex pattern across files in the workspace, skipping binary files."""
        try:
            target = self._resolve_safe_path(path)
            if not target.exists():
                return {"success": False, "error": f"Path not found: '{path}'."}

            flags = 0 if case_sensitive else re.IGNORECASE
            if is_regex:
                try:
                    pattern = re.compile(query, flags)
                except re.error as re_err:
                    return {
                        "success": False,
                        "error": f"Invalid regular expression (regex) '{query}': {str(re_err)}",
                    }
            else:
                pattern = re.compile(re.escape(query), flags)

            if target.is_file():
                files_to_search = [target] if self._is_safe_workspace_file(target) else []
            else:
                files_to_search = [
                    p for p in sorted(target.rglob("*")) if self._is_safe_workspace_file(p)
                ]

            matches: list[dict[str, Any]] = []
            max_matches = 500
            truncated = False

            for file_p in files_to_search:
                if self._is_binary_file(file_p):
                    continue
                try:
                    content = file_p.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue

                rel_path = str(file_p.relative_to(self.workspace_dir)).replace("\\", "/")
                for line_no, line in enumerate(content.splitlines(), start=1):
                    if pattern.search(line):
                        matches.append(
                            {
                                "file": rel_path,
                                "line": line_no,
                                "preview": line.rstrip("\r\n"),
                            }
                        )
                        if len(matches) >= max_matches:
                            truncated = True
                            break
                if truncated:
                    break

            return {
                "success": True,
                "query": query,
                "matches": matches,
                "total_matches": len(matches),
                "truncated": truncated,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc), "matches": []}

    async def run_sandbox_command(
        self,
        command: str,
        description: str | None = None,
        timeout_seconds: int = 30,
    ) -> dict[str, Any]:
        """Execute command inside jailed workspace subprocess and return structured result."""
        for pattern in FORBIDDEN_COMMAND_PATTERNS:
            if pattern.search(command):
                error_msg = (
                    f"Command rejected by security guardrails: forbidden pattern in '{command}'"
                )
                return {
                    "success": False,
                    "command": command,
                    "description": description,
                    "exit_code": -1,
                    "stdout": "",
                    "stderr": error_msg,
                    "combined_output": error_msg,
                    "duration_ms": 0,
                    "truncated": False,
                    "created_files": [],
                    "updated_files": [],
                    "deleted_files": [],
                    "error": error_msg,
                }

        clamped_timeout = max(1, min(60, int(timeout_seconds)))
        safe_env = self._build_safe_subprocess_env()
        before_snap = self._snapshot_workspace_files()
        start_time = time.perf_counter()

        max_output_len = 32768
        truncated = False

        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                "/bin/bash",
                "-lc",
                command,
                cwd=str(self.workspace_dir),
                env=safe_env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )

            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(),
                timeout=clamped_timeout,
            )
            exit_code = proc.returncode if proc.returncode is not None else 0
        except asyncio.TimeoutError:
            if proc is not None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, OSError):
                    pass
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except Exception:
                    pass
            duration_ms = int((time.perf_counter() - start_time) * 1000)
            timeout_msg = f"Command timed out after {clamped_timeout} seconds."
            return {
                "success": False,
                "command": command,
                "description": description,
                "exit_code": 124,
                "stdout": "",
                "stderr": timeout_msg,
                "combined_output": timeout_msg,
                "duration_ms": duration_ms,
                "truncated": False,
                "created_files": [],
                "updated_files": [],
                "deleted_files": [],
                "error": timeout_msg,
            }
        except Exception as exc:
            duration_ms = int((time.perf_counter() - start_time) * 1000)
            err_msg = f"Subprocess execution failed: {str(exc)}"
            return {
                "success": False,
                "command": command,
                "description": description,
                "exit_code": -1,
                "stdout": "",
                "stderr": err_msg,
                "combined_output": err_msg,
                "duration_ms": duration_ms,
                "truncated": False,
                "created_files": [],
                "updated_files": [],
                "deleted_files": [],
                "error": err_msg,
            }

        duration_ms = int((time.perf_counter() - start_time) * 1000)
        after_snap = self._snapshot_workspace_files()

        created_files = sorted(set(after_snap.keys()) - set(before_snap.keys()))
        deleted_files = sorted(set(before_snap.keys()) - set(after_snap.keys()))
        updated_files = sorted(
            f
            for f in set(before_snap.keys()) & set(after_snap.keys())
            if before_snap[f] != after_snap[f]
        )

        stdout_str = stdout_bytes.decode("utf-8", errors="replace")
        stderr_str = stderr_bytes.decode("utf-8", errors="replace")

        if len(stdout_str) > max_output_len:
            stdout_str = stdout_str[:max_output_len] + "\n[Output truncated]"
            truncated = True
        if len(stderr_str) > max_output_len:
            stderr_str = stderr_str[:max_output_len] + "\n[Output truncated]"
            truncated = True

        combined_output = (stdout_str + ("\n" + stderr_str if stderr_str else "")).strip()

        return {
            "success": exit_code == 0,
            "command": command,
            "description": description,
            "exit_code": exit_code,
            "stdout": stdout_str,
            "stderr": stderr_str,
            "combined_output": combined_output,
            "duration_ms": duration_ms,
            "truncated": truncated,
            "created_files": created_files,
            "updated_files": updated_files,
            "deleted_files": deleted_files,
        }

    async def run_latex_compiler(
        self,
        engine: str = "auto",
        synctex: bool = True,
    ) -> dict[str, Any]:
        """Compile the LaTeX document using CLSILatexCompiler and capture diagnostics."""
        try:
            main_tex_file = self.workspace_dir / "main.tex"
            if not main_tex_file.exists():
                return {
                    "success": False,
                    "error": "main.tex does not exist in the workspace.",
                }

            main_tex = main_tex_file.read_text(encoding="utf-8")
            bib_file = self.workspace_dir / "references.bib"
            bib_content = bib_file.read_text(encoding="utf-8") if bib_file.exists() else ""

            compiler = self.compiler
            if compiler is None:
                from api.services.clsi_latex_compiler import CLSILatexCompiler

                compiler = CLSILatexCompiler(work_dir=str(self.workspace_dir.parent))

            draft_id = self.draft_id or uuid4()
            compile_fn = getattr(compiler, "compile", compiler)
            assets = self._collect_workspace_assets()

            try:
                call_res = compile_fn(
                    draft_id=draft_id,
                    main_tex=main_tex,
                    bib_content=bib_content,
                    assets=assets,
                )
            except TypeError:
                try:
                    call_res = compile_fn(
                        draft_id=draft_id,
                        main_tex=main_tex,
                        bib_content=bib_content,
                    )
                except TypeError:
                    try:
                        call_res = compile_fn(main_tex=main_tex, bib_content=bib_content)
                    except TypeError:
                        call_res = compile_fn()

            if inspect.isawaitable(call_res):
                compile_result = await call_res
            else:
                compile_result = call_res

            if not isinstance(compile_result, dict):
                compile_result = {
                    "success": bool(compile_result),
                    "logs": str(compile_result),
                }

            logs = compile_result.get("logs") or compile_result.get("log") or ""
            if "logs" not in compile_result and logs:
                compile_result["logs"] = logs
            self.last_compiler_log = logs
            self.last_compiler_result = compile_result

            return compile_result
        except Exception as exc:
            error_msg = f"LaTeX compilation failed: {str(exc)}"
            self.last_compiler_log = error_msg
            return {"success": False, "error": error_msg, "logs": error_msg, "log": error_msg}

    def inspect_compiler_log(self, filter: str = "all") -> dict[str, Any]:
        """Inspect and filter compiler logs by 'all', 'errors_only', or 'warnings'."""
        try:
            raw_log = self.last_compiler_log
            if not raw_log:
                log_candidates = [
                    self.workspace_dir / "output.log",
                    self.workspace_dir / "main.log",
                    self.workspace_dir / "output" / "output.log",
                    self.workspace_dir / "cache" / "output.log",
                ]
                for cand in log_candidates:
                    if cand.exists():
                        raw_log = cand.read_text(encoding="utf-8", errors="replace")
                        break

            diagnostics: list[LatexDiagnostic] = (
                LatexLogParser.parse_log(raw_log) if raw_log else []
            )

            total_errors = sum(1 for d in diagnostics if d.get("severity") == "error")
            total_warnings = sum(1 for d in diagnostics if d.get("severity") == "warning")

            normalized_filter = filter.lower().strip()
            if normalized_filter in ("errors_only", "errors", "error"):
                filtered_diags = [d for d in diagnostics if d.get("severity") == "error"]
                filtered_lines = [
                    line
                    for line in raw_log.splitlines()
                    if line.strip().startswith("!") or "error" in line.lower()
                ]
                filtered_log_text = "\n".join(filtered_lines)
            elif normalized_filter in ("warnings", "warning"):
                filtered_diags = [d for d in diagnostics if d.get("severity") == "warning"]
                filtered_lines = [
                    line for line in raw_log.splitlines() if "warning" in line.lower()
                ]
                filtered_log_text = "\n".join(filtered_lines)
            else:
                filtered_diags = diagnostics
                filtered_log_text = raw_log

            return {
                "success": True,
                "filter": filter,
                "diagnostics": filtered_diags,
                "log": filtered_log_text,
                "logs": filtered_log_text,
                "total_errors": total_errors,
                "total_warnings": total_warnings,
            }
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
                "diagnostics": [],
                "log": "",
                "logs": "",
            }

    @staticmethod
    def _clean_bibtex_field_value(raw_value: str) -> str:
        """Strip BibTeX outer/inner braces and collapse whitespace for clean metadata display."""
        cleaned = re.sub(r"\\(['\"`^~=.uvHc])\{?([A-Za-z])\}?", r"\2", raw_value or "")
        cleaned = cleaned.replace("{", "").replace("}", "")
        return re.sub(r"\s+", " ", cleaned).strip()

    @staticmethod
    def _normalize_bibtex_search_text(text: str) -> str:
        """Normalize braces, LaTeX diacritics, and Unicode accents for token matching."""
        stripped = SandboxWorkspace._clean_bibtex_field_value(text)
        decomposed = unicodedata.normalize("NFKD", stripped)
        ascii_folded = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
        return re.sub(r"\s+", " ", ascii_folded).strip().lower()

    @classmethod
    def _parse_bibtex_fields(cls, fields_body: str) -> dict[str, str]:
        """Parse key=value BibTeX fields supporting nested braces, quotes, and # concatenation."""
        fields: dict[str, str] = {}
        pos = 0
        n = len(fields_body)
        field_head_re = re.compile(r"([A-Za-z0-9_:-]+)\s*=\s*")

        while pos < n:
            while pos < n and fields_body[pos] in " \t\r\n,":
                pos += 1
            if pos >= n:
                break
            m = field_head_re.match(fields_body, pos)
            if not m:
                next_comma = fields_body.find(",", pos)
                if next_comma == -1:
                    break
                pos = next_comma + 1
                continue

            field_name = m.group(1).lower()
            pos = m.end()
            parts: list[str] = []

            while pos < n:
                while pos < n and fields_body[pos] in " \t\r\n":
                    pos += 1
                if pos >= n or fields_body[pos] == ",":
                    break
                ch = fields_body[pos]
                if ch == "{":
                    pos += 1
                    start = pos
                    depth = 1
                    while pos < n and depth > 0:
                        cur = fields_body[pos]
                        if cur == "\\":
                            pos += 2
                            continue
                        if cur == "{":
                            depth += 1
                        elif cur == "}":
                            depth -= 1
                            if depth == 0:
                                break
                        pos += 1
                    parts.append(fields_body[start:pos])
                    if pos < n and fields_body[pos] == "}":
                        pos += 1
                elif ch == '"':
                    pos += 1
                    start = pos
                    depth = 0
                    while pos < n:
                        cur = fields_body[pos]
                        if cur == "\\":
                            pos += 2
                            continue
                        if cur == "{":
                            depth += 1
                        elif cur == "}" and depth > 0:
                            depth -= 1
                        elif cur == '"' and depth == 0:
                            break
                        pos += 1
                    parts.append(fields_body[start:pos])
                    if pos < n and fields_body[pos] == '"':
                        pos += 1
                else:
                    start = pos
                    while pos < n and fields_body[pos] not in ",#\r\n":
                        pos += 1
                    parts.append(fields_body[start:pos].strip())

                while pos < n and fields_body[pos] in " \t\r\n":
                    pos += 1
                if pos < n and fields_body[pos] == "#":
                    pos += 1
                    continue
                break

            fields[field_name] = cls._clean_bibtex_field_value(" ".join(p for p in parts if p))
        return fields

    @classmethod
    def _parse_bibtex_entries(cls, bib_content: str) -> list[dict[str, str]]:
        """Parse full @type{key, ...} BibTeX entry blocks into structured metadata dictionaries."""
        entries: list[dict[str, str]] = []
        n = len(bib_content)
        idx = 0
        entry_start_re = re.compile(r"@(\w+)\s*([{(])")

        while idx < n:
            at_pos = bib_content.find("@", idx)
            if at_pos == -1:
                break
            m = entry_start_re.match(bib_content, at_pos)
            if not m:
                idx = at_pos + 1
                continue

            entry_type = m.group(1).lower()
            open_delim = m.group(2)
            pos = m.end()
            brace_depth = 1 if open_delim == "{" else 0
            paren_depth = 1 if open_delim == "(" else 0

            while pos < n and (brace_depth > 0 or paren_depth > 0):
                cur = bib_content[pos]
                if cur == "\\":
                    pos += 2
                    continue
                if cur == "{":
                    brace_depth += 1
                elif cur == "}":
                    if brace_depth > 0:
                        brace_depth -= 1
                elif cur == "(" and open_delim == "(" and brace_depth == 0:
                    paren_depth += 1
                elif cur == ")" and open_delim == "(" and brace_depth == 0:
                    paren_depth -= 1
                if brace_depth == 0 and paren_depth == 0:
                    break
                pos += 1

            entry_body = bib_content[m.end() : pos]
            idx = pos + 1

            if entry_type in {"string", "preamble", "comment"}:
                continue

            comma_idx = entry_body.find(",")
            if comma_idx == -1:
                continue
            cite_key = entry_body[:comma_idx].strip()
            if not cite_key:
                continue

            fields = cls._parse_bibtex_fields(entry_body[comma_idx + 1 :])
            venue = (
                fields.get("booktitle")
                or fields.get("journal")
                or fields.get("venue")
                or fields.get("howpublished")
                or fields.get("publisher")
                or ""
            )
            entries.append(
                {
                    "key": cite_key,
                    "title": fields.get("title", ""),
                    "author": fields.get("author", ""),
                    "year": fields.get("year", ""),
                    "venue": venue,
                    "eprint": fields.get("eprint", ""),
                }
            )
        return entries

    def _collect_workspace_bib_files(self) -> list[Path]:
        """Return workspace .bib files prioritizing references.bib while avoiding duplicates."""
        bib_files: list[Path] = []
        seen_resolved: set[Path] = set()
        root_bib = self.workspace_dir / "references.bib"
        if root_bib.is_file() and self._is_safe_workspace_file(root_bib):
            resolved = root_bib.resolve()
            seen_resolved.add(resolved)
            bib_files.append(root_bib)

        if self.workspace_dir.is_dir():
            for p in sorted(self.workspace_dir.rglob("*.bib")):
                if not self._is_safe_workspace_file(p):
                    continue
                resolved = p.resolve()
                if resolved not in seen_resolved:
                    seen_resolved.add(resolved)
                    bib_files.append(p)
        return bib_files

    def search_bibtex_keys(self, query: str = "") -> dict[str, Any]:
        """Search workspace .bib entries by key, title, author, year, and venue."""
        try:
            bib_files = self._collect_workspace_bib_files()
            if not bib_files:
                return {
                    "success": True,
                    "query": query,
                    "keys": [],
                    "entries": [],
                    "count": 0,
                    "message": "No references.bib file found in workspace.",
                }

            all_entries: list[dict[str, str]] = []
            seen_keys: set[str] = set()
            for bf in bib_files:
                bib_content = bf.read_text(encoding="utf-8", errors="replace")
                for entry in self._parse_bibtex_entries(bib_content):
                    if entry["key"] not in seen_keys:
                        seen_keys.add(entry["key"])
                        all_entries.append(entry)

            norm_q = self._normalize_bibtex_search_text(query)
            if norm_q:
                tokens = [tok for tok in re.findall(r"[a-z0-9_.:/-]+", norm_q) if tok]
                matched_entries: list[dict[str, str]] = []
                for entry in all_entries:
                    haystack = self._normalize_bibtex_search_text(
                        " ".join(
                            [
                                entry["key"],
                                entry["title"],
                                entry["author"],
                                entry["year"],
                                entry["venue"],
                                entry["eprint"],
                            ]
                        )
                    )
                    if norm_q in haystack or (tokens and all(tok in haystack for tok in tokens)):
                        matched_entries.append(entry)
            else:
                matched_entries = all_entries

            public_entries = [
                {
                    "key": e["key"],
                    "title": e["title"],
                    "author": e["author"],
                    "year": e["year"],
                    "venue": e["venue"],
                }
                for e in matched_entries
            ]
            matching_keys = [e["key"] for e in public_entries]
            return {
                "success": True,
                "query": query,
                "keys": matching_keys,
                "entries": public_entries,
                "count": len(matching_keys),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc), "keys": [], "entries": [], "count": 0}

    def build_initial_context_summary(self, max_chars: int = 2500) -> str:
        """Build a compact turn-1 workspace snapshot (files, main.tex outline, BibTeX keys)."""
        snap = self._snapshot_workspace_files()
        files = sorted(
            path
            for path in snap.keys()
            if not any(part in {".env", ".ssh"} for part in Path(path).parts)
        )

        lines: list[str] = ["## WORKSPACE SNAPSHOT"]
        if files:
            shown_files = files[:35]
            file_list = ", ".join(shown_files)
            if len(files) > len(shown_files):
                file_list += f" (+{len(files) - len(shown_files)} more)"
            lines.append(f"Files: {file_list}")
        else:
            lines.append("Files: (empty workspace)")

        main_tex_file = self.workspace_dir / "main.tex"
        if main_tex_file.is_file():
            try:
                main_content = main_tex_file.read_text(encoding="utf-8", errors="replace")
                outline_pattern = re.compile(r"\\(?:sub)*section\*?\s*\{|\\(?:input|include)\s*\{")
                outline_entries: list[str] = []
                for idx, raw_line in enumerate(main_content.splitlines(), start=1):
                    stripped = raw_line.strip()
                    if outline_pattern.search(stripped):
                        outline_entries.append(f"  - L{idx}: {stripped[:120]}")
                        if len(outline_entries) >= 30:
                            break
                if outline_entries:
                    lines.append("main.tex outline:")
                    lines.extend(outline_entries)
            except Exception:
                pass

        bib_entries = self.search_bibtex_keys("").get("entries", [])[:30]
        if bib_entries:
            formatted_bib: list[str] = []
            for entry in bib_entries:
                key_name = entry.get("key", "")
                title_text = (entry.get("title") or "").strip()
                if title_text:
                    short_title = (
                        title_text if len(title_text) <= 120 else f"{title_text[:117].rstrip()}..."
                    )
                    formatted_bib.append(f"{key_name} ({short_title})")
                else:
                    formatted_bib.append(key_name)
            lines.append(f"BibTeX keys (references.bib): {', '.join(formatted_bib)}")

        summary = "\n".join(lines)
        if len(summary) > max_chars:
            suffix = "\n... [truncated]"
            budget = max(0, max_chars - len(suffix))
            summary = summary[:budget].rstrip() + suffix
        return summary

    async def query_library_evidence(self, query: str) -> dict[str, Any]:
        """Query evidence from the scholarly research library via callback."""
        try:
            if not self.evidence_retriever:
                return {
                    "success": True,
                    "query": query,
                    "evidence": [],
                    "message": "No evidence retriever configured for this workspace.",
                }

            if asyncio.iscoroutinefunction(self.evidence_retriever):
                res = await self.evidence_retriever(query)
            else:
                res = self.evidence_retriever(query)
                if inspect.isawaitable(res):
                    res = await res

            evidence_list = res if isinstance(res, list) else [res]
            return {
                "success": True,
                "query": query,
                "evidence": evidence_list,
            }
        except Exception as exc:
            return {"success": False, "query": query, "error": str(exc), "evidence": []}

    async def search_arxiv_live(self, query: str) -> dict[str, Any]:
        """Search arXiv live for candidate papers and deterministic BibTeX entries."""
        clean_query = (query or "").strip()
        if not clean_query:
            return {
                "success": True,
                "query": query,
                "count": 0,
                "papers": [],
                "message": "Empty search query.",
            }

        try:
            from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter
            from api.services.source_attribution_helper import build_bibtex_key_and_entry

            adapter = ScholarlySearchAdapter()
            results = await asyncio.wait_for(
                adapter.search_papers(query=clean_query, limit=5),
                timeout=15.0,
            )

            def _field(obj: Any, key: str, default: Any = None) -> Any:
                if isinstance(obj, dict):
                    return obj.get(key, default)
                return getattr(obj, key, default)

            papers: list[dict[str, Any]] = []
            for p in results:
                title = str(_field(p, "title", "") or "Untitled Paper")
                authors = _field(p, "authors", []) or []
                year = _field(p, "publication_year", None) or _field(p, "year", None)
                arxiv_id = _field(p, "arxiv_id", None)
                doi = _field(p, "doi", None)
                bibtex_key, bibtex_entry = build_bibtex_key_and_entry(
                    title=title,
                    authors=authors,
                    year=year,
                    fallback_id=str(arxiv_id or doi or "arxiv"),
                    arxiv_id=str(arxiv_id) if arxiv_id else None,
                )
                papers.append(
                    {
                        "title": title,
                        "authors": authors,
                        "publication_year": year,
                        "arxiv_id": arxiv_id,
                        "doi": doi,
                        "abstract": _field(p, "abstract", None),
                        "pdf_url": _field(p, "pdf_url", None),
                        "venue": _field(p, "venue", None),
                        "bibtex_key": bibtex_key,
                        "bibtex_entry": bibtex_entry,
                    }
                )

            return {
                "success": True,
                "query": clean_query,
                "count": len(papers),
                "papers": papers,
            }
        except TimeoutError:
            logger.warning("sandbox_arxiv_live_timeout", query=clean_query)
            return {
                "success": False,
                "query": clean_query,
                "count": 0,
                "papers": [],
                "error": "arXiv search timed out after 15s",
            }
        except Exception as exc:
            logger.warning("sandbox_arxiv_live_failed", query=clean_query, error=str(exc))
            return {
                "success": False,
                "query": clean_query,
                "count": 0,
                "papers": [],
                "error": str(exc),
            }

    @staticmethod
    def get_responses_tool_definitions() -> list[dict[str, Any]]:
        """Return tool definitions conforming to flat Responses API schema."""
        return get_responses_tool_definitions()

    @staticmethod
    def get_chat_completions_tool_definitions() -> list[dict[str, Any]]:
        """Return tool definitions conforming to nested Chat Completions schema."""
        return get_chat_completions_tool_definitions()

    @staticmethod
    def get_openai_tool_definitions(flat: bool = True) -> list[dict[str, Any]]:
        """Return tool definitions schema (flat by default for Responses API)."""
        return get_openai_tool_definitions(flat=flat)

    async def execute_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Dispatch a tool call by name with provided arguments."""
        args = arguments or {}
        tool_map = {
            "read_file": self.read_file,
            "write_file": self.write_file,
            "edit_file_block": self.edit_file_block,
            "delete_file": self.delete_file,
            "create_directory": self.create_directory,
            "move_entry": self.move_entry,
            "delete_entry": self.delete_entry,
            "list_directory": self.list_directory,
            "find_files": self.find_files,
            "grep_search": self.grep_search,
            "run_sandbox_command": self.run_sandbox_command,
            "run_latex_compiler": self.run_latex_compiler,
            "inspect_compiler_log": self.inspect_compiler_log,
            "search_bibtex_keys": self.search_bibtex_keys,
            "query_library_evidence": self.query_library_evidence,
            "search_arxiv_live": self.search_arxiv_live,
        }

        handler = tool_map.get(name)
        if not handler:
            return {
                "success": False,
                "error": f"Unknown tool: '{name}'. Available tools: {list(tool_map.keys())}",
            }

        try:
            res = handler(**args)
            if inspect.isawaitable(res):
                res = await res
            return res
        except TypeError as te:
            return {
                "success": False,
                "error": f"Invalid arguments for tool '{name}': {str(te)}",
            }
        except Exception as exc:
            return {
                "success": False,
                "error": f"Tool execution failed for '{name}': {str(exc)}",
            }

    async def execute_tool_async(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Async dispatch alias for execute_tool."""
        return await self.execute_tool(name=name, arguments=arguments)
