# Unified Assistant UI, Multi-Workspace Chat Threads, Sidebar Cabinet Fix & Session Manager Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unify `/writing` and `/graph` AI assistant panes with `/reading` UX quality, persist multi-thread conversations across Reading/Writing/Graph in PostgreSQL, fix `DashboardTaskbar` bottom-avatar clipping with a Perplexity-style `Recents` workspace filter, and build a Claude-style `/sessions` `"View all"` batch session manager.

**Architecture:** `ResearchSessionModel` (`research_sessions`) acts as the canonical omnichannel thread index via `workspace_type IN ('reading', 'writing', 'graph')`, optional `draft_id`, and optional `folder_id`, preserving complete backward compatibility with existing Reading sessions while storing Writing turns in `draft_messages.thread_id` and Graph turns in a new `graph_messages` table. On the frontend, shared chat primitives under `apps/web/src/components/shared/chat/` provide unified bubble hierarchy, `AcademicMarkdownRenderer` math/table formatting, inward-aligned bottom-right `ModelSelectorPopover`/`ReasoningPopover`, and thread switching, while `DashboardTaskbar` uses true 3-zone flex containment (`flex-1 min-h-0`) and `/sessions` delivers batch multi-select delete/archive.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (async PostgreSQL + SQLite tests), Pydantic v2, React 19, TypeScript, TanStack Query v5, Zustand, Vitest + React Testing Library, Tailwind CSS.

**Spec:** [`docs/superpowers/specs/2026-11-08-omnichannel-sessions-and-provenance-graph-design.md`](../specs/2026-11-08-omnichannel-sessions-and-provenance-graph-design.md)

## Global Constraints

- Apply ONLY the approved omnichannel session & unified assistant UI architecture; DO NOT invent separate incompatible auth/session systems.
- Maintain strict 100% SQLite compatibility in ORM queries alongside PostgreSQL idempotent DDL in `apps/api/src/api/db/init_db.py`.
- Keep all existing `/api/v1/sessions` Reading contracts (including `ETag`/`If-Match` OCC, `viewport_state`, and cascade safety that never deletes underlying PDFs/Drafts) intact so existing Reading tests pass unchanged.
- Preserve accessibility and existing `data-testid` / `aria-label` contracts (`model-selector-btn`, `model-selector-popover`, `toggle-reasoning-btn`, `reasoning-popover`, `graph-assistant-fab`, `taskbar-avatar-btn`).
- Verification Gates after final task: `uv run ruff check apps/api packages/core`, `uv run pytest`, `npm --prefix apps/web run test -- --run`, and `npm --prefix apps/web run build`.

## Review Focus

- **Silent failure mode 1:** `ALTER TABLE` or `CHECK` constraint updates in `init_db.py` crashing existing PostgreSQL deployments or failing on SQLite during `pytest` (`create_all`). Pinned verification: `apps/api/tests/test_omnichannel_sessions_models.py` + inspecting PG `DO $$` idempotent migration syntax in `init_db.py`.
- **Silent failure mode 2:** Deleting a session accidentally cascading to delete a user's `DraftModel` or `DocumentModel`, OR leaving orphan `draft_messages` / `graph_messages` when bulk-deleting. Pinned verification: `apps/api/tests/test_omnichannel_sessions_api.py` asserting batch delete removes `ResearchSessionModel`, `DraftMessageModel`, and `GraphMessageModel` rows while `DraftModel`, `FolderModel`, and `DocumentModel` remain intact.
- **Silent failure mode 3:** `WritingAssistantPane` / `GraphAssistantPane` breaking offline/unauthenticated unit tests that seed `localStorage` without mocking thread APIs, OR `ModelSelectorPopover` overflowing left outside narrow split panes. Pinned verification: `apps/web/src/features/writing/__tests__/WritingAssistantPaneFix.test.tsx`, `apps/web/src/features/wiki/__tests__/GraphAssistantAndSpotlight.test.tsx`, and new multi-thread tests in both features.
- **Silent failure mode 4:** `DashboardTaskbar` scrolling regression clipping `taskbar-avatar-btn` out of the `h-screen` viewport when `Recents` contains 25+ items. Pinned verification: `apps/web/src/features/dashboard/__tests__/TaskbarOmnichannelFilter.test.tsx`.

---

## File Map Overview

- **Backend Models & DB Init:**
  - Modify: `apps/api/src/api/db/models/session.py`, `apps/api/src/api/db/models/draft_message.py`, `apps/api/src/api/db/models/__init__.py`, `apps/api/src/api/db/init_db.py`
  - Create: `apps/api/src/api/db/models/graph_message.py`
- **Backend Schemas, Services & Endpoints:**
  - Modify: `apps/api/src/api/schemas/session.py`, `apps/api/src/api/schemas/draft.py`, `apps/api/src/api/services/session_service.py`, `apps/api/src/api/services/draft_service.py`, `apps/api/src/api/v1/endpoints/sessions.py`, `apps/api/src/api/v1/endpoints/drafts.py`, `apps/api/src/api/v1/endpoints/library.py`
- **Frontend Shared Chat Primitives:**
  - Create: `apps/web/src/components/shared/chat/UnifiedAssistantEmptyState.tsx`, `apps/web/src/components/shared/chat/UnifiedAssistantMessageList.tsx`, `apps/web/src/components/shared/chat/UnifiedAssistantComposer.tsx`, `apps/web/src/components/shared/chat/WorkspaceThreadSwitcher.tsx`, `apps/web/src/components/shared/chat/index.ts`
  - Modify: `apps/web/src/components/shared/ModelSelectorPopover.tsx`
