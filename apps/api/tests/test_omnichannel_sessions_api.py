"""Integration tests for Omnichannel Research Sessions REST API.

Covers:
1. Creating sessions for reading, writing (draft_id), and graph (folder_id) with target_route calculation.
2. Filtering GET /api/v1/sessions by workspace_type ("all", "reading", "writing", "graph"), draft_id, and folder_id.
3. POST /api/v1/sessions:batch-delete (user scoping, child cascade safety, DraftModel preservation).
4. POST /api/v1/sessions:batch-archive (archive and unarchive).
5. Ownership validation for draft_id and folder_id on creation.
"""

from uuid import uuid4

import pytest
from api.db.models.draft import DraftModel
from api.db.models.draft_message import DraftMessageModel
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_create_sessions_across_workspaces_and_routes(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
):
    """Test 1: Creating sessions for reading, writing, and graph generates valid target_routes."""
    # 1. Reading session (default)
    res_reading = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Attention Paper Reading", "workspace_type": "reading"},
    )
    assert res_reading.status_code == 201
    reading_data = res_reading.json()["data"]
    reading_id = reading_data["id"]
    assert reading_data["workspace_type"] == "reading"
    assert reading_data["draft_id"] is None
    assert reading_data["folder_id"] is None
    assert reading_data["target_route"] == f"/reading/{reading_id}"

    # Verify detail restoration matches
    res_detail = await async_client.get(f"/api/v1/sessions/{reading_id}", headers=auth_headers)
    assert res_detail.status_code == 200
    assert res_detail.json()["data"]["target_route"] == f"/reading/{reading_id}"
    assert res_detail.json()["data"]["workspace_type"] == "reading"

    # 2. Writing session linked to draft_id
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Draft On Attention"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    res_writing = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Draft Writing Thread",
            "workspace_type": "writing",
            "draft_id": draft_id,
        },
    )
    assert res_writing.status_code == 201
    writing_data = res_writing.json()["data"]
    writing_id = writing_data["id"]
    assert writing_data["workspace_type"] == "writing"
    assert writing_data["draft_id"] == draft_id
    assert writing_data["target_route"] == f"/writing/{draft_id}?thread={writing_id}"

    # 2b. Writing session without draft_id falls back to /writing?thread={id}
    res_writing_nodraft = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Draft Writing Thread No Draft",
            "workspace_type": "writing",
        },
    )
    assert res_writing_nodraft.status_code == 201
    writing_nodraft_data = res_writing_nodraft.json()["data"]
    writing_nodraft_id = writing_nodraft_data["id"]
    assert writing_nodraft_data["workspace_type"] == "writing"
    assert writing_nodraft_data["draft_id"] is None
    assert writing_nodraft_data["target_route"] == f"/writing?thread={writing_nodraft_id}"

    # 3. Graph session linked to folder_id
    res_folder = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Graph Neural Networks"},
    )
    assert res_folder.status_code == 201
    folder_id = res_folder.json()["data"]["id"]

    res_graph = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Folder Graph Session",
            "workspace_type": "graph",
            "folder_id": folder_id,
        },
    )
    assert res_graph.status_code == 201
    graph_data = res_graph.json()["data"]
    graph_id = graph_data["id"]
    assert graph_data["workspace_type"] == "graph"
    assert graph_data["folder_id"] == folder_id
    assert graph_data["target_route"] == f"/graph?folder={folder_id}&thread={graph_id}"

    # 4. Graph session with no folder_id defaults folder to 'all'
    res_graph_all = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Global Graph Session",
            "workspace_type": "graph",
        },
    )
    assert res_graph_all.status_code == 201
    graph_all_data = res_graph_all.json()["data"]
    graph_all_id = graph_all_data["id"]
    assert graph_all_data["target_route"] == f"/graph?folder=all&thread={graph_all_id}"


