"""Tests for /writing Persistent Agent Execution, Structured Timeline SSE & DB Persistence.

Verifies:
1. LatexCoauthorAgent.run_stream(..., workspace_dir=persistent_dir) executes tools in sequence,
   preserves created custom files (e.g. chapters/ch1.tex) in persistent_dir after the turn finishes,
   emits timeline_item events with line ranges, $ command + output, workspace_sync, reasoning_done,
   and done.data.timeline_events + worked_seconds.
2. Calls ai_tracing.span(...) for tool/command executions with scrubbed metadata.
3. DraftService.stream_chat_assist hydrates the persistent workspace via WritingWorkspaceManager,
   passes workspace_dir into LatexCoauthorAgent, streams timeline_item and workspace_sync,
   snapshots main.tex/references.bib, and persists reasoning_trace and timeline_events onto
   DraftMessageModel, returned verbatim by list_thread_messages and
   GET /drafts/{id}/threads/{thread_id}/messages.
4. Legacy reload parity: DraftMessageModel and DraftMessageItem gracefully handle null/None fields.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from api.agents.latex_coauthor_agent import LatexCoauthorAgent
from api.db.models.draft_message import DraftMessageModel
from api.schemas.draft import DraftMessageItem
from api.services.ai_tracing_service import AITracingService
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


def _parse_sse(raw: str) -> list[tuple[str, dict]]:
    events = []
    for block in raw.strip().split("\n\n"):
        if not block.strip():
            continue
        ev_name = "message"
        data_str = ""
        for line in block.split("\n"):
            if line.startswith("event:"):
                ev_name = line.replace("event:", "", 1).strip()
            elif line.startswith("data:"):
                data_str = line.replace("data:", "", 1).strip()
        if data_str:
            try:
                data = json.loads(data_str)
            except Exception:
                data = {"raw": data_str}
            events.append((ev_name, data))
    return events


class MockStreamChunk:
    def __init__(self, type_str: str, **kwargs):
        self.type = type_str
        for k, v in kwargs.items():
            setattr(self, k, v)


class MockLLMResponsesClient:
    """Mock OpenAI client simulating Responses API streaming with tool calls and reasoning."""

    def __init__(self, step_responses: list[list[Any]]):
        self._step_responses = list(step_responses)
        self.responses = MagicMock()
        self.responses.create = self._create_response

    def _create_response(self, **kwargs):
        if self._step_responses:
            chunks = self._step_responses.pop(0)
        else:
            chunks = [
                MockStreamChunk(
                    "response.output_item.added",
                    item={"type": "message", "content": "Done."},
                ),
                MockStreamChunk(
                    "response.done",
                    response={"id": "resp_done"},
                ),
            ]

        async def _gen():
            for c in chunks:
                yield c

        return _gen()


def _make_tool_call_chunks(call_id: str, fn_name: str, fn_args: dict) -> list[Any]:
    args_json = json.dumps(fn_args)
    return [
        MockStreamChunk(
            "response.output_item.added",
            item={
                "type": "function_call",
                "call_id": call_id,
                "name": fn_name,
                "arguments": "",
            },
        ),
        MockStreamChunk(
            "response.function_call_arguments.done",
            arguments=args_json,
        ),
        MockStreamChunk(
            "response.output_item.done",
            item={
                "type": "function_call",
                "call_id": call_id,
                "name": fn_name,
                "arguments": args_json,
            },
        ),
        MockStreamChunk(
            "response.done",
            response={"id": f"resp_{call_id}"},
        ),
    ]


@pytest.mark.asyncio
async def test_draft_message_model_and_schema_fields():
    """Verify DraftMessageModel has reasoning_trace and timeline_events, roundtripping to DraftMessageItem."""
    msg = DraftMessageModel(
        id=uuid4(),
        user_id=uuid4(),
        draft_id=uuid4(),
        thread_id=uuid4(),
        role="assistant",
        content="Here is the chapter.",
        reasoning_trace="Step 1: Check files.\nStep 2: Write chapter.",
        timeline_events=[
            {
                "id": "tl_1",
                "seq": 1,
                "group": "explore",
                "kind": "read",
                "status": "done",
                "title": "Analyzed main.tex #L1-10",
                "file_path": "main.tex",
                "start_line": 1,
                "end_line": 10,
                "duration_ms": 12,
            }
        ],
        created_at=datetime.now(UTC),
    )
    assert msg.reasoning_trace == "Step 1: Check files.\nStep 2: Write chapter."
    assert isinstance(msg.timeline_events, list)
    assert msg.timeline_events[0]["kind"] == "read"

    item = DraftMessageItem.model_validate(msg)
    assert item.reasoning_trace == "Step 1: Check files.\nStep 2: Write chapter."
    assert item.timeline_events is not None
    assert item.timeline_events[0]["title"] == "Analyzed main.tex #L1-10"

    # Legacy message with None fields
    legacy = DraftMessageModel(
        id=uuid4(),
        user_id=uuid4(),
        draft_id=uuid4(),
        role="user",
        content="Hello",
        reasoning_trace=None,
        timeline_events=None,
        created_at=datetime.now(UTC),
    )
    item_legacy = DraftMessageItem.model_validate(legacy)
    assert item_legacy.reasoning_trace is None
    assert item_legacy.timeline_events is None


@pytest.mark.asyncio
async def test_latex_coauthor_agent_persistent_workspace_and_timeline_events(tmp_path: Path):
    """Verify run_stream operates inside persistent workspace_dir without deleting it on exit,

    executes read_file -> grep_search -> run_sandbox_command -> write_file in sequence,
    preserves created chapters/ch1.tex, and emits structured timeline_item, reasoning_done,
    workspace_sync, and done events with accurate metadata.
    """
    persistent_dir = tmp_path / "persistent_workspace"
    persistent_dir.mkdir(parents=True, exist_ok=True)
    (persistent_dir / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nHello World\n\\end{document}\n",
        encoding="utf-8",
    )
    (persistent_dir / "references.bib").write_text("", encoding="utf-8")

    # Setup 4 tool turns + 1 final answer turn
    step_chunks = [
        # Turn 1: reasoning -> read_file
        [
            MockStreamChunk(
                "response.reasoning_summary_text.delta",
                delta="Let's read the main file.",
            ),
            *_make_tool_call_chunks(
                "call_1",
                "read_file",
                {"path": "main.tex", "start_line": 1, "end_line": 3},
            ),
        ],
        # Turn 2: reasoning -> grep_search
        [
            MockStreamChunk(
                "response.reasoning_summary_text.delta",
                delta="Search for documentclass.",
            ),
            *_make_tool_call_chunks(
                "call_2",
                "grep_search",
                {"query": "documentclass", "path": "main.tex"},
            ),
        ],
        # Turn 3: reasoning -> run_sandbox_command
        [
            MockStreamChunk(
                "response.reasoning_summary_text.delta",
                delta="Run shell check.",
            ),
            *_make_tool_call_chunks(
                "call_3",
                "run_sandbox_command",
                {"command": "echo 'sandbox ok'", "description": "Verify environment"},
            ),
        ],
        # Turn 4: write_file
        _make_tool_call_chunks(
            "call_4",
            "write_file",
            {"path": "chapters/ch1.tex", "content": "\\section{Intro}\nChapter 1 text.\n"},
        ),
        # Turn 5: final answer
        [
            MockStreamChunk(
                "response.output_text.delta",
                delta="I have read main.tex, verified environment, and created chapters/ch1.tex.",
            ),
            MockStreamChunk(
                "response.done",
                response={"id": "resp_final"},
            ),
        ],
    ]

    mock_client = MockLLMResponsesClient(step_chunks)
    mock_tracing = MagicMock(spec=AITracingService)
    mock_span_ctx = MagicMock()
    mock_span_obj = MagicMock()
    mock_span_ctx.__enter__.return_value = mock_span_obj
    mock_span_ctx.__exit__.return_value = False
    mock_tracing.span.return_value = mock_span_ctx
    mock_tracing.tool.return_value = mock_span_ctx

    agent = LatexCoauthorAgent(
        openai_client=mock_client,
        ai_tracing=mock_tracing,
    )

    events: list[dict[str, Any]] = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Please create chapter 1",
        main_tex=(persistent_dir / "main.tex").read_text(encoding="utf-8"),
        bib_content="",
        workspace_dir=persistent_dir,
    ):
        events.append(ev)

    # 1. Verify persistent directory NOT deleted and chapters/ch1.tex exists
    assert persistent_dir.exists(), "Persistent workspace directory must not be deleted on exit"
    ch1_file = persistent_dir / "chapters" / "ch1.tex"
    assert ch1_file.exists(), "chapters/ch1.tex must be preserved in persistent workspace"
    assert "Chapter 1 text" in ch1_file.read_text(encoding="utf-8")

    # 2. Verify reasoning_done events emitted
    reasoning_done_events = [
        e for e in events if (e.get("type") or e.get("event")) == "reasoning_done"
    ]
    assert len(reasoning_done_events) >= 1
    for r_ev in reasoning_done_events:
        assert "duration_seconds" in r_ev["data"]
        assert isinstance(r_ev["data"]["duration_seconds"], (int, float))

    # 3. Verify timeline_item events emitted
    timeline_items = [e for e in events if (e.get("type") or e.get("event")) == "timeline_item"]
    assert len(timeline_items) >= 8  # 4 tools * (running + done)

    # Check read_file timeline items
    read_items = [e["data"] for e in timeline_items if e["data"].get("kind") == "read"]
    assert len(read_items) >= 2  # running and done
    running_read = read_items[0]
    done_read = read_items[-1]
    assert running_read["status"] == "running"
    assert done_read["status"] == "done"
    assert running_read["id"] == done_read["id"]
    assert done_read["group"] == "explore"
    assert done_read["file_path"] == "main.tex"
    assert done_read["start_line"] == 1
    assert done_read["end_line"] == 3
    assert (
        "#L1-3" in done_read["title"]
        or "#L1-L3" in done_read["title"]
        or "main.tex" in done_read["title"]
    )
    assert isinstance(done_read.get("duration_ms"), int)

    # Check grep_search timeline items
    grep_items = [e["data"] for e in timeline_items if e["data"].get("kind") == "search"]
    assert len(grep_items) >= 2
    done_grep = grep_items[-1]
    assert done_grep["group"] == "explore"
    assert done_grep["status"] == "done"

    # Check command timeline items
    cmd_items = [e["data"] for e in timeline_items if e["data"].get("kind") == "command"]
    assert len(cmd_items) >= 2
    done_cmd = cmd_items[-1]
    assert done_cmd["group"] == "execute"
    assert done_cmd["status"] == "done"
    assert done_cmd["command"] == "echo 'sandbox ok'"
    assert "sandbox ok" in done_cmd.get("output", "")
    assert done_cmd.get("exit_code") == 0

    # Check write_file timeline items
    write_items = [e["data"] for e in timeline_items if e["data"].get("kind") in ("create", "edit")]
    assert len(write_items) >= 2
    done_write = write_items[-1]
    assert done_write["group"] == "execute"
    assert done_write["status"] == "done"
    assert "chapters/ch1.tex" in done_write.get("file_path", "")

    # 4. Verify workspace_sync emitted
    sync_events = [e for e in events if (e.get("type") or e.get("event")) == "workspace_sync"]
    assert len(sync_events) >= 1
    # One of the sync events should report chapters/ch1.tex as created
    created_any = any(
        "chapters/ch1.tex" in ev["data"].get("created_files", []) for ev in sync_events
    )
    assert created_any, "workspace_sync must report created chapters/ch1.tex"

    # 5. Verify tracing called with scrubbed metadata
    assert mock_tracing.tool.called or mock_tracing.span.called
    span_calls = list(mock_tracing.span.call_args_list) + list(mock_tracing.tool.call_args_list)
    span_names = [
        call.kwargs.get("name") or (call.args[0] if call.args else "") for call in span_calls
    ]
    assert any("read_file" in name for name in span_names)
    assert any("run_sandbox_command" in name for name in span_names)

    # 6. Verify done event contains timeline_events and worked_seconds
    done_events = [e for e in events if (e.get("type") or e.get("event")) == "done"]
    assert len(done_events) == 1
    done_data = done_events[0]["data"]
    assert "timeline_events" in done_data
    assert isinstance(done_data["timeline_events"], list)
    assert len(done_data["timeline_events"]) == 4  # 4 finalized tools
    assert "worked_seconds" in done_data
    assert isinstance(done_data["worked_seconds"], (int, float))
    assert "reasoning_trace" in done_data
    assert "read the main file" in done_data["reasoning_trace"]


@pytest.mark.asyncio
async def test_draft_service_stream_chat_assist_timeline_db_roundtrip(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
):
    """Verify DraftService.stream_chat_assist hydrates persistent workspace, streams timeline_item,

    and saves reasoning_trace & timeline_events on DraftMessageModel, accessible via list_thread_messages.
    """
    # 1. Create a draft
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Draft for Timeline Test"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    # 2. Create a writing thread
    res_th = await async_client.post(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
        json={"title": "Timeline Thread"},
    )
    assert res_th.status_code == 201
    thread_id = res_th.json()["data"]["id"]

    mock_timeline = [
        {
            "id": "tl_1",
            "seq": 1,
            "group": "explore",
            "kind": "read",
            "status": "done",
            "title": "Analyzed main.tex #L1-5",
            "file_path": "main.tex",
            "start_line": 1,
            "end_line": 5,
            "duration_ms": 25,
        },
        {
            "id": "tl_2",
            "seq": 2,
            "group": "execute",
            "kind": "create",
            "status": "done",
            "title": "Created chapters/intro.tex",
            "file_path": "chapters/intro.tex",
            "duration_ms": 40,
        },
    ]

    mock_events = [
        {
            "event": "reasoning_done",
            "type": "reasoning_done",
            "data": {"duration_seconds": 1.25, "step_index": 0},
        },
        {
            "event": "timeline_item",
            "type": "timeline_item",
            "data": {**mock_timeline[0], "status": "running"},
        },
        {
            "event": "timeline_item",
            "type": "timeline_item",
            "data": mock_timeline[0],
        },
        {
            "event": "workspace_sync",
            "type": "workspace_sync",
            "data": {
                "created_files": ["chapters/intro.tex"],
                "updated_files": [],
                "deleted_files": [],
            },
        },
        {
            "event": "delta",
            "type": "delta",
            "data": {"text": "I created intro.tex."},
        },
        {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": "I created intro.tex successfully.",
                "reasoning_trace": "Phân tích yêu cầu và viết intro.",
                "thought_duration_seconds": 1.25,
                "worked_seconds": 2.50,
                "timeline_events": mock_timeline,
                "main_tex": "\\section{Intro}",
                "bib_content": "",
            },
        },
    ]

    async def _mock_run_stream(*args, **kwargs):
        # Verify workspace_dir is passed into agent!
        assert "workspace_dir" in kwargs
        assert kwargs["workspace_dir"] is not None
        for ev in mock_events:
            yield ev

    from unittest.mock import patch

    with patch.object(LatexCoauthorAgent, "run_stream", side_effect=_mock_run_stream):
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={"prompt": "Add intro chapter", "thread_id": thread_id},
        ) as stream_resp:
            assert stream_resp.status_code == 200
            raw_text = ""
            async for chunk in stream_resp.aiter_text():
                raw_text += chunk

    parsed = _parse_sse(raw_text)
    event_names = [e[0] for e in parsed]
    assert "timeline_item" in event_names
    assert "workspace_sync" in event_names
    assert "reasoning_done" in event_names
    assert "done" in event_names

    # 3. Retrieve messages via GET /drafts/{id}/threads/{thread_id}/messages
    res_msgs = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{thread_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs.status_code == 200
    msgs = res_msgs.json()["data"]
    assert len(msgs) == 2
    user_msg = msgs[0]
    asst_msg = msgs[1]

    assert user_msg["role"] == "user"
    assert asst_msg["role"] == "assistant"
    assert asst_msg["reasoning_trace"] == "Phân tích yêu cầu và viết intro."
    assert asst_msg["timeline_events"] is not None
    assert len(asst_msg["timeline_events"]) == 2
    assert asst_msg["timeline_events"][0]["title"] == "Analyzed main.tex #L1-5"
    assert asst_msg["timeline_events"][1]["title"] == "Created chapters/intro.tex"


@pytest.mark.asyncio
async def test_latex_coauthor_agent_preserves_modified_assets_in_persistent_workspace(
    tmp_path: Path,
):
    """Verify that existing on-disk asset files in a persistent workspace are NOT overwritten by DB assets."""
    persistent_dir = tmp_path / "persistent_ws_assets"
    persistent_dir.mkdir(parents=True, exist_ok=True)
    (persistent_dir / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nHi\n\\end{document}\n",
        encoding="utf-8",
    )
    (persistent_dir / "references.bib").write_text("", encoding="utf-8")

    asset_dir = persistent_dir / "figures"
    asset_dir.mkdir(parents=True, exist_ok=True)
    asset_file = asset_dir / "plot.dat"
    asset_file.write_text("modified on disk by user", encoding="utf-8")

    db_assets = [
        {
            "name": "figures/plot.dat",
            "content": "old db content that should not overwrite disk",
        }
    ]

    mock_client = MockLLMResponsesClient(
        [
            [
                MockStreamChunk(
                    "response.output_text.delta",
                    delta="No changes needed.",
                ),
                MockStreamChunk(
                    "response.done",
                    response={"id": "resp_done"},
                ),
            ]
        ]
    )

    agent = LatexCoauthorAgent(openai_client=mock_client)
    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Check assets",
        main_tex=(persistent_dir / "main.tex").read_text(encoding="utf-8"),
        bib_content="",
        assets=db_assets,
        workspace_dir=persistent_dir,
    ):
        events.append(ev)

    assert asset_file.read_text(encoding="utf-8") == "modified on disk by user", (
        "On-disk asset in persistent workspace must not be overwritten by DB asset snapshot"
    )


@pytest.mark.asyncio
async def test_draft_service_stream_chat_assist_syncs_current_content_to_existing_disk_workspace(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
):
    """Verify DraftService.stream_chat_assist refreshes on-disk main.tex and references.bib when client sends current_content."""
    from unittest.mock import patch

    from api.services.writing_workspace_manager import WritingWorkspaceManager

    # 1. Create draft with initial content
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Test Sync Root", "content": "\\section{Old Initial Content}"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    # Pre-hydrate workspace so main.tex exists with old content
    ws_manager = WritingWorkspaceManager()
    ws_dir = ws_manager.get_workspace_dir(draft_id)
    ws_dir.mkdir(parents=True, exist_ok=True)
    (ws_dir / "main.tex").write_text("\\section{Old Initial Content}", encoding="utf-8")
    (ws_dir / "references.bib").write_text("", encoding="utf-8")

    captured_disk_content: dict[str, str] = {}

    async def _mock_run_stream(*args, **kwargs):
        ws_path = kwargs.get("workspace_dir")
        if ws_path:
            captured_disk_content["main_tex"] = (Path(ws_path) / "main.tex").read_text(
                encoding="utf-8"
            )
            captured_disk_content["bib_content"] = (Path(ws_path) / "references.bib").read_text(
                encoding="utf-8"
            )
        yield {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": "Done.",
                "main_tex": (
                    (Path(ws_path) / "main.tex").read_text(encoding="utf-8") if ws_path else ""
                ),
                "bib_content": (
                    (Path(ws_path) / "references.bib").read_text(encoding="utf-8")
                    if ws_path
                    else ""
                ),
            },
        }

    with patch.object(LatexCoauthorAgent, "run_stream", side_effect=_mock_run_stream):
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={
                "prompt": "Improve intro",
                "current_content": "\\section{Client Edited Editor Text}",
                "current_bib_content": "@article{ref2026, title={Updated Bib}}",
            },
        ) as stream_resp:
            assert stream_resp.status_code == 200
            async for _ in stream_resp.aiter_text():
                pass

    # Verify that before the agent ran, disk main.tex and references.bib were synced from current_content/current_bib_content
    assert captured_disk_content.get("main_tex") == "\\section{Client Edited Editor Text}", (
        "Existing on-disk main.tex must be updated from client current_content before agent executes"
    )
    assert "@article{ref2026" in captured_disk_content.get("bib_content", ""), (
        "Existing on-disk references.bib must be updated from client current_bib_content before agent executes"
    )


@pytest.mark.asyncio
async def test_subpath_or_domain_tex_does_not_emit_root_content_update(tmp_path: Path) -> None:
    """Modifying chapters/main.tex or domain.tex must NOT trigger root content_update for main.tex."""
    persistent_dir = tmp_path / "workspace_test_subpath_content_update"
    persistent_dir.mkdir(parents=True, exist_ok=True)
    (persistent_dir / "main.tex").write_text("\\documentclass{article}", encoding="utf-8")
    (persistent_dir / "references.bib").write_text("", encoding="utf-8")

    step1_chunks = [
        MockStreamChunk(
            "response.output_item.added",
            item={
                "type": "function_call",
                "name": "write_file",
                "arguments": json.dumps({"path": "chapters/main.tex", "content": "% chapter main"}),
                "call_id": "call_1",
            },
        ),
        MockStreamChunk(
            "response.output_item.done",
            item={
                "type": "function_call",
                "name": "write_file",
                "arguments": json.dumps({"path": "chapters/main.tex", "content": "% chapter main"}),
                "call_id": "call_1",
            },
        ),
        MockStreamChunk("response.completed"),
    ]
    step2_chunks = [
        MockStreamChunk(
            "response.output_item.added",
            item={
                "type": "function_call",
                "name": "write_file",
                "arguments": json.dumps({"path": "domain.tex", "content": "% domain tex"}),
                "call_id": "call_2",
            },
        ),
        MockStreamChunk(
            "response.output_item.done",
            item={
                "type": "function_call",
                "name": "write_file",
                "arguments": json.dumps({"path": "domain.tex", "content": "% domain tex"}),
                "call_id": "call_2",
            },
        ),
        MockStreamChunk("response.completed"),
    ]
    step3_chunks = [
        MockStreamChunk(
            "response.output_item.added",
            item={"type": "message", "content": "Done creating files."},
        ),
        MockStreamChunk(
            "response.output_item.done",
            item={"type": "message", "content": "Done creating files."},
        ),
        MockStreamChunk("response.completed"),
    ]

    mock_client = MockLLMResponsesClient([step1_chunks, step2_chunks, step3_chunks])
    mock_tracing = MagicMock(spec=AITracingService)
    mock_span_ctx = MagicMock()
    mock_span_ctx.__enter__.return_value = MagicMock()
    mock_span_ctx.__exit__.return_value = False
    mock_tracing.span.return_value = mock_span_ctx

    agent = LatexCoauthorAgent(
        openai_client=mock_client,
        ai_tracing=mock_tracing,
    )

    events: list[dict[str, Any]] = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Create chapters/main.tex and domain.tex",
        main_tex=(persistent_dir / "main.tex").read_text(encoding="utf-8"),
        bib_content="",
        workspace_dir=persistent_dir,
    ):
        events.append(ev)

    content_updates = [e for e in events if (e.get("type") or e.get("event")) == "content_update"]
    assert len(content_updates) == 0, (
        f"Expected zero root content_update events for chapters/main.tex and domain.tex, got: {content_updates}"
    )

    assert (persistent_dir / "chapters" / "main.tex").exists()
    assert (persistent_dir / "domain.tex").exists()