- **Frontend Writing, Graph, Sessions & Taskbar:**
  - Modify: `apps/web/src/types/session.ts`, `apps/web/src/types/dashboard.ts`, `apps/web/src/features/dashboard/api/dashboardApi.ts`, `apps/web/src/features/sessions/api/sessionsApi.ts`, `apps/web/src/features/sessions/hooks/useSessionsQuery.ts`, `apps/web/src/features/dashboard/hooks/useDashboardQueries.ts`, `apps/web/src/features/dashboard/components/DashboardTaskbar.tsx`, `apps/web/src/features/dashboard/components/AppLayout.tsx`, `apps/web/src/app/routes.tsx`
  - Create: `apps/web/src/features/sessions/components/SessionsManagerPage.tsx`
  - Modify: `apps/web/src/features/writing/api/draftsApi.ts`, `apps/web/src/features/writing/stores/useWritingStore.ts`, `apps/web/src/features/writing/components/WritingAssistantPane.tsx`, `apps/web/src/features/writing/components/WritingWorkspace.tsx`
  - Modify: `apps/web/src/features/library/api/libraryApi.ts`, `apps/web/src/features/wiki/stores/useWikiGraphStore.ts`, `apps/web/src/features/wiki/components/GraphAssistantPane.tsx`, `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`

---

### Task 1: Omnichannel Session Schema & PostgreSQL Idempotent DDL

**Files:**
- Modify: `apps/api/src/api/db/models/session.py`
- Modify: `apps/api/src/api/db/models/draft_message.py`
- Create: `apps/api/src/api/db/models/graph_message.py`
- Modify: `apps/api/src/api/db/models/__init__.py`
- Modify: `apps/api/src/api/db/init_db.py`
- Test: `apps/api/tests/test_omnichannel_sessions_models.py`

**Interfaces:**
- Consumes: `ResearchSessionModel`, `DraftMessageModel`, `DraftModel`, `FolderModel`, `UserModel`.
- Produces: Extended `ResearchSessionModel` (`workspace_type`, `draft_id`, `folder_id`), `DraftMessageModel` (`thread_id`), new `GraphMessageModel` (`graph_messages`), and idempotent PostgreSQL column/constraint upgrades in `ensure_database_schema`.

- [ ] **Step 1: Write failing model & cascade tests (`apps/api/tests/test_omnichannel_sessions_models.py`)**

```python
from uuid import uuid4
import pytest
from sqlalchemy import CheckConstraint, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import (
    DraftMessageModel,
    DraftModel,
    FolderModel,
    GraphMessageModel,
    ResearchSessionModel,
    UserModel,
)


def test_research_session_workspace_constraints() -> None:
    table = ResearchSessionModel.__table__
    assert "workspace_type" in table.c
    assert "draft_id" in table.c
    assert "folder_id" in table.c
    checks = {c.name: c for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "ck_research_sessions_workspace_type" in checks
    sql_text = str(checks["ck_research_sessions_workspace_type"].sqltext)
    for ws in ("reading", "writing", "graph"):
        assert ws in sql_text


def test_draft_and_graph_message_thread_fk_columns() -> None:
    assert "thread_id" in DraftMessageModel.__table__.c
    graph_table = GraphMessageModel.__table__
    assert graph_table.name == "graph_messages"
    for col in ("id", "user_id", "thread_id", "folder_id", "role", "content", "spotlight_data", "arxiv_candidates"):
        assert col in graph_table.c


@pytest.mark.asyncio
async def test_omnichannel_thread_cascade_behavior(db_session: AsyncSession) -> None:
    user = UserModel(
        id=uuid4(),
        email=f"omni.{uuid4().hex[:6]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Tester",
    )
    folder = FolderModel(id=uuid4(), user_id=user.id, name="Architecture")
    draft = DraftModel(id=uuid4(), user_id=user.id, title="Paper 1")
    db_session.add_all([user, folder, draft])
    await db_session.flush()

    w_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Writing Thread",
        workspace_type="writing",
        draft_id=draft.id,
    )
    g_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        title="Graph Thread",
        workspace_type="graph",
        folder_id=folder.id,
    )
    db_session.add_all([w_thread, g_thread])
    await db_session.flush()

    w_msg = DraftMessageModel(
        user_id=user.id, draft_id=draft.id, thread_id=w_thread.id, role="user", content="Hello LaTeX"
    )
    g_msg = GraphMessageModel(
        user_id=user.id,
        thread_id=g_thread.id,
        folder_id=folder.id,
        role="assistant",
        content="Graph reply",
        spotlight_data={"node_ids": ["n1"]},
    )
    db_session.add_all([w_msg, g_msg])
    await db_session.flush()

    # Deleting writing thread leaves DraftModel intact
    await db_session.delete(w_thread)
    await db_session.flush()
    assert await db_session.get(DraftModel, draft.id) is not None
    rem_w = (await db_session.execute(select(DraftMessageModel).where(DraftMessageModel.id == w_msg.id))).scalar_one_or_none()
    assert rem_w is None
```

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_omnichannel_sessions_models.py -v`
  Expected: `ImportError: cannot import name 'GraphMessageModel'` or assertion failures on missing `workspace_type`, `draft_id`, `folder_id`, `thread_id`.

- [ ] **Step 3: Implement ORM models and PG DDL upgrades**
  1. In `apps/api/src/api/db/models/session.py`, add on `ResearchSessionModel`:
     - `workspace_type: Mapped[str] = mapped_column(String(20), nullable=False, default="reading")`
     - `draft_id: Mapped[UUID | None] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"), nullable=True, index=True)`
     - `folder_id: Mapped[UUID | None] = mapped_column(ForeignKey("folders.id", ondelete="SET NULL"), nullable=True, index=True)`
     - Extend `__table_args__` with `CheckConstraint("workspace_type IN ('reading', 'writing', 'graph')", name="ck_research_sessions_workspace_type")` and `Index("idx_sessions_user_workspace_archived", "user_id", "workspace_type", "is_archived", "updated_at")`.
     - Ensure `__init__` (if defined) or SQLAlchemy default initializes `workspace_type="reading"` consistently before flush.
  2. In `apps/api/src/api/db/models/draft_message.py`, add `thread_id: Mapped[UUID | None] = mapped_column(ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=True, index=True)` and `Index("idx_draft_messages_thread_time", "thread_id", "created_at")`.
  3. Create `apps/api/src/api/db/models/graph_message.py` defining `GraphMessageModel(IdentifiableTimestampedModel)` mapped to `graph_messages` with `user_id`, `thread_id`, `folder_id`, `role` (`CHECK IN ('user', 'assistant', 'tool')`), `content`, `reasoning_trace`, `tool_calls`, `spotlight_data`, `arxiv_candidates` using `JSONType` (`JSONB().with_variant(JSON(), "sqlite")`), and `Index("idx_graph_messages_thread_time", "thread_id", "created_at")`.
  4. Export `GraphMessageModel` from `apps/api/src/api/db/models/__init__.py`.
  5. In `apps/api/src/api/db/init_db.py` inside the `DO $$` block under `research_sessions` & `draft_messages` & `graph_messages`, add idempotent `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` statements for `workspace_type`, `draft_id`, `folder_id`, `thread_id`, `idx_sessions_user_workspace_archived`, and `ck_research_sessions_workspace_type`.

