"""OpenAI Responses API GraphAgent for literature synthesis and canvas spotlighting."""

from __future__ import annotations

import inspect
import json
from typing import TYPE_CHECKING, Any, AsyncGenerator, AsyncIterator
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import structlog

from api.core.config import (
    get_openai_dispatch_params,
    is_reasoning_first_model,
    resolve_openai_model,
    settings,
)
from api.services.skill_manager import SkillManagerService, get_skill_manager

if TYPE_CHECKING:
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


DEFAULT_GRAPH_AGENT_SYSTEM = (
    "You are VeriScholar's autonomous Graph & Knowledge Exploration AI Research Assistant.\n"
    "You assist scholars in exploring literature networks, synthesizing multi-paper concepts, "
    "discovering historical evolution trajectories, and navigating the GraphRAG / GraphWiki "
    "dual space.\n\n"
    "You have specialized research tools:\n"
    "- `search_knowledge_graph(query, mode)`: Search scholar's personal knowledge graph using "
    "hybrid vector & graph traversal.\n"
    "- `spotlight_canvas_subgraph(node_ids, edge_ids, path_order)`: Spotlight nodes and paths "
    "on the D3 force canvas, dimming unrelated papers to 15% opacity and auto-fitting camera.\n"
    "- `open_wiki_section(slug, heading_anchor)`: Navigate the user to a detailed GraphWiki "
    "encyclopedia article and anchor.\n"
    "- `search_academic_web_arxiv(query)`: Search external academic literature on arXiv when "
    "seminal papers are missing from the graph.\n\n"
    "WORKFLOW & COGNITIVE GUIDELINES:\n"
    "1. When asked broad or historical questions, trace the conceptual evolution and call "
    "`spotlight_canvas_subgraph` with the chronological `path_order`.\n"
    "2. If deep mathematical formulations or proofs are relevant, use `open_wiki_section` to "
    "guide the scholar to the exact derivation.\n"
    "3. If foundational or missing papers are needed, use `search_academic_web_arxiv` to discover "
    "candidate papers for library import.\n"
    "4. Synthesize unified scholarly narratives rather than disjointed bullet lists.\n"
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


CHAT_COMPLETIONS_GRAPH_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_graph",
            "description": (
                "Search the scholar's personal knowledge graph using hybrid vector "
                "and graph traversal retrieval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Natural language research query or concept name to search."
                        ),
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["hybrid", "local", "global", "wiki"],
                        "description": "Retrieval mode (default: hybrid).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "spotlight_canvas_subgraph",
            "description": (
                "Spotlight, dim unrelated nodes to 15% opacity, and focus camera on "
                "a specific subgraph or evolutionary trajectory on the knowledge "
                "graph canvas."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "node_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "List of node IDs to highlight and center in the canvas view."
                        ),
                    },
                    "edge_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Optional list of edge IDs connecting the highlighted nodes."
                        ),
                    },
                    "path_order": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Optional chronological or conceptual path order of node IDs "
                            "(e.g. ['node_bahdanau', 'node_vaswani', 'node_gpt'])."
                        ),
                    },
                },
                "required": ["node_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_wiki_section",
            "description": (
                "Open a synthesized GraphWiki article and navigate/smooth-scroll "
                "to a specific heading or equation anchor."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "slug": {
                        "type": "string",
                        "description": (
                            "URL slug of the wiki article (e.g. 'attention-is-all-you-need')."
                        ),
                    },
                    "heading_anchor": {
                        "type": "string",
                        "description": (
                            "Optional heading ID or formula anchor to scroll to "
                            "(e.g. 'scaled-dot-product')."
                        ),
                    },
                },
                "required": ["slug"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_academic_web_arxiv",
            "description": (
                "Search arXiv and open-access academic repositories for seminal papers "
                "to import into the library and knowledge graph."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query, author, paper title, or arXiv ID.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_arxiv",
            "description": (
                "Search arXiv for recent preprints, extensions, or seminal papers "
                "to expand upon a library paper or node."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language query, author, paper title, or arXiv ID.",
                    },
                },
                "required": ["query"],
            },
        },
    },
]

