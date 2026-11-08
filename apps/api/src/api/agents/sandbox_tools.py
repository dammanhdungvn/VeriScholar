"""ReAct sandbox filesystem actuators, compiler tools, and evidence query tools."""

from __future__ import annotations

import asyncio
import inspect
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable
from uuid import uuid4

import structlog
from core.services.latex_log_parser import LatexDiagnostic, LatexLogParser

if TYPE_CHECKING:
    from api.services.clsi_latex_compiler import CLSILatexCompiler

logger = structlog.get_logger(__name__)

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
            "description": "Search and list citation keys defined in references.bib.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Substring to search in citation keys. Leave empty to list all."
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
    """Return all 8 sandbox tool definitions conforming to flat OpenAI Responses API format."""
    return RESPONSES_SANDBOX_TOOL_DEFINITIONS


def get_chat_completions_tool_definitions() -> list[dict[str, Any]]:
    """Return all 8 sandbox tool definitions conforming to nested Chat Completions format."""
    return SANDBOX_TOOL_DEFINITIONS


def get_openai_tool_definitions(flat: bool = True) -> list[dict[str, Any]]:
    """Return all 8 sandbox tool definitions (flat by default for Responses API)."""
    return RESPONSES_SANDBOX_TOOL_DEFINITIONS if flat else SANDBOX_TOOL_DEFINITIONS


class SandboxWorkspace:
    """Manages an isolated LaTeX workspace sandbox with actuators and compiler tools."""

    def __init__(
        self,
        workspace_dir: Path | str,
        compiler: CLSILatexCompiler | None = None,
        evidence_retriever: Callable[[str], Any] | None = None,
    ) -> None:
        self.workspace_dir = Path(workspace_dir).resolve()
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.compiler = compiler
        self.evidence_retriever = evidence_retriever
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
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def write_file(self, path: str, content: str) -> dict[str, Any]:
        """Write or overwrite a file in the workspace, automatically creating subdirectories."""
        try:
            target = self._resolve_safe_path(path)
            if target.is_dir():
                return {"success": False, "error": f"Path is a directory, not a file: '{path}'."}

            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return {
                "success": True,
                "path": path,
                "bytes_written": len(content.encode("utf-8")),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def edit_file_block(
        self,
        path: str,
        target_block: str,
        replacement_block: str,
    ) -> dict[str, Any]:
        """Replace an exact block of text within a file with replacement text."""
        try:
            target = self._resolve_safe_path(path)
            if not target.exists():
                return {"success": False, "error": f"File not found: '{path}'."}
            if target.is_dir():
                return {"success": False, "error": f"Path is a directory: '{path}'."}

            content = target.read_text(encoding="utf-8")
            if target_block not in content:
                return {
                    "success": False,
                    "error": (
                        f"Target block not found in '{path}'. "
                        "Ensure exact character and whitespace match."
                    ),
                }

            new_content = content.replace(target_block, replacement_block, 1)
            target.write_text(new_content, encoding="utf-8")
            return {
                "success": True,
                "path": path,
                "message": f"Successfully replaced target block in '{path}'.",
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

            draft_id = uuid4()
            compile_fn = getattr(compiler, "compile", compiler)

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

            logs = compile_result.get("logs") or ""
            self.last_compiler_log = logs
            self.last_compiler_result = compile_result

            return compile_result
        except Exception as exc:
            error_msg = f"LaTeX compilation failed: {str(exc)}"
            self.last_compiler_log = error_msg
            return {"success": False, "error": error_msg, "logs": error_msg}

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
                "total_errors": total_errors,
                "total_warnings": total_warnings,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc), "diagnostics": [], "log": ""}

    def search_bibtex_keys(self, query: str = "") -> dict[str, Any]:
        """Search and list citation keys defined in references.bib."""
        try:
            bib_file = self.workspace_dir / "references.bib"
            if not bib_file.exists():
                return {
                    "success": True,
                    "query": query,
                    "keys": [],
                    "count": 0,
                    "message": "No references.bib file found in workspace.",
                }

            bib_content = bib_file.read_text(encoding="utf-8")
            raw_keys = re.findall(r"@\w+\s*\{\s*([^,\s]+)", bib_content)
            unique_keys: list[str] = []
            for k in raw_keys:
                cleaned = k.strip()
                if cleaned and cleaned not in unique_keys:
                    unique_keys.append(cleaned)

            q = query.strip().lower()
            if q:
                matching_keys = [k for k in unique_keys if q in k.lower()]
            else:
                matching_keys = unique_keys

            return {
                "success": True,
                "query": query,
                "keys": matching_keys,
                "count": len(matching_keys),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc), "keys": [], "count": 0}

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
            "list_directory": self.list_directory,
            "run_latex_compiler": self.run_latex_compiler,
            "inspect_compiler_log": self.inspect_compiler_log,
            "search_bibtex_keys": self.search_bibtex_keys,
            "query_library_evidence": self.query_library_evidence,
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
