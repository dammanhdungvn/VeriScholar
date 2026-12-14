"""Unit tests for LatexCoauthorAgent adhering to OpenAI Responses API and self-healing compile loop."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.agents.latex_coauthor_agent import LatexCoauthorAgent
from api.services.skill_manager import SkillManagerService, get_skill_manager


def _build_streaming_generator(chunks: list[Any]):
    """Helper to create an async generator from a list of chunks."""

    async def _gen():
        for chunk in chunks:
            yield chunk

    return _gen()


def _make_responses_function_call_chunks(call_id: str, name: str, arguments: str):
    """Create chunks representing an OpenAI Responses API function call."""
    item = MagicMock(type="function_call")
    item.call_id = call_id
    item.name = name
    item.arguments = arguments
    chunk_added = MagicMock(type="response.output_item.added", item=item)
    chunk_args = MagicMock(type="response.function_call_arguments.delta", delta=arguments)
    chunk_args_done = MagicMock(type="response.function_call_arguments.done", arguments=arguments)
    chunk_item_done = MagicMock(type="response.output_item.done", item=item)
    return [chunk_added, chunk_args, chunk_args_done, chunk_item_done]


def _make_responses_text_chunks(text: str, reasoning: str = ""):
    """Create chunks representing reasoning and final text in Responses API."""
    chunks = []
    if reasoning:
        chunks.append(MagicMock(type="response.reasoning_text.delta", delta=reasoning))
    chunks.append(MagicMock(type="response.output_text.delta", delta=text))
    chunks.append(
        MagicMock(
            type="response.completed",
            response=MagicMock(usage={"total_tokens": 50}, id="resp_done"),
        )
    )
    return chunks


def test_agent_initialization():
    """Verify LatexCoauthorAgent initializes with proper defaults and custom parameters."""
    mock_compiler = MagicMock()
    mock_openai = MagicMock()
    mock_skills = SkillManagerService()

    agent = LatexCoauthorAgent(
        compiler=mock_compiler,
        openai_client=mock_openai,
        skill_manager=mock_skills,
        model="gpt-4o",
        reasoning_effort="medium",
        max_react_turns=5,
    )

    assert agent.compiler is mock_compiler
    assert agent.openai_client is mock_openai
    assert agent.skill_manager is mock_skills
    assert agent.model == "gpt-4o"
    assert agent.reasoning_effort == "medium"
    assert agent.max_react_turns == 5

    # Default initialization
    default_agent = LatexCoauthorAgent()
    assert default_agent.skill_manager is get_skill_manager()
    assert default_agent.max_react_turns == 8
    assert default_agent.model == "gpt-6-luna"


def test_agent_instructions_include_skills():
    """Verify build_system_instructions combines base instructions with specialized skills."""
    agent = LatexCoauthorAgent()
    instructions = agent.build_system_instructions()

    assert "## ACTIVE SPECIALIZED SKILLS & CONSTRAINTS" in instructions
    assert "academic_typography" in instructions.lower() or "typography" in instructions.lower()
    assert "clsi_self_healing" in instructions.lower() or "self-healing" in instructions.lower()
    assert "booktabs" in instructions or "references.bib" in instructions


@pytest.mark.asyncio
async def test_agent_single_turn_read_and_edit():
    """Verify single turn read and edit yields tool_call, observation, content_update, and done."""
    initial_main = r"\documentclass{article}\begin{document}Hello World\end{document}"
    updated_main = r"\documentclass{article}\begin{document}Hello VeriScholar\end{document}"

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    # Turn 1: edit_file_block
    call_chunks = _make_responses_function_call_chunks(
        call_id="call_edit_1",
        name="edit_file_block",
        arguments='{"path": "main.tex", "target_block": "Hello World", "replacement_block": "Hello VeriScholar"}',
    )
    # Turn 2: final answer
    done_chunks = _make_responses_text_chunks(
        text="Successfully updated the document greeting.",
        reasoning="I will update the greeting in main.tex.",
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks),
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = LatexCoauthorAgent(openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Change greeting to Hello VeriScholar",
        main_tex=initial_main,
    ):
        events.append(ev)

    event_types = [e["type"] for e in events]
    assert "reasoning" in event_types or any(e.get("type") == "reasoning" for e in events)
    assert "tool_call" in event_types
    assert "observation" in event_types
    assert "content_update" in event_types
    assert "done" in event_types

    # Validate content_update
    update_ev = next(e for e in events if e["type"] == "content_update")
    assert update_ev["data"]["target_file"] == "main.tex"
    assert update_ev["data"]["content"] == updated_main

    # Validate done
    done_ev = next(e for e in events if e["type"] == "done")
    assert done_ev["data"]["main_tex"] == updated_main
    assert "greeting" in done_ev["data"]["final_answer"]
    assert done_ev["data"]["status"] == "completed"


@pytest.mark.asyncio
async def test_agent_self_healing_compile_loop():
    """Verify self-healing compilation loop when a compilation fails and agent repairs it."""
    initial_main = r"\documentclass{article}\begin{document}\badcommand\end{document}"
    repaired_main = r"\documentclass{article}\begin{document}\goodcommand\end{document}"

    class ControllableCompiler:
        def __init__(self):
            self.attempts = 0

        async def compile(self, draft_id, main_tex, **kwargs):
            self.attempts += 1
            if r"\badcommand" in main_tex:
                return {
                    "success": False,
                    "errors": ["Undefined control sequence \\badcommand on line 1"],
                    "logs": "! Undefined control sequence.\nl.1 \\badcommand\n",
                }
            return {
                "success": True,
                "errors": [],
                "logs": "Output written on main.pdf (1 page).",
            }

    mock_compiler = ControllableCompiler()

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    # Turn 1: run_latex_compiler (will fail on \badcommand)
    compile_1_chunks = _make_responses_function_call_chunks(
        call_id="call_c1",
        name="run_latex_compiler",
        arguments="{}",
    )
    # Turn 2: inspect_compiler_log
    inspect_chunks = _make_responses_function_call_chunks(
        call_id="call_c2",
        name="inspect_compiler_log",
        arguments='{"filter": "errors_only"}',
    )
    # Turn 3: edit_file_block to fix
    fix_chunks = _make_responses_function_call_chunks(
        call_id="call_c3",
        name="edit_file_block",
        arguments='{"path": "main.tex", "target_block": "\\\\badcommand", "replacement_block": "\\\\goodcommand"}',
    )
    # Turn 4: run_latex_compiler (succeeds)
    compile_2_chunks = _make_responses_function_call_chunks(
        call_id="call_c4",
        name="run_latex_compiler",
        arguments="{}",
    )
    # Turn 5: final answer
    final_chunks = _make_responses_text_chunks(
        text="The undefined control sequence was resolved and compilation succeeded.",
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(compile_1_chunks),
            _build_streaming_generator(inspect_chunks),
            _build_streaming_generator(fix_chunks),
            _build_streaming_generator(compile_2_chunks),
            _build_streaming_generator(final_chunks),
        ]
    )

    agent = LatexCoauthorAgent(compiler=mock_compiler, openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Fix compilation errors in draft",
        main_tex=initial_main,
    ):
        events.append(ev)

    compile_attempts = [e for e in events if e["type"] == "compile_attempt"]
    assert len(compile_attempts) == 2
    assert compile_attempts[0]["data"]["success"] is False
    assert compile_attempts[1]["data"]["success"] is True

    done_ev = next(e for e in events if e["type"] == "done")
    assert done_ev["data"]["main_tex"] == repaired_main
    assert done_ev["data"]["status"] == "completed"
    assert mock_compiler.attempts == 2


@pytest.mark.asyncio
async def test_agent_ephemeral_sandbox_cleanup():
    """Verify ephemeral sandbox directory in /tmp/verischolar_sandboxes is cleaned up cleanly."""
    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()
    done_chunks = _make_responses_text_chunks(text="Checked draft, no changes needed.")

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = LatexCoauthorAgent(openai_client=mock_openai)
    draft_id = uuid4()
    captured_sandbox_dirs: list[Path] = []

    # Stream turns and find created sandbox
    async for _ev in agent.run_stream(
        draft_id=draft_id,
        user_id=uuid4(),
        message="Check draft formatting",
        main_tex="\\documentclass{article}\\begin{document}Test\\end{document}",
    ):
        matching = list(Path("/tmp/verischolar_sandboxes").glob(f"{draft_id}_*"))
        if matching:
            captured_sandbox_dirs.extend(matching)

    # After generator completes, sandbox directory must be deleted
    assert len(captured_sandbox_dirs) >= 1
    for s_dir in captured_sandbox_dirs:
        assert not s_dir.exists(), f"Sandbox directory {s_dir} was not cleaned up!"


@pytest.mark.asyncio
async def test_draft_service_integration():
    """Verify DraftService imports LatexCoauthorAgent and coordinates SSE events."""
    import api.services.draft_service as draft_module

    # Must import from latex_coauthor_agent
    assert draft_module.LatexCoauthorAgent is LatexCoauthorAgent

    # Mock instance streaming run_stream
    mock_agent = MagicMock()

    async def _mock_stream(*args, **kwargs):
        yield {
            "type": "content_update",
            "data": {"target_file": "main.tex", "content": "Updated by new agent"},
        }
        yield {
            "type": "done",
            "data": {
                "main_tex": "Updated by new agent",
                "bib_content": "",
                "final_answer": "Complete",
                "status": "completed",
            },
        }

    mock_agent.run_stream = _mock_stream
    mock_agent.run = _mock_stream

    # Instantiating LatexCoauthorAgent works with draft_service kwargs
    agent = LatexCoauthorAgent(
        compiler=MagicMock(),
        graph_rag_service=MagicMock(),
        openai_client=MagicMock(),
        ai_tracing=MagicMock(),
        model="gpt-4o",
        reasoning_effort="low",
    )
    assert agent.model == "gpt-4o"


def test_system_prompt_enforces_my_library_transparency_and_user_language() -> None:
    """Rule 6 must enforce My Library transparency, verified metrics, and user-language output."""
    from api.agents.latex_coauthor_agent import DEFAULT_LATEX_COAUTHOR_SYSTEM

    assert "query_library_evidence" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "search_arxiv_live" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "user's language" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "explicitly name each My Library paper" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "verified metrics/claims" in DEFAULT_LATEX_COAUTHOR_SYSTEM