- [ ] **Step 4: Run model & session baseline tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_omnichannel_sessions_models.py apps/api/tests/test_session_note_models.py -v`
  Expected: All tests PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/api/db/models/session.py apps/api/src/api/db/models/draft_message.py apps/api/src/api/db/models/graph_message.py apps/api/src/api/db/models/__init__.py apps/api/src/api/db/init_db.py apps/api/tests/test_omnichannel_sessions_models.py
  git commit -m "feat(db): extend research_sessions for omnichannel workspaces and add graph_messages"
  ```

---

### Task 2: Unified Session REST API (`workspace_type`, `target_route`, Batch Delete & Archive)

**Files:**
- Modify: `apps/api/src/api/schemas/session.py`
- Modify: `apps/api/src/api/services/session_service.py`
- Modify: `apps/api/src/api/v1/endpoints/sessions.py`
- Test: `apps/api/tests/test_omnichannel_sessions_api.py`

**Interfaces:**
- Consumes: `ResearchSessionModel`, `DraftMessageModel`, `GraphMessageModel`, `SessionTurnModel`.
- Produces:
  - `GET /api/v1/sessions` with `workspace_type: Literal["all", "reading", "writing", "graph"] = "all"`, `draft_id: UUID | None = None`, `folder_id: UUID | None = None`.
  - Enriched `SessionHistoryItem` & `SessionResponseData` with `workspace_type`, `draft_id`, `folder_id`, `target_route`, `message_count`.
  - `POST /api/v1/sessions:batch-delete` (`ids: list[UUID]`) and `POST /api/v1/sessions:batch-archive` (`ids: list[UUID], is_archived: bool`).