@pytest.mark.asyncio
async def test_list_sessions_omnichannel_filtering(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
):
    """Test 2: GET /api/v1/sessions filters by workspace_type, draft_id, and folder_id."""
    # Create draft
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Draft Filter Test"},
    )
    draft_id = res_draft.json()["data"]["id"]

    # Create folder
    res_folder = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Folder Filter Test"},
    )
    folder_id = res_folder.json()["data"]["id"]

    # Create 1 reading, 1 writing, 1 graph
    res_r = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Reading Thread 1", "workspace_type": "reading"},
    )
    reading_id = res_r.json()["data"]["id"]

    res_w = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Writing Thread 1", "workspace_type": "writing", "draft_id": draft_id},
    )
    writing_id = res_w.json()["data"]["id"]

    res_g = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Graph Thread 1", "workspace_type": "graph", "folder_id": folder_id},
    )
    graph_id = res_g.json()["data"]["id"]

    # Filter: workspace_type=writing
    res_list_w = await async_client.get(
        "/api/v1/sessions?workspace_type=writing",
        headers=auth_headers,
    )
    assert res_list_w.status_code == 200
    items_w = res_list_w.json()["data"]
    item_ids_w = [item["id"] for item in items_w]
    assert writing_id in item_ids_w
    assert reading_id not in item_ids_w
    assert graph_id not in item_ids_w
    assert all(item["workspace_type"] == "writing" for item in items_w)

    # Filter: workspace_type=reading
    res_list_r = await async_client.get(
        "/api/v1/sessions?workspace_type=reading",
        headers=auth_headers,
    )
    assert res_list_r.status_code == 200
    items_r = res_list_r.json()["data"]
    item_ids_r = [item["id"] for item in items_r]
    assert reading_id in item_ids_r
    assert writing_id not in item_ids_r
    assert graph_id not in item_ids_r

    # Filter: workspace_type=graph
    res_list_g = await async_client.get(
        "/api/v1/sessions?workspace_type=graph",
        headers=auth_headers,
    )
    assert res_list_g.status_code == 200
    items_g = res_list_g.json()["data"]
    item_ids_g = [item["id"] for item in items_g]
    assert graph_id in item_ids_g
    assert reading_id not in item_ids_g
    assert writing_id not in item_ids_g

    # Filter: workspace_type=all
    res_list_all = await async_client.get(
        "/api/v1/sessions?workspace_type=all",
        headers=auth_headers,
    )
    assert res_list_all.status_code == 200
    item_ids_all = [item["id"] for item in res_list_all.json()["data"]]
    assert reading_id in item_ids_all
    assert writing_id in item_ids_all
    assert graph_id in item_ids_all

    # Filter by draft_id
    res_list_draft = await async_client.get(
        f"/api/v1/sessions?draft_id={draft_id}",
        headers=auth_headers,
    )
    assert res_list_draft.status_code == 200
    items_draft = res_list_draft.json()["data"]
    assert len(items_draft) >= 1
    assert all(item["draft_id"] == draft_id for item in items_draft)

    # Filter by folder_id
    res_list_folder = await async_client.get(
        f"/api/v1/sessions?folder_id={folder_id}",
        headers=auth_headers,
    )
    assert res_list_folder.status_code == 200
    items_folder = res_list_folder.json()["data"]
    assert len(items_folder) >= 1
    assert all(item["folder_id"] == folder_id for item in items_folder)