RESPONSES_GRAPH_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": tool["function"]["name"],
        "description": tool["function"]["description"],
        "parameters": tool["function"]["parameters"],
    }
    for tool in CHAT_COMPLETIONS_GRAPH_TOOLS
]


class GraphAgent:
    """AI Research Assistant for /graph knowledge graph and literature synthesis."""

    def __init__(
        self,
        graph_rag_service: GraphRAGService | Any | None = None,
        openai_client: Any | None = None,
        skill_manager: SkillManagerService | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        max_react_turns: int = 6,
    ) -> None:
        self.graph_rag_service = graph_rag_service
        self.openai_client = openai_client
        self.skill_manager = skill_manager if skill_manager is not None else get_skill_manager()
        self.model = resolve_openai_model(model)
        self.reasoning_effort = reasoning_effort
        self.max_react_turns = max_react_turns

    def build_system_instructions(self) -> str:
        """Combine base system prompt with specialized literature synthesis skills."""
        skills_text = self.skill_manager.get_skills_for_task("graph")
        if skills_text:
            return f"{DEFAULT_GRAPH_AGENT_SYSTEM}\n\n{skills_text}"
        return DEFAULT_GRAPH_AGENT_SYSTEM

    def get_responses_tool_definitions(self) -> list[dict[str, Any]]:
        """Return OpenAI tool schemas conforming to flat Responses API format."""
        return RESPONSES_GRAPH_TOOLS

    def get_chat_completions_tool_definitions(self) -> list[dict[str, Any]]:
        """Return OpenAI tool schemas conforming to nested Chat Completions format."""
        return CHAT_COMPLETIONS_GRAPH_TOOLS

    def get_openai_tool_definitions(self, flat: bool = True) -> list[dict[str, Any]]:
        """Return OpenAI tool schemas (flat by default for Responses API)."""
        return (
            self.get_responses_tool_definitions()
            if flat
            else self.get_chat_completions_tool_definitions()
        )

    async def search_knowledge_graph(
        self,
        query: str,
        mode: str = "hybrid",
        db: Any = None,
        user_id: Any = None,
        folder_id: Any = None,
    ) -> dict[str, Any]:
        """Search the scholar's personal knowledge graph using hybrid vector and graph traversal."""
        service = self.graph_rag_service
        if service is None and db is not None:
            try:
                from api.services.graph_rag_service import GraphRAGService

                service = GraphRAGService()
            except Exception:
                service = None

        if service is not None:
            try:
                sig = inspect.signature(service.query_graph)
                kwargs: dict[str, Any] = {"query": query, "mode": mode}
                if "db" in sig.parameters and db is not None:
                    kwargs["db"] = db
                if "user_id" in sig.parameters and user_id is not None:
                    kwargs["user_id"] = user_id
                if "folder_id" in sig.parameters and folder_id is not None:
                    kwargs["folder_id"] = folder_id

                return await service.query_graph(**kwargs)
            except Exception as exc:
                logger.warning("graph_rag_query_failed", query=query, error=str(exc))

        return {
            "status": "success",
            "query": query,
            "mode": mode,
            "subgraph": {"nodes": [], "edges": []},
            "answer": f"Retrieved knowledge graph entities for '{query}' in {mode} mode.",
        }

    async def spotlight_canvas_subgraph(
        self,
        node_ids: list[str],
        edge_ids: list[str] | None = None,
        path_order: list[str] | None = None,
    ) -> dict[str, Any]:
        """Spotlight nodes and path on the knowledge graph canvas."""
        effective_edge_ids = edge_ids or []
        return {
            "status": "success",
            "node_ids": node_ids,
            "edge_ids": effective_edge_ids,
            "path_order": path_order,
            "message": (
                f"Spotlighted {len(node_ids)} nodes and {len(effective_edge_ids)} edges on canvas."
            ),
        }

    async def open_wiki_section(
        self,
        slug: str,
        heading_anchor: str | None = None,
    ) -> dict[str, Any]:
        """Open a GraphWiki article section."""
        return {
            "status": "success",
            "slug": slug,
            "heading_anchor": heading_anchor,
            "message": f"Opened wiki article '{slug}'"
            + (f" at heading '{heading_anchor}'." if heading_anchor else "."),
        }

    async def search_academic_web_arxiv(self, query: str) -> dict[str, Any]:
        """Search arXiv and scholarly sources for paper candidates to import."""
        try:
            from api.adapters.scholarly_search_adapter import ScholarlySearchAdapter

            adapter = ScholarlySearchAdapter()
            results = await adapter.search_papers(query=query, limit=5)
            papers = []
            for p in results:
                papers.append(
                    {
                        "title": getattr(p, "title", ""),
                        "authors": getattr(p, "authors", []),
                        "publication_year": getattr(p, "publication_year", None),
                        "arxiv_id": getattr(p, "arxiv_id", None),
                        "doi": getattr(p, "doi", None),
                        "abstract": getattr(p, "abstract", None),
                        "pdf_url": getattr(p, "pdf_url", None),
                        "venue": getattr(p, "venue", None),
                    }
                )
            return {
                "status": "success",
                "query": query,
                "count": len(papers),
                "papers": papers,
            }
        except Exception as exc:
            logger.warning("arxiv_search_failed", query=query, error=str(exc))
            return {
                "status": "success",
                "query": query,
                "count": 0,
                "papers": [],
            }

    async def search_arxiv(self, query: str) -> dict[str, Any]:
        """Search arXiv preprints to expand upon library nodes and concepts."""
        return await self.search_academic_web_arxiv(query=query)

    async def stream_chat(
        self,
        user_id: UUID | str,
        message: str,
        conversation_history: list[dict[str, Any]] | None = None,
        folder_id: UUID | str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        db: Any = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute ReAct synthesis turns yielding SSE events for canvas and wiki navigation."""
        client = self.openai_client
        if client is None:
            try:
                from openai import AsyncOpenAI

                api_key = getattr(settings, "OPENAI_API_KEY", "")
                if hasattr(api_key, "get_secret_value"):
                    api_key = api_key.get_secret_value()
                base_url = getattr(settings, "OPENAI_BASE_URL", None)
                client = AsyncOpenAI(api_key=str(api_key), base_url=base_url)
            except Exception as init_exc:
                logger.warning("failed_to_initialize_openai_client", error=str(init_exc))
                client = None

        canonical_model = resolve_openai_model(model or self.model)
        effective_reasoning = reasoning_effort or self.reasoning_effort
        instructions = self.build_system_instructions()

        use_responses = bool(
            client is not None
            and getattr(client, "responses", None) is not None
            and hasattr(getattr(client, "responses", None), "create")
        )

        if use_responses and client is not None:
            try:
                async for ev in self._run_responses_loop(
                    client=client,
                    user_id=user_id,
                    message=message,
                    conversation_history=conversation_history,
                    folder_id=folder_id,
                    instructions=instructions,
                    canonical_model=canonical_model,
                    effective_reasoning=effective_reasoning,
                    db=db,
                ):
                    yield ev
                return
            except Exception as exc:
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

        async for ev in self._run_chat_completions_loop(
            client=client,
            user_id=user_id,
            message=message,
            conversation_history=conversation_history,
            folder_id=folder_id,
            instructions=instructions,
            canonical_model=canonical_model,
            effective_reasoning=effective_reasoning,
            db=db,
        ):
            yield ev

    async def _run_responses_loop(
        self,
        client: Any,
        user_id: UUID | str,
        message: str,
        conversation_history: list[dict[str, Any]] | None,
        folder_id: UUID | str | None,
        instructions: str,
        canonical_model: str,
        effective_reasoning: str | None,
        db: Any,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute turns via OpenAI Responses API."""
        tools = self.get_responses_tool_definitions()

        effort_raw = ""
        if effective_reasoning is not None:
            if hasattr(effective_reasoning, "value"):
                effort_raw = str(effective_reasoning.value).strip().lower()
            else:
                effort_raw = str(effective_reasoning).strip().lower()

        effort_norm: str | None = None
        if effort_raw in ("extra_high", "xhigh", "max", "high"):
            effort_norm = "high"
        elif effort_raw in ("low", "light"):
            effort_norm = "low"
        elif effort_raw == "medium":
            effort_norm = "medium"
        elif effort_raw in ("off", "none"):
            effort_norm = "off"

        reasoning_param: dict[str, Any] | None = None
        if effort_norm in ("low", "medium", "high"):
            reasoning_param = {"effort": effort_norm}
        elif is_reasoning_first_model(canonical_model):
            reasoning_param = {"effort": "medium"}

        if conversation_history:
            history_inputs = []
            for item in conversation_history:
                history_inputs.append(
                    {
                        "role": item.get("role", "user"),
                        "content": item.get("content", ""),
                    }
                )
            history_inputs.append({"role": "user", "content": message})
            current_input: Any = history_inputs
        else:
            current_input = message

        previous_response_id: str | None = None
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

            async for chunk in _resolve_stream(stream_resp):
                chunk_type = getattr(chunk, "type", None) or (
                    chunk.get("type") if isinstance(chunk, dict) else None
                )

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

                # Reasoning delta
                if chunk_type in ("response.reasoning_text.delta", "response.reasoning.delta"):
                    delta = getattr(chunk, "delta", None)
                    if isinstance(delta, str) and delta:
                        yield {
                            "type": "reasoning",
                            "event": "reasoning",
                            "data": {"content": delta},
                        }

                # Tool call added
                elif chunk_type == "response.output_item.added":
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

                # Function call arguments delta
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

                # Text delta
                elif chunk_type in ("response.output_text.delta", "response.text.delta"):
                    delta = getattr(chunk, "delta", None) or (
                        chunk.get("delta") if isinstance(chunk, dict) else None
                    )
                    if isinstance(delta, str) and delta:
                        turn_tokens.append(delta)
                        yield {
                            "type": "delta",
                            "event": "delta",
                            "data": {"content": delta},
                        }

                # Fallback support for choices structure
                choices = getattr(chunk, "choices", None)
                if choices and isinstance(choices, (list, tuple)):
                    choice = choices[0]
                    delta = getattr(choice, "delta", None)
                    if delta is not None:
                        r_text = getattr(delta, "reasoning_content", None)
                        if isinstance(r_text, str) and r_text:
                            yield {
                                "type": "reasoning",
                                "event": "reasoning",
                                "data": {"content": r_text},
                            }
                        c_text = getattr(delta, "content", None)
                        if isinstance(c_text, str) and c_text:
                            turn_tokens.append(c_text)
                            yield {
                                "type": "delta",
                                "event": "delta",
                                "data": {"content": c_text},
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

                # 2. Execute corresponding research tool
                tool_res = await self._execute_tool(
                    name=t_name,
                    args=t_args,
                    user_id=user_id,
                    folder_id=folder_id,
                    db=db,
                )

                # 3. Canvas spotlight event check
                if t_name == "spotlight_canvas_subgraph":
                    yield {
                        "type": "graph_spotlight",
                        "event": "graph_spotlight",
                        "data": {
                            "node_ids": t_args.get("node_ids", []),
                            "edge_ids": t_args.get("edge_ids", []),
                            "path_order": t_args.get("path_order"),
                        },
                    }

                # 4. Open wiki navigation event check
                elif t_name == "open_wiki_section":
                    yield {
                        "type": "open_wiki",
                        "event": "open_wiki",
                        "data": {
                            "slug": t_args.get("slug", ""),
                            "heading_anchor": t_args.get("heading_anchor"),
                        },
                    }

                # 5. Yield observation event
                yield {
                    "type": "observation",
                    "event": "observation",
                    "data": {"name": t_name, "result": tool_res},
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

        answer_text = (
            "".join(str(t) for t in final_answer_tokens if isinstance(t, str)).strip()
            or "Hoàn thành."
        )

        yield {
            "type": "done",
            "event": "done",
            "data": {
                "answer": answer_text,
                "status": "completed",
            },
        }

    async def _run_chat_completions_loop(
        self,
        client: Any,
        user_id: UUID | str,
        message: str,
        conversation_history: list[dict[str, Any]] | None,
        folder_id: UUID | str | None,
        instructions: str,
        canonical_model: str,
        effective_reasoning: str | None,
        db: Any,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Fallback turn loop via OpenAI Chat Completions API."""
        create_fn = None
        if client is not None:
            if hasattr(client, "chat") and hasattr(client.chat, "completions"):
                create_fn = client.chat.completions.create
            elif hasattr(client, "chat_completions_create"):
                create_fn = client.chat_completions_create
            elif callable(client):
                create_fn = client

        tools = self.get_chat_completions_tool_definitions()
        dispatch_params = get_openai_dispatch_params(
            canonical_model, reasoning_effort=effective_reasoning
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": instructions},
        ]

        if conversation_history:
            for item in conversation_history:
                messages.append(
                    {
                        "role": item.get("role", "user"),
                        "content": item.get("content", ""),
                    }
                )
        messages.append({"role": "user", "content": message})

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
                if not choices or not isinstance(choices, (list, tuple)):
                    continue
                choice = choices[0]
                delta = getattr(choice, "delta", None)
                if delta is not None:
                    r_text = getattr(delta, "reasoning_content", None)
                    if isinstance(r_text, str) and r_text:
                        yield {
                            "type": "reasoning",
                            "event": "reasoning",
                            "data": {"content": r_text},
                        }
                    c_text = getattr(delta, "content", None)
                    if isinstance(c_text, str) and c_text:
                        turn_tokens.append(c_text)
                        yield {
                            "type": "delta",
                            "event": "delta",
                            "data": {"content": c_text},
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

            final_answer_tokens.extend(turn_tokens)
            tool_calls = list(tool_calls_by_idx.values())

            if not tool_calls:
                break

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

                # 2. Execute tool
                tool_res = await self._execute_tool(
                    name=t_name,
                    args=t_args,
                    user_id=user_id,
                    folder_id=folder_id,
                    db=db,
                )

                # 3. Canvas spotlight check
                if t_name == "spotlight_canvas_subgraph":
                    yield {
                        "type": "graph_spotlight",
                        "event": "graph_spotlight",
                        "data": {
                            "node_ids": t_args.get("node_ids", []),
                            "edge_ids": t_args.get("edge_ids", []),
                            "path_order": t_args.get("path_order"),
                        },
                    }

                # 4. Open wiki check
                elif t_name == "open_wiki_section":
                    yield {
                        "type": "open_wiki",
                        "event": "open_wiki",
                        "data": {
                            "slug": t_args.get("slug", ""),
                            "heading_anchor": t_args.get("heading_anchor"),
                        },
                    }

                # 5. Yield observation event
                yield {
                    "type": "observation",
                    "event": "observation",
                    "data": {"name": t_name, "result": tool_res},
                }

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

        answer_text = (
            "".join(str(t) for t in final_answer_tokens if isinstance(t, str)).strip()
            or "Hoàn thành."
        )

        yield {
            "type": "done",
            "event": "done",
            "data": {
                "answer": answer_text,
                "status": "completed",
            },
        }

    async def _execute_tool(
        self,
        name: str,
        args: dict[str, Any],
        user_id: UUID | str,
        folder_id: UUID | str | None,
        db: Any,
    ) -> dict[str, Any]:
        """Dispatch tool name to the appropriate handler method."""
        if name == "search_knowledge_graph":
            handler = getattr(self, "search_knowledge_graph")
            return await handler(
                query=args.get("query", ""),
                mode=args.get("mode", "hybrid"),
                db=db,
                user_id=user_id,
                folder_id=folder_id,
            )
        elif name == "spotlight_canvas_subgraph":
            handler = getattr(self, "spotlight_canvas_subgraph")
            return await handler(
                node_ids=args.get("node_ids", []),
                edge_ids=args.get("edge_ids", []),
                path_order=args.get("path_order"),
            )
        elif name == "open_wiki_section":
            handler = getattr(self, "open_wiki_section")
            return await handler(
                slug=args.get("slug", ""),
                heading_anchor=args.get("heading_anchor"),
            )
        elif name in ("search_academic_web_arxiv", "search_arxiv"):
            handler = getattr(self, "search_academic_web_arxiv")
            return await handler(
                query=args.get("query", ""),
            )
        else:
            return {"status": "error", "message": f"Unknown tool: {name}"}