- [ ] **Step 1: Write failing API tests (`apps/api/tests/test_omnichannel_sessions_api.py`)**
  Cover:
  1. Creating sessions for `reading`, `writing` (linked to `draft_id`), and `graph` (linked to `folder_id`), verifying `target_route` equals `/reading/{id}`, `/writing/{draft_id}?thread={id}`, and `/graph?folder={folder_id}&thread={id}`.
  2. Querying `GET /api/v1/sessions?workspace_type=writing` returns only writing threads; `workspace_type=all` returns all three.
  3. `POST /api/v1/sessions:batch-delete` deletes selected session IDs across all workspaces, ignores/forbids other users' session IDs (only deletes owned IDs and returns `deleted_count`), and verifies `DraftModel` remains untouched.
  4. `POST /api/v1/sessions:batch-archive` archives & unarchives multiple sessions cleanly.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_omnichannel_sessions_api.py -v`
  Expected: FAIL (422 / 404 / AssertionError on missing `workspace_type`, `target_route`, `:batch-delete`).

- [ ] **Step 3: Implement schemas, service helpers, and session endpoints**
  1. In `apps/api/src/api/schemas/session.py`:
     - Define `WorkspaceType = Literal["reading", "writing", "graph"]`.
     - Add `workspace_type: WorkspaceType = "reading"`, `draft_id: UUID | None = None`, `folder_id: UUID | None = None` to `SessionCreateRequest`.
     - Add `workspace_type: WorkspaceType = "reading"`, `draft_id: UUID | None = None`, `folder_id: UUID | None = None`, `target_route: str | None = None`, `message_count: int = 0` to `SessionHistoryItem` and `SessionResponseData`.
     - Add `SessionBatchDeleteRequest(ids: list[UUID] = Field(..., min_length=1, max_length=200))`, `SessionBatchArchiveRequest(ids: list[UUID] = Field(..., min_length=1, max_length=200), is_archived: bool = True)`, and `SessionBatchActionResponse(affected_count: int, ids: list[UUID])`.
  2. Add helper `compute_target_route(session: ResearchSessionModel) -> str`:
     - If `workspace_type == "writing"` and `session.draft_id`: `/writing/{session.draft_id}?thread={session.id}`.
     - If `workspace_type == "graph"`: `/graph?folder={session.folder_id or 'all'}&thread={session.id}`.
     - Otherwise: `/reading/{session.id}`.
  3. In `apps/api/src/api/services/session_service.py`:
     - Update `create_session(...)` to validate ownership of `draft_id` / `folder_id` when supplied, persist `workspace_type`, `draft_id`, `folder_id`, and skip `initial_document_ids` enforcement cleanly for non-reading sessions.
     - Update `list_sessions(...)` with optional filters `workspace_type`, `draft_id`, `folder_id` (`workspace_type="all"` skips filter; `"reading"`/`"writing"`/`"graph"` filters exact match), returning per-session message counts aggregated across `SessionTurnModel`, `DraftMessageModel`, and `GraphMessageModel`.
     - Implement `batch_delete_sessions(user_id, session_ids)` and `batch_archive_sessions(user_id, session_ids, is_archived)` using parameterized `SELECT`/`DELETE`/`UPDATE` scoped strictly by `user_id`.
  4. In `apps/api/src/api/v1/endpoints/sessions.py`:
     - Expose query params `workspace_type`, `draft_id`, `folder_id` on `GET /api/v1/sessions` (keeping `workspace_type: Literal["all", "reading", "writing", "graph"] = Query(default="all")`).
     - Register `POST /api/v1/sessions:batch-delete` and `POST /api/v1/sessions:batch-archive` (before parameterized `/{id}` routes if needed by FastAPI path matching — verify route ordering!).

- [ ] **Step 4: Run tests to verify pass and backward compatibility**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_omnichannel_sessions_api.py apps/api/tests/test_session_tabs_and_viewport.py -v`
  Expected: All tests PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/api/schemas/session.py apps/api/src/api/services/session_service.py apps/api/src/api/v1/endpoints/sessions.py apps/api/tests/test_omnichannel_sessions_api.py
  git commit -m "feat(api): support omnichannel workspace filtering and batch session actions"
  ```

---

### Task 3: Writing & Graph Multi-Thread Chat APIs & Persistence (`/drafts/{id}/threads`, `/library/graph/threads`)

**Files:**
- Modify: `apps/api/src/api/schemas/draft.py`
- Modify: `apps/api/src/api/services/draft_service.py`
- Modify: `apps/api/src/api/v1/endpoints/drafts.py`
- Modify: `apps/api/src/api/v1/endpoints/library.py`
- Test: `apps/api/tests/test_workspace_chat_threads_api.py`

**Interfaces:**
- Consumes: `ResearchSessionModel`, `DraftMessageModel`, `GraphMessageModel`, `LatexCoauthorAgent`, `GraphAgent`.
- Produces:
  - `GET /api/v1/drafts/{id}/threads`, `POST /api/v1/drafts/{id}/threads`, `GET /api/v1/drafts/{id}/threads/{thread_id}/messages`.
  - Updated `POST /api/v1/drafts/{id}/chat:stream` accepting `thread_id: UUID | None`, emitting `event: thread`, persisting messages under `thread_id`, and bumping `ResearchSessionModel.updated_at`.
  - `GET /api/v1/library/graph/threads`, `POST /api/v1/library/graph/threads`, `GET /api/v1/library/graph/threads/{thread_id}/messages`.
  - Updated `POST /api/v1/library/graph/chat:stream` accepting `thread_id: UUID | None`, emitting `event: thread`, and persisting turns (`content`, `reasoning_trace`, `tool_calls`, `spotlight_data`, `arxiv_candidates`) into `graph_messages`.

- [ ] **Step 1: Write failing endpoint tests (`apps/api/tests/test_workspace_chat_threads_api.py`)**
  Cover:
  1. Creating 2 distinct Writing threads (`"Outline Draft"`, `"Fix BibTeX"`) under 1 draft via `POST /api/v1/drafts/{id}/threads`, listing them via `GET /api/v1/drafts/{id}/threads`, and verifying isolated message retrieval via `GET /api/v1/drafts/{id}/threads/{thread_id}/messages`.
  2. Calling `POST /api/v1/drafts/{id}/chat:stream` without `thread_id` auto-creates a `workspace_type="writing"` thread, emits `event: thread`, and persists user + assistant messages.
  3. Creating/listing Graph threads via `POST /api/v1/library/graph/threads` and `GET /api/v1/library/graph/threads?folder_id=...`.
  4. Streaming via `POST /api/v1/library/graph/chat:stream` persists user + assistant + `spotlight_data` + `arxiv_candidates` to `graph_messages`, retrievable via `GET /api/v1/library/graph/threads/{thread_id}/messages`.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_workspace_chat_threads_api.py -v`
  Expected: 404 / 422 failures on unimplemented thread endpoints.

- [ ] **Step 3: Implement Writing & Graph thread endpoints and SSE persistence**
  1. In `apps/api/src/api/schemas/draft.py`:
     - Add `thread_id: UUID | None = None` to `DraftChatStreamRequest`.
     - Add `DraftThreadCreateRequest(title: str | None = None)`, `DraftMessageItem(id, thread_id, role, content, tool_calls, compile_attempts, created_at)`.
  2. In `apps/api/src/api/services/draft_service.py`:
     - Update `stream_chat_assist(..., thread_id: UUID | None = None)`:
       - Resolve existing owned `ResearchSessionModel(workspace_type="writing", draft_id=draft_id)` if `thread_id` passed, else create one with title `f"{draft.title} — {message[:48]}"` and yield `{"event": "thread", "data": {"thread_id": str(thread.id), "title": thread.title, "workspace_type": "writing"}}` immediately before running agent!
       - Store `thread_id=thread.id` on both user and assistant `DraftMessageModel` rows and update `thread.updated_at = datetime.now(UTC)`.
     - Add `list_draft_threads`, `create_draft_thread`, `list_thread_messages` methods.
  3. In `apps/api/src/api/v1/endpoints/drafts.py`:
     - Pass `thread_id=request.thread_id` in `chat_stream`.
     - Add `GET /{id}/threads`, `POST /{id}/threads`, `GET /{id}/threads/{thread_id}/messages`.
  4. In `apps/api/src/api/v1/endpoints/library.py`:
     - Add `thread_id: UUID | None = None` to `GraphChatStreamRequest` and `GraphThreadCreateRequest(title: str | None = None, folder_id: UUID | None = None)`.
     - Implement `GET /graph/threads`, `POST /graph/threads`, `GET /graph/threads/{thread_id}/messages`.
     - In `stream_graph_chat`: auto-resolve/create `ResearchSessionModel(workspace_type="graph", folder_id=request.folder_id)`, yield `event: thread` first, buffer `delta`/`reasoning`/`tool_call`/`graph_spotlight`/`observation(search_academic_web_arxiv)` during the generator, and persist both user and assistant `GraphMessageModel` rows inside an isolated commit/flush once the stream completes, bumping `thread.updated_at`.
     - Important: Guard DB persistence inside `finally` / non-cancelled completion cleanly so aborted test generators or SQLite transactions commit cleanly without leaking detached session errors.

