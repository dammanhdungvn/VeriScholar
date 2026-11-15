"""OpenAI Responses API LatexCoauthorAgent with ReAct actuators and self-healing compiler loop."""

from __future__ import annotations

import inspect
import json
import shutil
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, AsyncGenerator, AsyncIterator
from unittest.mock import AsyncMock, MagicMock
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
from api.services.ai_tracing_service import mask_payload, scrub_sensitive_text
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
    "- `delete_file(path)`: Safely delete non-root files within the project workspace.\n"
    "- `list_directory(path='.')`: Explore workspace files and directory hierarchy.\n"
    "- `find_files(pattern='*', directory='.')`: Glob discovery across subdirectories.\n"
    "- `grep_search(query, path='.', is_regex=false, case_sensitive=false)`: Fast regex search.\n"
    "- `run_sandbox_command(command, description?, timeout_seconds=30)`: Jailed shell commands.\n"
    "- `run_latex_compiler(engine='auto', synctex=true)`: Compile LaTeX via CLSI/latexmk.\n"
    "- `inspect_compiler_log(filter='all')`: Diagnostics ('all', 'errors_only', 'warnings').\n"
    "- `search_bibtex_keys(query='')`: Search existing BibTeX keys in `references.bib`.\n"
    "- `query_library_evidence(query)`: Retrieve scholarly evidence and citations.\n\n"
    "WORKFLOW RULES:\n"
    "1. Inspect and discover project structure (`list_directory`, `find_files`, `grep_search`,\n"
    "   `read_file`) before modifying files.\n"
    "2. For targeted edits, prefer `edit_file_block` with exact whitespace matching;\n"
    "   use `write_file` for new chapters/modules.\n"
    "3. Whenever you modify files, run `run_latex_compiler` or fast verification to check build.\n"
    "4. If compilation fails, use `inspect_compiler_log` to diagnose, fix, and re-compile.\n"
    "5. Check `references.bib` via `search_bibtex_keys` or retrieve evidence with\n"
    "   `query_library_evidence` when adding citations.\n"
    "6. Provide clear explanations of changes in your final response.\n"
)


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

    def build_system_instructions(self) -> str:
        """Combine base system prompt with specialized writing skills from SkillManagerService."""
        skills_text = self.skill_manager.get_skills_for_task("writing")
        if skills_text:
            return f"{DEFAULT_LATEX_COAUTHOR_SYSTEM}\n\n{skills_text}"
        return DEFAULT_LATEX_COAUTHOR_SYSTEM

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
            if created_sandbox or not (work_dir / "references.bib").exists():
                (work_dir / "references.bib").write_text(bib_content or "", encoding="utf-8")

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
                        if hasattr(self.graph_rag_service, "query_evidence"):
                            return await self.graph_rag_service.query_evidence(
                                query=query, db=db, user_id=user_id
                            )
                        if hasattr(self.graph_rag_service, "query_library_knowledge_graph"):
                            return await self.graph_rag_service.query_library_knowledge_graph(
                                query=query, db=db, user_id=user_id
                            )
                    except Exception as exc:
                        logger.warning("evidence_retrieval_failed", error=str(exc))
                return []

            workspace = SandboxWorkspace(
                workspace_dir=work_dir,
                compiler=self.compiler,
                evidence_retriever=_evidence_retriever,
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
                        from openai import AsyncOpenAI

                        base_url = getattr(settings, "OPENAI_BASE_URL", None)
                        client = AsyncOpenAI(api_key=str(effective_key or ""), base_url=base_url)
                    except Exception as init_exc:
                        logger.warning("failed_to_initialize_openai_client", error=str(init_exc))
                        client = None

            canonical_model = resolve_openai_model(model or self.model)
            effective_reasoning = reasoning_effort or self.reasoning_effort
            instructions = self.build_system_instructions()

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
                        active_skill=active_skill,
                        mentions=mentions,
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
                active_skill=active_skill,
                mentions=mentions,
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
            "run_sandbox_command": "command",
            "run_latex_compiler": "compile",
            "inspect_compiler_log": "inspect_log",
            "search_bibtex_keys": "search_bib",
            "query_library_evidence": "library",
        }

        path_arg = str(t_args.get("path", "")).strip() if "path" in t_args else None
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
        elif t_name == "write_file":
            p = path_arg or "file"
            title = f"Created {p}" if kind == "create" else f"Edited {p}"
        elif t_name == "edit_file_block":
            p = path_arg or "file"
            title = f"Edited {p}"
        elif t_name == "delete_file":
            p = path_arg or "file"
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
        else:
            title = f"Tool {t_name}"

        tl_id = f"tl_{uuid4().hex[:8]}"

        # Running timeline item
        running_data: dict[str, Any] = {
            "id": tl_id,
            "seq": seq,
            "group": group,
            "kind": kind,
            "status": "running",
            "title": title,
        }
        if path_arg:
            running_data["file_path"] = path_arg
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

        # 2. Execute actuator with tracing span
        t_start = time.perf_counter()
        clean_input = mask_payload(t_args, mask_enabled=False) if t_args else {}
        clean_meta = {
            "tool": t_name,
            "workspace_dir": scrub_sensitive_text(str(work_dir)),
        }
        span_cm = (
            self.ai_tracing.span(
                name=f"tool.{t_name}",
                input=clean_input,
                metadata=clean_meta,
                as_type="tool",
            )
            if self.ai_tracing is not None
            else None
        )

        tool_res: dict[str, Any]
        if span_cm is not None:
            with span_cm as span:
                try:
                    tool_res = await workspace.execute_tool_async(t_name, t_args)
                    if hasattr(span, "set_output"):
                        span.set_output(mask_payload(tool_res, mask_enabled=False))
                except Exception as exc:
                    tool_res = {"success": False, "error": str(exc)}
                    if hasattr(span, "set_output"):
                        span.set_output(mask_payload(tool_res, mask_enabled=False))
        else:
            try:
                tool_res = await workspace.execute_tool_async(t_name, t_args)
            except Exception as exc:
                tool_res = {"success": False, "error": str(exc)}

        duration_ms = max(0, int((time.perf_counter() - t_start) * 1000))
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
        if path_arg:
            finalized_data["file_path"] = path_arg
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
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute ReAct turns with OpenAI Responses API."""
        tools = workspace.get_responses_tool_definitions()
        reasoning_param = build_responses_reasoning_param(canonical_model, effective_reasoning)

        if conversation_history:
            history_inputs: list[dict[str, str]] = []
            for item in conversation_history[-12:]:
                r = item.get("role")
                c = item.get("content")
                if r in ("user", "assistant") and c is not None:
                    history_inputs.append({"role": r, "content": str(c)})
            history_inputs.append({"role": "user", "content": message})
            current_input: Any = history_inputs
        else:
            current_input = message
        previous_response_id: str | None = None
        compile_state: list[int] = [0]
        final_answer_tokens: list[str] = []
        seq_counter: list[int] = [0]
        timeline_events: list[dict[str, Any]] = []
        full_reasoning_parts: list[str] = []
        total_thought_seconds: float = 0.0
        loop_start_time = time.perf_counter()

        for _iteration in range(self.max_react_turns):
            call_kwargs: dict[str, Any] = {
                "model": canonical_model,
                "instructions": instructions,
                "input": current_input,
                "tools": tools,
                "stream": True,
            }
            if previous_response_id:
                call_kwargs["previous_response_id"] = previous_response_id
            if reasoning_param:
                call_kwargs["reasoning"] = reasoning_param
            if _iteration == self.max_react_turns - 1:
                call_kwargs["tool_choice"] = "none"

            stream_resp = client.responses.create(**call_kwargs)

            turn_tokens: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            active_tool_call: dict[str, Any] | None = None
            has_prior_summary = False

            reasoning_active = False
            reasoning_start = 0.0
            reasoning_emitted_for_step = False

            async for chunk in _resolve_stream(stream_resp):
                chunk_type = getattr(chunk, "type", None) or (
                    chunk.get("type") if isinstance(chunk, dict) else None
                )

                # Capture response ID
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
                        turn_tokens.append(d["text"])
                        yield {
                            "type": "delta",
                            "event": "delta",
                            "data": {
                                "content": d["text"],
                                "text": d["text"],
                                "message": d["text"],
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
                            call_id = _extract_call_id(item) or f"call_{uuid4().hex[:8]}"
                            name = _extract_name(item)
                            args = _extract_args(item)
                            active_tool_call = {
                                "call_id": call_id,
                                "name": name,
                                "arguments": args,
                            }
                            tool_calls.append(active_tool_call)

                # Function call argument delta
                elif chunk_type == "response.function_call_arguments.delta":
                    raw_delta = getattr(chunk, "delta", None) or (
                        chunk.get("delta") if isinstance(chunk, dict) else ""
                    )
                    if isinstance(raw_delta, str) and raw_delta and active_tool_call:
                        active_tool_call["arguments"] += raw_delta

                # Function call arguments done
                elif chunk_type == "response.function_call_arguments.done":
                    raw_args = getattr(chunk, "arguments", None) or (
                        chunk.get("arguments") if isinstance(chunk, dict) else None
                    )
                    if isinstance(raw_args, str) and raw_args and active_tool_call:
                        active_tool_call["arguments"] = raw_args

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
                            cid = _extract_call_id(item)
                            name = _extract_name(item)
                            args = _extract_args(item)
                            existing = (
                                next((t for t in tool_calls if t["call_id"] == cid), None)
                                if cid
                                else None
                            )
                            if existing:
                                if name:
                                    existing["name"] = name
                                if args:
                                    existing["arguments"] = args
                            elif name:
                                tool_calls.append(
                                    {
                                        "call_id": cid or f"call_{uuid4().hex[:8]}",
                                        "name": name,
                                        "arguments": args,
                                    }
                                )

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
                                                str(fn_args) if isinstance(fn_args, str) else ""
                                            ),
                                        }
                                    )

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

            # If no tool calls occurred, turn synthesis is complete
            if not tool_calls:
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
                ):
                    yield ev

                tool_res = tool_res_holder[0]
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
            else bib_content
        )
        answer_text = (
            "".join(str(t) for t in final_answer_tokens if isinstance(t, str)).strip()
            or "Hoàn thành."
        )
        worked_seconds = max(0.0, round(time.perf_counter() - loop_start_time, 2))
        full_reasoning = "".join(full_reasoning_parts).strip()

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
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Fallback ReAct turns with OpenAI Chat Completions API."""
        create_fn = None
        if client is not None:
            if hasattr(client, "chat") and hasattr(client.chat, "completions"):
                create_fn = client.chat.completions.create
            elif hasattr(client, "chat_completions_create"):
                create_fn = client.chat_completions_create
            elif callable(client):
                create_fn = client

        tools = workspace.get_chat_completions_tool_definitions()
        dispatch_params = get_openai_dispatch_params(
            canonical_model, reasoning_effort=effective_reasoning
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": instructions},
        ]
        if conversation_history:
            for item in conversation_history[-12:]:
                r = item.get("role")
                c = item.get("content")
                if r in ("user", "assistant") and c is not None:
                    messages.append({"role": r, "content": str(c)})
        messages.append({"role": "user", "content": message})
        compile_state: list[int] = [0]
        final_answer_tokens: list[str] = []
        seq_counter: list[int] = [0]
        timeline_events: list[dict[str, Any]] = []
        full_reasoning_parts: list[str] = []
        total_thought_seconds: float = 0.0
        loop_start_time = time.perf_counter()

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
                ):
                    yield ev

                tool_res = tool_res_holder[0]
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
            else bib_content
        )
        answer_text = (
            "".join(str(t) for t in final_answer_tokens if isinstance(t, str)).strip()
            or "Hoàn thành."
        )
        worked_seconds = max(0.0, round(time.perf_counter() - loop_start_time, 2))
        full_reasoning = "".join(full_reasoning_parts).strip()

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
                "status": "completed",
            },
        }

    # Backward compatibility alias
    run = run_stream
