import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { sessionsApi } from "../api/sessionsApi";
import { SessionsManagerPage } from "../components/SessionsManagerPage";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";

function renderHub() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <SessionsManagerPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("SessionsManagerPage systematic bugfixes", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("sends valid versioned ETag ('v7' / 'v3') instead of '*' when renaming projects and threads, and catches rename errors without unhandled rejections", async () => {
    vi.spyOn(sessionsApi, "getSessionsHub").mockResolvedValue({
      data: [
        {
          id: "read-proj-1",
          workspace_type: "reading",
          title: "FlashAttention Study",
          version: 7,
          paper_count: 2,
          note_count: 1,
          thread_count: 1,
          is_archived: false,
          updated_at: "2026-11-29T10:00:00Z",
          threads: [],
        },
        {
          id: "notes-bucket-1",
          workspace_type: "notes",
          title: "Study Studio",
          version: 1,
          paper_count: 2,
          note_count: 5,
          thread_count: 1,
          is_archived: false,
          updated_at: "2026-11-29T11:00:00Z",
          threads: [
            {
              id: "notes-thread-1",
              session_id: "notes-bucket-1",
              title: "Old Notes Thread",
              version: 3,
              turn_count: 4,
              is_archived: false,
              created_at: "2026-11-29T10:00:00Z",
              updated_at: "2026-11-29T11:00:00Z",
            },
          ],
        },
      ],
      meta: {
        total: 2,
        page: 1,
        per_page: 15,
        total_pages: 1,
        request_id: "r1",
        timestamp: "2026-11-29T11:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    const updateSpy = vi
      .spyOn(sessionsApi, "updateSessionMetadata")
      .mockResolvedValueOnce({
        data: {
          id: "read-proj-1",
          title: "FlashAttention v2 Study",
          document_ids: [],
          viewport_state: { page: 1, zoom_ratio: 1, scroll_top: 0 },
          active_tab: "chat",
          is_archived: false,
          version: 8,
          created_at: "2026-11-29T10:00:00Z",
          updated_at: "2026-11-29T11:00:00Z",
        },
        etag: '"v8"',
        headers: new Headers({ ETag: '"v8"' }),
      })
      .mockRejectedValueOnce(new Error("Simulated network error"));

    renderHub();

    const readHeader = await screen.findByTestId("project-header-read-proj-1");
    fireEvent.click(within(readHeader).getByLabelText("Rename"));

    const projInput = screen.getByTestId("project-rename-input-read-proj-1");
    fireEvent.change(projInput, { target: { value: "FlashAttention v2 Study" } });
    fireEvent.keyDown(projInput, { key: "Enter" });

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        "read-proj-1",
        "FlashAttention v2 Study",
        "v7"
      );
    });

    // Expand Study Studio and rename notes thread (simulating rejection -> no uncaught error)
    fireEvent.click(screen.getByTestId("project-expand-notes-bucket-1"));
    const threadRow = await screen.findByTestId("thread-row-notes-thread-1");
    fireEvent.click(within(threadRow).getByLabelText("Rename"));

    const threadInput = screen.getByTestId("thread-rename-input-notes-thread-1");
    fireEvent.change(threadInput, { target: { value: "Updated Notes Thread" } });
    fireEvent.keyDown(threadInput, { key: "Enter" });

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        "notes-thread-1",
        "Updated Notes Thread",
        "v3"
      );
    });
  });

  it("preserves server-matched Reading projects when searching by attached paper title", async () => {
    vi.spyOn(sessionsApi, "getSessionsHub").mockImplementation(async (params) => {
      if (params?.q === "Self-RAG") {
        return {
          data: [
            {
              id: "read-paper-match",
              workspace_type: "reading",
              title: "Cross-Paper Memory Chain",
              version: 2,
              paper_count: 3,
              note_count: 0,
              thread_count: 1,
              is_archived: false,
              updated_at: "2026-11-29T10:00:00Z",
              threads: [
                {
                  id: "th-1",
                  session_id: "read-paper-match",
                  title: "General Discussion",
                  turn_count: 5,
                  created_at: "2026-11-29T10:00:00Z",
                  updated_at: "2026-11-29T10:00:00Z",
                },
              ],
            },
          ],
          meta: {
            total: 1,
            page: 1,
            per_page: 15,
            total_pages: 1,
            request_id: "r2",
            timestamp: "2026-11-29T10:00:00Z",
          },
          links: { first: "", prev: null, self: "", next: null, last: "" },
        };
      }
      return {
        data: [],
        meta: {
          total: 0,
          page: 1,
          per_page: 15,
          total_pages: 0,
          request_id: "r0",
          timestamp: "2026-11-29T10:00:00Z",
        },
        links: { first: "", prev: null, self: "", next: null, last: "" },
      };
    });

    renderHub();

    const searchInput = await screen.findByPlaceholderText("Search sessions...");
    fireEvent.change(searchInput, { target: { value: "Self-RAG" } });

    expect(await screen.findByText("Cross-Paper Memory Chain")).toBeInTheDocument();
  });

  it("renders Restore action and hides active threads inside Archived tab when only a child thread is archived", async () => {
    vi.spyOn(sessionsApi, "getSessionsHub").mockResolvedValue({
      data: [
        {
          id: "notes-bucket-arch",
          workspace_type: "notes",
          title: "Study Studio",
          version: 1,
          paper_count: 1,
          note_count: 1,
          thread_count: 2,
          is_archived: false,
          updated_at: "2026-11-29T12:00:00Z",
          threads: [
            {
              id: "th-archived",
              session_id: "notes-bucket-arch",
              title: "Archived Study Thread",
              version: 2,
              turn_count: 3,
              is_archived: true,
              created_at: "2026-11-29T10:00:00Z",
              updated_at: "2026-11-29T11:00:00Z",
            },
            {
              id: "th-active",
              session_id: "notes-bucket-arch",
              title: "Still Active Thread",
              version: 1,
              turn_count: 2,
              is_archived: false,
              created_at: "2026-11-29T11:00:00Z",
              updated_at: "2026-11-29T12:00:00Z",
            },
          ],
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 15,
        total_pages: 1,
        request_id: "r3",
        timestamp: "2026-11-29T12:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    const archiveSpy = vi
      .spyOn(sessionsApi, "batchArchiveSessions")
      .mockResolvedValue({ affected_count: 1, ids: ["th-archived"] });

    renderHub();

    fireEvent.click(await screen.findByRole("button", { name: "Archived" }));
    fireEvent.click(await screen.findByTestId("project-expand-notes-bucket-arch"));

    const archivedRow = await screen.findByTestId("thread-row-th-archived");
    expect(screen.queryByTestId("thread-row-th-active")).toBeNull();

    const restoreBtn = within(archivedRow).getByLabelText("Restore");
    fireEvent.click(restoreBtn);

    await waitFor(() => {
      expect(archiveSpy).toHaveBeenCalledWith(["th-archived"], false);
    });
  });

  it("shows the latest Study Studio ('notes') session in DashboardTaskbar Recents (All) while collapsing older notes threads and hiding graph sub-threads", async () => {
    vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [
        {
          id: "read-1",
          title: "Attention Paper Session",
          document_count: 1,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          created_at: "2026-11-29T09:00:00Z",
          updated_at: "2026-11-29T10:00:00Z",
          message_count: 4,
        },
        {
          id: "notes-latest",
          title: "LoRA Study Synthesis",
          document_count: 0,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "notes",
          target_route: "/notes?thread=notes-latest",
          created_at: "2026-11-29T11:00:00Z",
          updated_at: "2026-11-29T12:00:00Z",
          message_count: 6,
        },
        {
          id: "notes-older",
          title: "Older Study Thread",
          document_count: 0,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "notes",
          target_route: "/notes?thread=notes-older",
          created_at: "2026-11-29T08:00:00Z",
          updated_at: "2026-11-29T08:30:00Z",
          message_count: 2,
        },
        {
          id: "graph-hidden",
          title: "Graph Sub-thread Hidden",
          document_count: 0,
          active_tab: "graph",
          is_archived: false,
          workspace_type: "graph",
          created_at: "2026-11-29T11:30:00Z",
          updated_at: "2026-11-29T11:45:00Z",
          message_count: 3,
        },
      ],
      meta: {
        total: 4,
        page: 1,
        per_page: 50,
        total_pages: 1,
        request_id: "r-taskbar-notes",
        timestamp: "2026-11-29T12:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardTaskbar />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Attention Paper Session")).toBeInTheDocument();
    const notesLink = await screen.findByRole("link", { name: /LoRA Study Synthesis/i });
    expect(notesLink).toHaveAttribute("href", "/notes?thread=notes-latest");
    expect(screen.queryByText("Older Study Thread")).toBeNull();
    expect(screen.queryByText("Graph Sub-thread Hidden")).toBeNull();
  });
});