- [ ] **Step 4: Run tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar && uv run pytest apps/api/tests/test_workspace_chat_threads_api.py -v`
  Expected: All tests PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/api/schemas/draft.py apps/api/src/api/services/draft_service.py apps/api/src/api/v1/endpoints/drafts.py apps/api/src/api/v1/endpoints/library.py apps/api/tests/test_workspace_chat_threads_api.py
  git commit -m "feat(api): add persistent multi-thread chat APIs for Writing and Graph workspaces"
  ```

---

### Task 4: Shared Unified Assistant UI Primitives (`UnifiedAssistantMessageList`, `UnifiedAssistantComposer`, `WorkspaceThreadSwitcher`)

**Files:**
- Modify: `apps/web/src/components/shared/ModelSelectorPopover.tsx`
- Create: `apps/web/src/components/shared/chat/UnifiedAssistantEmptyState.tsx`
- Create: `apps/web/src/components/shared/chat/UnifiedAssistantMessageList.tsx`
- Create: `apps/web/src/components/shared/chat/UnifiedAssistantComposer.tsx`
- Create: `apps/web/src/components/shared/chat/WorkspaceThreadSwitcher.tsx`
- Create: `apps/web/src/components/shared/chat/index.ts`
- Test: `apps/web/src/components/shared/chat/__tests__/UnifiedAssistantPrimitives.test.tsx`

**Interfaces:**
- Consumes: `AcademicMarkdownRenderer`, `TypingWaveIndicator`, `ModelSelectorPopover`, `ReasoningPopover`, `useDashboardStore`.
- Produces: Reusable chat presentation layer implementing exact `/reading` (`DashboardChatStreamView` + `DashboardChatInputBox`) spacing, soft bordered user bubbles, collapsible `Suy luận` accordion, ReAct tool badges, `<AcademicMarkdownRenderer />` math/table formatting, inward-aligned popovers (`max-w-[calc(100vw-2rem)]`, `align="right"` default for right-hand buttons), and accessible `sendAriaLabel` prop.

