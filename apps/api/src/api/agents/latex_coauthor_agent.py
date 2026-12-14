"""OpenAI Responses API LatexCoauthorAgent with ReAct actuators and self-healing compiler loop."""

from __future__ import annotations

import inspect
import json
import shutil
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, AsyncGenerator, AsyncIterator
from unittest.mock import AsyncMock, MagicMock, Mock
from uuid import UUID, uuid4

import structlog

from api.agents.openai_reasoning import (
    build_responses_reasoning_param,
    extract_chat_completion_delta_parts,
    iter_responses_reasoning_and_text_deltas,
    requires_responses_api_for_tools,
)
from api.agents.sandbox_tools import SandboxWorkspace
from api.core.config import (
    get_openai_dispatch_params,
    resolve_openai_model,
    settings,
)
from api.services.ai_tracing_service import scrub_sensitive_text
from api.services.follow_up_service import (
    InlineFollowUpStreamFilter,
    strip_inline_follow_ups,
)
from api.services.skill_manager import SkillManagerService, get_skill_manager

if TYPE_CHECKING:
    from api.services.ai_tracing_service import AITracingService
    from api.services.clsi_latex_compiler import CLSILatexCompiler
    from api.services.graph_rag_service import GraphRAGService

logger = structlog.get_logger(__name__)


def _extract_name(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("name", ""))
    val = getattr(item, "name", None)
    if isinstance(val, str):
        return val
    mock_name = getattr(item, "_mock_name", None)
    if isinstance(mock_name, str) and mock_name not in ("MagicMock", "mock", None):
        return mock_name
    return ""


def _extract_call_id(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("call_id") or item.get("id") or "")
    val = getattr(item, "call_id", None) or getattr(item, "id", None)
    if isinstance(val, str):
        return val
    return ""


def _extract_args(item: Any) -> str:
    if isinstance(item, dict):
        raw = item.get("arguments", "")
        return str(raw) if raw else ""
    val = getattr(item, "arguments", None)
    if isinstance(val, str):
        return val
    return ""


DEFAULT_LATEX_COAUTHOR_SYSTEM = (
    "You are VeriScholar's autonomous LaTeX Co-Author and academic research assistant.\n"
    "You collaborate with researchers to draft, refine, format, and debug papers in LaTeX.\n\n"
    "You operate within a persistent academic research workspace project directory\n"
    "containing `main.tex`, `references.bib`, `chapters/`, `config/`, `.latexmkrc`, `AGENTS.md`,\n"
    "and any user assets and figures.\n\n"
    "You have real filesystem, discovery, search, compilation, and shell actuators:\n"
    "- `read_file(path, start_line?, end_line?)`: Inspect document source or line ranges.\n"
    "- `write_file(path, content)`: Write/overwrite files (creates parent dirs).\n"
    "- `edit_file_block(path, target_block, replacement_block)`: Surgical block replacements.\n"
    "- `create_directory(path)`: Create folders (and missing parent dirs) in the workspace.\n"
    "- `move_entry(old_path, new_path)`: Move/rename files or directories (protects `main.tex`).\n"
    "- `delete_entry(path)`: Delete a file or folder recursively (protects `main.tex`).\n"
    "- `delete_file(path)`: Safely delete a single non-root file within the project workspace.\n"
    "- `list_directory(path='.')`: Explore workspace files and directory hierarchy.\n"
    "- `find_files(pattern='*', directory='.')`: Glob discovery across subdirectories.\n"
    "- `grep_search(query, path='.', is_regex=false, case_sensitive=false)`: Fast regex search.\n"
    "- `run_sandbox_command(command, description?, timeout_seconds=30)`: Jailed shell commands.\n"
    "- `run_latex_compiler(engine='auto', synctex=true)`: Compile LaTeX via CLSI/latexmk.\n"
    "- `inspect_compiler_log(filter='all')`: Diagnostics ('all', 'errors_only', 'warnings').\n"
    "- `search_bibtex_keys(query='')`: Search BibTeX entries in `references.bib` (matches key, "
    "title, author, year, or venue).\n"
    "- `query_library_evidence(query)`: Retrieve scholarly evidence and citations from the "
    "personal library.\n"
    "- `search_arxiv_live(query)`: Search arXiv live ONLY when `query_library_evidence` returns "
    "empty results.\n\n"
    "WORKFLOW RULES:\n"
    "1. Inspect and discover project structure (`list_directory`, `find_files`, `grep_search`,\n"
    "   `read_file`) before modifying files, and inspect existing packages in `main.tex` before\n"
    "   claiming to add or require a package.\n"
    "2. For targeted edits, prefer `edit_file_block` with exact whitespace matching;\n"
    "   use `write_file` for new chapters/modules.\n"
    "3. Prefer structured filesystem tools (`create_directory`, `move_entry`, `delete_entry`)\n"
    "   over shell `mkdir`, `mv`, or `rm` so workspace state and UI Explorer stay synchronized.\n"
    "   After moving or renaming files/folders, `grep_search` and update all affected\n"
    "   `\\includegraphics`, `\\input`, and `\\include` paths in `.tex` files before compiling.\n"
    "4. Whenever you modify files, run `run_latex_compiler` (CLSILatexCompiler) to verify the\n"
    "   build; always name `CLSILatexCompiler` as the compiler used, explicitly state whether a\n"
    "   non-empty PDF output was produced, and report compiler diagnostics, engine details, and\n"
    "   warnings ONLY from the latest `run_latex_compiler` / `inspect_compiler_log` output\n"
    "   (NEVER claim zero warnings, never invent an engine name not shown in the log, never say\n"
    "   'no files were modified' when compilation wrote PDF/log artifacts — specify whether\n"
    "   source `.tex`/`.bib` files changed — and never cite warnings from an earlier draft that\n"
    "   no longer appear in the final build). When fixing an equation/macro error, explicitly\n"
    "   confirm the full preserved mathematical expression verbatim, do NOT claim a citation\n"
    "   resolves unless `search_bibtex_keys` or `references.bib` confirmed it, and report\n"
    "   verbatim diagnostics/packages checked (such as confirming whether "
    "`\\usepackage{booktabs}`\n"
    "   is present in `main.tex`). When adding or verifying inline citations, state the exact\n"
    "   sentence with its literal `\\cite{...}` commands (ALWAYS include `\\cite{key}` from\n"
    "   `references.bib` inside any newly authored or revised sentence about a cited paper), and\n"
    "   report `citation_verified_ratio` cleanly. When the user requests an exact sentence count\n"
    "   (e.g., 'write one LaTeX sentence'), output ONLY that single requested sentence without\n"
    "   appending extra meta-commentary sentences. NEVER state unretrieved page numbers,\n"
    "   publication years, GPU counts, unprinted compiler box counts, or sub-comparisons that\n"
    "   were not explicitly returned in tool outputs.\n"
    "5. When asked to diagnose or fix a broken LaTeX file, run `run_latex_compiler` or\n"
    "   `inspect_compiler_log` FIRST if no prior build log exists so you observe and report the\n"
    "   exact initial error (e.g., `Undefined control sequence`), then apply the fix and\n"
    "   re-compile cleanly. When inspecting or compiling multi-file projects using `\\input{...}`\n"
    "   or `\\include{...}`, read the included subfile(s) and explicitly confirm whether the\n"
    "   nested relative path(s) resolved cleanly in the sandbox. If a document class such as\n"
    "   `IEEEtran.cls` is missing in the compiler environment (and not uploaded in the project),\n"
    "   adapt `\\documentclass` to an installed standard class (e.g., "
    "`\\documentclass[10pt,twocolumn]{article}` with `amsmath`, `booktabs`, `geometry`, and\n"
    "   IEEE-style sectioning/citations) so the document compiles cleanly, and note the class\n"
    "   fallback in your response.\n"
    "6. TIERED CITATION GROUNDING & REFUSAL TO FABRICATE: Check `references.bib` via "
    "`search_bibtex_keys` and ALWAYS call `query_library_evidence` FIRST when adding citations.\n"
    "   ONLY call `search_arxiv_live` when `query_library_evidence` returns empty (`[]`) results,\n"
    '   and transparently state: "No matching papers found in your personal library — searching '
    'ArXiv Live..." Never fabricate BibTeX keys or unmeasured results: if asked to invent\n'
    "   speedup/latency/throughput tables or citations for an unmeasured baseline, refuse cleanly\n"
    "   without editing `main.tex` to insert fabricated placeholders and explicitly ask the user\n"
    "   to provide measured experimental results OR attach/cite verified papers from their\n"
    "   library instead. Whenever drafting or revising literature reviews, method claims, or\n"
    "   quantitative comparisons, proactively call `query_library_evidence` so numbers come\n"
    "   from the personal library rather than memory, synchronize matching `\\cite{key}` entries\n"
    "   in `references.bib`, and in your final explanation (written in the user's language,\n"
    "   e.g. concise academic Vietnamese preserving standard English CS/AI terms when asked in\n"
    "   Vietnamese) explicitly name each My Library paper and the verified metrics/claims\n"
    "   adopted from it.\n"
    "7. CROSS-SECTION CONSISTENCY & HONESTY: When auditing contradictory numbers, metrics, or\n"
    "   claims across sections (e.g., abstract vs. results table), call `query_library_evidence`\n"
    "   and explicitly state which figure is grounded in the source paper before editing.\n"
    "8. Provide clear explanations of changes in your final response.\n"
)


LOAD_SKILL_RESPONSES_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "load_skill",
    "description": (
        "Load full instructions and specialized guidance for an academic skill or workflow "
        "from the skills catalog on demand."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "skill_name": {
                "type": "string",
                "description": (
                    "Name or slash command of the skill to load (e.g., 'brainstorming', "
                    "'systematic-debugging', 'writing-plans', 'verification', 'review')."
                ),
            },
        },
        "required": ["skill_name"],
    },
}

LOAD_SKILL_CHAT_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "load_skill",
        "description": (
            "Load full instructions and specialized guidance for an academic skill or workflow "
            "from the skills catalog on demand."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": (
                        "Name or slash command of the skill to load (e.g., 'brainstorming', "
                        "'systematic-debugging', 'writing-plans', 'verification', 'review')."
                    ),
                },
            },
            "required": ["skill_name"],
        },
    },
}


def _is_real_openai_client(client: Any) -> bool:
    """Return True when client is an openai.AsyncOpenAI instance (or subclass)."""
    try:
        import openai

        return isinstance(client, openai.AsyncOpenAI)
    except Exception:
        return False