@pytest.mark.asyncio
async def test_batch_delete_sessions_and_ownership(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
):
    """Test 3: POST /api/v1/sessions:batch-delete deletes only owned sessions and preserves DraftModel."""
    # User B
    res_user_b = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"user_b_{uuid4().hex[:8]}@vnu.edu.vn",
            "password": "Password123!",
            "full_name": "TS. User B",
        },
    )
    b_body = res_user_b.json()
    b_data = b_body.get("data", b_body)
    token_b = b_data.get("access_token") or b_data.get("tokens", {}).get("access_token", "")
    auth_headers_b = {"Authorization": f"Bearer {token_b}"}

    # User B creates a session
    res_b_sess = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers_b,
        json={"title": "User B Session"},
    )
    user_b_sess_id = res_b_sess.json()["data"]["id"]

    # User A creates a draft and 2 sessions
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Important Dissertation Draft"},
    )
    draft_id = res_draft.json()["data"]["id"]

    res_a_sess1 = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "User A Writing Session", "workspace_type": "writing", "draft_id": draft_id},
    )
    sess_a_1_id = res_a_sess1.json()["data"]["id"]

    res_a_sess2 = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "User A Reading Session", "workspace_type": "reading"},
    )
    sess_a_2_id = res_a_sess2.json()["data"]["id"]

    # Insert a child message under sess_a_1 to test SQLite cascade deletion
    draft_msg = DraftMessageModel(
        user_id=uuid4(),  # placeholder, updated below
        draft_id=uuid4(),
        thread_id=uuid4(),
        role="assistant",
        content="Test message in thread",
    )
    # Get user A's user_id from db
    draft_row = (
        await db_session.execute(select(DraftModel).where(DraftModel.id == draft_id))
    ).scalar_one()
    draft_msg.user_id = draft_row.user_id
    draft_msg.draft_id = draft_row.id
    draft_msg.thread_id = sess_a_1_id
    db_session.add(draft_msg)
    await db_session.commit()

    # User A calls batch delete with sess_a_1 and user_b_sess_id (should ignore user B's session)
    res_batch_del = await async_client.post(
        "/api/v1/sessions:batch-delete",
        headers=auth_headers,
        json={"ids": [sess_a_1_id, user_b_sess_id]},
    )
    assert res_batch_del.status_code == 200
    del_data = res_batch_del.json().get("data", res_batch_del.json())
    assert del_data["affected_count"] == 1
    assert sess_a_1_id in del_data["ids"]
    assert user_b_sess_id not in del_data["ids"]

    # Check sess_a_1 is deleted
    res_check_del = await async_client.get(
        f"/api/v1/sessions/{sess_a_1_id}",
        headers=auth_headers,
    )
    assert res_check_del.status_code == 404

    # Check sess_a_2 still exists for User A
    res_check_a2 = await async_client.get(
        f"/api/v1/sessions/{sess_a_2_id}",
        headers=auth_headers,
    )
    assert res_check_a2.status_code == 200

    # Check User B's session still exists
    res_check_b = await async_client.get(
        f"/api/v1/sessions/{user_b_sess_id}",
        headers=auth_headers_b,
    )
    assert res_check_b.status_code == 200

    # Check DraftModel was NEVER deleted
    stmt = select(DraftModel).where(DraftModel.id == draft_id)
    draft_exists = (await db_session.execute(stmt)).scalar_one_or_none()
    assert draft_exists is not None
    assert draft_exists.id == draft_row.id

    # Check child draft_msg was deleted when sess_a_1 was batch-deleted
    msg_stmt = select(DraftMessageModel).where(DraftMessageModel.id == draft_msg.id)
    msg_exists = (await db_session.execute(msg_stmt)).scalar_one_or_none()
    assert msg_exists is None

    # Check validation on empty ids
    res_empty = await async_client.post(
        "/api/v1/sessions:batch-delete",
        headers=auth_headers,
        json={"ids": []},
    )
    assert res_empty.status_code == 422