- [ ] **Step 1: Write failing component unit tests (`apps/web/src/components/shared/chat/__tests__/UnifiedAssistantPrimitives.test.tsx`)**
  Assert:
  1. `UnifiedAssistantEmptyState` renders 2x2 prompt cards (`empty-hint-chip-0..3`) and triggers `onSelectPrompt(prompt)` when clicked.
  2. `UnifiedAssistantMessageList` renders soft white/charcoal user bubbles (`!className.includes("bg-[#c15f3e]")`), renders assistant response via `<AcademicMarkdownRenderer />` (verifying `$...$` / KaTeX elements and code blocks, NEVER raw text), renders collapsible `Suy luận` (`reasoning-accordion`), tool badges, optional extra slot (`renderMessageExtras`), and copy button.
  3. `UnifiedAssistantComposer` places `model-selector-btn` (`data-testid="model-selector-btn"`) and `toggle-reasoning-btn` (`data-testid="toggle-reasoning-btn"`) in the bottom-right control group alongside Send (`aria-label={sendAriaLabel}`), defaulting popovers to `align="right"` so they open rightward-anchored inward over split panes without colliding left.
  4. `WorkspaceThreadSwitcher` lists threads and triggers `onSelectThread` / `onNewThread`.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/components/shared/chat/__tests__/UnifiedAssistantPrimitives.test.tsx --run`
  Expected: FAIL (`Failed to resolve import ...`).

- [ ] **Step 3: Implement shared chat primitives & responsive popover safety**
  1. Update `apps/web/src/components/shared/ModelSelectorPopover.tsx` line 173 so width is `w-80 max-w-[min(320px,calc(100vw-24px))]`, preventing viewport overflow on narrow panes regardless of alignment.
  2. Create `UnifiedAssistantEmptyState.tsx`: clean sparkle badge, title, subtitle, 2x2 prompt card grid (`data-testid="empty-hint-chip-${idx}"`).
  3. Create `UnifiedAssistantMessageList.tsx`: accepts normalized `UnifiedChatMessage[]` (`id, role, content, thought?, toolCalls?, isStreaming?`), `renderMessageExtras?(msg)`, `assistantName`, `emptyStateProps`, `onWikilinkClick?`. Uses identical `/reading` styling:
     - User bubble: `bg-white dark:bg-[#252320] border border-[#e8e4dc] dark:border-[#38342c] text-ink dark:text-zinc-100 rounded-2xl rounded-tr-xs shadow-xs`
     - Assistant body: compact sparkle avatar + collapsible `<details data-testid="reasoning-accordion">` + ReAct tool pills + `<AcademicMarkdownRenderer content={msg.content} onWikilinkClick={onWikilinkClick} />` + Copy action button.
  4. Create `UnifiedAssistantComposer.tsx`: matches `DashboardChatInputBox` rounded-3xl pill (`bg-[#fbf9f5] dark:bg-[#212120] border-[#e5dfd4] dark:border-[#38342e]`), optional quick-chips slot above pill (`quickActionsSlot`), auto-resize textarea, bottom-left slot (`leftToolbarSlot`), bottom-right `[ModelSelectorPopover(align={popoverAlign}), ReasoningPopover(align={popoverAlign}), Send/Stop circular button(aria-label={sendAriaLabel || "Gửi yêu cầu"})]`.
  5. Create `WorkspaceThreadSwitcher.tsx`: compact dropdown button showing current thread title + message count, popover list of prior threads in the current Draft/Folder, and `+ Cuộc hội thoại mới` CTA.

- [ ] **Step 4: Run tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/components/shared/chat/__tests__/UnifiedAssistantPrimitives.test.tsx --run`
  Expected: PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/components/shared/ModelSelectorPopover.tsx apps/web/src/components/shared/chat
  git commit -m "feat(ui): create unified assistant chat primitives matching reading workspace"
  ```

---

### Task 5: `/writing` Assistant UI Upgrade, Model Popover Fix & Multi-Thread Persistence

**Files:**
- Modify: `apps/web/src/features/writing/api/draftsApi.ts`
- Modify: `apps/web/src/features/writing/stores/useWritingStore.ts`
- Modify: `apps/web/src/features/writing/components/WritingAssistantPane.tsx`
- Modify: `apps/web/src/features/writing/components/WritingWorkspace.tsx`
- Create: `apps/web/src/features/writing/__tests__/WritingAssistantPaneMultiThread.test.tsx`

**Interfaces:**
- Consumes: `UnifiedAssistantMessageList`, `UnifiedAssistantComposer`, `WorkspaceThreadSwitcher`, `/api/v1/drafts/{id}/threads`.
- Produces: `/writing` assistant pane with `<AcademicMarkdownRenderer />`, right-aligned Model + Reasoning controls (never overflowing onto PDF preview), thread switching (`?thread=` URL sync), and PostgreSQL message hydration.

- [ ] **Step 1: Write failing tests (`apps/web/src/features/writing/__tests__/WritingAssistantPaneMultiThread.test.tsx`)**
  Assert:
  1. Assistant responses containing `$$E=mc^2$$` or ````latex` blocks render through `<AcademicMarkdownRenderer />` (HTML contains KaTeX/formatted code block rather than flat whitespace pre-wrap).
  2. Clicking `model-selector-btn` renders `model-selector-popover` with `align="right"` (`right-0` class, NOT `left-0`) inside the bottom-right composer bar.
  3. Clicking `+ Cuộc hội thoại mới` creates/clears a new Writing thread via `draftsApi.createDraftThread` and clears visible messages while keeping old thread selectable in switcher.
  4. When mounted with `threadId` (from URL `?thread=...`), `WritingAssistantPane` hydrates turns via `draftsApi.listThreadMessages`.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/writing/__tests__/WritingAssistantPaneMultiThread.test.tsx --run`
  Expected: FAIL.

- [ ] **Step 3: Upgrade `draftsApi`, store, `WritingAssistantPane`, and `WritingWorkspace`**
  1. In `apps/web/src/features/writing/api/draftsApi.ts`:
     - Add `listDraftThreads(draftId)`, `createDraftThread(draftId, title?)`, `listThreadMessages(draftId, threadId)`.
     - Extend `streamDraftChat(..., options)` to pass `thread_id?: string | null` and invoke `onThreadCreated?(payload: { thread_id: string; title: string })` on `event: thread`.
  2. In `useWritingStore.ts`: add `activeThreadId: string | null`, `setActiveThreadId`, reset on draft switch unless explicitly navigated with `?thread=`.
  3. In `WritingWorkspace.tsx`: read `useSearchParams().get("thread")`, sync to `activeThreadId`, and invalidate `["sessions", "list"]` whenever a new thread is created/completed so Sidebar `Recents` updates live.
  4. In `WritingAssistantPane.tsx`:
     - Replace legacy flat message rendering (`whitespace-pre-wrap`) with `<UnifiedAssistantMessageList assistantName="Co-Author AI" ... />`.
     - Replace cramped bottom-left `ModelSelectorPopover` bar with `<UnifiedAssistantComposer popoverAlign="right" quickActionsSlot={latexQuickChips} ... />`.
     - Add `<WorkspaceThreadSwitcher />` in the top pane header alongside `Hoàn tác` undo button and close button.
     - Preserve existing localStorage fallback key (`verischolar_writing_chat_${draftId}`) ONLY when API threads are empty/offline so existing `WritingAssistantPane*.test.tsx` tests pass 100%!

- [ ] **Step 4: Run all Writing tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/writing --run`
  Expected: All existing & new Writing tests PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/features/writing
  git commit -m "feat(writing): upgrade assistant pane to unified markdown UX and multi-thread persistence"
  ```

---

### Task 6: `/graph` Assistant UI Upgrade, FAB Restoration & Multi-Thread Persistence

**Files:**
- Modify: `apps/web/src/features/library/api/libraryApi.ts`
- Modify: `apps/web/src/features/wiki/stores/useWikiGraphStore.ts`
- Modify: `apps/web/src/features/wiki/components/GraphAssistantPane.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Create: `apps/web/src/features/wiki/__tests__/GraphAssistantMultiThread.test.tsx`

**Interfaces:**
- Consumes: `UnifiedAssistantMessageList`, `UnifiedAssistantComposer`, `WorkspaceThreadSwitcher`, `/api/v1/library/graph/threads`.
- Produces: Calm `/reading`-grade Graph Assistant pane using `<AcademicMarkdownRenderer />` (with clickable `[[wikilink]]` resolution), empty state 2x2 prompt cards (replacing forced welcome bubble), bottom-right Model + Reasoning controls, collapsible `X` + `graph-assistant-fab`, and multi-thread DB persistence per folder scope.

- [ ] **Step 1: Write failing tests (`apps/web/src/features/wiki/__tests__/GraphAssistantMultiThread.test.tsx`)**
  Assert:
  1. Empty state displays `empty-hint-chip-0..3` instead of a pre-populated mock assistant greeting bubble.
  2. Assistant content containing math `$O(N^2)$` and `[[transformer]]` renders cleanly via `<AcademicMarkdownRenderer />` (triggers `onOpenWikiSlug("transformer")` when `[[transformer]]` clicked).
  3. Switching threads via `WorkspaceThreadSwitcher` loads messages from `libraryApi.listGraphThreadMessages` and updates active thread.
  4. User message bubble uses calm bordered surface rather than harsh orange `bg-[#c15f3e]`.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/wiki/__tests__/GraphAssistantMultiThread.test.tsx --run`
  Expected: FAIL.

- [ ] **Step 3: Refactor `libraryApi`, `useWikiGraphStore`, `GraphAssistantPane`, and `WikiGraphWorkspaceView`**
  1. In `apps/web/src/features/library/api/libraryApi.ts`:
     - Add `listGraphThreads(folderId?)`, `createGraphThread(title?, folderId?)`, `listGraphThreadMessages(threadId)`, and `streamGraphChat` supporting `thread_id` & `event: thread`.
  2. In `useWikiGraphStore.ts`: add `activeThreadId`, `setActiveThreadId`, `pendingAssistantPrompt` (allowing Wiki `PaperLineageDossier` formula buttons in Plan 2 to send prompts directly into `GraphAssistantPane`).
  3. In `GraphAssistantPane.tsx`:
     - Remove hardcoded `"welcome-1"` initial message (`initialMessages` empty unless loaded from DB or `localStorage` fallback).
     - Use `<UnifiedAssistantEmptyState />` (4 Graph discovery prompts: tìm đường tiến hóa Attention, phát hiện khoảng trống nghiên cứu, so sánh các phương pháp, tìm paper trên arXiv).
     - Render messages through `<UnifiedAssistantMessageList />` with `<AcademicMarkdownRenderer onWikilinkClick={...} />`, placing spotlight badge (`Đã nổi bật N nút`) and ArXiv import candidate cards in `renderMessageExtras`.
     - Replace tiny `<textarea>` + orange `"Gửi"` button and crowded top header popovers with `<UnifiedAssistantComposer sendAriaLabel="Gửi yêu cầu" placeholder="Hỏi về đồ thị tri thức, tác giả, xu hướng nghiên cứu..." />`, keeping `WorkspaceThreadSwitcher` + Close `X` button in the sleek header.
     - Keep `localStorage` read/write (`verischolar_graph_chat_${folderId}`) synchronized as fallback so `GraphAssistantAndSpotlight.test.tsx` passes cleanly!
  4. Ensure `WikiGraphWorkspaceView.tsx` preserves floating `data-testid="graph-assistant-fab"` when `isAssistantOpen === false` and syncs `?thread=` query param.

- [ ] **Step 4: Run all Wiki & Graph tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/wiki --run`
  Expected: Both `GraphAssistantAndSpotlight.test.tsx` and `GraphAssistantMultiThread.test.tsx` PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/features/library/api/libraryApi.ts apps/web/src/features/wiki
  git commit -m "feat(graph): overhaul GraphAssistantPane UX, wikilink markdown, and multi-thread history"
  ```

---

### Task 7: Sidebar 3-Zone Cabinet Fix, Perplexity `Recents` Filter & Workspace Routing (`DashboardTaskbar`)

**Files:**
- Modify: `apps/web/src/types/session.ts`
- Modify: `apps/web/src/types/dashboard.ts`
- Modify: `apps/web/src/features/dashboard/api/dashboardApi.ts`
- Modify: `apps/web/src/features/sessions/api/sessionsApi.ts`
- Modify: `apps/web/src/features/sessions/hooks/useSessionsQuery.ts`
- Modify: `apps/web/src/features/dashboard/hooks/useDashboardQueries.ts`
- Modify: `apps/web/src/features/dashboard/components/DashboardTaskbar.tsx`
- Modify: `apps/web/src/features/dashboard/components/AppLayout.tsx`
- Create: `apps/web/src/features/dashboard/__tests__/TaskbarOmnichannelFilter.test.tsx`

**Interfaces:**
- Consumes: `GET /api/v1/sessions?workspace_type=...`, `useAuthStore`, `useDashboardStore`.
- Produces: Fixed flex cabinet sidebar guaranteeing bottom Avatar Bar visibility, Perplexity-style `Recents` workspace filter menu (`All | Reading | Writing | Graph | Archived`), workspace icon badge per item, pinned `"View all"` link to `/sessions`, and workspace-aware session navigation.

- [ ] **Step 1: Write failing Taskbar tests (`apps/web/src/features/dashboard/__tests__/TaskbarOmnichannelFilter.test.tsx`)**
  Assert:
  1. Top wrapper has `flex-1 min-h-0 flex flex-col`, session list container uses `flex-1 min-h-0 overflow-y-auto` without hardcoded `max-h-[calc(100vh-340px)]`, and bottom `taskbar-avatar-btn` renders with `shrink-0` even with 40 sessions.
  2. Clicking Perplexity `recents-filter-btn` opens menu with `All`, `Reading`, `Writing`, `Graph`, `Archived`; selecting `Writing` filters list exclusively to writing sessions.
  3. Clicking a Writing session navigates to `/writing/{draft_id}?thread={id}`; clicking a Graph session navigates to `/graph?folder={folder_id}&thread={id}`; clicking a Reading session navigates to `/reading/{id}`.
  4. `"View all"` link renders pinned below Recents list pointing to `/sessions`.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/dashboard/__tests__/TaskbarOmnichannelFilter.test.tsx --run`
  Expected: FAIL.

- [ ] **Step 3: Implement session client types, cabinet layout fix, and Perplexity filter**
  1. Update `apps/web/src/types/session.ts`, `dashboard.ts`, `dashboardApi.ts`, and `sessionsApi.ts`:
     - Add `workspace_type?: "reading" | "writing" | "graph"`, `draft_id?: string | null`, `folder_id?: string | null`, `target_route?: string`.
     - Pass `workspace_type` query param in BOTH `dashboardApi.listSessions` (powering `useDashboardSessions` in `AppLayout`) and `sessionsApi.listSessions` (powering `/sessions`), defaulting `"all"` in Taskbar/SessionsManager.
     - Ensure `WritingWorkspace` & `GraphAssistantPane` invalidate both `SESSION_QUERY_KEYS.lists()` and `DASHBOARD_QUERY_KEYS.allSessions` when creating/updating threads.
     - Add `batchDeleteSessions(ids: string[])` and `batchArchiveSessions(ids: string[], isArchived: boolean)` to `sessionsApi`.
  2. In `apps/web/src/features/dashboard/components/DashboardTaskbar.tsx`:
     - Replace outer top `<div className="flex flex-col w-full">` with `<div className="flex-1 min-h-0 flex flex-col w-full overflow-hidden">`.
     - Replace expanded Recents wrapper (`max-h-[calc(100vh-280px)]` & `max-h-[calc(100vh-340px)]`) with `isExpanded ? "flex-1 min-h-0 flex flex-col opacity-100" : "h-0 opacity-0 pointer-events-none overflow-hidden"` and scroll list container `flex-1 min-h-0 overflow-y-auto px-2 pt-1 pb-1 space-y-1 scrollbar-none`.
     - Replace single `View archived` toggle with Perplexity-style `Recents` header + right-aligned Filter trigger (`data-testid="recents-filter-btn"`) opening compact popover: `All`, `Reading`, `Writing`, `Graph`, divider, `Archived` (`lucide` check mark on active option).
     - Render workspace micro-icon (`BookOpen` for reading, `PenTool` for writing, `Network` for graph) beside each session title.
     - Render pinned `<Link to="/sessions" data-testid="recents-view-all-link">View all</Link>` in `shrink-0` footer strip right above the Avatar section divider.
  3. Update `AppLayout.tsx` session navigation handler to honor `session.target_route` or switch on `session.workspace_type` (`writing` -> `/writing/${session.draft_id}?thread=${session.id}`, `graph` -> `/graph?folder=${session.folder_id ?? "all"}&thread=${session.id}`, default `/reading/${session.id}`).

- [ ] **Step 4: Run all Dashboard Taskbar tests**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/dashboard/__tests__/DashboardTaskbar.test.tsx src/features/dashboard/components/__tests__/TaskbarAndAvatarRefinements.test.tsx src/features/dashboard/__tests__/TaskbarOmnichannelFilter.test.tsx --run`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/types apps/web/src/features/sessions/api/sessionsApi.ts apps/web/src/features/sessions/hooks/useSessionsQuery.ts apps/web/src/features/dashboard
  git commit -m "feat(sidebar): fix cabinet flex overflow, add Perplexity workspace filter and routing"
  ```

---

### Task 8: Claude-Style `"View all"` Session Manager Page (`/sessions`)

**Files:**
- Create: `apps/web/src/features/sessions/components/SessionsManagerPage.tsx`
- Modify: `apps/web/src/features/sessions/hooks/useSessionsQuery.ts`
- Modify: `apps/web/src/app/routes.tsx`
- Create: `apps/web/src/features/sessions/__tests__/SessionsManagerPage.test.tsx`

**Interfaces:**
- Consumes: `sessionsApi.listSessions`, `sessionsApi.batchDeleteSessions`, `sessionsApi.batchArchiveSessions`, `useNavigate`.
- Produces: Dedicated `/sessions` route inside `AppLayout` matching Claude's `"Chats and tasks"` batch management UX (`Select`, checkboxes, `Select all` / `Deselect all`, counter, bulk Archive & Delete with confirmation modal).

- [ ] **Step 1: Write failing tests (`apps/web/src/features/sessions/__tests__/SessionsManagerPage.test.tsx`)**
  Assert:
  1. Renders workspace filter pills (`Tất cả`, `Reading`, `Writing`, `Graph`, `Đã lưu trữ`) and live search input filtering rows by title.
  2. Clicking `Select` button enters selection mode (`role="checkbox"` appears per row).
  3. Clicking `Select all` selects all visible rows, displays `"{N} selected"` & toggles button label to `Deselect all`.
  4. Clicking bulk Delete opens confirmation modal and confirms by calling `sessionsApi.batchDeleteSessions(selectedIds)` + clearing selection.
  5. Clicking a session row in normal mode navigates to its workspace `target_route`.

- [ ] **Step 2: Run test to verify failure**
  Run: `cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar/apps/web && npm run test -- src/features/sessions/__tests__/SessionsManagerPage.test.tsx --run`
  Expected: FAIL (`Failed to resolve import`).

- [ ] **Step 3: Implement `SessionsManagerPage` and `/sessions` route**
  1. Add `useBatchDeleteSessionsMutation` and `useBatchArchiveSessionsMutation` in `useSessionsQuery.ts` invalidating `SESSION_QUERY_KEYS.lists()`.
  2. Build `SessionsManagerPage.tsx`:
     - Clean max-w-4xl centered editorial layout on `#faf9f5` / `dark:#181715`:
       - Header mode A (default): `"Phiên nghiên cứu & Trao đổi"` + Search input + Filter tabs + `[Select]` button + `[+ Phiên mới]`.
       - Header mode B (`isSelectionMode === true`): `"{selectedIds.size} đã chọn"` + `[Select all / Deselect all]` button + Archive icon button + Delete trash icon button (`text-rose-500`) + `[✕]` exit button.
     - Rows show optional checkbox (when `isSelectionMode`), workspace pill badge (`Reading` / `Writing` / `Graph`), session title, timestamp, and row `...` action menu (`Mở`, `Đổi tên`, `Lưu trữ / Khôi phục`, `Xóa`).
     - Batch Delete Confirmation Dialog clearly listing count and stating that underlying PDFs/Drafts remain safe.
  3. Add `{ path: "/sessions", element: <SessionsManagerPage /> }` under `AppLayout` children in `apps/web/src/app/routes.tsx`.

- [ ] **Step 4: Run Sessions Manager tests & Full Pillar A Verification Gates**
  Run:
  ```bash
  cd /home/dammanhdungvn/Downloads/Workspace/VeriScholar
  uv run ruff check apps/api packages/core
  uv run pytest
  npm --prefix apps/web run test -- --run
  npm --prefix apps/web run build
  ```
  Expected: Ruff clean (0 errors), all Pytest suites PASS, all Vitest suites PASS, production Vite build PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/web/src/features/sessions apps/web/src/app/routes.tsx
  git commit -m "feat(sessions): add Claude-style /sessions View All batch session manager"
  ```
