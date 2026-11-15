"""Red-Green TDD tests for:
1. /writing AI asset move/delete reconciliation & _load_draft_assets no-resurrection (Bug 2)
2. WritingWorkspaceManager.rename_entry FileExistsError -> HTTP 409 & storage_path move
3. Meaningful writing thread auto-titling (Bug 5)
4. DraftMessageModel thought_duration_seconds & worked_seconds persistence
5. GraphAgent reasoning_done, timeline_item, done metadata, arxiv timeout guard (Bugs 1 & 4)
6. GraphMessageModel & library.py timeline_events, thought_duration_seconds, worked_seconds persistence
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.agents.graph_agent import GraphAgent
from api.agents.latex_coauthor_agent import LatexCoauthorAgent
from api.core.config import settings
from api.db.models.draft import DraftModel
from api.db.models.draft_asset import DraftAssetModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.user import UserModel
from api.schemas.draft import DraftMessageItem
from api.services.auth_service import AuthService
from api.services.draft_service import DraftService, _draft_assets_cache
from api.services.writing_workspace_manager import WritingWorkspaceManager
from api.v1.endpoints.library import GraphMessageItem
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = claims["sub"]
    user = await db_session.get(UserModel, UUID(user_id))
    assert user is not None
    return user


def _parse_sse(raw: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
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


# ==============================================================================
# Part A.1: _load_draft_assets DB authority (never resurrect stale cache)
# ==============================================================================


@pytest.mark.asyncio
async def test_load_draft_assets_db_authoritative_clears_stale_cache(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """DB rows are authoritative: empty DB clears stale cache; deleted rows are not re-appended."""
    draft = DraftModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Cache Authority Draft",
        content="\\documentclass{article}",
        bib_content="",
        version=1,
    )
    db_session.add(draft)
    await db_session.commit()

    _draft_assets_cache[draft.id] = [
        {
            "id": uuid4(),
            "draft_id": draft.id,
            "asset_type": "image",
            "filename": "pdf-images/ghost.jpeg",
            "file_size_bytes": 123,
            "storage_url": "/fake",
            "storage_path": "/tmp/ghost.jpeg",
            "caption": "Ghost",
            "latex_label": "fig:ghost",
        }
    ]
    try:
        service = DraftService(db=db_session)
        # 1. Empty DB rows must return [] and clear cache
        loaded = await service._load_draft_assets(draft.id)
        assert loaded == []
        assert _draft_assets_cache[draft.id] == []

        # 2. DB has 1 row, cache has 1 matching row + 1 stale row
        kept_id = uuid4()
        kept_row = DraftAssetModel(
            id=kept_id,
            user_id=current_user.id,
            draft_id=draft.id,
            file_name="figures/kept.png",
            mime_type="image/png",
            byte_size=456,
            storage_path="/tmp/kept.png",
        )
        db_session.add(kept_row)
        await db_session.commit()

        _draft_assets_cache[draft.id] = [
            {
                "id": kept_id,
                "draft_id": draft.id,
                "asset_type": "image",
                "filename": "figures/kept.png",
                "file_size_bytes": 456,
                "storage_url": "/kept",
                "storage_path": "/tmp/kept.png",
                "caption": "Kept Figure",
                "latex_label": "fig:kept",
            },
            {
                "id": uuid4(),
                "draft_id": draft.id,
                "asset_type": "image",
                "filename": "pdf-images/deleted.jpeg",
                "file_size_bytes": 789,
                "storage_url": "/deleted",
                "storage_path": "/tmp/deleted.jpeg",
            },
        ]

        loaded2 = await service._load_draft_assets(draft.id)
        assert [a["filename"] for a in loaded2] == ["figures/kept.png"]
        assert loaded2[0]["caption"] == "Kept Figure"
        assert loaded2[0]["latex_label"] == "fig:kept"
    finally:
        _draft_assets_cache.pop(draft.id, None)


# ==============================================================================
# Part A.2: Post-turn DraftAssetModel reconciliation after AI moves/deletes files
# ==============================================================================


@pytest.mark.asyncio
async def test_stream_chat_assist_reconciles_ai_moved_and_deleted_assets(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When AI moves or deletes asset files on disk via sandbox commands, DB and storage sync."""
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path / "storage"))
    ws_base = tmp_path / "writing_workspaces"
    monkeypatch.setattr(settings, "WRITING_WORKSPACES_DIR", str(ws_base))

    # Create draft
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={
            "title": "Reconcile Assets Paper",
            "content": "\\documentclass{article}\\begin{document}Hi\\end{document}",
        },
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]
    draft_uuid = UUID(draft_id)

    # Create backing files inside draft_assets/{draft_id}/
    asset_storage_dir = (Path(settings.STORAGE_DIR).parent / "draft_assets" / draft_id).resolve()
    (asset_storage_dir / "pdf-images").mkdir(parents=True, exist_ok=True)
    img0_bytes = b"\xff\xd8\xff\xe0JPEG_IMG_0_UNIQUE_CONTENT"
    img1_bytes = b"\xff\xd8\xff\xe0JPEG_IMG_1_TO_DELETE"
    sp0 = asset_storage_dir / "pdf-images" / "img-0.jpeg"
    sp1 = asset_storage_dir / "pdf-images" / "img-1.jpeg"
    sp0.write_bytes(img0_bytes)
    sp1.write_bytes(img1_bytes)

    row0 = DraftAssetModel(
        id=uuid4(),
        user_id=current_user.id,
        draft_id=draft_uuid,
        file_name="pdf-images/img-0.jpeg",
        mime_type="image/jpeg",
        byte_size=len(img0_bytes),
        storage_path=str(sp0),
    )
    row1 = DraftAssetModel(
        id=uuid4(),
        user_id=current_user.id,
        draft_id=draft_uuid,
        file_name="pdf-images/img-1.jpeg",
        mime_type="image/jpeg",
        byte_size=len(img1_bytes),
        storage_path=str(sp1),
    )
    db_session.add_all([row0, row1])
    await db_session.commit()

    async def _mock_ai_moves_and_deletes(*args, **kwargs):
        work_dir = Path(kwargs["workspace_dir"])
        # Simulate AI running `mv pdf-images/img-0.jpeg figures/fig-0.jpeg && rm -rf pdf-images`
        (work_dir / "figures").mkdir(parents=True, exist_ok=True)
        (work_dir / "pdf-images" / "img-0.jpeg").rename(work_dir / "figures" / "fig-0.jpeg")
        (work_dir / "pdf-images" / "img-1.jpeg").unlink()
        (work_dir / "pdf-images").rmdir()
        yield {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": "Moved img-0 to figures/fig-0.jpeg and removed img-1.",
                "main_tex": "\\documentclass{article}\\begin{document}Hi\\end{document}",
                "bib_content": "",
                "thought_duration_seconds": 0.5,
                "worked_seconds": 1.2,
            },
        }

    try:
        with patch.object(LatexCoauthorAgent, "run_stream", side_effect=_mock_ai_moves_and_deletes):
            async with async_client.stream(
                "POST",
                f"/api/v1/drafts/{draft_id}/chat:stream",
                headers=auth_headers,
                json={"prompt": "Organize pdf-images into figures/"},
            ) as resp:
                assert resp.status_code == 200
                async for _ in resp.aiter_text():
                    pass

        # Verify DB rows reconciled
        db_session.expire_all()
        rows_after = (
            (
                await db_session.execute(
                    select(DraftAssetModel).where(DraftAssetModel.draft_id == draft_uuid)
                )
            )
            .scalars()
            .all()
        )
        filenames_after = [r.file_name for r in rows_after]
        assert filenames_after == ["figures/fig-0.jpeg"]

        # Verify backing storage moved for img-0 and unlinked for img-1
        moved_sp = Path(rows_after[0].storage_path)
        assert moved_sp.exists()
        assert moved_sp.read_bytes() == img0_bytes
        assert "figures/fig-0.jpeg" in moved_sp.as_posix()
        assert not sp1.exists()

        # Subsequent GET /files must NOT resurrect pdf-images/*
        list_resp = await async_client.get(
            f"/api/v1/drafts/{draft_id}/files",
            headers=auth_headers,
        )
        assert list_resp.status_code == 200
        paths = [n["path"] for n in list_resp.json()["data"]]
        assert "figures/fig-0.jpeg" in paths
        assert not any(p.startswith("pdf-images") for p in paths)
    finally:
        _draft_assets_cache.pop(draft_uuid, None)