@pytest.mark.asyncio
async def test_batch_archive_and_unarchive_sessions(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
):
    """Test 4: POST /api/v1/sessions:batch-archive archives and unarchives sessions."""
    # Create two sessions
    res1 = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Session to Archive 1"},
    )
    id1 = res1.json()["data"]["id"]

    res2 = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Session to Archive 2"},
    )
    id2 = res2.json()["data"]["id"]

    # Batch archive both
    res_archive = await async_client.post(
        "/api/v1/sessions:batch-archive",
        headers=auth_headers,
        json={"ids": [id1, id2], "is_archived": True},
    )
    assert res_archive.status_code == 200
    arch_data = res_archive.json().get("data", res_archive.json())
    assert arch_data["affected_count"] == 2
    assert id1 in arch_data["ids"]
    assert id2 in arch_data["ids"]

    # Default list excludes archived
    res_list = await async_client.get("/api/v1/sessions", headers=auth_headers)
    assert res_list.status_code == 200
    active_ids = [item["id"] for item in res_list.json()["data"]]
    assert id1 not in active_ids
    assert id2 not in active_ids

    # With include_archived=true they appear
    res_list_arch = await async_client.get(
        "/api/v1/sessions?include_archived=true",
        headers=auth_headers,
    )
    assert res_list_arch.status_code == 200
    all_items = {item["id"]: item for item in res_list_arch.json()["data"]}
    assert id1 in all_items and all_items[id1]["is_archived"] is True
    assert id2 in all_items and all_items[id2]["is_archived"] is True

    # Batch unarchive id1
    res_unarchive = await async_client.post(
        "/api/v1/sessions:batch-archive",
        headers=auth_headers,
        json={"ids": [id1], "is_archived": False},
    )
    assert res_unarchive.status_code == 200
    unarch_data = res_unarchive.json().get("data", res_unarchive.json())
    assert unarch_data["affected_count"] == 1

    # Now id1 is in active list, id2 is not
    res_list_after = await async_client.get("/api/v1/sessions", headers=auth_headers)
    assert res_list_after.status_code == 200
    new_active_ids = [item["id"] for item in res_list_after.json()["data"]]
    assert id1 in new_active_ids
    assert id2 not in new_active_ids


@pytest.mark.asyncio
async def test_session_creation_ownership_validation(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
):
    """Test 5: Creating sessions with foreign or non-existent draft_id or folder_id returns 404."""
    random_uuid = uuid4()

    # Nonexistent draft_id
    res_draft_missing = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Invalid Draft Session",
            "workspace_type": "writing",
            "draft_id": str(random_uuid),
        },
    )
    assert res_draft_missing.status_code == 404

    # Nonexistent folder_id
    res_folder_missing = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Invalid Folder Session",
            "workspace_type": "graph",
            "folder_id": str(random_uuid),
        },
    )
    assert res_folder_missing.status_code == 404

    # Cross-tenant ownership: User B creates draft and folder
    res_user_b = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"user_b_cross_{uuid4().hex[:8]}@vnu.edu.vn",
            "password": "Password123!",
            "full_name": "TS. User B Cross-Tenant",
        },
    )
    b_body = res_user_b.json()
    b_data = b_body.get("data", b_body)
    token_b = b_data.get("access_token") or b_data.get("tokens", {}).get("access_token", "")
    auth_headers_b = {"Authorization": f"Bearer {token_b}"}

    res_b_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers_b,
        json={"title": "User B Confidential Draft"},
    )
    assert res_b_draft.status_code == 201
    user_b_draft_id = res_b_draft.json()["data"]["id"]

    res_b_folder = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers_b,
        json={"name": "User B Private Folder"},
    )
    assert res_b_folder.status_code == 201
    user_b_folder_id = res_b_folder.json()["data"]["id"]

    # User A tries to link session to User B's draft_id -> 404
    res_a_hijack_draft = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "User A Linking to User B Draft",
            "workspace_type": "writing",
            "draft_id": user_b_draft_id,
        },
    )
    assert res_a_hijack_draft.status_code in (404, 403)

    # User A tries to link session to User B's folder_id -> 404
    res_a_hijack_folder = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "User A Linking to User B Folder",
            "workspace_type": "graph",
            "folder_id": user_b_folder_id,
        },
    )
    assert res_a_hijack_folder.status_code in (404, 403)


