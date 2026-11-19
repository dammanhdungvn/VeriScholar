"""Unit tests for LatexCoauthorAgent Harness Engineering upgrades.

Covers:
1. build_system_instructions: Available Skills Catalog, bounded AGENTS.md (<= 4000 chars,
   rejecting escaping symlinks), and active skill body injection (with slash command fallback).
2. ReAct load_skill tool call in Responses API & Chat loops resolving via SkillManagerService
   (including workspace .agents/skills overrides).
3. _build_grounded_mentions_block: bounded file excerpts (L1..L250, <= 12KB/file, <= 32KB total),
   directory listings (<= 100 entries), and safe rejection of path traversals/symlinks.
4. Loop guardrail: (tool_name, canonical_json_args) tracker injecting strategy-change
   diagnostic nudge after >= 2 identical failing calls in a single turn.
5. Deterministic Verification Gate: forcing compilation when .tex/.bib is mutated without
   a subsequent compile, skipped cleanly on 0 mutated files (advisory turns).
6. DraftService.stream_chat_assist forwards active_skill and mentions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.agents.latex_coauthor_agent import (
    LOAD_SKILL_CHAT_TOOL,
    LOAD_SKILL_RESPONSES_TOOL,
    LatexCoauthorAgent,
)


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


def test_build_system_instructions_catalog_agents_md_and_active_skill(tmp_path: Path):
    """Verify build_system_instructions includes Skills Catalog, bounded AGENTS.md, and active skill body."""
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)

    # 1. Normal AGENTS.md
    agents_file = ws / "AGENTS.md"
    agents_file.write_text(
        "# Project Custom Rules\n- Always use booktabs for tables.\n", encoding="utf-8"
    )

    agent = LatexCoauthorAgent()
    instructions = agent.build_system_instructions(workspace_dir=ws, active_skill="brainstorming")

    # Includes Available Skills Catalog
    assert "## AVAILABLE SKILLS CATALOG (call load_skill on demand)" in instructions
    assert "/brainstorming" in instructions
    assert "/systematic-debugging" in instructions

    # Includes AGENTS.md
    assert "Always use booktabs for tables" in instructions

    # Includes full body of active skill brainstorming
    assert (
        "Paper Outline" in instructions
        or "Contribution" in instructions
        or "Clarify paper argument" in instructions
    )

    # 2. Bounded AGENTS.md (<= 4000 characters)
    huge_rules = "# Long Rules\n" + ("x" * 6000)
    agents_file.write_text(huge_rules, encoding="utf-8")
    instructions_bounded = agent.build_system_instructions(workspace_dir=ws, active_skill=None)
    # File content inside instructions must not exceed 4000 characters
    assert len(huge_rules) > 4000
    assert "x" * 4500 not in instructions_bounded

    # 3. Escaping symlink AGENTS.md rejection
    agents_file.unlink()
    outside_file = tmp_path / "secret_outside.txt"
    outside_file.write_text("SENSITIVE HOST DATA", encoding="utf-8")
    agents_file.symlink_to(outside_file)
    instructions_symlink = agent.build_system_instructions(workspace_dir=ws, active_skill=None)
    assert "SENSITIVE HOST DATA" not in instructions_symlink


def test_build_system_instructions_slash_command_fallback():
    """Verify leading /command fallback resolves to the matching skill body."""
    agent = LatexCoauthorAgent()
    # When active_skill is "/systematic-debugging" or leading command
    instructions = agent.build_system_instructions(active_skill="/systematic-debugging")
    assert "systematic-debugging" in instructions.lower() or "diagnosis" in instructions.lower()


@pytest.mark.asyncio
async def test_react_load_skill_tool_in_responses_loop(tmp_path: Path):
    """Verify ReAct load_skill tool call resolves via SkillManagerService with workspace overrides."""
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)

    # Create a custom workspace skill
    custom_skill_dir = ws / ".agents" / "skills" / "lab_protocol"
    custom_skill_dir.mkdir(parents=True, exist_ok=True)
    custom_skill_file = custom_skill_dir / "SKILL.md"
    custom_skill_file.write_text(
        "---\nname: lab_protocol\ncommand: /lab-protocol\ndescription: Custom laboratory protocols\n---\n"
        "# Custom Lab Protocol\nFollow strict reproducibility standards.\n",
        encoding="utf-8",
    )

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    # Turn 1: agent calls load_skill for custom workspace skill
    call_chunks = _make_responses_function_call_chunks(
        call_id="call_skill_1",
        name="load_skill",
        arguments='{"skill_name": "lab_protocol"}',
    )
    # Turn 2: final answer
    done_chunks = _make_responses_text_chunks(
        text="Loaded lab protocol and verified requirements.",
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
        message="Review lab protocol",
        main_tex=r"\documentclass{article}\begin{document}Content\end{document}",
        workspace_dir=ws,
    ):
        events.append(ev)

    obs_events = [e for e in events if e.get("type") == "observation"]
    assert len(obs_events) >= 1
    skill_obs = obs_events[0]["data"]
    assert skill_obs["name"] == "load_skill"
    assert skill_obs["result"]["success"] is True
    assert "Follow strict reproducibility standards" in skill_obs["result"]["content"]

    # Verify tool definition constants exist
    assert LOAD_SKILL_RESPONSES_TOOL["type"] == "function"
    assert LOAD_SKILL_RESPONSES_TOOL["name"] == "load_skill"
    assert LOAD_SKILL_CHAT_TOOL["type"] == "function"
    assert LOAD_SKILL_CHAT_TOOL["function"]["name"] == "load_skill"


def test_build_grounded_mentions_block(tmp_path: Path):
    """Verify _build_grounded_mentions_block bounds files (L1..L250, <=12KB), lists folders (<=100), and rejects traversals."""
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)

    # 1. File with > 300 lines
    ch1_dir = ws / "chapters"
    ch1_dir.mkdir(parents=True, exist_ok=True)
    ch1_file = ch1_dir / "ch1.tex"
    lines = [f"% Line {i}: Content of chapter 1" for i in range(1, 350)]
    ch1_file.write_text("\n".join(lines), encoding="utf-8")

    # 2. Folder with figures
    fig_dir = ws / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    (fig_dir / "diagram.png").write_text("dummy png", encoding="utf-8")
    (fig_dir / "plot.pdf").write_text("dummy pdf", encoding="utf-8")

    # 3. Sensitive outside file
    outside_file = tmp_path / "etc_passwd"
    outside_file.write_text("root:x:0:0:root:/root:/bin/bash", encoding="utf-8")

    agent = LatexCoauthorAgent()
    mentions = ["chapters/ch1.tex", "figures/", f"../../{outside_file.name}"]

    block = agent._build_grounded_mentions_block(work_dir=ws, mentions=mentions)

    # chapters/ch1.tex excerpted up to line 250
    assert "chapters/ch1.tex" in block
    assert "Line 1:" in block
    assert "Line 250:" in block
    assert "Line 340:" not in block  # truncated
    assert "Truncated" in block or "read_file" in block

    # figures/ directory tree listing
    assert "figures/" in block
    assert "diagram.png" in block
    assert "plot.pdf" in block

    # Path traversal rejected without leaking
    assert "root:x:0:0" not in block
    assert (
        "Rejected" in block
        or "escapes" in block
        or "invalid" in block
        or outside_file.name not in block
    )


@pytest.mark.asyncio
async def test_loop_guardrail_repeating_failing_calls(tmp_path: Path):
    """Verify (tool_name, args) tracker injects strategy-change diagnostic nudge after >= 2 identical failing calls."""
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    # Turn 1: failing edit_file_block
    call_chunks_1 = _make_responses_function_call_chunks(
        call_id="call_fail_1",
        name="edit_file_block",
        arguments='{"path": "nonexistent.tex", "target_block": "foo", "replacement_block": "bar"}',
    )
    # Turn 2: identical failing edit_file_block
    call_chunks_2 = _make_responses_function_call_chunks(
        call_id="call_fail_2",
        name="edit_file_block",
        arguments='{"path": "nonexistent.tex", "target_block": "foo", "replacement_block": "bar"}',
    )
    # Turn 3: final answer
    done_chunks = _make_responses_text_chunks(text="I stopped retrying and changed strategy.")

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks_1),
            _build_streaming_generator(call_chunks_2),
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = LatexCoauthorAgent(openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Edit nonexistent file",
        main_tex=r"\documentclass{article}\begin{document}Test\end{document}",
        workspace_dir=ws,
    ):
        events.append(ev)

    obs_events = [e for e in events if e.get("type") == "observation"]
    assert len(obs_events) == 2

    # First failure is normal error
    obs_1 = obs_events[0]["data"]["result"]
    assert obs_1["success"] is False
    assert "Harness Guardrail" not in str(obs_1.get("error", ""))

    # Second identical failure contains strategy-change harness nudge
    obs_2 = obs_events[1]["data"]["result"]
    assert obs_2["success"] is False
    err_text = str(obs_2.get("error", "")) + str(obs_2.get("harness_nudge", ""))
    assert (
        "Harness Guardrail" in err_text or "Change strategy" in err_text or "failed 2" in err_text
    )


@pytest.mark.asyncio
async def test_deterministic_verification_gate_forces_compile(tmp_path: Path):
    """Verify mutating .tex/.bib forces 1 verification pass prompting run_latex_compiler before completion."""
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    main_tex_file = ws / "main.tex"
    main_tex_file.write_text(
        r"\documentclass{article}\begin{document}Initial\end{document}", encoding="utf-8"
    )

    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "diagnostics": [],
        }
    )

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    # Turn 1: agent edits main.tex
    call_chunks_edit = _make_responses_function_call_chunks(
        call_id="call_edit_tex",
        name="edit_file_block",
        arguments='{"path": "main.tex", "target_block": "Initial", "replacement_block": "Modified"}',
    )
    # Turn 2: agent attempts to complete WITHOUT running compiler
    premature_done_chunks = _make_responses_text_chunks(
        text="I finished editing main.tex without compiling."
    )

    # Turn 3: harness forced verification pass -> agent calls run_latex_compiler
    call_chunks_compile = _make_responses_function_call_chunks(
        call_id="call_compile_gate",
        name="run_latex_compiler",
        arguments="{}",
    )
    # Turn 4: agent provides final verified answer
    final_done_chunks = _make_responses_text_chunks(
        text="Compilation succeeded and document is verified."
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(call_chunks_edit),
            _build_streaming_generator(premature_done_chunks),
            _build_streaming_generator(call_chunks_compile),
            _build_streaming_generator(final_done_chunks),
        ]
    )

    agent = LatexCoauthorAgent(compiler=mock_compiler, openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Update document to Modified",
        main_tex=r"\documentclass{article}\begin{document}Initial\end{document}",
        workspace_dir=ws,
    ):
        events.append(ev)

    event_types = [e.get("type") for e in events]
    # Verification pass forced run_latex_compiler
    assert "compile_attempt" in event_types
    assert mock_compiler.compile.await_count == 1

    done_ev = next(e for e in events if e.get("type") == "done")
    assert (
        "verified" in done_ev["data"]["final_answer"].lower()
        or "succeeded" in done_ev["data"]["final_answer"].lower()
    )
    # Finding 1: premature unverified text must NOT be concatenated into final_answer
    assert "without compiling" not in done_ev["data"]["final_answer"]
    assert done_ev["data"]["final_answer"] == "Compilation succeeded and document is verified."


@pytest.mark.asyncio
async def test_deterministic_verification_gate_skipped_when_zero_mutations(tmp_path: Path):
    """Verify advisory turns with zero .tex/.bib mutations skip verification pass cleanly."""
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)

    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock()

    mock_openai = MagicMock()
    mock_openai.responses = MagicMock()

    # Advisory turn (e.g. /brainstorming): only returns text advice, no tools called
    done_chunks = _make_responses_text_chunks(
        text="Here is your paper chapter outline for Section 3."
    )

    mock_openai.responses.create = AsyncMock(
        side_effect=[
            _build_streaming_generator(done_chunks),
        ]
    )

    agent = LatexCoauthorAgent(compiler=mock_compiler, openai_client=mock_openai)
    events: list[dict[str, Any]] = []

    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="/brainstorming Help structure chapter 3",
        main_tex=r"\documentclass{article}\begin{document}Initial\end{document}",
        workspace_dir=ws,
        active_skill="brainstorming",
    ):
        events.append(ev)

    event_types = [e.get("type") for e in events]
    # No compile attempts occurred
    assert "compile_attempt" not in event_types
    assert mock_compiler.compile.await_count == 0

    done_ev = next(e for e in events if e.get("type") == "done")
    assert "outline" in done_ev["data"]["final_answer"].lower()


@pytest.mark.asyncio
async def test_draft_service_stream_chat_assist_forwards_skill_and_mentions():
    """Verify DraftService.stream_chat_assist forwards active_skill and mentions to agent.run_stream."""
    from api.services.draft_service import DraftService

    mock_db = MagicMock()
    service = DraftService(db=mock_db)

    # Mock role and draft
    mock_draft = MagicMock()
    mock_draft.id = uuid4()
    mock_draft.user_id = uuid4()
    mock_draft.version = 1
    mock_draft.content = "Initial"
    mock_draft.bib_content = ""
    mock_draft.previous_snapshot = None
    mock_draft.title = "Test Paper"

    from core.domain.entities.draft import DraftRole

    service.get_user_draft_role = AsyncMock(return_value=(mock_draft, DraftRole.OWNER))
    service._load_draft_assets = AsyncMock(return_value=[])
    service.workspace_manager = MagicMock()
    service.workspace_manager.ensure_workspace = AsyncMock(return_value=Path("/tmp/ws_test"))
    service._snapshot_workspace_subfiles = MagicMock(return_value={})

    captured_kwargs: dict[str, Any] = {}

    async def _mock_run_stream(**kwargs):
        captured_kwargs.update(kwargs)
        yield {
            "type": "done",
            "data": {
                "main_tex": "Initial",
                "bib_content": "",
                "final_answer": "Done",
                "status": "completed",
            },
        }

    # Patch LatexCoauthorAgent inside draft_service
    mock_agent_instance = MagicMock()
    mock_agent_instance.run_stream = _mock_run_stream
    mock_agent_instance.run = _mock_stream = _mock_run_stream

    mock_thread = MagicMock()
    mock_thread.id = uuid4()
    mock_thread.title = "Test Thread"
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.in_transaction = MagicMock(return_value=False)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            "api.services.draft_service.LatexCoauthorAgent", lambda **kw: mock_agent_instance
        )
        events = []
        async for ev in service.stream_chat_assist(
            user_id=mock_draft.user_id,
            draft_id=mock_draft.id,
            message="Check equations",
            thread=mock_thread,
            active_skill="verification",
            mentions=["chapters/eq.tex", "figures/"],
        ):
            events.append(ev)

    assert captured_kwargs.get("active_skill") == "verification"
    assert captured_kwargs.get("mentions") == ["chapters/eq.tex", "figures/"]


@pytest.mark.asyncio
async def test_chat_completions_verification_gate_turn_alternation_and_cleared_tokens(
    tmp_path: Path,
):
    """Verify chat completions loop:
    1. Finding 1: Clears final_answer_tokens on verification gate pass.
    2. Finding 2: Records premature assistant response before user verification prompt,
       preserving strict user -> assistant -> user alternation.
    """
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "main.tex").write_text(
        r"\documentclass{article}\begin{document}Original\end{document}", encoding="utf-8"
    )
    (ws / "references.bib").write_text("", encoding="utf-8")

    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={"success": True, "pdf_path": "/tmp/test.pdf", "diagnostics": []}
    )

    recorded_calls: list[dict[str, Any]] = []

    class FakeFunction:
        def __init__(self, name: str, arguments: str):
            self.name = name
            self.arguments = arguments

    class FakeToolCall:
        def __init__(self, id: str, name: str, arguments: str):
            self.id = id
            self.function = FakeFunction(name, arguments)
            self.index = 0

    class FakeDelta:
        def __init__(self, content: str | None = None, tool_calls: list | None = None):
            self.content = content
            self.tool_calls = tool_calls

    class FakeChoice:
        def __init__(self, content: str | None = None, tool_calls: list | None = None):
            self.delta = FakeDelta(content=content, tool_calls=tool_calls)
            self.message = None

    class FakeChunk:
        def __init__(self, content: str | None = None, tool_calls: list | None = None):
            self.choices = [FakeChoice(content=content, tool_calls=tool_calls)]

    turn_responses = [
        # Turn 1: Edit file
        [
            FakeChunk(
                tool_calls=[
                    FakeToolCall(
                        "call_edit",
                        "edit_file_block",
                        '{"path": "main.tex", "target_block": "Original", "replacement_block": "Updated"}',
                    )
                ]
            )
        ],
        # Turn 2: Premature text without tool call
        [FakeChunk(content="Document is updated without running compiler.")],
        # Turn 3: After verification gate -> model calls run_latex_compiler
        [FakeChunk(tool_calls=[FakeToolCall("call_compile", "run_latex_compiler", "{}")])],
        # Turn 4: Verified final answer
        [FakeChunk(content="LaTeX document compiled and verified successfully.")],
    ]

    turn_idx = [0]

    class MockChatCompletions:
        def create(self, **kwargs):
            recorded_calls.append(kwargs)
            chunks = turn_responses[turn_idx[0]]
            turn_idx[0] += 1

            async def _gen():
                for c in chunks:
                    yield c

            return _gen()

    class MockChatClient:
        def __init__(self):
            self.chat = type("Chat", (), {"completions": MockChatCompletions()})()

    agent = LatexCoauthorAgent(compiler=mock_compiler, openai_client=MockChatClient())
    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Update document to Updated",
        main_tex=r"\documentclass{article}\begin{document}Original\end{document}",
        workspace_dir=ws,
    ):
        events.append(ev)

    done_ev = next(e for e in events if e.get("type") == "done")
    # Finding 1 check: premature text discarded from final_answer
    assert "without running compiler" not in done_ev["data"]["final_answer"]
    assert done_ev["data"]["final_answer"] == "LaTeX document compiled and verified successfully."

    # Finding 2 check: Check Turn 3 messages history for proper alternation
    assert len(recorded_calls) >= 3
    turn_3_messages = recorded_calls[2]["messages"]
    # The last 2 messages before Turn 3's generation must be:
    # 1. assistant: "Document is updated without running compiler."
    # 2. user: Deterministic Verification Gate prompt
    assert turn_3_messages[-2]["role"] == "assistant"
    assert turn_3_messages[-2]["content"] == "Document is updated without running compiler."
    assert turn_3_messages[-1]["role"] == "user"
    assert "Deterministic Verification Gate" in turn_3_messages[-1]["content"]

    # Verify no two consecutive user messages in the entire conversation history
    roles = [m["role"] for m in turn_3_messages]
    for i in range(len(roles) - 1):
        assert not (roles[i] == "user" and roles[i + 1] == "user"), (
            f"Found consecutive user messages at index {i} and {i + 1} in {roles}"
        )


def test_build_grounded_mentions_security_dotfiles_and_binary_files(tmp_path: Path):
    """Verify _build_grounded_mentions_block rejects sensitive dotfiles and handles binary files."""
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)

    # 1. Sensitive dotfiles: .env, .git/config
    env_file = ws / ".env"
    env_file.write_text(
        "DATABASE_URL=postgres://user:secret@localhost/db\nAPI_KEY=sk-123456\n", encoding="utf-8"
    )
    git_dir = ws / ".git"
    git_dir.mkdir(parents=True, exist_ok=True)
    git_config = git_dir / "config"
    git_config.write_text("[core]\nrepositoryformatversion = 0\n", encoding="utf-8")

    # 2. Binary file with null bytes: diagram.png
    diag_file = ws / "diagram.png"
    binary_payload = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    )
    diag_file.write_bytes(binary_payload)

    agent = LatexCoauthorAgent()
    mentions = [".env", ".git/config", "diagram.png"]

    block = agent._build_grounded_mentions_block(work_dir=ws, mentions=mentions)

    # Security: .env and .git/config must be rejected, leaking NO secret contents
    assert "DATABASE_URL" not in block
    assert "sk-123456" not in block
    assert "repositoryformatversion" not in block
    assert "Rejected" in block

    # Binary file: must emit [Binary file: <size> bytes. Content omitted.]
    expected_bin_msg = f"[Binary file: {len(binary_payload)} bytes. Content omitted.]"
    assert expected_bin_msg in block
    assert "\ufffd" not in block


@pytest.mark.asyncio
async def test_dispatch_tool_json_dumps_safety_with_unserializable_args(tmp_path: Path):
    """Verify _dispatch_tool failure tracker handles non-JSON-serializable arg values safely."""
    from api.agents.sandbox_tools import SandboxWorkspace

    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    workspace = SandboxWorkspace(workspace_dir=ws)

    agent = LatexCoauthorAgent()
    failing_counts: dict[tuple[str, str], int] = {}
    compile_state = [0]
    timeline_events = []
    out_tool_res = [None]

    # Tool call with Path object in arguments (unserializable in standard json.dumps without default=str)
    tc = {
        "call_id": "call_fail_unserializable",
        "name": "read_file",
        "arguments": {"path": Path("nonexistent.tex")},
    }

    events = []
    async for ev in agent._dispatch_tool(
        tc=tc,
        workspace=workspace,
        work_dir=ws,
        seq=1,
        compile_state=compile_state,
        timeline_events=timeline_events,
        out_tool_res=out_tool_res,
        failing_tool_call_counts=failing_counts,
    ):
        events.append(ev)

    assert len(failing_counts) == 1
    call_key = list(failing_counts.keys())[0]
    assert call_key[0] == "read_file"
    assert "nonexistent.tex" in call_key[1]


def test_default_system_prompt_documents_fs_tools_and_path_updates():
    """Verify DEFAULT_LATEX_COAUTHOR_SYSTEM documents fs tools and LaTeX path update rules."""
    from api.agents.latex_coauthor_agent import DEFAULT_LATEX_COAUTHOR_SYSTEM

    assert "create_directory" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "move_entry" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "delete_entry" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "\\includegraphics" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    assert "\\input" in DEFAULT_LATEX_COAUTHOR_SYSTEM
    prompt_lower = DEFAULT_LATEX_COAUTHOR_SYSTEM.lower()
    assert "mv" in prompt_lower and "rm" in prompt_lower and "mkdir" in prompt_lower


@pytest.mark.asyncio
async def test_dispatch_tool_fs_ops_emit_timeline_and_workspace_sync(tmp_path: Path):
    """Verify _dispatch_tool for create_directory, move_entry, delete_entry emits timeline_item and workspace_sync."""
    from api.agents.sandbox_tools import SandboxWorkspace

    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "main.tex").write_text(
        r"\documentclass{article}\begin{document}Hi\end{document}", encoding="utf-8"
    )
    (ws / "assets").mkdir(parents=True, exist_ok=True)
    (ws / "assets" / "fig1.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (ws / "drafts").mkdir(parents=True, exist_ok=True)
    (ws / "drafts" / "old.tex").write_text(r"\section{Old}", encoding="utf-8")

    workspace = SandboxWorkspace(workspace_dir=ws)
    agent = LatexCoauthorAgent()
    compile_state = [0]
    timeline_events: list[dict[str, Any]] = []
    mutation_state: dict[str, Any] = {"dirty_after_compile": False}
    dirty_latex_files: set[str] = set()

    # 1. create_directory
    out_res: list[Any] = [None]
    ev_mkdir = [
        ev
        async for ev in agent._dispatch_tool(
            tc={
                "call_id": "call_mkdir",
                "name": "create_directory",
                "arguments": {"path": "figures/sub"},
            },
            workspace=workspace,
            work_dir=ws,
            seq=1,
            compile_state=compile_state,
            timeline_events=timeline_events,
            out_tool_res=out_res,
            mutation_state=mutation_state,
            dirty_latex_files=dirty_latex_files,
        )
    ]
    mkdir_tl = [
        e["data"]
        for e in ev_mkdir
        if e.get("type") == "timeline_item" and e["data"]["status"] == "done"
    ]
    assert len(mkdir_tl) == 1
    assert mkdir_tl[0]["group"] == "execute"
    assert mkdir_tl[0]["kind"] == "create"
    assert "figures/sub" in mkdir_tl[0]["title"]
    for tl_ev in (e["data"] for e in ev_mkdir if e.get("type") == "timeline_item"):
        assert "file_path" not in tl_ev
    mkdir_sync = [e["data"] for e in ev_mkdir if e.get("type") == "workspace_sync"]
    assert len(mkdir_sync) == 1
    assert "figures/sub" in mkdir_sync[0]["created_files"]

    # 2. move_entry (file -> exposes destination file_path on finalized timeline item)
    out_res = [None]
    ev_move = [
        ev
        async for ev in agent._dispatch_tool(
            tc={
                "call_id": "call_move",
                "name": "move_entry",
                "arguments": {
                    "old_path": "assets/fig1.png",
                    "new_path": "figures/sub/fig1.png",
                },
            },
            workspace=workspace,
            work_dir=ws,
            seq=2,
            compile_state=compile_state,
            timeline_events=timeline_events,
            out_tool_res=out_res,
            mutation_state=mutation_state,
            dirty_latex_files=dirty_latex_files,
        )
    ]
    move_tl = [
        e["data"]
        for e in ev_move
        if e.get("type") == "timeline_item" and e["data"]["status"] == "done"
    ]
    assert len(move_tl) == 1
    assert move_tl[0]["group"] == "execute"
    assert move_tl[0]["kind"] == "edit"
    assert "assets/fig1.png" in move_tl[0]["title"]
    assert "figures/sub/fig1.png" in move_tl[0]["title"]
    assert move_tl[0].get("file_path") == "figures/sub/fig1.png"
    move_sync = [e["data"] for e in ev_move if e.get("type") == "workspace_sync"]
    assert len(move_sync) == 1
    assert move_sync[0]["created_files"] == ["figures/sub/fig1.png"]
    assert move_sync[0]["deleted_files"] == ["assets/fig1.png"]

    # 2b. move_entry (directory -> omits file_path on both running and finalized timeline items)
    out_res = [None]
    ev_move_dir = [
        ev
        async for ev in agent._dispatch_tool(
            tc={
                "call_id": "call_move_dir",
                "name": "move_entry",
                "arguments": {
                    "old_path": "figures",
                    "new_path": "media_figures",
                },
            },
            workspace=workspace,
            work_dir=ws,
            seq=3,
            compile_state=compile_state,
            timeline_events=timeline_events,
            out_tool_res=out_res,
            mutation_state=mutation_state,
            dirty_latex_files=dirty_latex_files,
        )
    ]
    move_dir_tl = [
        e["data"]
        for e in ev_move_dir
        if e.get("type") == "timeline_item" and e["data"]["status"] == "done"
    ]
    assert len(move_dir_tl) == 1
    assert move_dir_tl[0]["kind"] == "edit"
    for tl_ev in (e["data"] for e in ev_move_dir if e.get("type") == "timeline_item"):
        assert "file_path" not in tl_ev

    # 3. delete_entry (recursive directory with .tex file -> omits file_path)
    out_res = [None]
    ev_del = [
        ev
        async for ev in agent._dispatch_tool(
            tc={
                "call_id": "call_del",
                "name": "delete_entry",
                "arguments": {"path": "drafts"},
            },
            workspace=workspace,
            work_dir=ws,
            seq=4,
            compile_state=compile_state,
            timeline_events=timeline_events,
            out_tool_res=out_res,
            mutation_state=mutation_state,
            dirty_latex_files=dirty_latex_files,
        )
    ]
    del_tl = [
        e["data"]
        for e in ev_del
        if e.get("type") == "timeline_item" and e["data"]["status"] == "done"
    ]
    assert len(del_tl) == 1
    assert del_tl[0]["group"] == "execute"
    assert del_tl[0]["kind"] == "delete"
    assert "drafts" in del_tl[0]["title"]
    for tl_ev in (e["data"] for e in ev_del if e.get("type") == "timeline_item"):
        assert "file_path" not in tl_ev
    del_sync = [e["data"] for e in ev_del if e.get("type") == "workspace_sync"]
    assert len(del_sync) == 1
    assert del_sync[0]["deleted_files"] == ["drafts/old.tex"]
    assert mutation_state["dirty_after_compile"] is True
    assert "drafts/old.tex" in dirty_latex_files

    # 4. delete_file -> omits file_path on running and finalized timeline items
    (ws / "obsolete.tex").write_text("% obsolete", encoding="utf-8")
    out_res = [None]
    ev_del_file = [
        ev
        async for ev in agent._dispatch_tool(
            tc={
                "call_id": "call_del_file",
                "name": "delete_file",
                "arguments": {"path": "obsolete.tex"},
            },
            workspace=workspace,
            work_dir=ws,
            seq=5,
            compile_state=compile_state,
            timeline_events=timeline_events,
            out_tool_res=out_res,
            mutation_state=mutation_state,
            dirty_latex_files=dirty_latex_files,
        )
    ]
    del_file_tl = [
        e["data"]
        for e in ev_del_file
        if e.get("type") == "timeline_item" and e["data"]["status"] == "done"
    ]
    assert len(del_file_tl) == 1
    assert del_file_tl[0]["kind"] == "delete"
    for tl_ev in (e["data"] for e in ev_del_file if e.get("type") == "timeline_item"):
        assert "file_path" not in tl_ev


@pytest.mark.asyncio
async def test_draft_service_stream_chat_assist_syncs_bib_when_moved_or_deleted(tmp_path: Path):
    """Verify DraftService.stream_chat_assist clears draft.bib_content and avoids resurrecting references.bib when moved."""
    from api.services.draft_service import DraftService
    from api.services.writing_workspace_manager import WritingWorkspaceManager
    from core.domain.entities.draft import DraftRole

    ws_manager = WritingWorkspaceManager(base_dir=tmp_path / "ws")
    mock_db = MagicMock()
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.in_transaction = MagicMock(return_value=False)

    service = DraftService(db=mock_db, workspace_manager=ws_manager)

    mock_draft = MagicMock()
    mock_draft.id = uuid4()
    mock_draft.user_id = uuid4()
    mock_draft.version = 1
    mock_draft.content = r"\documentclass{article}\begin{document}Hi\end{document}"
    mock_draft.bib_content = "@article{key2026, title={Moved Bib}}"
    mock_draft.previous_snapshot = None
    mock_draft.title = "Bib Move Paper"

    service.get_user_draft_role = AsyncMock(return_value=(mock_draft, DraftRole.OWNER))
    service._load_draft_assets = AsyncMock(return_value=[])
    reconcile_spy = AsyncMock(return_value=[])
    service._reconcile_draft_assets_after_turn = reconcile_spy

    async def _mock_run_stream(**kwargs):
        work_dir = Path(kwargs["workspace_dir"])
        (work_dir / "bib").mkdir(parents=True, exist_ok=True)
        (work_dir / "references.bib").rename(work_dir / "bib" / "references.bib")
        yield {
            "type": "workspace_sync",
            "event": "workspace_sync",
            "data": {
                "created_files": ["bib/references.bib"],
                "updated_files": [],
                "deleted_files": ["references.bib"],
            },
        }
        yield {
            "type": "done",
            "event": "done",
            "data": {
                "main_tex": mock_draft.content,
                "bib_content": "",
                "final_answer": "Moved references.bib to bib/references.bib.",
                "status": "completed",
            },
        }

    mock_agent = MagicMock()
    mock_agent.run_stream = _mock_run_stream
    mock_agent.run = _mock_run_stream

    mock_thread = MagicMock()
    mock_thread.id = uuid4()
    mock_thread.title = "Bib Thread"

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("api.services.draft_service.LatexCoauthorAgent", lambda **kw: mock_agent)
        events = [
            ev
            async for ev in service.stream_chat_assist(
                user_id=mock_draft.user_id,
                draft_id=mock_draft.id,
                message="Move references.bib into bib/",
                thread=mock_thread,
            )
        ]

    reconcile_spy.assert_awaited_once()
    assert mock_draft.bib_content == ""
    done_ev = next(e for e in events if e.get("type") == "done")
    assert done_ev["data"]["bib_content"] == ""

    ws_dir = ws_manager.get_workspace_dir(mock_draft.id)
    assert not (ws_dir / "references.bib").exists()
    assert (ws_dir / "bib" / "references.bib").read_text(encoding="utf-8") == (
        "@article{key2026, title={Moved Bib}}"
    )


@pytest.mark.asyncio
async def test_stream_chat_assist_current_content_without_bib_does_not_resurrect_nested_bib(
    tmp_path: Path,
):
    """Verify passing current_content with current_bib_content=None does not resurrect root references.bib
    when references.bib lives in a subfolder, and post-turn main.tex sync runs through ensure_workspace
    (locked + _atomic_write)."""
    from api.services.draft_service import DraftService
    from api.services.writing_workspace_manager import WritingWorkspaceManager
    from core.domain.entities.draft import DraftRole

    ws_manager = WritingWorkspaceManager(base_dir=tmp_path / "ws")
    mock_db = MagicMock()
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.in_transaction = MagicMock(return_value=False)

    service = DraftService(db=mock_db, workspace_manager=ws_manager)

    mock_draft = MagicMock()
    mock_draft.id = uuid4()
    mock_draft.user_id = uuid4()
    mock_draft.version = 2
    mock_draft.content = r"\documentclass{article}\begin{document}V1\end{document}"
    mock_draft.bib_content = ""
    mock_draft.previous_snapshot = None
    mock_draft.title = "Nested Bib Paper"

    # Pre-seed workspace with references.bib already moved into bib/references.bib
    ws_dir = ws_manager.get_workspace_dir(mock_draft.id)
    (ws_dir / "bib").mkdir(parents=True, exist_ok=True)
    (ws_dir / "main.tex").write_text(mock_draft.content, encoding="utf-8")
    (ws_dir / "bib" / "references.bib").write_text(
        "@article{nested2026, title={Subfolder Bib}}", encoding="utf-8"
    )
    assert not (ws_dir / "references.bib").exists()

    service.get_user_draft_role = AsyncMock(return_value=(mock_draft, DraftRole.OWNER))
    service._load_draft_assets = AsyncMock(return_value=[])
    service._reconcile_draft_assets_after_turn = AsyncMock(return_value=[])

    ensure_calls: list[dict[str, Any]] = []
    orig_ensure = ws_manager.ensure_workspace

    async def _spy_ensure(*args, **kwargs):
        ensure_calls.append({"args": args, "kwargs": kwargs})
        return await orig_ensure(*args, **kwargs)

    ws_manager.ensure_workspace = _spy_ensure  # type: ignore[method-assign]

    saw_root_bib_during_turn: list[bool] = []

    async def _mock_run_stream(**kwargs):
        work_dir = Path(kwargs["workspace_dir"])
        saw_root_bib_during_turn.append((work_dir / "references.bib").exists())
        updated_tex = r"\documentclass{article}\begin{document}V3 from AI\end{document}"
        yield {
            "type": "done",
            "event": "done",
            "data": {
                "main_tex": updated_tex,
                "bib_content": "",
                "final_answer": "Updated main.tex.",
                "status": "completed",
            },
        }

    mock_agent = MagicMock()
    mock_agent.run_stream = _mock_run_stream
    mock_agent.run = _mock_run_stream

    mock_thread = MagicMock()
    mock_thread.id = uuid4()
    mock_thread.title = "Nested Bib Thread"

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("api.services.draft_service.LatexCoauthorAgent", lambda **kw: mock_agent)
        events = [
            ev
            async for ev in service.stream_chat_assist(
                user_id=mock_draft.user_id,
                draft_id=mock_draft.id,
                message="Refine intro",
                current_content=r"\documentclass{article}\begin{document}V2 client edit\end{document}",
                current_bib_content=None,
                thread=mock_thread,
            )
        ]

    # 1. Pre-turn ensure_workspace must NOT have resurrected root references.bib
    assert saw_root_bib_during_turn == [False]
    assert not (ws_dir / "references.bib").exists()
    assert (ws_dir / "bib" / "references.bib").read_text(encoding="utf-8") == (
        "@article{nested2026, title={Subfolder Bib}}"
    )

    # 2. Post-turn sync must run through ensure_workspace(sync_root_tex=True, sync_root_bib=False)
    assert len(ensure_calls) == 2
    assert ensure_calls[0]["kwargs"].get("sync_root_tex") is True
    assert ensure_calls[0]["kwargs"].get("sync_root_bib") is False
    assert ensure_calls[1]["kwargs"].get("sync_root_tex") is True
    assert ensure_calls[1]["kwargs"].get("sync_root_bib") is False

    # 3. main.tex updated cleanly on disk without resurrecting references.bib
    assert (ws_dir / "main.tex").read_text(encoding="utf-8") == (
        r"\documentclass{article}\begin{document}V3 from AI\end{document}"
    )
    assert not (ws_dir / "references.bib").exists()
    done_ev = next(e for e in events if e.get("type") == "done")
    assert done_ev["data"]["bib_content"] == ""