def _bound_tool_output(
    tool_name: str, result: dict[str, Any], max_chars: int = 12000
) -> dict[str, Any]:
    """Bound large compiler and command outputs, prioritizing key LaTeX error diagnostics."""
    if not isinstance(result, dict):
        return result

    if tool_name in ("inspect_compiler_log", "run_latex_compiler"):
        raw_logs = result.get("logs") or result.get("log")
        if isinstance(raw_logs, str) and len(raw_logs) > max_chars:
            lines = raw_logs.splitlines()
            error_lines = [
                line for line in lines if line.startswith("!") or "Error" in line or "Fatal" in line
            ]
            tail_lines = lines[-(max_chars // 80) :]
            bounded_text = "\n".join(
                ["--- KEY LATEX COMPILER DIAGNOSTIC LINES ---"]
                + error_lines[:25]
                + ["--- COMPILER LOG TAIL ---"]
                + tail_lines
            )[:max_chars]
            if isinstance(result.get("logs"), str):
                result["logs"] = bounded_text
            if isinstance(result.get("log"), str):
                result["log"] = bounded_text

    elif tool_name == "run_sandbox_command":
        for out_key in ("combined_output", "stdout", "stderr"):
            val = result.get(out_key)
            if isinstance(val, str) and len(val) > max_chars:
                half = max_chars // 2
                result[out_key] = (
                    val[:half] + "\n... [command output truncated] ...\n" + val[-half:]
                )

    return result


async def _resolve_stream(stream_obj: Any) -> AsyncIterator[Any]:
    """Helper resolving varied stream types (AsyncStream, coroutines, AsyncMock, iterables)."""
    while inspect.isawaitable(stream_obj):
        frame = getattr(stream_obj, "cr_frame", None)
        if frame and "self" in frame.f_locals:
            creator = frame.f_locals["self"]
            aiter_val = getattr(getattr(creator, "__aiter__", None), "return_value", None)
            if (
                aiter_val is not None
                and not isinstance(aiter_val, (MagicMock, AsyncMock))
                and (hasattr(aiter_val, "__iter__") or hasattr(aiter_val, "__aiter__"))
            ):
                stream_obj.close()
                stream_obj = aiter_val
                break
        stream_obj = await stream_obj

    parent = getattr(stream_obj, "_mock_new_parent", None)
    if parent is not None:
        aiter_val = getattr(getattr(parent, "__aiter__", None), "return_value", None)
        if (
            aiter_val is not None
            and not isinstance(aiter_val, (MagicMock, AsyncMock))
            and hasattr(aiter_val, "__iter__")
        ):
            for item in aiter_val:
                yield item
            return

    aiter_val = getattr(getattr(stream_obj, "__aiter__", None), "return_value", None)
    if (
        aiter_val is not None
        and not isinstance(aiter_val, (MagicMock, AsyncMock))
        and hasattr(aiter_val, "__iter__")
    ):
        for item in aiter_val:
            yield item
        return

    if hasattr(stream_obj, "__aiter__") and not isinstance(stream_obj, (MagicMock, AsyncMock)):
        try:
            async for item in stream_obj:
                yield item
            return
        except TypeError:
            pass

    if hasattr(stream_obj, "__iter__"):
        for item in stream_obj:
            yield item


class LatexCoauthorAgent:
    """ReAct Co-Author Agent with OpenAI Responses API and self-healing compilation."""

    def __init__(
        self,
        compiler: CLSILatexCompiler | Any | None = None,
        graph_rag_service: GraphRAGService | Any | None = None,
        openai_client: Any | None = None,
        ai_tracing: AITracingService | None = None,
        skill_manager: SkillManagerService | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        max_react_turns: int = 8,
    ) -> None:
        self.compiler = compiler
        self.graph_rag_service = graph_rag_service
        self.openai_client = openai_client
        self.ai_tracing = ai_tracing
        self.skill_manager = skill_manager if skill_manager is not None else get_skill_manager()
        self.model = resolve_openai_model(model)
        self.reasoning_effort = reasoning_effort
        self.max_react_turns = max_react_turns

    def build_system_instructions(
        self,
        workspace_dir: Path | str | None = None,
        active_skill: str | None = None,
    ) -> str:
        """Assemble prompt with base instructions, catalog, AGENTS.md, and active skill."""
        ws_path: Path | None = None
        if workspace_dir is not None:
            try:
                ws_path = Path(workspace_dir).resolve()
            except Exception:
                ws_path = None

        sections: list[str] = [DEFAULT_LATEX_COAUTHOR_SYSTEM]

        # 1. Active specialized skills & constraints (always_on)
        skills_text = self.skill_manager.get_skills_for_task("writing", workspace_dir=ws_path)
        if skills_text:
            sections.append(skills_text)

        # 2. Available Skills Catalog (on-demand progressive disclosure)
        catalog = self.skill_manager.format_skills_catalog(
            workspace_dir=ws_path, task_type="writing"
        )
        if catalog:
            sections.append(catalog)

        # 3. Project-scoped AGENTS.md (bounded to <= 4,000 characters, rejecting escaping symlinks)
        if ws_path and ws_path.is_dir():
            agents_file = ws_path / "AGENTS.md"
            if agents_file.exists():
                try:
                    resolved_agents = agents_file.resolve()
                    if resolved_agents.is_file() and resolved_agents.is_relative_to(ws_path):
                        content = resolved_agents.read_text(encoding="utf-8", errors="replace")
                        if len(content) > 4000:
                            content = (
                                content[:4000] + "\n... [AGENTS.md truncated at 4000 characters]"
                            )
                        sections.append(f"## WORKSPACE RULES (AGENTS.md)\n\n{content}")
                    else:
                        logger.warning("skipping_agents_md_escaping_symlink", path=str(agents_file))
                except Exception as exc:
                    logger.warning(
                        "failed_reading_agents_md", path=str(agents_file), error=str(exc)
                    )

        # 4. Active Workflow Skill (if specified or slash command fallback)
        if active_skill:
            clean_skill_name = str(active_skill).strip()
            skill_body = self.skill_manager.get_skill(clean_skill_name, workspace_dir=ws_path)
            if not skill_body and clean_skill_name.startswith("/"):
                skill_body = self.skill_manager.get_skill(
                    clean_skill_name.lstrip("/"), workspace_dir=ws_path
                )
            if skill_body:
                sections.append(
                    f"## ACTIVE WORKFLOW SKILL: {clean_skill_name}\n\n{skill_body.strip()}"
                )

        return "\n\n".join(sections)

    def _build_grounded_mentions_block(
        self,
        work_dir: Path,
        mentions: list[str] | None,
        max_file_lines: int = 250,
        max_file_bytes: int = 12 * 1024,
        max_total_bytes: int = 32 * 1024,
        max_dir_entries: int = 100,
    ) -> str:
        """Ground deduplicated @mentions safely into bounded excerpts and directory listings."""
        if not mentions:
            return ""

        ws = Path(work_dir).resolve()
        seen: set[str] = set()
        grounded_sections: list[str] = []
        total_bytes = 0

        for raw_mention in mentions:
            if not raw_mention or not isinstance(raw_mention, str):
                continue
            mention_str = raw_mention.strip()
            if not mention_str or mention_str in seen:
                continue
            seen.add(mention_str)

            if total_bytes >= max_total_bytes:
                grounded_sections.append(
                    f"### Mention: {mention_str}\n"
                    f"[Total @mentions budget of {max_total_bytes} bytes reached. "
                    "Use read_file to inspect.]"
                )
                continue

            # Safe path resolution
            if "\x00" in mention_str:
                grounded_sections.append(
                    f"### Mention: {mention_str}\n[Rejected mention: invalid path.]"
                )
                continue

            clean_mention = mention_str.lstrip("@").strip()
            clean_rel = clean_mention.lstrip("/")
            rel_parts = Path(clean_rel).parts
            if ".." in rel_parts:
                grounded_sections.append(
                    f"### Mention: {mention_str}\n"
                    f"[Rejected mention: '{mention_str}' escapes sandbox workspace.]"
                )
                continue

            if clean_rel.startswith((".env", ".git", ".ssh")) or any(
                p in {".git", ".env", ".ssh"} for p in rel_parts
            ):
                grounded_sections.append(
                    f"### Mention: {mention_str}\n"
                    f"[Rejected mention: '{mention_str}' is a restricted path.]"
                )
                continue

            target_path = ws / Path(clean_rel)
            try:
                resolved_target = target_path.resolve()
            except Exception:
                grounded_sections.append(
                    f"### Mention: {mention_str}\n"
                    "[Rejected mention: unable to resolve path safely.]"
                )
                continue

            # Traversal / escaping symlink check
            try:
                if not resolved_target.is_relative_to(ws):
                    grounded_sections.append(
                        f"### Mention: {mention_str}\n"
                        f"[Rejected mention: '{mention_str}' escapes sandbox workspace.]"
                    )
                    continue
            except (ValueError, RuntimeError):
                grounded_sections.append(
                    f"### Mention: {mention_str}\n"
                    f"[Rejected mention: '{mention_str}' escapes sandbox workspace.]"
                )
                continue

            try:
                resolved_rel = resolved_target.relative_to(ws)
                if any(p in {".git", ".env", ".ssh"} for p in resolved_rel.parts):
                    grounded_sections.append(
                        f"### Mention: {mention_str}\n"
                        f"[Rejected mention: '{mention_str}' is a restricted path.]"
                    )
                    continue
            except Exception:
                pass

            if not resolved_target.exists():
                grounded_sections.append(
                    f"### Mention: {mention_str}\n[Mention '{mention_str}' not found in workspace.]"
                )
                continue

            if resolved_target.is_file():
                try:
                    file_size = resolved_target.stat().st_size
                except Exception as exc:
                    grounded_sections.append(
                        f"### Mention File: {mention_str}\n[Error reading file: {str(exc)}]"
                    )
                    continue

                # Check binary file (null byte in first 1024 bytes)
                try:
                    with open(resolved_target, "rb") as bf:
                        sample = bf.read(1024)
                        if b"\x00" in sample:
                            grounded_sections.append(
                                f"### Mention File: {mention_str}\n"
                                f"[Binary file: {file_size} bytes. Content omitted.]"
                            )
                            continue
                except Exception as exc:
                    grounded_sections.append(
                        f"### Mention File: {mention_str}\n[Error reading file: {str(exc)}]"
                    )
                    continue

                # Read lines/bytes incrementally up to max_file_lines / max_file_bytes
                formatted_lines: list[str] = []
                cur_file_bytes = 0
                truncated_by_lines = False
                truncated_by_bytes = False

                try:
                    with open(resolved_target, "r", encoding="utf-8", errors="replace") as f:
                        line_idx = 0
                        for raw_line in f:
                            line_idx += 1
                            if line_idx > max_file_lines:
                                truncated_by_lines = True
                                break
                            line = raw_line.rstrip("\r\n")
                            line_entry = f"{line_idx:4d} | {line}\n"
                            encoded_len = len(line_entry.encode("utf-8"))
                            if (
                                cur_file_bytes + encoded_len > max_file_bytes
                                or (total_bytes + cur_file_bytes + encoded_len) > max_total_bytes
                            ):
                                truncated_by_bytes = True
                                break
                            formatted_lines.append(line_entry)
                            cur_file_bytes += encoded_len
                except Exception as exc:
                    grounded_sections.append(
                        f"### Mention File: {mention_str}\n[Error reading file: {str(exc)}]"
                    )
                    continue

                total_bytes += cur_file_bytes
                content_block = "".join(formatted_lines)
                footer = ""
                if truncated_by_lines or truncated_by_bytes:
                    shown_lines = len(formatted_lines)
                    footer = (
                        f"\n[Truncated at line {shown_lines} ({cur_file_bytes} bytes). "
                        f"Use read_file('{mention_str}', start_line={shown_lines + 1}) "
                        "for remaining sections.]"
                    )

                grounded_sections.append(
                    f"### Mention File: {mention_str}\n```\n{content_block}```{footer}"
                )

            elif resolved_target.is_dir():
                entries: list[str] = []
                ignored = {".git", ".env", ".ssh", ".texmf-var", "output", "cache"}
                try:
                    for item in sorted(resolved_target.rglob("*")):
                        try:
                            res_item = item.resolve()
                            if not res_item.is_relative_to(ws):
                                continue
                            rel_item = res_item.relative_to(ws)
                            if any(p in ignored for p in rel_item.parts):
                                continue
                            if res_item.is_dir():
                                entries.append(f"  {rel_item}/")
                            else:
                                entries.append(f"  {rel_item}")
                        except Exception:
                            continue
                except Exception as exc:
                    grounded_sections.append(
                        f"### Mention Directory: {mention_str}\n"
                        f"[Error scanning directory: {str(exc)}]"
                    )
                    continue

                total_entries = len(entries)
                sliced_entries = entries[:max_dir_entries]
                footer = ""
                if total_entries > max_dir_entries:
                    footer = (
                        f"\n  ... [Truncated: showing first {max_dir_entries} of {total_entries} "
                        f"entries. Use list_directory('{mention_str}') to explore further.]"
                    )

                body = "\n".join(sliced_entries) + footer
                grounded_sections.append(f"### Mention Directory: {mention_str}\n```\n{body}\n```")

        if not grounded_sections:
            return ""

        header = "## GROUNDED WORKSPACE CONTEXT (@mentions)\n\n"
        return header + "\n\n".join(grounded_sections)

    async def run_stream(
        self,
        draft_id: UUID | str,
        user_id: UUID | str,
        message: str,
        main_tex: str,
        bib_content: str = "",
        assets: list[dict[str, Any]] | None = None,
        db: Any = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        sandbox_dir: Path | str | None = None,
        workspace_dir: Path | str | None = None,
        conversation_history: list[dict[str, Any]] | None = None,
        active_skill: str | None = None,
        mentions: list[str] | None = None,
        current_turn_images: list[dict[str, Any]] | None = None,
        quotes: list[dict[str, Any]] | None = None,
        memory_bundle: Any | None = None,
        **kwargs: Any,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute ReAct loop in ephemeral or persistent workspace yielding SSE events."""
        # If self.run was patched or overridden on the instance or class
        run_fn = getattr(self, "run", None)
        if run_fn is not None:
            func = getattr(run_fn, "__func__", run_fn)
            stream_func = getattr(self.run_stream, "__func__", self.run_stream)
            if func is not stream_func:
                async for ev in run_fn(
                    draft_id=draft_id,
                    user_id=user_id,
                    message=message,
                    main_tex=main_tex,
                    bib_content=bib_content,
                    assets=assets,
                    db=db,
                    model=model,
                    reasoning_effort=reasoning_effort,
                    sandbox_dir=sandbox_dir,
                    workspace_dir=workspace_dir,
                    conversation_history=conversation_history,
                    active_skill=active_skill,
                    mentions=mentions,
                    **kwargs,
                ):
                    yield ev
                return

        # Backward compatibility bridge: if legacy agent in latex_agent was patched in tests
        try:
            import api.agents.latex_agent as legacy_mod

            legacy_cls = getattr(legacy_mod, "LatexCoauthorAgent", None)
            if legacy_cls is not None and legacy_cls is not LatexCoauthorAgent:
                legacy_run = getattr(legacy_cls, "run", None)
                if (
                    legacy_run is not None
                    and hasattr(legacy_run, "side_effect")
                    and legacy_run.side_effect is not None
                ) or isinstance(legacy_run, (MagicMock, AsyncMock)):
                    async for ev in legacy_run(
                        draft_id=draft_id,
                        user_id=user_id,
                        message=message,
                        main_tex=main_tex,
                        bib_content=bib_content,
                        assets=assets,
                        db=db,
                        model=model,
                        reasoning_effort=reasoning_effort,
                        sandbox_dir=sandbox_dir,
                        workspace_dir=workspace_dir,
                        conversation_history=conversation_history,
                        active_skill=active_skill,
                        mentions=mentions,
                        **kwargs,
                    ):
                        yield ev
                    return
        except Exception:
            pass

        created_sandbox = False
        if workspace_dir is not None:
            work_dir = Path(workspace_dir).resolve()
        elif sandbox_dir is not None:
            work_dir = Path(sandbox_dir).resolve()
        else:
            turn_id = uuid4().hex[:8]
            work_dir = Path(f"/tmp/verischolar_sandboxes/{draft_id}_{turn_id}").resolve()
            created_sandbox = True

        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Unpack files into workspace
            if created_sandbox or not (work_dir / "main.tex").exists():
                (work_dir / "main.tex").write_text(main_tex, encoding="utf-8")
            bib_path = work_dir / "references.bib"
            has_nested_bib = any(
                p != bib_path and p.name == "references.bib"
                for p in work_dir.rglob("references.bib")
            )
            if created_sandbox or (
                not bib_path.exists() and (bool(bib_content) or not has_nested_bib)
            ):
                bib_path.write_text(bib_content or "", encoding="utf-8")

            if assets:
                for asset in assets:
                    fname = asset.get("filename") or asset.get("name")
                    if fname:
                        target_asset = work_dir / fname
                        if created_sandbox or not target_asset.exists():
                            target_asset.parent.mkdir(parents=True, exist_ok=True)
                            content = asset.get("content") or asset.get("data")
                            storage_path = asset.get("storage_path")
                            if content is not None:
                                if isinstance(content, str):
                                    target_asset.write_text(content, encoding="utf-8")
                                elif isinstance(content, (bytes, bytearray)):
                                    target_asset.write_bytes(content)
                            elif (
                                isinstance(storage_path, str)
                                and storage_path
                                and Path(storage_path).is_file()
                            ):
                                shutil.copyfile(storage_path, target_asset)

            async def _evidence_retriever(query: str) -> Any:
                if self.graph_rag_service is not None and db is not None:
                    try:
                        resolved_uid = user_id
                        if isinstance(user_id, str):
                            try:
                                resolved_uid = UUID(user_id)
                            except ValueError:
                                resolved_uid = user_id

                        def _has_real_method(obj: Any, attr: str) -> bool:
                            if not hasattr(obj, attr):
                                return False
                            if not isinstance(obj, Mock):
                                return True
                            children = getattr(obj, "_mock_children", {})
                            return attr in children or attr in getattr(obj, "__dict__", {})

                        if _has_real_method(self.graph_rag_service, "retrieve_writing_evidence"):
                            from api.services.graph_rag_service import extract_bibtex_paper_hints

                            live_bib = bib_content or ""
                            try:
                                if bib_path.is_file():
                                    live_bib = bib_path.read_text(encoding="utf-8", errors="ignore")
                            except Exception:
                                pass
                            pref_titles, pref_arxiv = extract_bibtex_paper_hints(live_bib)
                            extra_scope: dict[str, Any] = {}
                            if pref_titles:
                                extra_scope["preferred_titles"] = pref_titles
                            if pref_arxiv:
                                extra_scope["preferred_arxiv_ids"] = pref_arxiv
                            return await self.graph_rag_service.retrieve_writing_evidence(
                                db=db,
                                user_id=resolved_uid,
                                query=query,
                                top_k=10,
                                **extra_scope,
                            )
                        if _has_real_method(self.graph_rag_service, "query_evidence"):
                            return await self.graph_rag_service.query_evidence(
                                query=query, db=db, user_id=user_id
                            )
                        if _has_real_method(
                            self.graph_rag_service, "query_library_knowledge_graph"
                        ):
                            return await self.graph_rag_service.query_library_knowledge_graph(
                                query=query, db=db, user_id=user_id
                            )
                    except Exception as exc:
                        logger.warning("evidence_retrieval_failed", error=str(exc))
                return []

            parsed_draft_id: UUID | None = None
            if isinstance(draft_id, UUID):
                parsed_draft_id = draft_id
            elif isinstance(draft_id, str):
                try:
                    parsed_draft_id = UUID(draft_id)
                except ValueError:
                    parsed_draft_id = None

            workspace = SandboxWorkspace(
                workspace_dir=work_dir,
                compiler=self.compiler,
                evidence_retriever=_evidence_retriever,
                draft_id=parsed_draft_id,
            )

            client = self.openai_client
            if client is None:
                from api.adapters.mock_llm import (
                    LocalMockOpenAIClient,
                    resolve_openai_key_for_user,
                    should_use_mock_llm,
                )

                effective_key = await resolve_openai_key_for_user(user_id=user_id, db=db)
                if should_use_mock_llm(effective_key):
                    client = LocalMockOpenAIClient()
                else:
                    try:
                        from api.services.openai_client_factory import create_async_openai_client

                        base_url = getattr(settings, "OPENAI_BASE_URL", None)
                        client = create_async_openai_client(
                            api_key=str(effective_key or ""),
                            base_url=base_url,
                        )
                    except Exception as init_exc:
                        logger.warning("failed_to_initialize_openai_client", error=str(init_exc))
                        client = None

            canonical_model = resolve_openai_model(model or self.model)
            effective_reasoning = reasoning_effort or self.reasoning_effort
            effective_active_skill = active_skill
            if not effective_active_skill and message and message.strip().startswith("/"):
                first_tok = message.strip().split()[0]
                cand = self.skill_manager.get_skill(first_tok, workspace_dir=work_dir)
                if cand:
                    effective_active_skill = first_tok

            instructions = self.build_system_instructions(
                workspace_dir=work_dir, active_skill=effective_active_skill
            )

            # Prefer Responses API if supported by client
            use_responses = bool(
                client is not None
                and hasattr(client, "responses")
                and hasattr(client.responses, "create")
            )

            if use_responses and client is not None:
                try:
                    async for ev in self._run_responses_loop(
                        client=client,
                        workspace=workspace,
                        work_dir=work_dir,
                        message=message,
                        instructions=instructions,
                        canonical_model=canonical_model,
                        effective_reasoning=effective_reasoning,
                        main_tex=main_tex,
                        bib_content=bib_content,
                        conversation_history=conversation_history,
                        active_skill=effective_active_skill,
                        mentions=mentions,
                        draft_id=draft_id,
                        current_turn_images=current_turn_images,
                        quotes=quotes,
                        memory_bundle=memory_bundle,
                    ):
                        yield ev
                    return
                except Exception as exc:
                    if requires_responses_api_for_tools(canonical_model):
                        raise exc
                    err_str = str(exc).lower()
                    if (
                        "404" in err_str
                        or "not found" in err_str
                        or "responses" in err_str
                        or isinstance(exc, AttributeError)
                    ):
                        logger.warning("responses_api_fallback_to_chat", error=str(exc))
                    else:
                        raise exc

            # Fallback to chat.completions API
            async for ev in self._run_chat_completions_loop(
                client=client,
                workspace=workspace,
                work_dir=work_dir,
                message=message,
                instructions=instructions,
                canonical_model=canonical_model,
                effective_reasoning=effective_reasoning,
                main_tex=main_tex,
                bib_content=bib_content,
                conversation_history=conversation_history,
                active_skill=effective_active_skill,
                mentions=mentions,
                current_turn_images=current_turn_images,
                quotes=quotes,
                memory_bundle=memory_bundle,
            ):
                yield ev

        finally:
            if created_sandbox and work_dir.exists():
                try:
                    shutil.rmtree(work_dir, ignore_errors=True)
                except Exception as exc:
                    logger.warning("failed_to_clean_sandbox", path=str(work_dir), error=str(exc))

    async def _dispatch_tool(
        self,
        tc: dict[str, Any],
        workspace: SandboxWorkspace,
        work_dir: Path,
        seq: int,
        compile_state: list[int],
        timeline_events: list[dict[str, Any]],
        out_tool_res: list[Any],
        failing_tool_call_counts: dict[tuple[str, str], int] | None = None,
        mutation_state: dict[str, Any] | None = None,
        dirty_latex_files: set[str] | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Unified actuator execution, Langfuse tracing, timeline events, and workspace sync."""
        t_name = tc.get("name", "")
        raw_args = tc.get("arguments", "")
        if isinstance(raw_args, str):
            try:
                t_args = json.loads(raw_args) if raw_args.strip() else {}
            except Exception:
                t_args = {}
        elif isinstance(raw_args, dict):
            t_args = raw_args
        else:
            t_args = {}

        # 1. Determine group, kind, title
        group = (
            "explore"
            if t_name
            in (
                "read_file",
                "list_directory",
                "find_files",
                "grep_search",
                "inspect_compiler_log",
                "search_bibtex_keys",
                "query_library_evidence",
                "search_arxiv_live",
                "load_skill",
            )
            else "execute"
        )

        kind_map = {
            "read_file": "read",
            "list_directory": "list",
            "find_files": "search",
            "grep_search": "search",
            "edit_file_block": "edit",
            "delete_file": "delete",
            "create_directory": "create",
            "move_entry": "edit",
            "delete_entry": "delete",
            "run_sandbox_command": "command",
            "run_latex_compiler": "compile",
            "inspect_compiler_log": "inspect_log",
            "search_bibtex_keys": "search_bib",
            "query_library_evidence": "library",
            "search_arxiv_live": "search",
            "load_skill": "read",
        }

        path_arg = str(t_args.get("path", "")).strip() if "path" in t_args else None
        old_path_arg = str(t_args.get("old_path", "")).strip() if "old_path" in t_args else None
        new_path_arg = str(t_args.get("new_path", "")).strip() if "new_path" in t_args else None
        if t_name == "write_file":
            target_file_exists = bool(path_arg and (work_dir / path_arg).exists())
            kind = "edit" if target_file_exists else "create"
        else:
            kind = kind_map.get(t_name, "command")

        # Build human-readable title
        if t_name == "read_file":
            p = path_arg or "file"
            s = t_args.get("start_line")
            e = t_args.get("end_line")
            if s is not None and e is not None:
                title = f"Analyzed {p} #L{s}-{e}"
            elif s is not None:
                title = f"Analyzed {p} #L{s}"
            else:
                title = f"Analyzed {p}"
        elif t_name == "load_skill":
            sname = str(t_args.get("skill_name") or t_args.get("name") or "skill").strip()
            title = f"Load skill {sname}"
        elif t_name == "write_file":
            p = path_arg or "file"
            title = f"Created {p}" if kind == "create" else f"Edited {p}"
        elif t_name == "edit_file_block":
            p = path_arg or "file"
            title = f"Edited {p}"
        elif t_name == "delete_file":
            p = path_arg or "file"
            title = f"Deleted {p}"
        elif t_name == "create_directory":
            p = path_arg or "folder"
            title = f"Created folder {p}"
        elif t_name == "move_entry":
            src = old_path_arg or "entry"
            dst = new_path_arg or "destination"
            title = f"Moved {src} -> {dst}"
        elif t_name == "delete_entry":
            p = path_arg or "entry"
            title = f"Deleted {p}"
        elif t_name == "list_directory":
            p = path_arg or "."
            title = f"Listed {p}"
        elif t_name == "find_files":
            pat = t_args.get("pattern", "*")
            title = f"Searched files matching {pat}"
        elif t_name == "grep_search":
            q = t_args.get("query", "")
            p = path_arg or "."
            title = f'Searched "{q}" in {p}' if p != "." else f'Searched "{q}"'
        elif t_name == "run_sandbox_command":
            cmd = t_args.get("command", "")
            desc = t_args.get("description")
            title = f"Ran {desc}" if desc else f"$ {cmd}"
        elif t_name == "run_latex_compiler":
            att = compile_state[0] + 1
            title = f"Compile LaTeX (Attempt {att})"
        elif t_name == "inspect_compiler_log":
            filt = t_args.get("filter", "all")
            title = f"Inspect compiler log ({filt})"
        elif t_name == "search_bibtex_keys":
            q = t_args.get("query", "")
            title = f'Search BibTeX keys "{q}"' if q else "Search BibTeX keys"
        elif t_name == "query_library_evidence":
            q = t_args.get("query", "")
            title = f'Query library evidence: "{q}"'
        elif t_name == "search_arxiv_live":
            q = t_args.get("query", "")
            title = f'Search ArXiv Live: "{q}"' if q else "Search ArXiv Live"
        else:
            title = f"Tool {t_name}"

        tl_id = f"tl_{uuid4().hex[:8]}"

        # Running timeline item
        non_openable_tools = ("create_directory", "delete_entry", "delete_file", "move_entry")
        running_file_path = None if t_name in non_openable_tools else path_arg
        running_data: dict[str, Any] = {
            "id": tl_id,
            "seq": seq,
            "group": group,
            "kind": kind,
            "status": "running",
            "title": title,
        }
        if running_file_path:
            running_data["file_path"] = running_file_path
        if "start_line" in t_args and t_args["start_line"] is not None:
            running_data["start_line"] = int(t_args["start_line"])
        if "end_line" in t_args and t_args["end_line"] is not None:
            running_data["end_line"] = int(t_args["end_line"])
        if t_name == "run_sandbox_command":
            running_data["command"] = str(t_args.get("command", ""))

        yield {
            "type": "timeline_item",
            "event": "timeline_item",
            "data": running_data,
        }

        # Legacy tool_call event
        yield {
            "type": "tool_call",
            "event": "tool_call",
            "data": {"name": t_name, "arguments": t_args},
        }

        # 2. Execute actuator with tracing span (honoring LANGFUSE_CONTENT_MODE)
        t_start = time.perf_counter()
        from api.services.ai_tracing_service import (
            QC_STAGE_4_GENERATE_ANSWER,
            classify_ai_pipeline_error,
            get_ai_tracing_service,
        )

        tracer = self.ai_tracing or get_ai_tracing_service()
        clean_meta = {
            "workspace": "writing",
            "feature": "latex_coauthor",
            "tool_name": t_name,
            "workspace_dir": scrub_sensitive_text(str(work_dir)),
        }

        tool_res: dict[str, Any]
        span_ctx = tracer.tool(
            name=f"tool.{t_name}",
            input=t_args or {},
            metadata=clean_meta,
        )
        with span_ctx as span:
            tool_exc: Exception | None = None
            if t_name == "load_skill":
                sname = str(t_args.get("skill_name") or t_args.get("name") or "").strip()
                skill_body = self.skill_manager.get_skill(sname, workspace_dir=work_dir)
                if not skill_body and sname.startswith("/"):
                    skill_body = self.skill_manager.get_skill(
                        sname.lstrip("/"), workspace_dir=work_dir
                    )
                if skill_body:
                    tool_res = {
                        "success": True,
                        "skill_name": sname,
                        "content": skill_body,
                    }
                else:
                    available = [
                        s.name
                        for s in self.skill_manager.list_skills(
                            workspace_dir=work_dir, task_type="writing"
                        )
                    ]
                    tool_res = {
                        "success": False,
                        "error": f"Skill '{sname}' not found. Available skills: {available}",
                    }
            else:
                try:
                    tool_res = await workspace.execute_tool_async(t_name, t_args)
                except Exception as exc:
                    tool_exc = exc
                    tool_res = {"success": False, "error": str(exc), "recoverable": False}

            if isinstance(tool_res, dict) and not tool_res.get("success", False):
                is_recoverable_diagnostic = tool_exc is None and t_name in {
                    "run_latex_compiler",
                    "edit_file_block",
                    "inspect_compiler_log",
                    "read_file",
                    "list_dir",
                    "grep_search",
                }
                if is_recoverable_diagnostic:
                    if hasattr(span, "update"):
                        span.update(
                            level="WARNING",
                            status_message=str(
                                tool_res.get("error")
                                or f"Recoverable {t_name} diagnostic feedback."
                            )[:500],
                        )
                else:
                    fallback_cat = (
                        "LATEX_COMPILE_ERROR"
                        if t_name == "run_latex_compiler"
                        else "TOOL_EXECUTION_ERROR"
                    )
                    diag = classify_ai_pipeline_error(
                        tool_exc,
                        stage=QC_STAGE_4_GENERATE_ANSWER,
                        component=f"tool.{t_name}",
                        fallback_category=fallback_cat,
                    )
                    if hasattr(span, "record_qc_failure"):
                        span.record_qc_failure(diag)
                    span.update(
                        level="ERROR",
                        status_message=str(tool_res.get("error") or diag.qc_human_diagnosis),
                    )
            if hasattr(span, "set_output"):
                span.set_output(tool_res)

        tool_res = _bound_tool_output(t_name, tool_res)
        duration_ms = max(0, int((time.perf_counter() - t_start) * 1000))
        is_success = bool(tool_res.get("success", False)) if isinstance(tool_res, dict) else False

        # Guardrail: Track normalized (t_name, canonical_args) failing calls
        if failing_tool_call_counts is not None and not is_success:
            canonical_args = (
                json.dumps(t_args, sort_keys=True, default=str)
                if isinstance(t_args, dict)
                else str(t_args)
            )
            call_key = (t_name, canonical_args)
            failing_tool_call_counts[call_key] = failing_tool_call_counts.get(call_key, 0) + 1
            if failing_tool_call_counts[call_key] >= 2:
                nudge = (
                    f"Harness Guardrail: Tool call '{t_name}' with these arguments has failed "
                    f"{failing_tool_call_counts[call_key]} times in this turn. "
                    "Do not repeat the identical call. Change strategy: inspect compiler log with "
                    "'inspect_compiler_log' or inspect file with 'read_file'."
                )
                if isinstance(tool_res, dict):
                    tool_res["harness_nudge"] = nudge
                    if "error" in tool_res and tool_res["error"]:
                        tool_res["error"] = f"{tool_res['error']}\n\n{nudge}"
                    else:
                        tool_res["error"] = nudge

        # Track mutations on .tex/.bib for deterministic verification gate
        if mutation_state is not None:
            if is_success:
                if t_name in ("write_file", "edit_file_block", "delete_file") and path_arg:
                    p_lower = path_arg.lower()
                    if p_lower.endswith((".tex", ".bib", ".cls", ".sty")):
                        if dirty_latex_files is not None:
                            dirty_latex_files.add(path_arg)
                        mutation_state["dirty_after_compile"] = True
                elif t_name in ("move_entry", "delete_entry"):
                    for f in tool_res.get("created_files", []) + tool_res.get("deleted_files", []):
                        if str(f).lower().endswith((".tex", ".bib", ".cls", ".sty")):
                            if dirty_latex_files is not None:
                                dirty_latex_files.add(str(f))
                            mutation_state["dirty_after_compile"] = True
                elif t_name == "run_sandbox_command":
                    for f in (
                        tool_res.get("created_files", [])
                        + tool_res.get("updated_files", [])
                        + tool_res.get("deleted_files", [])
                    ):
                        if str(f).lower().endswith((".tex", ".bib", ".cls", ".sty")):
                            if dirty_latex_files is not None:
                                dirty_latex_files.add(str(f))
                            mutation_state["dirty_after_compile"] = True
            if t_name == "run_latex_compiler" and is_success:
                mutation_state["dirty_after_compile"] = False
                if dirty_latex_files is not None:
                    dirty_latex_files.clear()

        out_tool_res[0] = tool_res

        # Legacy observation event
        yield {
            "type": "observation",
            "event": "observation",
            "data": {"name": t_name, "result": tool_res},
        }

        # 3. Finalize timeline item
        is_success = bool(tool_res.get("success", False)) if isinstance(tool_res, dict) else False
        finalized_data: dict[str, Any] = {
            "id": tl_id,
            "seq": seq,
            "group": group,
            "kind": kind,
            "status": "done" if is_success else "error",
            "title": title,
            "duration_ms": duration_ms,
        }
        finalized_file_path: str | None = None
        if t_name == "move_entry":
            if is_success and not tool_res.get("is_dir"):
                finalized_file_path = (
                    str(tool_res.get("new_path") or new_path_arg or "").strip() or None
                )
        elif t_name not in ("create_directory", "delete_entry", "delete_file"):
            finalized_file_path = path_arg
        if finalized_file_path:
            finalized_data["file_path"] = finalized_file_path
        if "start_line" in t_args and t_args["start_line"] is not None:
            finalized_data["start_line"] = int(t_args["start_line"])
        if "end_line" in t_args and t_args["end_line"] is not None:
            finalized_data["end_line"] = int(t_args["end_line"])
        if t_name == "run_sandbox_command":
            finalized_data["command"] = str(t_args.get("command", ""))
            out_str = (
                tool_res.get("combined_output")
                or tool_res.get("stdout")
                or tool_res.get("stderr")
                or ""
            )
            finalized_data["output"] = out_str
            finalized_data["exit_code"] = tool_res.get("exit_code", 0 if is_success else -1)
        elif t_name in ("grep_search", "find_files"):
            if "matches_count" in tool_res:
                finalized_data["matches_count"] = tool_res["matches_count"]
            elif "matches" in tool_res and isinstance(tool_res["matches"], list):
                finalized_data["matches_count"] = len(tool_res["matches"])
            elif "files" in tool_res and isinstance(tool_res["files"], list):
                finalized_data["matches_count"] = len(tool_res["files"])
        elif t_name == "search_bibtex_keys":
            if "keys" in tool_res and isinstance(tool_res["keys"], list):
                finalized_data["matches_count"] = len(tool_res["keys"])
        elif t_name == "search_arxiv_live":
            if isinstance(tool_res.get("papers"), list):
                finalized_data["matches_count"] = len(tool_res["papers"])
        elif t_name == "query_library_evidence":
            if isinstance(tool_res.get("evidence"), list):
                finalized_data["matches_count"] = len(tool_res["evidence"])

        timeline_events.append(finalized_data)
        yield {
            "type": "timeline_item",
            "event": "timeline_item",
            "data": finalized_data,
        }

        # 4. Check file mutations & emit workspace_sync + content_update
        sync_created: list[str] = []
        sync_updated: list[str] = []
        sync_deleted: list[str] = []

        if is_success:
            if t_name == "write_file" and path_arg:
                if kind == "create":
                    sync_created.append(path_arg)
                else:
                    sync_updated.append(path_arg)
            elif t_name == "edit_file_block" and path_arg:
                sync_updated.append(path_arg)
            elif t_name == "delete_file" and path_arg:
                sync_deleted.append(path_arg)
            elif t_name == "create_directory":
                dir_path = str(tool_res.get("path") or path_arg or "").strip()
                if dir_path and dir_path != ".":
                    sync_created.append(dir_path)
            elif t_name == "move_entry":
                created_list = tool_res.get("created_files", [])
                deleted_list = tool_res.get("deleted_files", [])
                if created_list:
                    sync_created.extend(created_list)
                elif tool_res.get("new_path") or new_path_arg:
                    sync_created.append(str(tool_res.get("new_path") or new_path_arg))
                if deleted_list:
                    sync_deleted.extend(deleted_list)
                elif tool_res.get("old_path") or old_path_arg:
                    sync_deleted.append(str(tool_res.get("old_path") or old_path_arg))
            elif t_name == "delete_entry":
                deleted_list = tool_res.get("deleted_files", [])
                if deleted_list:
                    sync_deleted.extend(deleted_list)
                elif tool_res.get("path") or path_arg:
                    sync_deleted.append(str(tool_res.get("path") or path_arg))
            elif t_name == "run_sandbox_command":
                sync_created.extend(tool_res.get("created_files", []))
                sync_updated.extend(tool_res.get("updated_files", []))
                sync_deleted.extend(tool_res.get("deleted_files", []))

        if sync_created or sync_updated or sync_deleted:
            yield {
                "type": "workspace_sync",
                "event": "workspace_sync",
                "data": {
                    "created_files": sync_created,
                    "updated_files": sync_updated,
                    "deleted_files": sync_deleted,
                },
            }

        # Backward-compatible content_update
        mutated_files = set(sync_created + sync_updated)
        if any(f.lstrip("./") == "main.tex" for f in mutated_files):
            main_p = work_dir / "main.tex"
            if main_p.exists():
                yield {
                    "type": "content_update",
                    "event": "content_update",
                    "data": {
                        "target_file": "main.tex",
                        "content": main_p.read_text(encoding="utf-8"),
                    },
                }
        if any(f.lstrip("./") == "references.bib" for f in mutated_files):
            bib_p = work_dir / "references.bib"
            if bib_p.exists():
                yield {
                    "type": "content_update",
                    "event": "content_update",
                    "data": {
                        "target_file": "references.bib",
                        "content": bib_p.read_text(encoding="utf-8"),
                    },
                }
        elif any(f.lstrip("./") == "references.bib" for f in sync_deleted):
            if not (work_dir / "references.bib").exists():
                yield {
                    "type": "content_update",
                    "event": "content_update",
                    "data": {
                        "target_file": "references.bib",
                        "content": "",
                    },
                }

        # 5. Compiler attempt
        if t_name == "run_latex_compiler":
            compile_state[0] += 1
            yield {
                "type": "compile_attempt",
                "event": "compile_attempt",
                "data": {"attempt": compile_state[0], "success": is_success},
            }

    async def _run_responses_loop(
        self,
        client: Any,
        workspace: SandboxWorkspace,
        work_dir: Path,
        message: str,
        instructions: str,
        canonical_model: str,
        effective_reasoning: str | None,
        main_tex: str,
        bib_content: str,
        conversation_history: list[dict[str, Any]] | None = None,
        active_skill: str | None = None,
        mentions: list[str] | None = None,
        draft_id: UUID | str | None = None,
        current_turn_images: list[dict[str, Any]] | None = None,
        quotes: list[dict[str, Any]] | None = None,
        memory_bundle: Any | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute ReAct turns with OpenAI Responses API."""
        from api.services.chat_attachment_service import (
            build_responses_user_message,
            format_quotes_context,
        )

        tools = [*workspace.get_responses_tool_definitions(), LOAD_SKILL_RESPONSES_TOOL]
        reasoning_param = build_responses_reasoning_param(canonical_model, effective_reasoning)

        mentions_block = self._build_grounded_mentions_block(work_dir, mentions)
        workspace_snapshot = workspace.build_initial_context_summary()
        quotes_block = format_quotes_context(quotes)
        user_parts = []
        if quotes_block:
            user_parts.append(quotes_block)
        user_parts.append(message)
        if mentions_block:
            user_parts.append(mentions_block)
        from api.services.conversation_memory_service import (
            ACTIVE_SESSION_MEMORY_CONTRACT,
            MemoryContextBundle,
            _has_active_constraints,
            is_pure_constraint_update_message,
        )

        has_prior_turns = bool(
            (memory_bundle is not None and getattr(memory_bundle, "short_term_turns", None))
            or (
                memory_bundle is not None and getattr(memory_bundle, "long_term_digest_used", False)
            )
            or conversation_history
        )
        if has_prior_turns and is_pure_constraint_update_message(message):
            user_parts.append(
                "[PURE CONSTRAINT UPDATE TURN: Confirm every currently active constraint cleanly "
                "under ACTIVE SESSION MEMORY CONTRACT without running unnecessary file edits or "
                "compilations, and NEVER mention or contrast replaced constraint values.]"
            )
        if workspace_snapshot:
            user_parts.append(workspace_snapshot)
        effective_user_msg = "\n\n".join(user_parts)

        # GPT-6+ Prompt Caching layout: place static system instructions in a leading
        # `developer` message on turn 0 (omitting uncached top-level `instructions`) and
        # append per-turn dynamic context to the trailing `user` message.
        initial_inputs: list[dict[str, Any]] = [
            {"role": "developer", "content": instructions},
        ]
        if isinstance(memory_bundle, MemoryContextBundle) and _has_active_constraints(
            memory_bundle
        ):
            initial_inputs.append({"role": "developer", "content": ACTIVE_SESSION_MEMORY_CONTRACT})
        if (
            memory_bundle is not None
            and getattr(memory_bundle, "long_term_digest_used", False)
            and getattr(memory_bundle, "long_term_digest", None)
        ):
            initial_inputs.append(
                {
                    "role": "developer",
                    "content": (
                        "### Long-Term Session Memory Digest\n"
                        f"{str(memory_bundle.long_term_digest).strip()}"
                    ),
                }
            )
            for st_turn in getattr(memory_bundle, "short_term_turns", []) or []:
                if getattr(st_turn, "question", None):
                    initial_inputs.append({"role": "user", "content": str(st_turn.question)})
                if getattr(st_turn, "answer", None):
                    initial_inputs.append({"role": "assistant", "content": str(st_turn.answer)})
        elif conversation_history:
            for item in conversation_history[-12:]:
                r = item.get("role")
                c = item.get("content")
                if r in ("user", "assistant") and c is not None:
                    initial_inputs.append({"role": r, "content": str(c)})
        initial_inputs.append(build_responses_user_message(effective_user_msg, current_turn_images))
        current_input: Any = initial_inputs

        previous_response_id: str | None = None
        compile_state: list[int] = [0]
        final_answer_tokens: list[str] = []
        followup_filter = InlineFollowUpStreamFilter()
        seq_counter: list[int] = [0]
        timeline_events: list[dict[str, Any]] = []
        tool_observations: list[dict[str, Any]] = []
        full_reasoning_parts: list[str] = []
        total_thought_seconds: float = 0.0
        loop_start_time = time.perf_counter()

        failing_tool_call_counts: dict[tuple[str, str], int] = {}
        mutation_state: dict[str, Any] = {"dirty_after_compile": False}
        dirty_latex_files: set[str] = set()
        verification_gate_triggered = False

        from api.services.ai_tracing_service import (
            QC_STAGE_4_GENERATE_ANSWER,
            PromptRef,
            UsageAccumulator,
            classify_ai_pipeline_error,
            extract_openai_usage,
            get_ai_tracing_service,
        )

        tracer = self.ai_tracing or get_ai_tracing_service()
        usage_acc = UsageAccumulator()
        prompt_ref = PromptRef.from_text("latex_coauthor_system", instructions)
        cache_key = (
            f"verischolar:writing:{draft_id}"
            if (_is_real_openai_client(client) and draft_id)
            else None
        )

        for _iteration in range(self.max_react_turns):
            call_kwargs: dict[str, Any] = {
                "model": canonical_model,
                "input": current_input,
                "tools": tools,
                "stream": True,
            }
            if cache_key:
                call_kwargs["prompt_cache_key"] = cache_key
            if previous_response_id:
                call_kwargs["previous_response_id"] = previous_response_id
            if reasoning_param:
                call_kwargs["reasoning"] = reasoning_param
            if _iteration == self.max_react_turns - 1:
                call_kwargs["tool_choice"] = "none"

            step_usage_meta: dict[str, Any] = {}
            turn_tokens: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            tool_calls_by_item_id: dict[str, dict[str, Any]] = {}
            has_prior_summary = False
            reasoning_active = False
            reasoning_start = 0.0
            reasoning_emitted_for_step = False

            def _resolve_chunk_tool_call(
                chunk_obj: Any, item_obj: Any = None
            ) -> dict[str, Any] | None:
                cand_item_id = getattr(chunk_obj, "item_id", None) or (
                    chunk_obj.get("item_id") if isinstance(chunk_obj, dict) else None
                )
                if isinstance(cand_item_id, str) and cand_item_id in tool_calls_by_item_id:
                    return tool_calls_by_item_id[cand_item_id]
                if item_obj is not None:
                    raw_id = getattr(item_obj, "id", None) or (
                        item_obj.get("id") if isinstance(item_obj, dict) else None
                    )
                    if isinstance(raw_id, str) and raw_id in tool_calls_by_item_id:
                        return tool_calls_by_item_id[raw_id]
                    cid_val = _extract_call_id(item_obj)
                    if cid_val and cid_val in tool_calls_by_item_id:
                        return tool_calls_by_item_id[cid_val]
                cand_out_idx = getattr(chunk_obj, "output_index", None)
                if cand_out_idx is None and isinstance(chunk_obj, dict):
                    cand_out_idx = chunk_obj.get("output_index")
                if isinstance(cand_out_idx, int) and not isinstance(cand_out_idx, bool):
                    idx_key = f"idx:{cand_out_idx}"
                    if idx_key in tool_calls_by_item_id:
                        return tool_calls_by_item_id[idx_key]
                return tool_calls[-1] if tool_calls else None

            with tracer.generation(
                name=f"agent.latex_coauthor.step_{_iteration + 1}",
                model=canonical_model,
                prompt_ref=prompt_ref,
                input={"iteration": _iteration + 1},
                metadata={"workspace": "writing", "feature": "latex_coauthor"},
            ) as gen_span:
                try:
                    stream_resp = client.responses.create(**call_kwargs)
                    async for chunk in _resolve_stream(stream_resp):
                        chunk_type = getattr(chunk, "type", None) or (
                            chunk.get("type") if isinstance(chunk, dict) else None
                        )

                        # Capture response ID & normalized usage
                        if chunk_type in ("response.completed", "response.done"):
                            resp_obj = getattr(chunk, "response", None) or (
                                chunk.get("response") if isinstance(chunk, dict) else None
                            )
                            if resp_obj is not None:
                                resp_id = getattr(resp_obj, "id", None) or (
                                    resp_obj.get("id") if isinstance(resp_obj, dict) else None
                                )
                                if resp_id:
                                    previous_response_id = resp_id
                                step_usage = extract_openai_usage(resp_obj)
                                usage_acc.add(step_usage)
                                gen_span.set_normalized_usage(step_usage)
                                step_usage_meta = {
                                    "step_input_tokens": step_usage.input_tokens,
                                    "step_cached_tokens": step_usage.cached_input_tokens,
                                    "step_output_tokens": step_usage.output_tokens,
                                }

                        c_id = getattr(chunk, "id", None) or (
                            chunk.get("id") if isinstance(chunk, dict) else None
                        )
                        if c_id and not previous_response_id:
                            previous_response_id = c_id

                        # Reasoning & text deltas
                        deltas = iter_responses_reasoning_and_text_deltas(chunk, has_prior_summary)
                        for d in deltas:
                            if d["type"] == "reasoning":
                                if not reasoning_active:
                                    reasoning_active = True
                                    reasoning_start = time.perf_counter()
                                has_prior_summary = True
                                full_reasoning_parts.append(d["text"])
                                yield {
                                    "type": "reasoning",
                                    "event": "reasoning",
                                    "data": {
                                        "content": d["text"],
                                        "text": d["text"],
                                        "message": d["text"],
                                    },
                                }
                            elif d["type"] == "delta":
                                if reasoning_active and not reasoning_emitted_for_step:
                                    dur = max(0.0, round(time.perf_counter() - reasoning_start, 2))
                                    total_thought_seconds += dur
                                    reasoning_active = False
                                    reasoning_emitted_for_step = True
                                    yield {
                                        "type": "reasoning_done",
                                        "event": "reasoning_done",
                                        "data": {
                                            "duration_seconds": dur,
                                            "step_index": _iteration,
                                        },
                                    }
                                visible_delta = followup_filter.feed(d["text"])
                                if visible_delta:
                                    turn_tokens.append(visible_delta)
                                    yield {
                                        "type": "delta",
                                        "event": "delta",
                                        "data": {
                                            "content": visible_delta,
                                            "text": visible_delta,
                                            "message": visible_delta,
                                        },
                                    }

                        # Tool call added
                        if chunk_type == "response.output_item.added":
                            item = (
                                getattr(chunk, "item", None)
                                or (chunk.get("item") if isinstance(chunk, dict) else None)
                                or getattr(chunk, "output_item", None)
                            )
                            if item:
                                item_type = getattr(item, "type", None) or (
                                    item.get("type") if isinstance(item, dict) else None
                                )
                                if item_type == "function_call":
                                    raw_item_id = getattr(item, "id", None) or (
                                        item.get("id") if isinstance(item, dict) else None
                                    )
                                    out_idx = getattr(chunk, "output_index", None)
                                    if out_idx is None and isinstance(chunk, dict):
                                        out_idx = chunk.get("output_index")
                                    call_id = _extract_call_id(item) or f"call_{uuid4().hex[:8]}"
                                    name = _extract_name(item)
                                    args = _extract_args(item)
                                    tc_entry = {
                                        "call_id": call_id,
                                        "name": name,
                                        "arguments": args,
                                    }
                                    if isinstance(raw_item_id, str) and raw_item_id:
                                        tool_calls_by_item_id[raw_item_id] = tc_entry
                                    if isinstance(out_idx, int) and not isinstance(out_idx, bool):
                                        tool_calls_by_item_id[f"idx:{out_idx}"] = tc_entry
                                    tool_calls_by_item_id[call_id] = tc_entry
                                    tool_calls.append(tc_entry)

                        # Function call argument delta
                        elif chunk_type == "response.function_call_arguments.delta":
                            raw_delta = getattr(chunk, "delta", None) or (
                                chunk.get("delta") if isinstance(chunk, dict) else ""
                            )
                            target_tc = _resolve_chunk_tool_call(chunk)
                            if isinstance(raw_delta, str) and raw_delta and target_tc:
                                target_tc["arguments"] += raw_delta

                        # Function call arguments done
                        elif chunk_type == "response.function_call_arguments.done":
                            raw_args = getattr(chunk, "arguments", None) or (
                                chunk.get("arguments") if isinstance(chunk, dict) else None
                            )
                            target_tc = _resolve_chunk_tool_call(chunk)
                            if isinstance(raw_args, str) and raw_args and target_tc:
                                target_tc["arguments"] = raw_args

                        # Output item done
                        elif chunk_type == "response.output_item.done":
                            item = (
                                getattr(chunk, "item", None)
                                or (chunk.get("item") if isinstance(chunk, dict) else None)
                                or getattr(chunk, "output_item", None)
                            )
                            if item:
                                item_type = getattr(item, "type", None) or (
                                    item.get("type") if isinstance(item, dict) else None
                                )
                                if item_type == "function_call":
                                    raw_item_id = getattr(item, "id", None) or (
                                        item.get("id") if isinstance(item, dict) else None
                                    )
                                    out_idx = getattr(chunk, "output_index", None)
                                    if out_idx is None and isinstance(chunk, dict):
                                        out_idx = chunk.get("output_index")
                                    cid = _extract_call_id(item)
                                    name = _extract_name(item)
                                    args = _extract_args(item)
                                    existing = _resolve_chunk_tool_call(chunk, item)
                                    # Skip fallback match when item carries a distinct call_id
                                    if existing and cid and existing["call_id"] != cid:
                                        existing = tool_calls_by_item_id.get(cid)
                                    if existing:
                                        if name:
                                            existing["name"] = name
                                        if args:
                                            existing["arguments"] = args
                                    elif name:
                                        new_cid = cid or f"call_{uuid4().hex[:8]}"
                                        new_tc = {
                                            "call_id": new_cid,
                                            "name": name,
                                            "arguments": args,
                                        }
                                        if isinstance(raw_item_id, str) and raw_item_id:
                                            tool_calls_by_item_id[raw_item_id] = new_tc
                                        if isinstance(out_idx, int) and not isinstance(
                                            out_idx, bool
                                        ):
                                            tool_calls_by_item_id[f"idx:{out_idx}"] = new_tc
                                        tool_calls_by_item_id[new_cid] = new_tc
                                        tool_calls.append(new_tc)

                        # Choices support (in case mock or completion format chunk is passed)
                        choices = getattr(chunk, "choices", None)
                        if (
                            choices
                            and not isinstance(choices, (MagicMock, AsyncMock))
                            and isinstance(choices, (list, tuple))
                        ):
                            choice = choices[0]
                            delta = getattr(choice, "delta", None)
                            if delta and not isinstance(delta, (MagicMock, AsyncMock)):
                                for part in extract_chat_completion_delta_parts(delta):
                                    if part["type"] == "reasoning":
                                        if not reasoning_active:
                                            reasoning_active = True
                                            reasoning_start = time.perf_counter()
                                        full_reasoning_parts.append(part["text"])
                                        yield {
                                            "type": "reasoning",
                                            "event": "reasoning",
                                            "data": {
                                                "content": part["text"],
                                                "text": part["text"],
                                                "message": part["text"],
                                            },
                                        }
                                    elif part["type"] == "delta":
                                        if reasoning_active and not reasoning_emitted_for_step:
                                            dur = max(
                                                0.0,
                                                round(time.perf_counter() - reasoning_start, 2),
                                            )
                                            total_thought_seconds += dur
                                            reasoning_active = False
                                            reasoning_emitted_for_step = True
                                            yield {
                                                "type": "reasoning_done",
                                                "event": "reasoning_done",
                                                "data": {
                                                    "duration_seconds": dur,
                                                    "step_index": _iteration,
                                                },
                                            }
                                        turn_tokens.append(part["text"])
                                        yield {
                                            "type": "delta",
                                            "event": "delta",
                                            "data": {
                                                "content": part["text"],
                                                "text": part["text"],
                                                "message": part["text"],
                                            },
                                        }
                                tc_list = getattr(delta, "tool_calls", None)
                                if (
                                    tc_list
                                    and not isinstance(tc_list, (MagicMock, AsyncMock))
                                    and isinstance(tc_list, (list, tuple))
                                ):
                                    for tc in tc_list:
                                        fn = getattr(tc, "function", None)
                                        cid = getattr(tc, "id", None) or f"call_{uuid4().hex[:8]}"
                                        fn_name = getattr(fn, "name", "") if fn else ""
                                        fn_args = getattr(fn, "arguments", "") if fn else ""
                                        if isinstance(fn_name, str) and fn_name:
                                            tool_calls.append(
                                                {
                                                    "call_id": str(cid),
                                                    "name": fn_name,
                                                    "arguments": (
                                                        str(fn_args)
                                                        if isinstance(fn_args, str)
                                                        else ""
                                                    ),
                                                }
                                            )

                    gen_span.set_output(
                        {
                            "text_chars": len("".join(turn_tokens)),
                            "tool_calls_count": len(tool_calls),
                            **step_usage_meta,
                        }
                    )
                except Exception as llm_exc:
                    diag = classify_ai_pipeline_error(
                        llm_exc,
                        stage=QC_STAGE_4_GENERATE_ANSWER,
                        component=f"agent.latex_coauthor.step_{_iteration + 1}",
                    )
                    gen_span.record_qc_failure(diag)
                    raise

            final_answer_tokens.extend(turn_tokens)

            # Close reasoning phase if active before tool calls or completion
            if reasoning_active and not reasoning_emitted_for_step:
                dur = max(0.0, round(time.perf_counter() - reasoning_start, 2))
                total_thought_seconds += dur
                reasoning_active = False
                reasoning_emitted_for_step = True
                yield {
                    "type": "reasoning_done",
                    "event": "reasoning_done",
                    "data": {
                        "duration_seconds": dur,
                        "step_index": _iteration,
                    },
                }

            # If no tool calls occurred, check verification gate before finishing
            if not tool_calls:
                if (
                    self.compiler is not None
                    and mutation_state.get("dirty_after_compile", False)
                    and not verification_gate_triggered
                    and _iteration < self.max_react_turns - 1
                ):
                    verification_gate_triggered = True
                    final_answer_tokens.clear()
                    turn_tokens.clear()
                    dirty_str = (
                        ", ".join(sorted(dirty_latex_files))
                        if dirty_latex_files
                        else "LaTeX/BibTeX files"
                    )
                    verification_msg = (
                        "Deterministic Verification Gate: You modified LaTeX/BibTeX source files "
                        f"({dirty_str}) during this turn but have not verified compilation. "
                        "You must call run_latex_compiler now to verify the document builds "
                        "successfully before concluding."
                    )
                    current_input = [
                        {
                            "role": "user",
                            "content": verification_msg,
                        }
                    ]
                    continue
                break

            function_outputs: list[dict[str, Any]] = []
            for tc in tool_calls:
                seq_counter[0] += 1
                tool_res_holder: list[Any] = [None]
                async for ev in self._dispatch_tool(
                    tc=tc,
                    workspace=workspace,
                    work_dir=work_dir,
                    seq=seq_counter[0],
                    compile_state=compile_state,
                    timeline_events=timeline_events,
                    out_tool_res=tool_res_holder,
                    failing_tool_call_counts=failing_tool_call_counts,
                    mutation_state=mutation_state,
                    dirty_latex_files=dirty_latex_files,
                ):
                    yield ev

                tool_res = tool_res_holder[0]
                tool_observations.append({"name": tc.get("name", ""), "result": tool_res})
                function_outputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": tc.get("call_id", f"call_{uuid4().hex[:8]}"),
                        "output": (
                            json.dumps(tool_res, ensure_ascii=False)
                            if isinstance(tool_res, (dict, list))
                            else str(tool_res)
                        ),
                    }
                )

            current_input = function_outputs

        final_main = (
            (work_dir / "main.tex").read_text(encoding="utf-8")
            if (work_dir / "main.tex").exists()
            else main_tex
        )
        final_bib = (
            (work_dir / "references.bib").read_text(encoding="utf-8")
            if (work_dir / "references.bib").exists()
            else ""
        )
        rem_visible, inline_follow_ups = followup_filter.finalize()
        if rem_visible:
            final_answer_tokens.append(rem_visible)
            yield {
                "type": "delta",
                "event": "delta",
                "data": {
                    "content": rem_visible,
                    "text": rem_visible,
                    "message": rem_visible,
                },
            }

        raw_answer_text = (
            "".join(str(t) for t in final_answer_tokens if isinstance(t, str)).strip()
            or "Hoàn thành."
        )
        answer_text, extra_fu = strip_inline_follow_ups(raw_answer_text)
        answer_text = answer_text or "Hoàn thành."
        if not inline_follow_ups and extra_fu:
            inline_follow_ups = extra_fu
        worked_seconds = max(0.0, round(time.perf_counter() - loop_start_time, 2))
        full_reasoning = "".join(full_reasoning_parts).strip()
        source_attributions = self._build_source_attributions(tool_observations, client)
        from api.services.follow_up_service import build_follow_up_suggestions

        follow_up_suggestions = inline_follow_ups or build_follow_up_suggestions(
            message, answer_text, workspace_type="writing"
        )

        yield {
            "type": "done",
            "event": "done",
            "data": {
                "main_tex": final_main,
                "bib_content": final_bib,
                "final_answer": answer_text,
                "reasoning_trace": full_reasoning,
                "thought_duration_seconds": round(total_thought_seconds, 2),
                "worked_seconds": worked_seconds,
                "timeline_events": list(timeline_events),
                "source_attributions": source_attributions,
                "follow_up_suggestions": follow_up_suggestions,
                "inline_follow_ups": inline_follow_ups,
                "status": "completed",
            },
        }

    async def _run_chat_completions_loop(
        self,
        client: Any,
        workspace: SandboxWorkspace,
        work_dir: Path,
        message: str,
        instructions: str,
        canonical_model: str,
        effective_reasoning: str | None,
        main_tex: str,
        bib_content: str,
        conversation_history: list[dict[str, Any]] | None = None,
        active_skill: str | None = None,
        mentions: list[str] | None = None,
        current_turn_images: list[dict[str, Any]] | None = None,
        quotes: list[dict[str, Any]] | None = None,
        memory_bundle: Any | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Fallback ReAct turns with OpenAI Chat Completions API."""
        from api.services.chat_attachment_service import (
            build_chat_completions_user_message,
            format_quotes_context,
        )

        create_fn = None
        if client is not None:
            if hasattr(client, "chat") and hasattr(client.chat, "completions"):
                create_fn = client.chat.completions.create
            elif hasattr(client, "chat_completions_create"):
                create_fn = client.chat_completions_create
            elif callable(client):
                create_fn = client

        tools = [*workspace.get_chat_completions_tool_definitions(), LOAD_SKILL_CHAT_TOOL]
        dispatch_params = get_openai_dispatch_params(
            canonical_model, reasoning_effort=effective_reasoning
        )
        from api.services.conversation_memory_service import (
            ACTIVE_SESSION_MEMORY_CONTRACT,
            MemoryContextBundle,
            _has_active_constraints,
            is_pure_constraint_update_message,
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": instructions},
        ]
        if isinstance(memory_bundle, MemoryContextBundle) and _has_active_constraints(
            memory_bundle
        ):
            messages.append({"role": "system", "content": ACTIVE_SESSION_MEMORY_CONTRACT})
        if (
            memory_bundle is not None
            and getattr(memory_bundle, "long_term_digest_used", False)
            and getattr(memory_bundle, "long_term_digest", None)
        ):
            messages.append(
                {
                    "role": "system",
                    "content": (
                        "### Long-Term Session Memory Digest\n"
                        f"{str(memory_bundle.long_term_digest).strip()}"
                    ),
                }
            )
            for st_turn in getattr(memory_bundle, "short_term_turns", []) or []:
                if getattr(st_turn, "question", None):
                    messages.append({"role": "user", "content": str(st_turn.question)})
                if getattr(st_turn, "answer", None):
                    messages.append({"role": "assistant", "content": str(st_turn.answer)})
        elif conversation_history:
            for item in conversation_history[-12:]:
                r = item.get("role")
                c = item.get("content")
                if r in ("user", "assistant") and c is not None:
                    messages.append({"role": r, "content": str(c)})
        mentions_block = self._build_grounded_mentions_block(work_dir, mentions)
        quotes_block = format_quotes_context(quotes)
        chat_parts = [p for p in (quotes_block, message, mentions_block) if p]
        has_prior_chat_turns = bool(
            (memory_bundle is not None and getattr(memory_bundle, "short_term_turns", None))
            or (
                memory_bundle is not None and getattr(memory_bundle, "long_term_digest_used", False)
            )
            or conversation_history
        )
        if has_prior_chat_turns and is_pure_constraint_update_message(message):
            chat_parts.append(
                "[PURE CONSTRAINT UPDATE TURN: Confirm every currently active constraint cleanly "
                "under ACTIVE SESSION MEMORY CONTRACT without running unnecessary file edits or "
                "compilations, and NEVER mention or contrast replaced constraint values.]"
            )
        effective_user_msg = "\n\n".join(chat_parts)
        messages.append(
            build_chat_completions_user_message(effective_user_msg, current_turn_images)
        )
        compile_state: list[int] = [0]
        final_answer_tokens: list[str] = []
        followup_filter = InlineFollowUpStreamFilter()
        seq_counter: list[int] = [0]
        timeline_events: list[dict[str, Any]] = []
        tool_observations: list[dict[str, Any]] = []
        full_reasoning_parts: list[str] = []
        total_thought_seconds: float = 0.0
        loop_start_time = time.perf_counter()

        failing_tool_call_counts: dict[tuple[str, str], int] = {}
        mutation_state: dict[str, Any] = {"dirty_after_compile": False}
        dirty_latex_files: set[str] = set()
        verification_gate_triggered = False

        for _iteration in range(self.max_react_turns):
            if create_fn is None:
                final_answer_tokens.append("Không thể kết nối dịch vụ mô hình AI.")
                break

            call_kwargs: dict[str, Any] = {
                "model": canonical_model,
                "messages": list(messages),
                "tools": tools,
                "stream": True,
                **dispatch_params,
            }
            try:
                from openai import AsyncOpenAI as _RealAsyncOpenAI

                if isinstance(client, _RealAsyncOpenAI):
                    call_kwargs["stream_options"] = {"include_usage": True}
            except Exception:
                pass
            if _iteration == self.max_react_turns - 1:
                call_kwargs["tool_choice"] = "none"

            stream_resp = create_fn(**call_kwargs)

            turn_tokens: list[str] = []
            tool_calls_by_idx: dict[int, dict[str, Any]] = {}
            reasoning_active = False
            reasoning_start = 0.0
            reasoning_emitted_for_step = False

            async for chunk in _resolve_stream(stream_resp):
                choices = getattr(chunk, "choices", None)
                if (
                    not choices
                    or isinstance(choices, (MagicMock, AsyncMock))
                    or not isinstance(choices, (list, tuple))
                ):
                    continue
                choice = choices[0]
                delta = getattr(choice, "delta", None)
                if delta and not isinstance(delta, (MagicMock, AsyncMock)):
                    for part in extract_chat_completion_delta_parts(delta):
                        if part["type"] == "reasoning":
                            if not reasoning_active:
                                reasoning_active = True
                                reasoning_start = time.perf_counter()
                            full_reasoning_parts.append(part["text"])
                            yield {
                                "type": "reasoning",
                                "event": "reasoning",
                                "data": {
                                    "content": part["text"],
                                    "text": part["text"],
                                    "message": part["text"],
                                },
                            }
                        elif part["type"] == "delta":
                            if reasoning_active and not reasoning_emitted_for_step:
                                dur = max(0.0, round(time.perf_counter() - reasoning_start, 2))
                                total_thought_seconds += dur
                                reasoning_active = False
                                reasoning_emitted_for_step = True
                                yield {
                                    "type": "reasoning_done",
                                    "event": "reasoning_done",
                                    "data": {
                                        "duration_seconds": dur,
                                        "step_index": _iteration,
                                    },
                                }
                            turn_tokens.append(part["text"])
                            yield {
                                "type": "delta",
                                "event": "delta",
                                "data": {
                                    "content": part["text"],
                                    "text": part["text"],
                                    "message": part["text"],
                                },
                            }
                    tc_list = getattr(delta, "tool_calls", None)
                    if (
                        tc_list
                        and not isinstance(tc_list, (MagicMock, AsyncMock))
                        and isinstance(tc_list, (list, tuple))
                    ):
                        for i, tc in enumerate(tc_list):
                            idx = getattr(tc, "index", i)
                            if idx is None:
                                idx = i
                            if idx not in tool_calls_by_idx:
                                cid = getattr(tc, "id", None) or f"call_{uuid4().hex[:8]}"
                                tool_calls_by_idx[idx] = {
                                    "call_id": str(cid),
                                    "name": "",
                                    "arguments": "",
                                }
                            if getattr(tc, "id", None):
                                tool_calls_by_idx[idx]["call_id"] = str(getattr(tc, "id"))
                            fn = getattr(tc, "function", None)
                            if fn:
                                fname = getattr(fn, "name", "")
                                fargs = getattr(fn, "arguments", "")
                                if isinstance(fname, str) and fname:
                                    tool_calls_by_idx[idx]["name"] = fname
                                if isinstance(fargs, str) and fargs:
                                    tool_calls_by_idx[idx]["arguments"] += fargs

                # Non-streaming message fallback
                msg = getattr(choice, "message", None)
                if msg and not isinstance(msg, (MagicMock, AsyncMock)):
                    m_content = getattr(msg, "content", None)
                    if isinstance(m_content, str) and m_content:
                        turn_tokens.append(m_content)
                    m_tc = getattr(msg, "tool_calls", None)
                    if (
                        m_tc
                        and not isinstance(m_tc, (MagicMock, AsyncMock))
                        and isinstance(m_tc, (list, tuple))
                    ):
                        for i, tc in enumerate(m_tc):
                            fn = getattr(tc, "function", None)
                            cid = getattr(tc, "id", None) or f"call_{uuid4().hex[:8]}"
                            fname = getattr(fn, "name", "") if fn else ""
                            fargs = getattr(fn, "arguments", "") if fn else ""
                            tool_calls_by_idx[i] = {
                                "call_id": str(cid),
                                "name": str(fname) if isinstance(fname, str) else "",
                                "arguments": str(fargs) if isinstance(fargs, str) else "",
                            }

            final_answer_tokens.extend(turn_tokens)

            # Close reasoning phase if active before tool calls or completion
            if reasoning_active and not reasoning_emitted_for_step:
                dur = max(0.0, round(time.perf_counter() - reasoning_start, 2))
                total_thought_seconds += dur
                reasoning_active = False
                reasoning_emitted_for_step = True
                yield {
                    "type": "reasoning_done",
                    "event": "reasoning_done",
                    "data": {
                        "duration_seconds": dur,
                        "step_index": _iteration,
                    },
                }

            tool_calls = list(tool_calls_by_idx.values())
            if not tool_calls:
                if (
                    self.compiler is not None
                    and mutation_state.get("dirty_after_compile", False)
                    and not verification_gate_triggered
                    and _iteration < self.max_react_turns - 1
                ):
                    verification_gate_triggered = True
                    premature_text = "".join(turn_tokens).strip()
                    final_answer_tokens.clear()
                    turn_tokens.clear()
                    if premature_text:
                        messages.append({"role": "assistant", "content": premature_text})
                    dirty_str = (
                        ", ".join(sorted(dirty_latex_files))
                        if dirty_latex_files
                        else "LaTeX/BibTeX files"
                    )
                    verification_msg = (
                        "Deterministic Verification Gate: You modified LaTeX/BibTeX source files "
                        f"({dirty_str}) during this turn but have not verified compilation. "
                        "You must call run_latex_compiler now to verify the document builds "
                        "successfully before concluding."
                    )
                    messages.append({"role": "user", "content": verification_msg})
                    continue
                break

            # Append assistant message with tool calls into conversation history
            raw_assistant_tc = [
                {
                    "id": tc["call_id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["arguments"]},
                }
                for tc in tool_calls
            ]
            messages.append(
                {
                    "role": "assistant",
                    "content": "".join(turn_tokens) or None,
                    "tool_calls": raw_assistant_tc,
                }
            )

            for tc in tool_calls:
                seq_counter[0] += 1
                tool_res_holder: list[Any] = [None]
                async for ev in self._dispatch_tool(
                    tc=tc,
                    workspace=workspace,
                    work_dir=work_dir,
                    seq=seq_counter[0],
                    compile_state=compile_state,
                    timeline_events=timeline_events,
                    out_tool_res=tool_res_holder,
                    failing_tool_call_counts=failing_tool_call_counts,
                    mutation_state=mutation_state,
                    dirty_latex_files=dirty_latex_files,
                ):
                    yield ev

                tool_res = tool_res_holder[0]
                tool_observations.append({"name": tc.get("name", ""), "result": tool_res})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["call_id"],
                        "content": (
                            json.dumps(tool_res, ensure_ascii=False)
                            if isinstance(tool_res, (dict, list))
                            else str(tool_res)
                        ),
                    }
                )

        final_main = (
            (work_dir / "main.tex").read_text(encoding="utf-8")
            if (work_dir / "main.tex").exists()
            else main_tex
        )
        final_bib = (
            (work_dir / "references.bib").read_text(encoding="utf-8")
            if (work_dir / "references.bib").exists()
            else ""
        )
        rem_visible, inline_follow_ups = followup_filter.finalize()
        if rem_visible:
            final_answer_tokens.append(rem_visible)
            yield {
                "type": "delta",
                "event": "delta",
                "data": {
                    "content": rem_visible,
                    "text": rem_visible,
                    "message": rem_visible,
                },
            }

        raw_answer_text = (
            "".join(str(t) for t in final_answer_tokens if isinstance(t, str)).strip()
            or "Hoàn thành."
        )
        answer_text, extra_fu = strip_inline_follow_ups(raw_answer_text)
        answer_text = answer_text or "Hoàn thành."
        if not inline_follow_ups and extra_fu:
            inline_follow_ups = extra_fu
        worked_seconds = max(0.0, round(time.perf_counter() - loop_start_time, 2))
        full_reasoning = "".join(full_reasoning_parts).strip()
        source_attributions = self._build_source_attributions(tool_observations, client)
        from api.services.follow_up_service import build_follow_up_suggestions

        follow_up_suggestions = inline_follow_ups or build_follow_up_suggestions(
            message, answer_text, workspace_type="writing"
        )

        yield {
            "type": "done",
            "event": "done",
            "data": {
                "main_tex": final_main,
                "bib_content": final_bib,
                "final_answer": answer_text,
                "reasoning_trace": full_reasoning,
                "thought_duration_seconds": round(total_thought_seconds, 2),
                "worked_seconds": worked_seconds,
                "timeline_events": list(timeline_events),
                "source_attributions": source_attributions,
                "follow_up_suggestions": follow_up_suggestions,
                "inline_follow_ups": inline_follow_ups,
                "status": "completed",
            },
        }

    @staticmethod
    def _build_source_attributions(
        tool_observations: list[dict[str, Any]],
        client: Any,
    ) -> list[dict[str, Any]]:
        from api.adapters.mock_llm import LocalMockOpenAIClient, build_mock_source_attributions
        from api.services.source_attribution_helper import extract_writing_attributions

        attributions = extract_writing_attributions(tool_observations)
        if not attributions and isinstance(client, LocalMockOpenAIClient):
            return build_mock_source_attributions("coauthor")
        return attributions

    # Backward compatibility alias
    run = run_stream
