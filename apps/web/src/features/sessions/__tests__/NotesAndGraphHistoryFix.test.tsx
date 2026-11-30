import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { SessionsManagerPage } from "../components/SessionsManagerPage";
import { NotesHubPage } from "@/features/notes/components/NotesHubPage";
import { KnowledgeGraphWorkspaceView } from "@/features/graph/components/KnowledgeGraphWorkspaceView";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";
import * as dashboardSessionsModule from "@/features/dashboard/hooks/useDashboardSessions";
import { sessionsApi } from "../api/sessionsApi";
import { studyApi } from "@/features/notes/api/studyApi";
import { notesApi } from "@/features/notes/api/notesApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { libraryApi } from "@/features/library/api/libraryApi";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import { useKnowledgeGraphStore } from "@/features/graph/stores/useKnowledgeGraphStore";

vi.mock("@/features/library/components/KnowledgeGraphCanvas", () => ({
  KnowledgeGraphCanvas: () => <div data-testid="mock-kg-canvas">GraphCanvas</div>,
}));

function LocationProbe() {
  const loc = useLocation();
  return <div data-testid="location-probe">{`${loc.pathname}${loc.search}`}</div>;
}

function renderWithQuery(ui: React.ReactElement, initialEntries: string[] = ["/"]) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        {ui}
        <LocationProbe />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("AI Notes & Graph Session History End-to-End Regression", () => {
  beforeAll(() => {
    if (typeof window !== "undefined") {
      window.HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null) as unknown as typeof window.HTMLCanvasElement.prototype.getContext;
    }
  });

  beforeEach(() => {
    vi.restoreAllMocks();
    useDashboardStore.setState({ sidebarState: "expanded" });
    useKnowledgeGraphStore.setState({ activeThreadId: null, selectedFolderId: null });
    useAuthStore.setState({
      user: {
        id: "usr-hist-1",
        email: "scholar@verischolar.org",
        full_name: "Dr. Ada",
        role: "researcher",
        is_verified: true,
        created_at: "2026-11-01T00:00:00Z",
      },
    });
  });

  it("1. SessionsManagerPage renders Notes filter tab, Study Studio card ('Open Studio' -> /notes?thread=...), and Graph card ('Open Graph' -> /graph?folder=...&thread=...)", async () => {
    vi.spyOn(sessionsApi, "getSessionsHub").mockResolvedValue({
      data: [
        {
          id: "notes-studio-bucket",
          workspace_type: "notes" as any,
          title: "Study Studio",
          draft_id: null,
          folder_id: null,
          paper_count: 2,
          note_count: 5,
          thread_count: 1,
          is_archived: false,
          updated_at: "2026-11-29T10:00:00Z",
          threads: [
            {
              id: "th-notes-1",
              session_id: "notes-studio-bucket",
              title: "DPO Closed-Form Study Guide",
              turn_count: 4,
              last_message_preview: "DPO eliminates separate reward model...",
              created_at: "2026-11-29T09:00:00Z",
              updated_at: "2026-11-29T10:00:00Z",
            },
          ],
        },
        {
          id: "graph-bucket-all",
          workspace_type: "graph",
          title: "All Papers",
          draft_id: null,
          folder_id: null,
          paper_count: 10,
          note_count: 0,
          thread_count: 1,
          is_archived: false,
          updated_at: "2026-11-29T11:00:00Z",
          threads: [
            {
              id: "th-graph-latest",
              session_id: "graph-bucket-all",
              title: "PagedAttention Lineage",
              turn_count: 2,
              last_message_preview: "Virtual memory blocks reduce waste...",
              created_at: "2026-11-29T10:30:00Z",
              updated_at: "2026-11-29T11:00:00Z",
            },
          ],
        },
      ],
      meta: { total: 2, page: 1, per_page: 20, total_pages: 1, request_id: "r-hub", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    renderWithQuery(<SessionsManagerPage />, ["/sessions"]);

    // Notes filter tab exists
    expect(await screen.findByRole("button", { name: "Notes" })).toBeInTheDocument();

    // Study Studio card & Open Studio link deep-linking to /notes?thread=th-notes-1
    const notesHeader = await screen.findByTestId("project-header-notes-studio-bucket");
    expect(within(notesHeader).getByText("Notes")).toBeInTheDocument();
    expect(within(notesHeader).getByRole("link", { name: "Open Studio" })).toHaveAttribute(
      "href",
      "/notes?thread=th-notes-1"
    );

    // Graph card Open Graph link deep-links to latest thread so Assistant opens immediately
    const graphHeader = screen.getByTestId("project-header-graph-bucket-all");
    expect(within(graphHeader).getByRole("link", { name: "Open Graph" })).toHaveAttribute(
      "href",
      "/graph?folder=all&thread=th-graph-latest"
    );
  });

  it("2. NotesHubPage deep-links via /notes?thread=<id>, loads persisted messages, and renders visible Study History switcher pill", async () => {
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [],
      meta: { total: 0, page: 1, per_page: 100, total_pages: 0, request_id: "r1", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });
    vi.spyOn(notesApi, "listNotes").mockResolvedValue({
      data: [],
      meta: { total: 0, page: 1, per_page: 300, total_pages: 0, request_id: "r2", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });
    vi.spyOn(studyApi, "listFolders").mockResolvedValue([]);
    vi.spyOn(studyApi, "listLessons").mockResolvedValue([]);
    vi.spyOn(studyApi, "listThreads").mockResolvedValue([
      {
        id: "th-notes-deep",
        user_id: "usr-hist-1",
        title: "FlashAttention Study Notes",
        workspace_type: "notes",
        message_count: 2,
        created_at: "2026-11-29T08:00:00Z",
        updated_at: "2026-11-29T09:00:00Z",
      },
    ]);
    const listMsgsSpy = vi.spyOn(studyApi, "listThreadMessages").mockResolvedValue([
      {
        id: "m-1",
        user_id: "usr-hist-1",
        thread_id: "th-notes-deep",
        role: "user",
        content: "Check my FlashAttention SRAM note.",
        reasoning_trace: null,
        selected_note_ids: [],
        synthesis_config: null,
        source_attributions: [],
        follow_up_suggestions: [],
        created_at: "2026-11-29T08:01:00Z",
        updated_at: "2026-11-29T08:01:00Z",
      },
      {
        id: "m-2",
        user_id: "usr-hist-1",
        thread_id: "th-notes-deep",
        role: "assistant",
        content: "Confirmed accurate: SRAM tiling avoids O(N^2) HBM reads/writes.",
        reasoning_trace: null,
        selected_note_ids: [],
        synthesis_config: null,
        source_attributions: [],
        follow_up_suggestions: [],
        created_at: "2026-11-29T08:02:00Z",
        updated_at: "2026-11-29T08:02:00Z",
      },
    ]);

    renderWithQuery(
      <Routes>
        <Route path="/notes" element={<NotesHubPage />} />
      </Routes>,
      ["/notes?thread=th-notes-deep"]
    );

    await waitFor(() => {
      expect(listMsgsSpy).toHaveBeenCalledWith("th-notes-deep");
    });

    expect(
      await screen.findByText(/Confirmed accurate: SRAM tiling avoids/i)
    ).toBeInTheDocument();

    // Icon-only History switcher renders active dot and opens thread list on click
    const switcher = screen.getByTestId("thread-switcher-trigger");
    expect(switcher).toHaveAttribute("aria-label", "Chat History");
    expect(switcher.textContent).toBe("");
    fireEvent.click(switcher);
    expect(await screen.findByText("FlashAttention Study Notes")).toBeInTheDocument();
  });

  it("3. KnowledgeGraphWorkspaceView mounted at /graph?folder=all&thread=<id> immediately hydrates and renders graph session messages on first render", async () => {
    useKnowledgeGraphStore.setState({ activeThreadId: "stale-old-thread-id" });
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({ nodes: [], edges: [] } as any);
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([
      {
        id: "th-graph-99",
        title: "MegaScale 55.2% MFU Lookup",
        workspace_type: "graph",
        folder_id: null,
        message_count: 2,
        created_at: "2026-11-29T09:00:00Z",
        updated_at: "2026-11-29T09:05:00Z",
      },
    ]);
    const listGraphMsgsSpy = vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "gm-1",
        thread_id: "th-graph-99",
        role: "user",
        content: "Which paper achieves 55.2% MFU on 12,288 GPUs?",
        created_at: "2026-11-29T09:01:00Z",
      },
      {
        id: "gm-2",
        thread_id: "th-graph-99",
        role: "assistant",
        content: "MegaScale achieves 55.2% MFU across 12,288 GPUs.",
        created_at: "2026-11-29T09:02:00Z",
      },
    ] as any);

    renderWithQuery(
      <Routes>
        <Route path="/graph" element={<KnowledgeGraphWorkspaceView />} />
      </Routes>,
      ["/graph?folder=all&thread=th-graph-99"]
    );

    await waitFor(() => {
      expect(listGraphMsgsSpy).toHaveBeenCalledWith("th-graph-99");
    });
    expect(listGraphMsgsSpy).not.toHaveBeenCalledWith("stale-old-thread-id");
    expect(
      await screen.findByText(/MegaScale achieves 55\.2% MFU across 12,288 GPUs/i)
    ).toBeInTheDocument();
  });

  it("4. DashboardTaskbar supports Notes filter, routes notes sessions to /notes?thread=<id>, and fetches non-top-level threads when filtering Notes or Graph", async () => {
    const useDashSpy = vi
      .spyOn(dashboardSessionsModule, "useDashboardSessions")
      .mockReturnValue({
        sessions: [
          {
            id: "th-notes-side-1",
            title: "SmoothQuant W8A8 Study Chat",
            document_ids: [],
            workspace_type: "notes" as any,
            version: 1,
            is_archived: false,
            created_at: "2026-11-29T08:00:00Z",
            updated_at: "2026-11-29T08:30:00Z",
          },
        ],
        activeSession: undefined,
        activeSessionId: undefined,
        isLoading: false,
        error: null,
        createSession: vi.fn(),
        deleteSession: vi.fn(),
        updateTitle: vi.fn(),
        selectSession: vi.fn(),
      });

    renderWithQuery(<DashboardTaskbar />);

    fireEvent.click(screen.getByTestId("recents-filter-btn"));
    const notesMenu = screen.getByRole("menuitem", { name: /^Notes$/i });
    fireEvent.click(notesMenu);

    expect(useDashSpy).toHaveBeenCalledWith({
      includeArchived: false,
      workspaceType: "notes",
      topLevelOnly: false,
    });

    const notesLink = await screen.findByRole("link", { name: /SmoothQuant W8A8 Study Chat/i });
    expect(notesLink).toHaveAttribute("href", "/notes?thread=th-notes-side-1");
  });
});