# ==============================================================================
# Part A.3: rename_entry collision -> FileExistsError / HTTP 409 & storage move
# ==============================================================================


@pytest.mark.asyncio
async def test_rename_entry_collision_raises_409_and_moves_storage_path(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Renaming onto an existing file or folder returns 409; valid rename moves storage_path."""
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "WRITING_WORKSPACES_DIR", str(tmp_path / "ws"))

    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Rename Collision Draft", "content": "\\documentclass{article}"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]
    draft_uuid = UUID(draft_id)

    # Create folder `figures` and file `pdf-images/a.png`
    mkdir_resp = await async_client.post(
        f"/api/v1/drafts/{draft_id}/files/mkdir",
        headers=auth_headers,
        json={"path": "figures"},
    )
    assert mkdir_resp.status_code == 200, mkdir_resp.text

    asset_storage_dir = (Path(settings.STORAGE_DIR).parent / "draft_assets" / draft_id).resolve()
    (asset_storage_dir / "pdf-images").mkdir(parents=True, exist_ok=True)
    sp_a = asset_storage_dir / "pdf-images" / "a.png"
    sp_a.write_bytes(b"\x89PNG\r\n\x1a\nPNGDATA")

    row_a_id = uuid4()
    row_a = DraftAssetModel(
        id=row_a_id,
        user_id=current_user.id,
        draft_id=draft_uuid,
        file_name="pdf-images/a.png",
        mime_type="image/png",
        byte_size=sp_a.stat().st_size,
        storage_path=str(sp_a),
    )
    db_session.add(row_a)
    await db_session.commit()

    # Hydrate workspace so pdf-images/a.png exists on disk
    files_resp = await async_client.get(
        f"/api/v1/drafts/{draft_id}/files",
        headers=auth_headers,
    )
    assert files_resp.status_code == 200

    try:
        # 0. Direct WritingWorkspaceManager.rename_entry raises FileExistsError on collision
        ws_mgr = WritingWorkspaceManager(base_dir=tmp_path / "ws")
        with pytest.raises(FileExistsError, match="figures"):
            ws_mgr.rename_entry(draft_uuid, "pdf-images", "figures")

        # 1. Attempting to rename `pdf-images` onto existing `figures` MUST fail with 409 (not nest!)
        resp_conflict = await async_client.post(
            f"/api/v1/drafts/{draft_id}/files/rename",
            headers=auth_headers,
            json={"old_path": "pdf-images", "new_path": "figures"},
        )
        assert resp_conflict.status_code == 409, resp_conflict.text
        assert resp_conflict.json()["error"]["code"] == "ENTRY_ALREADY_EXISTS"

        # 2. Renaming `pdf-images/a.png` -> `pdf-images/a.png` (same path) is safe no-op
        resp_same = await async_client.post(
            f"/api/v1/drafts/{draft_id}/files/rename",
            headers=auth_headers,
            json={"old_path": "pdf-images/a.png", "new_path": "pdf-images/a.png"},
        )
        assert resp_same.status_code == 200

        # 3. Valid rename `pdf-images/a.png` -> `figures/a.png` updates DB file_name AND moves storage_path
        resp_ok = await async_client.post(
            f"/api/v1/drafts/{draft_id}/files/rename",
            headers=auth_headers,
            json={"old_path": "pdf-images/a.png", "new_path": "figures/a.png"},
        )
        assert resp_ok.status_code == 200, resp_ok.text

        db_session.expire_all()
        updated_row = (
            await db_session.execute(select(DraftAssetModel).where(DraftAssetModel.id == row_a_id))
        ).scalar_one()
        assert updated_row.file_name == "figures/a.png"
        assert updated_row.storage_path is not None
        assert "figures/a.png" in updated_row.storage_path.replace("\\", "/")
        assert Path(updated_row.storage_path).exists()
        assert not sp_a.exists()
    finally:
        _draft_assets_cache.pop(draft_uuid, None)


# ==============================================================================
# Part A.4 & Part B: Meaningful Thread Auto-Titling & DraftMessageModel durations
# ==============================================================================


@pytest.mark.asyncio
async def test_writing_thread_auto_title_and_duration_persistence(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Auto-created writing thread gets prompt-derived title and persists thought/worked seconds."""
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Untitled Research Paper"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    async def _mock_run_stream(*args, **kwargs):
        yield {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": "Polished the methodology section.",
                "reasoning_trace": "Checked equations and notation.",
                "thought_duration_seconds": 3.45,
                "worked_seconds": 6.78,
                "timeline_events": [],
                "main_tex": "\\section{Method}",
                "bib_content": "",
            },
        }

    with patch.object(LatexCoauthorAgent, "run_stream", side_effect=_mock_run_stream):
        async with async_client.stream(
            "POST",
            f"/api/v1/drafts/{draft_id}/chat:stream",
            headers=auth_headers,
            json={
                "prompt": "/polish   Improve the\nmethodology section with clearer equations and proofs",
            },
        ) as resp:
            assert resp.status_code == 200
            raw = ""
            async for chunk in resp.aiter_text():
                raw += chunk

    parsed = _parse_sse(raw)
    thread_ev = next(d for name, d in parsed if name == "thread")
    thread_id = thread_ev["thread_id"]
    assert thread_ev["title"] != "Untitled Research Paper"
    assert thread_ev["title"].startswith("Improve the methodology section")
    assert thread_ev["title"].endswith("...")
    assert len(thread_ev["title"]) <= 52

    res_msgs = await async_client.get(
        f"/api/v1/drafts/{draft_id}/threads/{thread_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs.status_code == 200
    msgs = res_msgs.json()["data"]
    assert len(msgs) == 2
    asst = msgs[1]
    assert asst["thought_duration_seconds"] == pytest.approx(3.45)
    assert asst["worked_seconds"] == pytest.approx(6.78)

    # Legacy DraftMessageModel with None durations validates cleanly
    legacy = DraftMessageModel(
        id=uuid4(),
        user_id=uuid4(),
        draft_id=UUID(draft_id),
        role="assistant",
        content="Legacy",
        created_at=datetime.now(UTC),
    )
    validated = DraftMessageItem.model_validate(legacy)
    assert validated.thought_duration_seconds is None
    assert validated.worked_seconds is None


# ==============================================================================
# Part C.1: GraphAgent reasoning_done, timeline_item, done metadata & timeout
# ==============================================================================


@pytest.mark.asyncio
async def test_graph_agent_responses_loop_emits_timeline_and_durations() -> None:
    """GraphAgent Responses loop emits reasoning_done, timeline_item, and done timing metadata."""

    class FakeChunk:
        def __init__(self, type_str: str, **kwargs: Any):
            self.type = type_str
            for k, v in kwargs.items():
                setattr(self, k, v)

    async def _gen(chunks: list[Any]):
        for c in chunks:
            yield c

    step1 = [
        FakeChunk("response.reasoning_summary_text.delta", delta="Let me search the graph first."),
        FakeChunk(
            "response.output_item.added",
            item={
                "type": "function_call",
                "call_id": "c1",
                "name": "search_knowledge_graph",
                "arguments": '{"query": "attention mechanism"}',
            },
        ),
        FakeChunk(
            "response.output_item.done",
            item={
                "type": "function_call",
                "call_id": "c1",
                "name": "search_knowledge_graph",
                "arguments": '{"query": "attention mechanism"}',
            },
        ),
        FakeChunk("response.done", response={"id": "r1"}),
    ]
    step2 = [
        FakeChunk(
            "response.output_item.added",
            item={
                "type": "function_call",
                "call_id": "c2",
                "name": "spotlight_canvas_subgraph",
                "arguments": '{"node_ids": ["n1", "n2"]}',
            },
        ),
        FakeChunk(
            "response.output_item.done",
            item={
                "type": "function_call",
                "call_id": "c2",
                "name": "spotlight_canvas_subgraph",
                "arguments": '{"node_ids": ["n1", "n2"]}',
            },
        ),
        FakeChunk("response.done", response={"id": "r2"}),
    ]
    step3 = [
        FakeChunk("response.reasoning_summary_text.delta", delta="Synthesizing answer."),
        FakeChunk("response.output_text.delta", delta="Attention connects tokens."),
        FakeChunk("response.done", response={"id": "r3"}),
    ]

    mock_graph_rag = MagicMock()
    mock_graph_rag.query_graph = AsyncMock(
        return_value={
            "status": "success",
            "subgraph": {"nodes": [{"id": "n1"}, {"id": "n2"}], "edges": []},
            "answer": "Found 2 nodes.",
        }
    )

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = MagicMock(side_effect=[_gen(step1), _gen(step2), _gen(step3)])

    agent = GraphAgent(graph_rag_service=mock_graph_rag, openai_client=mock_client)
    events: list[dict[str, Any]] = []
    async for ev in agent.stream_chat(user_id=uuid4(), message="Explain attention"):
        events.append(ev)

    names = [e.get("event") for e in events]
    assert "reasoning_done" in names
    assert "timeline_item" in names
    assert "tool_call" in names
    assert "graph_spotlight" in names
    assert "observation" in names
    assert "done" in names

    r_done_events = [e for e in events if e.get("event") == "reasoning_done"]
    assert len(r_done_events) == 2
    assert r_done_events[0]["data"]["step_index"] == 0
    assert isinstance(r_done_events[0]["data"]["duration_seconds"], float)

    tl_events = [e["data"] for e in events if e.get("event") == "timeline_item"]
    assert len(tl_events) == 4  # 2 tools * (running + done)
    assert tl_events[0]["status"] == "running"
    assert tl_events[0]["group"] == "explore"
    assert tl_events[0]["kind"] == "search"
    assert tl_events[0]["tool_name"] == "search_knowledge_graph"
    assert tl_events[1]["status"] == "done"
    assert tl_events[1]["id"] == tl_events[0]["id"]
    assert tl_events[1]["matches_count"] == 2
    assert isinstance(tl_events[1]["duration_ms"], int)

    assert tl_events[2]["group"] == "execute"
    assert tl_events[2]["kind"] == "tool"
    assert tl_events[2]["tool_name"] == "spotlight_canvas_subgraph"
    assert tl_events[3]["status"] == "done"
    assert tl_events[3]["matches_count"] == 2

    done_data = next(e["data"] for e in events if e.get("event") == "done")
    assert "Let me search the graph first." in done_data["reasoning_trace"]
    assert "Synthesizing answer." in done_data["reasoning_trace"]
    assert isinstance(done_data["thought_duration_seconds"], float)
    assert isinstance(done_data["worked_seconds"], float)
    assert len(done_data["timeline_events"]) == 2


@pytest.mark.asyncio
async def test_graph_agent_chat_completions_loop_emits_timeline_and_durations() -> None:
    """GraphAgent Chat Completions fallback emits reasoning_done, timeline_item, and done metadata."""
    mock_client = MagicMock()
    mock_client.responses = None

    tc = MagicMock()
    tc.index = 0
    tc.id = "call_cc_1"
    tc.function.name = "search_academic_web_arxiv"
    tc.function.arguments = '{"query": "LoRA"}'

    c1_choice = MagicMock()
    c1_choice.delta.tool_calls = [tc]
    c1_choice.delta.content = None
    c1_choice.delta.reasoning_content = "Checking arXiv for LoRA."

    c2_choice = MagicMock()
    c2_choice.delta.tool_calls = None
    c2_choice.delta.content = "LoRA adapts weights."
    c2_choice.delta.reasoning_content = None

    async def _gen(items: list[Any]):
        for it in items:
            yield it

    mock_client.chat.completions.create = MagicMock(
        side_effect=[
            _gen([MagicMock(choices=[c1_choice])]),
            _gen([MagicMock(choices=[c2_choice])]),
        ]
    )

    agent = GraphAgent(openai_client=mock_client)
    with patch.object(
        agent,
        "search_academic_web_arxiv",
        AsyncMock(return_value={"status": "success", "count": 1, "papers": [{"title": "LoRA"}]}),
    ):
        events: list[dict[str, Any]] = []
        async for ev in agent.stream_chat(user_id=uuid4(), message="Find LoRA paper"):
            events.append(ev)

    assert any(e.get("event") == "reasoning_done" for e in events)
    tl_done = [
        e["data"]
        for e in events
        if e.get("event") == "timeline_item" and e["data"].get("status") == "done"
    ]
    assert len(tl_done) == 1
    assert tl_done[0]["group"] == "explore"
    assert tl_done[0]["kind"] == "search"
    assert tl_done[0]["matches_count"] == 1

    done_data = next(e["data"] for e in events if e.get("event") == "done")
    assert "Checking arXiv for LoRA." in done_data["reasoning_trace"]
    assert isinstance(done_data["thought_duration_seconds"], float)
    assert isinstance(done_data["worked_seconds"], float)
    assert len(done_data["timeline_events"]) == 1


@pytest.mark.asyncio
async def test_graph_agent_arxiv_search_timeout_returns_error_gracefully() -> None:
    """search_academic_web_arxiv must catch timeout and return error dict instead of hanging."""
    agent = GraphAgent()

    async def _slow_search(*args, **kwargs):
        await asyncio.sleep(5)
        return []

    async def _timeout_wait_for(coro, timeout):
        coro.close()
        raise TimeoutError("timed out")

    with (
        patch("api.adapters.scholarly_search_adapter.ScholarlySearchAdapter") as mock_adapter_cls,
        patch("api.agents.graph_agent.asyncio.wait_for", side_effect=_timeout_wait_for),
    ):
        mock_adapter_cls.return_value.search_papers = _slow_search
        res = await agent.search_academic_web_arxiv("slow query")

    assert res["status"] == "error"
    assert res["count"] == 0
    assert res["papers"] == []
    assert "error" in res


# ==============================================================================
# Part C.2: GraphMessageModel & library.py persistence of timeline & durations
# ==============================================================================


@pytest.mark.asyncio
async def test_graph_chat_stream_persists_timeline_and_durations(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """stream_graph_chat persists timeline_events, thought_duration_seconds, worked_seconds."""
    mock_timeline = [
        {
            "id": "tl_1",
            "seq": 1,
            "group": "explore",
            "kind": "search",
            "status": "done",
            "title": "Searched knowledge graph",
            "tool_name": "search_knowledge_graph",
            "duration_ms": 18,
            "matches_count": 3,
        }
    ]
    mock_events = [
        {"event": "reasoning", "data": {"content": "Thinking about graph..."}},
        {"event": "reasoning_done", "data": {"duration_seconds": 1.75, "step_index": 0}},
        {"event": "timeline_item", "data": {**mock_timeline[0], "status": "running"}},
        {"event": "timeline_item", "data": mock_timeline[0]},
        {"event": "delta", "data": {"content": "Graph answer."}},
        {
            "event": "done",
            "data": {
                "answer": "Graph answer.",
                "reasoning_trace": "Thinking about graph...",
                "thought_duration_seconds": 1.75,
                "worked_seconds": 3.2,
                "timeline_events": mock_timeline,
                "status": "completed",
            },
        },
    ]

    async def _mock_stream(*args, **kwargs):
        for ev in mock_events:
            yield ev

    with patch("api.agents.graph_agent.GraphAgent.stream_chat", side_effect=_mock_stream):
        async with async_client.stream(
            "POST",
            "/api/v1/library/graph/chat:stream",
            headers=auth_headers,
            json={"message": "Summarize my graph"},
        ) as resp:
            assert resp.status_code == 200
            raw = ""
            async for chunk in resp.aiter_text():
                raw += chunk

    parsed = _parse_sse(raw)
    thread_id = next(d["thread_id"] for n, d in parsed if n == "thread")

    res_msgs = await async_client.get(
        f"/api/v1/library/graph/threads/{thread_id}/messages",
        headers=auth_headers,
    )
    assert res_msgs.status_code == 200
    msgs = res_msgs.json()["data"]
    assert len(msgs) == 2
    asst = msgs[1]
    assert asst["thought_duration_seconds"] == pytest.approx(1.75)
    assert asst["worked_seconds"] == pytest.approx(3.2)
    assert asst["timeline_events"] == mock_timeline

    # Legacy GraphMessageModel with None fields validates cleanly
    legacy = GraphMessageModel(
        id=uuid4(),
        user_id=uuid4(),
        role="assistant",
        content="Legacy graph",
        created_at=datetime.now(UTC),
    )
    validated = GraphMessageItem.model_validate(legacy)
    assert validated.timeline_events is None
    assert validated.thought_duration_seconds is None
    assert validated.worked_seconds is None
