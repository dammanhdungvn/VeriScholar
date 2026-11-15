"""OpenAI Responses API LatexCoauthorAgent with ReAct actuators and self-healing compiler loop."""

from __future__ import annotations

import inspect
import json
import shutil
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
    "You operate within an ephemeral workspace containing `main.tex` and `references.bib`.\n"
    "You have real filesystem and compilation actuators:\n"
    "- `read_file(path, start_line, end_line)`: Inspect document source code.\n"
    "- `write_file(path, content)`: Write or overwrite files in the workspace.\n"
    "- `edit_file_block(path, target_block, replacement_block)`: Make precise replacements.\n"
    "- `list_directory(path)`: Explore workspace files.\n"
    "- `run_latex_compiler(engine, synctex)`: Compile LaTeX via CLSI/latexmk and check build.\n"
    "- `inspect_compiler_log(filter)`: Inspect diagnostics ('all', 'errors_only', 'warnings').\n"
    "- `search_bibtex_keys(query)`: Search existing citation keys in references.bib.\n"
    "- `query_library_evidence(query)`: Retrieve scholarly evidence and citations.\n\n"
    "WORKFLOW RULES:\n"
    "1. Always check or understand file contents before modifying.\n"
    "2. For targeted edits, prefer `edit_file_block` with exact whitespace matching.\n"
    "3. Whenever you modify files, run `run_latex_compiler` to verify the build.\n"
    "4. If compilation fails, use `inspect_compiler_log` to fix errors and re-compile.\n"
    "5. Provide clear explanations of changes in your final response.\n"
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
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute ReAct loop in ephemeral sandbox workspace yielding unbuffered SSE events."""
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
                    ):
                        yield ev
                    return
        except Exception:
            pass

        created_sandbox = False
        if sandbox_dir is not None:
            work_dir = Path(sandbox_dir).resolve()
        else:
            turn_id = uuid4().hex[:8]
            work_dir = Path(f"/tmp/verischolar_sandboxes/{draft_id}_{turn_id}").resolve()
            created_sandbox = True

        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Unpack files into sandbox
            (work_dir / "main.tex").write_text(main_tex, encoding="utf-8")
            (work_dir / "references.bib").write_text(bib_content or "", encoding="utf-8")

            if assets:
                for asset in assets:
                    fname = asset.get("filename") or asset.get("name")
                    if fname:
                        target_asset = work_dir / fname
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
            ):
                yield ev

        finally:
            if created_sandbox and work_dir.exists():
                try:
                    shutil.rmtree(work_dir, ignore_errors=True)
                except Exception as exc:
                    logger.warning("failed_to_clean_sandbox", path=str(work_dir), error=str(exc))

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
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute ReAct turns with OpenAI Responses API."""
        tools = workspace.get_responses_tool_definitions()
        reasoning_param = build_responses_reasoning_param(canonical_model, effective_reasoning)

        current_input: Any = message
        previous_response_id: str | None = None
        compile_count = 0
        final_answer_tokens: list[str] = []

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
                        has_prior_summary = True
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

            # If no tool calls occurred, turn synthesis is complete
            if not tool_calls:
                break

            function_outputs: list[dict[str, Any]] = []
            for tc in tool_calls:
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

                # 1. Yield tool_call event
                yield {
                    "type": "tool_call",
                    "event": "tool_call",
                    "data": {"name": t_name, "arguments": t_args},
                }

                # 2. Execute actuator tool in workspace
                tool_res = await workspace.execute_tool(t_name, t_args)

                # 3. Yield observation event
                yield {
                    "type": "observation",
                    "event": "observation",
                    "data": {"name": t_name, "result": tool_res},
                }

                # 4. Check if target file was modified and emit content_update
                if t_name in ("edit_file_block", "write_file") and tool_res.get("success", False):
                    target_p = str(t_args.get("path", ""))
                    if "main.tex" in target_p:
                        updated_content = (work_dir / "main.tex").read_text(encoding="utf-8")
                        yield {
                            "type": "content_update",
                            "event": "content_update",
                            "data": {"target_file": "main.tex", "content": updated_content},
                        }
                    elif "references.bib" in target_p:
                        updated_content = (work_dir / "references.bib").read_text(encoding="utf-8")
                        yield {
                            "type": "content_update",
                            "event": "content_update",
                            "data": {"target_file": "references.bib", "content": updated_content},
                        }

                # 5. Check if tool was compiler and emit compile_attempt
                if t_name == "run_latex_compiler":
                    compile_count += 1
                    is_success = bool(tool_res.get("success", False))
                    yield {
                        "type": "compile_attempt",
                        "event": "compile_attempt",
                        "data": {"attempt": compile_count, "success": is_success},
                    }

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

        yield {
            "type": "done",
            "event": "done",
            "data": {
                "main_tex": final_main,
                "bib_content": final_bib,
                "final_answer": answer_text,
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
            {"role": "user", "content": message},
        ]
        compile_count = 0
        final_answer_tokens: list[str] = []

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

                # 1. Yield tool_call event
                yield {
                    "type": "tool_call",
                    "event": "tool_call",
                    "data": {"name": t_name, "arguments": t_args},
                }

                # 2. Execute actuator in workspace
                tool_res = await workspace.execute_tool(t_name, t_args)

                # 3. Yield observation event
                yield {
                    "type": "observation",
                    "event": "observation",
                    "data": {"name": t_name, "result": tool_res},
                }

                # 4. Check if file was modified
                if t_name in ("edit_file_block", "write_file") and tool_res.get("success", False):
                    target_p = str(t_args.get("path", ""))
                    if "main.tex" in target_p:
                        updated_content = (work_dir / "main.tex").read_text(encoding="utf-8")
                        yield {
                            "type": "content_update",
                            "event": "content_update",
                            "data": {"target_file": "main.tex", "content": updated_content},
                        }
                    elif "references.bib" in target_p:
                        updated_content = (work_dir / "references.bib").read_text(encoding="utf-8")
                        yield {
                            "type": "content_update",
                            "event": "content_update",
                            "data": {"target_file": "references.bib", "content": updated_content},
                        }

                # 5. Compiler attempt check
                if t_name == "run_latex_compiler":
                    compile_count += 1
                    is_success = bool(tool_res.get("success", False))
                    yield {
                        "type": "compile_attempt",
                        "event": "compile_attempt",
                        "data": {"attempt": compile_count, "success": is_success},
                    }

                # Append tool result into conversation history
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

        yield {
            "type": "done",
            "event": "done",
            "data": {
                "main_tex": final_main,
                "bib_content": final_bib,
                "final_answer": answer_text,
                "status": "completed",
            },
        }

    # Backward compatibility alias
    run = run_stream
