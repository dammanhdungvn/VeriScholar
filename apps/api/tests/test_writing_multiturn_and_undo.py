"""Tests for Multi-Turn Writing History Replay, Standby create_new_thread, and Multi-File AI Undo/Redo.

Verifies:
1. DraftChatStreamRequest forbids extra fields while accepting create_new_thread, active_skill, mentions.
2. POST /chat:stream with create_new_thread: true always creates a new thread even when active thread exists.
3. Multi-turn conversation_history replay to LatexCoauthorAgent across turns on the same thread,
   and memory isolation across distinct threads (bounded to last 12 turns).
4. Subfile delta tracking in previous_snapshot["undo"]["files"] for created/modified/deleted files.
5. Two-way Undo / Redo symmetrically restores/deletes subfiles alongside root main.tex/references.bib.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from api.agents.latex_coauthor_agent import LatexCoauthorAgent
from api.schemas.draft import DraftChatStreamRequest
from api.services.writing_workspace_manager import WritingWorkspaceManager
from httpx import AsyncClient
from pydantic import ValidationError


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


def test_draft_chat_stream_request_schema_validation():
    """Verify DraftChatStreamRequest accepts new fields and rejects unknown fields."""
    req = DraftChatStreamRequest(
        prompt="Write discussion",
        create_new_thread=True,
        active_skill="academic_typography",
        mentions=["chapters/discussion.tex", "figures/"],
    )
    assert req.create_new_thread is True
    assert req.active_skill == "academic_typography"
    assert req.mentions == ["chapters/discussion.tex", "figures/"]

    # Default values
    default_req = DraftChatStreamRequest(prompt="Hello")
    assert default_req.create_new_thread is False
    assert default_req.active_skill is None
    assert default_req.mentions == []

    # Extra fields forbidden
    with pytest.raises(ValidationError):
        DraftChatStreamRequest(prompt="Hello", unknown_extra_arg="rejected")


@pytest.mark.asyncio
async def test_create_new_thread_flag_creates_distinct_session(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """Calling chat:stream with create_new_thread: true always creates a new session."""
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Multi Thread Manuscript"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    async def mock_run_stream(self, *args, **kwargs):
        yield {
            "event": "done",
            "type": "done",
            "data": {"final_answer": "Finished turn.", "success": True},
        }

    monkeypatch.setattr(LatexCoauthorAgent, "run_stream", mock_run_stream, raising=False)

    # 1. First call without thread_id or create_new_thread: creates Thread A
    resp1 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "Turn 1 in thread A", "create_new_thread": False},
    )
    assert resp1.status_code == 200
    events1 = _parse_sse(resp1.text)
    thread_event1 = next(e for e in events1 if e[0] == "thread")
    thread_a_id = thread_event1[1]["thread_id"]

    # 2. Second call without thread_id, create_new_thread=False: reuses Thread A
    resp2 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "Turn 2 in thread A", "create_new_thread": False},
    )
    assert resp2.status_code == 200
    events2 = _parse_sse(resp2.text)
    thread_event2 = next(e for e in events2 if e[0] == "thread")
    assert thread_event2[1]["thread_id"] == thread_a_id

    # 3. Third call with create_new_thread=True: MUST create a fresh Thread B
    resp3 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "Turn 1 in thread B", "create_new_thread": True},
    )
    assert resp3.status_code == 200
    events3 = _parse_sse(resp3.text)
    thread_event3 = next(e for e in events3 if e[0] == "thread")
    thread_b_id = thread_event3[1]["thread_id"]
    assert thread_b_id != thread_a_id

    # Verify both sessions exist in DB
    res_sessions = await async_client.get(
        f"/api/v1/sessions?workspace_type=writing&draft_id={draft_id}",
        headers=auth_headers,
    )
    assert res_sessions.status_code == 200
    session_ids = {s["id"] for s in res_sessions.json()["data"]}
    assert thread_a_id in session_ids
    assert thread_b_id in session_ids


@pytest.mark.asyncio
async def test_multi_turn_history_injection_into_latex_coauthor_agent(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """Subsequent turns on the same thread forward previous user/assistant turns into conversation_history."""
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "History Manuscript", "content": "\\section{Intro}"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    captured_histories: list[list[dict[str, Any]] | None] = []

    async def mock_run_stream(self, *args, **kwargs):
        captured_histories.append(kwargs.get("conversation_history"))
        turn_num = len(captured_histories)
        yield {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": f"Answer turn {turn_num}",
                "success": True,
                "main_tex": f"\\section{{Intro Turn {turn_num}}}",
            },
        }

    monkeypatch.setattr(LatexCoauthorAgent, "run_stream", mock_run_stream, raising=False)

    # Turn 1: create initial thread
    resp1 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "First instruction"},
    )
    assert resp1.status_code == 200
    thread_id = next(e for e in _parse_sse(resp1.text) if e[0] == "thread")[1]["thread_id"]
    assert captured_histories[0] in (None, [])

    # Turn 2 on same thread: should receive Turn 1 (user & assistant)
    resp2 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "Second instruction", "thread_id": thread_id},
    )
    assert resp2.status_code == 200
    history_turn2 = captured_histories[1]
    assert history_turn2 is not None
    assert len(history_turn2) == 2
    assert history_turn2[0] == {"role": "user", "content": "First instruction"}
    assert history_turn2[1] == {"role": "assistant", "content": "Answer turn 1"}

    # Turn 3 on a new thread (create_new_thread=True): must have empty conversation_history (isolated)
    resp3 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "Instruction in thread 2", "create_new_thread": True},
    )
    assert resp3.status_code == 200
    history_turn3 = captured_histories[2]
    assert history_turn3 in (None, [])


@pytest.mark.asyncio
async def test_subfile_deltas_snapshot_and_symmetrical_undo_redo(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """Subfile modifications and creations are captured in previous_snapshot['undo']['files'],

    and calling POST /undo reverts them, while a second POST /undo (Redo) reapplies them.
    """
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Subfiles Undo Draft", "content": "\\input{chapters/intro}"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    ws_manager = WritingWorkspaceManager()
    ws_dir = ws_manager.get_workspace_dir(draft_id)
    ws_dir.mkdir(parents=True, exist_ok=True)
    intro_file = ws_dir / "chapters" / "intro.tex"
    intro_file.parent.mkdir(parents=True, exist_ok=True)
    intro_file.write_text("\\section{Original Intro}", encoding="utf-8")
    (ws_dir / "main.tex").write_text("\\input{chapters/intro}", encoding="utf-8")
    (ws_dir / "references.bib").write_text("", encoding="utf-8")

    new_sec_file = ws_dir / "chapters" / "new_sec.tex"

    async def mock_run_stream(self, *args, **kwargs):
        ws_path = kwargs.get("workspace_dir")
        assert ws_path is not None
        ws = Path(ws_path)
        # Agent modifies chapters/intro.tex and creates chapters/new_sec.tex
        (ws / "chapters" / "intro.tex").write_text("\\section{AI Modified Intro}", encoding="utf-8")
        (ws / "chapters" / "new_sec.tex").write_text(
            "\\section{Brand New Section}", encoding="utf-8"
        )
        yield {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": "Edited intro and created new_sec.",
                "success": True,
                "main_tex": "\\input{chapters/intro}\n\\input{chapters/new_sec}",
            },
        }

    monkeypatch.setattr(LatexCoauthorAgent, "run_stream", mock_run_stream, raising=False)

    # 1. Run agent stream turn
    resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "Update intro and add new section"},
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    done_data = next(e for e in events if e[0] == "done")[1]

    # Verify previous_snapshot captures subfiles delta!
    snapshot = done_data.get("previous_snapshot")
    assert snapshot is not None
    undo_info = snapshot.get("undo")
    assert undo_info is not None
    assert "files" in undo_info
    subfile_deltas = undo_info["files"]
    assert subfile_deltas.get("chapters/intro.tex") == "\\section{Original Intro}"
    assert subfile_deltas.get("chapters/new_sec.tex") is None  # newly created

    # Both files currently exist on disk in their modified state
    assert intro_file.read_text(encoding="utf-8") == "\\section{AI Modified Intro}"
    assert new_sec_file.exists()
    assert new_sec_file.read_text(encoding="utf-8") == "\\section{Brand New Section}"

    # 2. Call POST /undo -> reverts chapters/intro.tex and deletes chapters/new_sec.tex
    undo_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/undo",
        headers=auth_headers,
    )
    assert undo_resp.status_code == 200
    restored_draft = undo_resp.json()["data"]
    assert restored_draft["content"] == "\\input{chapters/intro}"

    # Verify disk files after Undo
    assert intro_file.read_text(encoding="utf-8") == "\\section{Original Intro}"
    assert not new_sec_file.exists(), "Newly created subfile must be deleted on Undo"

    # Redo snapshot is prepared
    redo_snapshot = restored_draft.get("previous_snapshot", {}).get("redo", {})
    assert (
        redo_snapshot.get("files", {}).get("chapters/intro.tex") == "\\section{AI Modified Intro}"
    )
    assert (
        redo_snapshot.get("files", {}).get("chapters/new_sec.tex") == "\\section{Brand New Section}"
    )

    # 3. Call POST /undo again -> executes Redo!
    redo_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/undo",
        headers=auth_headers,
    )
    assert redo_resp.status_code == 200
    redone_draft = redo_resp.json()["data"]
    assert redone_draft["content"] == "\\input{chapters/intro}\n\\input{chapters/new_sec}"

    # Verify disk files after Redo
    assert intro_file.read_text(encoding="utf-8") == "\\section{AI Modified Intro}"
    assert new_sec_file.exists(), "Subfile must be recreated on Redo"
    assert new_sec_file.read_text(encoding="utf-8") == "\\section{Brand New Section}"


@pytest.mark.asyncio
async def test_latex_coauthor_agent_bounds_history_to_12_turns(tmp_path: Path):
    """Verify LatexCoauthorAgent bounds conversation_history to last 12 sanitized user/assistant messages."""
    persistent_dir = tmp_path / "ws_bounds"
    persistent_dir.mkdir(parents=True, exist_ok=True)
    (persistent_dir / "main.tex").write_text("\\documentclass{article}", encoding="utf-8")
    (persistent_dir / "references.bib").write_text("", encoding="utf-8")

    # 16 messages history
    long_history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Message {i}"}
        for i in range(16)
    ]

    recorded_call_kwargs: list[dict[str, Any]] = []

    class MockResponsesClient:
        def __init__(self):
            self.responses = self

        def create(self, **kwargs):
            recorded_call_kwargs.append(kwargs)

            async def _gen():
                class Chunk:
                    def __init__(self):
                        self.type = "response.output_item.added"
                        self.item = {"type": "message", "content": "Acknowledged."}

                yield Chunk()

            return _gen()

    agent = LatexCoauthorAgent(openai_client=MockResponsesClient())
    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Turn 17 prompt",
        main_tex="\\documentclass{article}",
        bib_content="",
        workspace_dir=persistent_dir,
        conversation_history=long_history,
    ):
        events.append(ev)

    assert len(recorded_call_kwargs) >= 1
    first_call_input = recorded_call_kwargs[0]["input"]
    assert isinstance(first_call_input, list)
    # 1 developer prefix + 12 history messages + 1 current message = 14 messages
    assert len(first_call_input) == 14
    assert first_call_input[0]["role"] == "developer"
    assert first_call_input[1] == {"role": "user", "content": "Message 4"}  # 16 - 12 = index 4
    assert first_call_input[-2] == {"role": "assistant", "content": "Message 15"}
    assert first_call_input[-1]["role"] == "user"
    assert first_call_input[-1]["content"].startswith("Turn 17 prompt")


@pytest.mark.asyncio
async def test_latex_coauthor_agent_chat_completions_bounds_history_to_12_turns(tmp_path: Path):
    """Verify fallback chat completions loop bounds conversation_history to last 12 turns."""
    persistent_dir = tmp_path / "ws_chat_bounds"
    persistent_dir.mkdir(parents=True, exist_ok=True)
    (persistent_dir / "main.tex").write_text("\\documentclass{article}", encoding="utf-8")
    (persistent_dir / "references.bib").write_text("", encoding="utf-8")

    long_history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i}"} for i in range(16)
    ]

    recorded_call_kwargs: list[dict[str, Any]] = []

    class MockChatCompletions:
        def create(self, **kwargs):
            recorded_call_kwargs.append(kwargs)

            async def _gen():
                class Choice:
                    def __init__(self):
                        self.delta = type("Delta", (), {"content": "Understood."})()
                        self.message = type(
                            "Message", (), {"content": "Understood.", "tool_calls": []}
                        )()

                class Chunk:
                    def __init__(self):
                        self.choices = [Choice()]

                yield Chunk()

            return _gen()

    class MockChatClient:
        def __init__(self):
            self.chat = type("Chat", (), {"completions": MockChatCompletions()})()

    agent = LatexCoauthorAgent(openai_client=MockChatClient())
    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Final user question",
        main_tex="\\documentclass{article}",
        bib_content="",
        workspace_dir=persistent_dir,
        conversation_history=long_history,
    ):
        events.append(ev)

    assert len(recorded_call_kwargs) >= 1
    messages = recorded_call_kwargs[0]["messages"]
    # 1 system message + 12 history messages + 1 user prompt = 14 messages
    assert len(messages) == 14
    assert messages[0]["role"] == "system"
    assert messages[1] == {"role": "user", "content": "Turn 4"}
    assert messages[-2] == {"role": "assistant", "content": "Turn 15"}
    assert messages[-1] == {"role": "user", "content": "Final user question"}


@pytest.mark.asyncio
async def test_draft_service_hydrates_bounded_12_history_from_db(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """When a thread has > 12 previous turns in DB, DraftService hydrates only the last 12 in order."""
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "14 Turns Manuscript", "content": "\\section{Init}"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    captured_histories: list[list[dict[str, Any]] | None] = []

    async def mock_run_stream(self, *args, **kwargs):
        captured_histories.append(kwargs.get("conversation_history"))
        turn_num = len(captured_histories)
        yield {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": f"Answer {turn_num}",
                "success": True,
            },
        }

    monkeypatch.setattr(LatexCoauthorAgent, "run_stream", mock_run_stream, raising=False)

    # Execute 7 interactions -> 7 user msgs + 7 assistant msgs = 14 messages total
    thread_id = None
    for i in range(7):
        body: dict[str, Any] = {"prompt": f"User query {i + 1}"}
        if thread_id:
            body["thread_id"] = thread_id
        resp = await async_client.post(
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json=body,
        )
        assert resp.status_code == 200
        if not thread_id:
            thread_id = next(e for e in _parse_sse(resp.text) if e[0] == "thread")[1]["thread_id"]

    # Now make the 8th call: there are 14 messages in DB, so conversation_history must be bounded to 12
    await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"prompt": "User query 8", "thread_id": thread_id},
    )
    history_turn_8 = captured_histories[-1]
    assert history_turn_8 is not None
    assert len(history_turn_8) == 12
    # The oldest in the 12 bounded window must be user turn 2 (turns 1 user & 1 assistant were dropped)
    assert history_turn_8[0] == {"role": "user", "content": "User query 2"}
    assert history_turn_8[1] == {"role": "assistant", "content": "Answer 2"}
    assert history_turn_8[-2] == {"role": "user", "content": "User query 7"}
    assert history_turn_8[-1] == {"role": "assistant", "content": "Answer 7"}