@pytest.mark.asyncio
async def test_writing_stream_chat_reuses_draft_thread_and_cleans_up_failed_orphan(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """Writing chat without thread_id must reuse active draft thread instead of spawning duplicates, and avoid 0-message orphan sessions on failure."""
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "Single Thread Manuscript"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    from api.services.draft_service import LatexCoauthorAgent

    call_count = 0

    async def mock_run_stream(self, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("Simulated mid-stream failure")
        yield {
            "event": "done",
            "type": "done",
            "data": {"final_answer": "Compiled clean draft.", "success": True},
        }

    monkeypatch.setattr(LatexCoauthorAgent, "run_stream", mock_run_stream, raising=False)

    # 1. Failed first attempt without thread_id should NOT leave an empty 0-message session in DB
    await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"message": "Fix compile error"},
    )
    res_list_after_fail = await async_client.get(
        f"/api/v1/sessions?workspace_type=writing&draft_id={draft_id}",
        headers=auth_headers,
    )
    assert res_list_after_fail.status_code == 200
    assert len(res_list_after_fail.json()["data"]) == 0

    # 2. Second and third attempts without explicit thread_id should reuse ONE thread
    await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"message": "Fix compile error turn 1"},
    )
    await async_client.post(
        f"/api/v1/drafts/{draft_id}/chat:stream",
        headers=auth_headers,
        json={"message": "Fix compile error turn 2"},
    )

    res_list_after_ok = await async_client.get(
        f"/api/v1/sessions?workspace_type=writing&draft_id={draft_id}",
        headers=auth_headers,
    )
    assert res_list_after_ok.status_code == 200
    threads = res_list_after_ok.json()["data"]
    assert len(threads) == 1
    assert threads[0]["message_count"] == 4


@pytest.mark.asyncio
async def test_session_add_document_supports_searched_paper_source_type(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
):
    """POST /api/v1/sessions/{id}/documents supports source_type='paper' from Paper Search modal."""
    res_session = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Search Import Reading Session", "workspace_type": "reading"},
    )
    assert res_session.status_code == 201
    session_id = res_session.json()["data"]["id"]

    res_add = await async_client.post(
        f"/api/v1/sessions/{session_id}/documents",
        headers=auth_headers,
        json={
            "source_type": "paper",
            "title": "Learning Phrase Representations using RNN Encoder-Decoder",
            "url": "https://arxiv.org/pdf/1406.1078v3.pdf",
            "paper_metadata": {
                "title": "Learning Phrase Representations using RNN Encoder-Decoder",
                "authors": ["Kyunghyun Cho", "Yoshua Bengio"],
                "publication_year": 2014,
                "doi": "10.3115/v1/d14-1179",
                "arxiv_id": "1406.1078v3",
                "abstract": "RNN Encoder-Decoder phrase model.",
                "pdf_url": "https://arxiv.org/pdf/1406.1078v3.pdf",
                "venue": "EMNLP 2014",
            },
        },
    )
    assert res_add.status_code == 202
    data = res_add.json()["data"]
    assert data["document_id"]

    res_detail = await async_client.get(f"/api/v1/sessions/{session_id}", headers=auth_headers)
    assert res_detail.status_code == 200
    docs = res_detail.json()["data"]["documents"]
    assert any(d["id"] == data["document_id"] for d in docs)


