"""Integration tests for Writing & Graph Multi-Thread Chat APIs and Persistence.

Covers:
1. Creating distinct Writing threads under 1 draft via POST /api/v1/drafts/{id}/threads,
   listing them via GET /api/v1/drafts/{id}/threads, and verifying isolated message retrieval
   via GET /api/v1/drafts/{id}/threads/{thread_id}/messages.
2. Calling POST /api/v1/drafts/{id}/chat:stream without thread_id auto-creates a
   workspace_type="writing" thread, emits event: thread, and persists user + assistant messages.
3. Creating/listing Graph threads via POST /api/v1/library/graph/threads and
   GET /api/v1/library/graph/threads?folder_id=... with strict ownership checks.
4. Streaming via POST /api/v1/library/graph/chat:stream persists user + assistant +
   spotlight_data + arxiv_candidates to graph_messages, retrievable via
   GET /api/v1/library/graph/threads/{thread_id}/messages.
"""

from __future__ import annotations

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


def _extract_sse_events(raw_sse: str) -> list[tuple[str, dict]]:
    """Parse raw SSE payload into list of (event_name, data_dict)."""
    events: list[tuple[str, dict]] = []
    blocks = raw_sse.strip().split("\n\n")
    for block in blocks:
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


@pytest.mark.asyncio
async def test_writing_threads_crud_and_message_isolation(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Test 1: Creating 2 distinct Writing threads under 1 draft, listing them, and verifying message isolation."""
    # 1. Create a draft
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Paper on Multi-Agent Reasoning"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    # 2. Create 2 distinct Writing threads under the draft
    res_th1 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
        json={"title": "Outline Draft"},
    )
    assert res_th1.status_code == 201
    th1_data = res_th1.json()["data"]
    th1_id = th1_data["id"]
    assert th1_data["title"] == "Outline Draft"
    assert th1_data["workspace_type"] == "writing"
    assert th1_data["draft_id"] == draft_id

    res_th2 = await async_client.post(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
        json={"title": "Fix BibTeX"},
    )
    assert res_th2.status_code == 201
    th2_data = res_th2.json()["data"]
    th2_id = th2_data["id"]
    assert th2_data["title"] == "Fix BibTeX"
    assert th2_data["workspace_type"] == "writing"
    assert th2_data["draft_id"] == draft_id

    # 3. List threads under the draft
    res_list = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
    )
    assert res_list.status_code == 200
    threads = res_list.json()["data"]
    thread_ids = [t["id"] for t in threads]
    assert th1_id in thread_ids
    assert th2_id in thread_ids

    # 4. Stream chat turns into Thread 1
    mock_events = [
        {"event": "thinking", "data": {"message": "Drafting outline..."}},
        {
            "event": "done",
            "data": {
                "final_answer": "Outline generated successfully.",
                "main_tex": "\\section{Introduction}\nContent",
                "bib_content": "",
            },
        },
    ]

    async def _mock_run(*args, **kwargs):
        for ev in mock_events:
            yield ev

    with patch("api.agents.latex_agent.LatexCoauthorAgent.run", side_effect=_mock_run):
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={
                "prompt": "Create an outline for section 1",
                "thread_id": th1_id,
            },
        ) as stream_resp:
            assert stream_resp.status_code == 200
            raw_text = ""
            async for chunk in stream_resp.aiter_text():
                raw_text += chunk

        parsed_events = _extract_sse_events(raw_text)
        thread_event = next((ev for ev in parsed_events if ev[0] == "thread"), None)
        assert thread_event is not None
        assert thread_event[1]["thread_id"] == th1_id

    # 5. Verify isolated message retrieval
    # Thread 1 must have user + assistant messages
    res_msgs1 = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{th1_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs1.status_code == 200
    msgs1 = res_msgs1.json()["data"]
    assert len(msgs1) == 2
    assert msgs1[0]["role"] == "user"
    assert msgs1[0]["content"] == "Create an outline for section 1"
    assert msgs1[0]["thread_id"] == th1_id
    assert msgs1[1]["role"] == "assistant"
    assert "Outline generated" in msgs1[1]["content"]
    assert msgs1[1]["thread_id"] == th1_id

    # Thread 2 must have ZERO messages (complete isolation)
    res_msgs2 = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{th2_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs2.status_code == 200
    msgs2 = res_msgs2.json()["data"]
    assert len(msgs2) == 0

    # 6. Verify cross-user tenant isolation
    res_user_b = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"user_b_{uuid4().hex[:8]}@vnu.edu.vn",
            "password": "Password123!",
            "full_name": "TS. User B",
        },
    )
    b_data = res_user_b.json().get("data", res_user_b.json())
    token_b = b_data.get("access_token") or b_data.get("tokens", {}).get("access_token", "")
    auth_b = {"Authorization": f"Bearer {token_b}"}

    # User B cannot access User A's threads or messages
    res_b_list = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_b,
    )
    assert res_b_list.status_code == 404

    res_b_msgs = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{th1_id}/messages",
        headers=auth_b,
    )
    assert res_b_msgs.status_code == 404


@pytest.mark.asyncio
async def test_writing_chat_stream_auto_creates_thread(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Test 2: Calling POST /api/v1/drafts/{id}/chat:stream without thread_id auto-creates thread."""
    # 1. Create a draft
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Draft Without Prior Thread"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    mock_events = [
        {"event": "thinking", "data": {"message": "Drafting..."}},
        {
            "event": "done",
            "data": {
                "final_answer": "Complete draft text.",
                "main_tex": "\\section{Intro}",
                "bib_content": "",
            },
        },
    ]

    async def _mock_run(*args, **kwargs):
        for ev in mock_events:
            yield ev

    # 2. Call stream chat without thread_id
    with patch("api.agents.latex_agent.LatexCoauthorAgent.run", side_effect=_mock_run):
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={"prompt": "Write introductory section on deep learning"},
        ) as stream_resp:
            assert stream_resp.status_code == 200
            raw_text = ""
            async for chunk in stream_resp.aiter_text():
                raw_text += chunk

    parsed_events = _extract_sse_events(raw_text)
    thread_event = next((ev for ev in parsed_events if ev[0] == "thread"), None)
    assert thread_event is not None
    auto_thread_id = thread_event[1]["thread_id"]
    assert auto_thread_id is not None
    assert thread_event[1]["workspace_type"] == "writing"

    # 3. Verify the thread exists in GET /drafts/{id}/threads
    res_list = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads",
        headers=auth_headers,
    )
    assert res_list.status_code == 200
    threads = res_list.json()["data"]
    assert any(t["id"] == auto_thread_id for t in threads)

    # 4. Verify messages are persisted under auto_thread_id
    res_msgs = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{auto_thread_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs.status_code == 200
    msgs = res_msgs.json()["data"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert "deep learning" in msgs[0]["content"]
    assert msgs[1]["role"] == "assistant"


@pytest.mark.asyncio
async def test_graph_threads_crud_and_folder_filtering(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Test 3: Creating and listing Graph threads with optional folder_id and ownership checks."""
    # 1. Create a folder
    res_folder = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Graph Neural Networks"},
    )
    assert res_folder.status_code == 201
    folder_id = res_folder.json()["data"]["id"]

    # 2. Create a graph thread linked to folder
    res_th1 = await async_client.post(
        "/api/v1/library/graph/threads",
        headers=auth_headers,
        json={
            "title": "GNN Architectures Inquiry",
            "folder_id": folder_id,
        },
    )
    assert res_th1.status_code == 201
    th1_data = res_th1.json()["data"]
    th1_id = th1_data["id"]
    assert th1_data["workspace_type"] == "graph"
    assert th1_data["folder_id"] == folder_id

    # 3. Create a global graph thread without folder
    res_th2 = await async_client.post(
        "/api/v1/library/graph/threads",
        headers=auth_headers,
        json={
            "title": "Seminal Papers Across Entire Library",
            "folder_id": None,
        },
    )
    assert res_th2.status_code == 201
    th2_data = res_th2.json()["data"]
    th2_id = th2_data["id"]
    assert th2_data["workspace_type"] == "graph"
    assert th2_data["folder_id"] is None

    # 4. List all graph threads
    res_all = await async_client.get(
        "/api/v1/library/graph/threads",
        headers=auth_headers,
    )
    assert res_all.status_code == 200
    all_ids = [t["id"] for t in res_all.json()["data"]]
    assert th1_id in all_ids
    assert th2_id in all_ids

    # 5. List graph threads filtered by folder_id
    res_folder_threads = await async_client.get(
        f"/api/v1/library/graph/threads?folder_id={folder_id}",
        headers=auth_headers,
    )
    assert res_folder_threads.status_code == 200
    folder_thread_ids = [t["id"] for t in res_folder_threads.json()["data"]]
    assert th1_id in folder_thread_ids
    assert th2_id not in folder_thread_ids

    # 6. Verify cross-user ownership: random/unowned folder returns 404
    fake_folder_id = str(uuid4())
    res_unowned = await async_client.get(
        f"/api/v1/library/graph/threads?folder_id={fake_folder_id}",
        headers=auth_headers,
    )
    assert res_unowned.status_code == 404


@pytest.mark.asyncio
async def test_graph_chat_stream_persistence_and_metadata(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Test 4: Streaming POST /api/v1/library/graph/chat:stream persists user + assistant + metadata to graph_messages."""
    # 1. Create a folder
    res_folder = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Transformer Papers"},
    )
    assert res_folder.status_code == 201
    folder_id = res_folder.json()["data"]["id"]

    mock_agent_events = [
        {
            "event": "reasoning",
            "data": {"content": "Analyzing citations in Transformer papers..."},
        },
        {
            "event": "tool_call",
            "data": {
                "name": "spotlight_canvas_subgraph",
                "arguments": {"node_ids": ["paper_vaswani"], "edge_ids": ["edge_cite_1"]},
            },
        },
        {
            "event": "graph_spotlight",
            "data": {
                "node_ids": ["paper_vaswani"],
                "edge_ids": ["edge_cite_1"],
                "path_order": ["paper_vaswani"],
            },
        },
        {
            "event": "observation",
            "data": {
                "name": "search_academic_web_arxiv",
                "result": {
                    "status": "success",
                    "count": 1,
                    "papers": [
                        {
                            "arxiv_id": "1706.03762",
                            "title": "Attention Is All You Need",
                            "authors": ["Ashish Vaswani"],
                        }
                    ],
                },
            },
        },
        {"event": "delta", "data": {"content": "Attention is the key breakthrough."}},
        {
            "event": "done",
            "data": {
                "answer": "Attention is the key breakthrough.",
                "status": "completed",
            },
        },
    ]

    async def _mock_stream_chat(*args, **kwargs):
        for ev in mock_agent_events:
            yield ev

    # 2. Call POST /api/v1/library/graph/chat:stream without thread_id
    with patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_mock_stream_chat):
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={
                "message": "Explain the significance of self-attention in transformers",
                "folder_id": folder_id,
            },
        ) as stream_resp:
            assert stream_resp.status_code == 200
            raw_text = ""
            async for chunk in stream_resp.aiter_text():
                raw_text += chunk

    parsed = _extract_sse_events(raw_text)
    thread_event = next((ev for ev in parsed if ev[0] == "thread"), None)
    assert thread_event is not None
    graph_thread_id = thread_event[1]["thread_id"]
    assert graph_thread_id is not None
    assert thread_event[1]["workspace_type"] == "graph"

    # 3. Retrieve persisted messages via GET /api/v1/library/graph/threads/{thread_id}/messages
    res_msgs = await async_client.get(
        f"/api/v1/library/graph/threads/{graph_thread_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs.status_code == 200
    msgs = res_msgs.json()["data"]
    assert len(msgs) == 2

    # User message check
    user_msg = msgs[0]
    assert user_msg["role"] == "user"
    assert "significance of self-attention" in user_msg["content"]
    assert user_msg["thread_id"] == graph_thread_id

    # Assistant message check
    assistant_msg = msgs[1]
    assert assistant_msg["role"] == "assistant"
    assert "Attention is the key breakthrough" in assistant_msg["content"]
    assert assistant_msg["thread_id"] == graph_thread_id
    assert "Analyzing citations" in (assistant_msg["reasoning_trace"] or "")

    # Tool calls, spotlight data, and arxiv candidates metadata
    assert assistant_msg["spotlight_data"] is not None
    assert "paper_vaswani" in str(assistant_msg["spotlight_data"])
    assert assistant_msg["arxiv_candidates"] is not None
    assert isinstance(assistant_msg["arxiv_candidates"], list)
    assert len(assistant_msg["arxiv_candidates"]) == 1
    assert assistant_msg["arxiv_candidates"][0]["arxiv_id"] == "1706.03762"

    # 4. Post follow-up turn passing explicit thread_id but omitting folder_id
    follow_up_events = [
        {"event": "delta", "data": {"content": "Multi-head attention allows joint attending."}},
        {"event": "done", "data": {"answer": "Multi-head attention allows joint attending."}},
    ]
    captured_followup_folder_id = None

    async def _mock_followup(*args, **kwargs):
        nonlocal captured_followup_folder_id
        captured_followup_folder_id = kwargs.get("folder_id")
        for ev in follow_up_events:
            yield ev

    with patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_mock_followup):
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={
                "message": "What about multi-head attention?",
                "thread_id": graph_thread_id,
                "folder_id": None,
            },
        ) as follow_resp:
            assert follow_resp.status_code == 200
            follow_raw = ""
            async for chunk in follow_resp.aiter_text():
                follow_raw += chunk

    # Assert agent.stream_chat inherited the thread's original folder_id
    assert str(captured_followup_folder_id) == str(folder_id)

    # 5. Check thread messages count is now 4 and folder_id was preserved on messages
    res_msgs2 = await async_client.get(
        f"/api/v1/library/graph/threads/{graph_thread_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs2.status_code == 200
    msgs2 = res_msgs2.json()["data"]
    assert len(msgs2) == 4
    assert msgs2[2]["role"] == "user"
    assert msgs2[2]["content"] == "What about multi-head attention?"
    assert str(msgs2[2]["folder_id"]) == str(folder_id)
    assert msgs2[3]["role"] == "assistant"
    assert str(msgs2[3]["folder_id"]) == str(folder_id)