@pytest.mark.asyncio
async def test_list_sessions_archived_only_and_context_titles(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
):
    """Test archived_only filter pagination across workspaces and draft_title/folder_name enrichment."""
    # 1. Create a Draft ("NeurIPS Paper") -> create writing thread
    res_draft = await async_client.post(
        "/api/v1/drafts",
        headers=auth_headers,
        json={"title": "NeurIPS Paper"},
    )
    assert res_draft.status_code == 201
    draft_id = res_draft.json()["data"]["id"]

    res_writing = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Writing Thread NeurIPS",
            "workspace_type": "writing",
            "draft_id": draft_id,
        },
    )
    assert res_writing.status_code == 201
    writing_id = res_writing.json()["data"]["id"]

    # 2. Create a Folder ("Transformers") -> create graph thread
    res_folder = await async_client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Transformers"},
    )
    assert res_folder.status_code == 201
    folder_id = res_folder.json()["data"]["id"]

    res_graph = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={
            "title": "Graph Thread Transformers",
            "workspace_type": "graph",
            "folder_id": folder_id,
        },
    )
    assert res_graph.status_code == 201
    graph_id = res_graph.json()["data"]["id"]

    # 3. Create a reading session
    res_reading = await async_client.post(
        "/api/v1/sessions",
        headers=auth_headers,
        json={"title": "Active Reading Session", "workspace_type": "reading"},
    )
    assert res_reading.status_code == 201
    reading_id = res_reading.json()["data"]["id"]

    # Verify context enrichment on active sessions before archiving
    res_active = await async_client.get("/api/v1/sessions", headers=auth_headers)
    assert res_active.status_code == 200
    active_items_by_id = {item["id"]: item for item in res_active.json()["data"]}
    assert active_items_by_id[writing_id]["draft_title"] == "NeurIPS Paper"
    assert active_items_by_id[graph_id]["folder_name"] == "Transformers"
    assert active_items_by_id[reading_id].get("draft_title") is None
    assert active_items_by_id[reading_id].get("folder_name") is None

    # 4. Archive writing and graph threads via /sessions:batch-archive
    res_archive = await async_client.post(
        "/api/v1/sessions:batch-archive",
        headers=auth_headers,
        json={"ids": [writing_id, graph_id], "is_archived": True},
    )
    assert res_archive.status_code == 200

    # 5. GET /api/v1/sessions (default) returns only active reading session, excludes archived items
    res_default = await async_client.get("/api/v1/sessions", headers=auth_headers)
    assert res_default.status_code == 200
    default_data = res_default.json()
    default_items = default_data["data"]
    default_ids = [item["id"] for item in default_items]
    assert reading_id in default_ids
    assert writing_id not in default_ids
    assert graph_id not in default_ids
    assert default_data["meta"]["total"] == 1

    # 6. GET /api/v1/sessions?archived_only=true returns both archived items with draft_title/folder_name
    res_archived = await async_client.get(
        "/api/v1/sessions?archived_only=true",
        headers=auth_headers,
    )
    assert res_archived.status_code == 200
    archived_data = res_archived.json()
    assert archived_data["meta"]["total"] == 2
    archived_items = archived_data["data"]
    assert len(archived_items) == 2
    archived_by_id = {item["id"]: item for item in archived_items}

    assert writing_id in archived_by_id
    assert archived_by_id[writing_id]["is_archived"] is True
    assert archived_by_id[writing_id]["draft_id"] == draft_id
    assert archived_by_id[writing_id]["draft_title"] == "NeurIPS Paper"

    assert graph_id in archived_by_id
    assert archived_by_id[graph_id]["is_archived"] is True
    assert archived_by_id[graph_id]["folder_id"] == folder_id
    assert archived_by_id[graph_id]["folder_name"] == "Transformers"

    assert reading_id not in archived_by_id

    # 7. GET /api/v1/sessions?archived_only=true&per_page=1 supports server pagination
    res_page1 = await async_client.get(
        "/api/v1/sessions?archived_only=true&page=1&per_page=1",
        headers=auth_headers,
    )
    assert res_page1.status_code == 200
    page1_data = res_page1.json()
    assert len(page1_data["data"]) == 1
    assert page1_data["meta"]["total"] == 2
    assert page1_data["meta"]["total_pages"] == 2

    # 8. GET /api/v1/sessions?include_archived=true returns all 3 items (backward compatible)
    res_all = await async_client.get(
        "/api/v1/sessions?include_archived=true",
        headers=auth_headers,
    )
    assert res_all.status_code == 200
    all_data = res_all.json()
    assert all_data["meta"]["total"] == 3
    all_by_id = {item["id"]: item for item in all_data["data"]}
    assert reading_id in all_by_id
    assert writing_id in all_by_id
    assert graph_id in all_by_id
    assert all_by_id[writing_id]["draft_title"] == "NeurIPS Paper"
    assert all_by_id[graph_id]["folder_name"] == "Transformers"
