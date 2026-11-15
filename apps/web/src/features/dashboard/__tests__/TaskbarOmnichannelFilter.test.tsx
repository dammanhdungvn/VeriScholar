import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { DashboardTaskbar } from "../components/DashboardTaskbar";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import { useDashboardStore } from "../stores/useDashboardStore";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import * as dashboardSessionsModule from "../hooks/useDashboardSessions";
import type { SessionItem } from "@/types/dashboard";

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

describe("Taskbar Omnichannel Filter & 3-Zone Cabinet Layout", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useDashboardStore.setState({ sidebarState: "expanded" });
    useAuthStore.setState({
      user: {
        id: "usr-test-1",
        email: "scholar@verischolar.org",
        full_name: "Dr. Scholar",
        role: "researcher",
        is_verified: true,
        created_at: "2026-11-01T00:00:00Z",
      },
    });
  });

  it("guarantees 3-zone cabinet layout without rigid clamp wrappers and avatar bar with shrink-0 even with 40 sessions", () => {
    const fortySessions: SessionItem[] = Array.from({ length: 40 }, (_, i) => ({
      id: `session-${i + 1}`,
      title: `Research Session #${i + 1}`,
      document_ids: [`doc-${i}`],
      workspace_type: i % 2 === 0 ? "reading" : "writing",
      draft_id: i % 2 !== 0 ? `draft-${i}` : undefined,
      version: 1,
      is_archived: false,
      created_at: new Date(2026, 10, i + 1).toISOString(),
      updated_at: new Date(2026, 10, i + 1).toISOString(),
    }));

    const { container } = render(
      <MemoryRouter>
        <DashboardTaskbar sessions={fortySessions} />
      </MemoryRouter>
    );

    // 1. Top wrapper has flex-1 min-h-0 flex flex-col and overflow-hidden
    const aside = container.querySelector("aside");
    expect(aside).toBeInTheDocument();
    const topWrapper = aside?.firstElementChild as HTMLElement;
    expect(topWrapper.className).toContain("flex-1");
    expect(topWrapper.className).toContain("min-h-0");
    expect(topWrapper.className).toContain("flex-col");
    expect(topWrapper.className).toContain("overflow-hidden");

    // 2. Session list container uses flex-1 min-h-0 overflow-y-auto and NO hardcoded max-h-[calc(100vh-340px)]
    const scrollContainer = screen.getByTestId("recents-scroll-container");
    expect(scrollContainer).toBeInTheDocument();
    expect(scrollContainer.className).toContain("flex-1");
    expect(scrollContainer.className).toContain("min-h-0");
    expect(scrollContainer.className).not.toContain("max-h-[calc(100vh-340px)]");
    expect(scrollContainer.className).not.toContain("max-h-[calc(100vh-280px)]");

    // 3. Bottom Avatar bar is pinned with shrink-0 and visible
    const avatarBtn = screen.getByTestId("taskbar-avatar-btn");
    expect(avatarBtn).toBeInTheDocument();
    const bottomSection = avatarBtn.closest(".shrink-0");
    expect(bottomSection).toBeInTheDocument();
    expect(bottomSection?.className).toContain("shrink-0");
  });

  it("renders Perplexity-style recents filter trigger, opens popover with All, Reading, Writing, Graph, and Archived, and filters list correctly", () => {
    const mockSessions: SessionItem[] = [
      {
        id: "sess-read-1",
        title: "Deep Residual Networks",
        document_ids: ["d1"],
        workspace_type: "reading",
        version: 1,
        is_archived: false,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
      },
      {
        id: "sess-read-default",
        title: "Legacy Session No Workspace Specified",
        document_ids: ["d2"],
        // workspace_type undefined -> should be treated as reading
        version: 1,
        is_archived: false,
        created_at: "2026-11-02T00:00:00Z",
        updated_at: "2026-11-02T00:00:00Z",
      },
      {
        id: "sess-write-1",
        title: "NeurIPS 2026 Manuscript Draft",
        document_ids: ["d3"],
        workspace_type: "writing",
        draft_id: "draft-777",
        version: 1,
        is_archived: false,
        created_at: "2026-11-03T00:00:00Z",
        updated_at: "2026-11-03T00:00:00Z",
      },
      {
        id: "sess-graph-1",
        title: "Graph Citation Explorer Topic",
        document_ids: ["d4"],
        workspace_type: "graph",
        folder_id: "folder-888",
        version: 1,
        is_archived: false,
        created_at: "2026-11-04T00:00:00Z",
        updated_at: "2026-11-04T00:00:00Z",
      },
      {
        id: "sess-archived-1",
        title: "Archived Old Experiment",
        document_ids: ["d5"],
        workspace_type: "reading",
        version: 1,
        is_archived: true,
        created_at: "2026-10-01T00:00:00Z",
        updated_at: "2026-10-01T00:00:00Z",
      },
    ];

    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={mockSessions} />
      </MemoryRouter>
    );

    // Initial state: "All" is active (excluding archived)
    expect(screen.getByText("Deep Residual Networks")).toBeInTheDocument();
    expect(screen.getByText("Legacy Session No Workspace Specified")).toBeInTheDocument();
    expect(screen.getByText("NeurIPS 2026 Manuscript Draft")).toBeInTheDocument();
    expect(screen.getByText("Graph Citation Explorer Topic")).toBeInTheDocument();
    expect(screen.queryByText("Archived Old Experiment")).not.toBeInTheDocument();

    // Trigger filter popover
    const filterBtn = screen.getByTestId("recents-filter-btn");
    expect(filterBtn).toBeInTheDocument();
    fireEvent.click(filterBtn);

    // Verify filter menu items
    const allOption = screen.getByRole("menuitem", { name: /all/i });
    const readingOption = screen.getByRole("menuitem", { name: /reading/i });
    const writingOption = screen.getByRole("menuitem", { name: /writing/i });
    const graphOption = screen.getByRole("menuitem", { name: /graph/i });
    const archivedOption = screen.getByRole("menuitem", { name: /archived/i });

    expect(allOption).toBeInTheDocument();
    expect(readingOption).toBeInTheDocument();
    expect(writingOption).toBeInTheDocument();
    expect(graphOption).toBeInTheDocument();
    expect(archivedOption).toBeInTheDocument();

    // Filter to Writing
    fireEvent.click(writingOption);
    expect(screen.getByText("NeurIPS 2026 Manuscript Draft")).toBeInTheDocument();
    expect(screen.queryByText("Deep Residual Networks")).not.toBeInTheDocument();
    expect(screen.queryByText("Legacy Session No Workspace Specified")).not.toBeInTheDocument();
    expect(screen.queryByText("Graph Citation Explorer Topic")).not.toBeInTheDocument();

    // Filter to Reading (should include legacy session with undefined workspace_type)
    fireEvent.click(filterBtn);
    fireEvent.click(screen.getByRole("menuitem", { name: /reading/i }));
    expect(screen.getByText("Deep Residual Networks")).toBeInTheDocument();
    expect(screen.getByText("Legacy Session No Workspace Specified")).toBeInTheDocument();
    expect(screen.queryByText("NeurIPS 2026 Manuscript Draft")).not.toBeInTheDocument();
    expect(screen.queryByText("Graph Citation Explorer Topic")).not.toBeInTheDocument();

    // Filter to Graph
    fireEvent.click(filterBtn);
    fireEvent.click(screen.getByRole("menuitem", { name: /graph/i }));
    expect(screen.getByText("Graph Citation Explorer Topic")).toBeInTheDocument();
    expect(screen.queryByText("Deep Residual Networks")).not.toBeInTheDocument();

    // Filter to Archived
    fireEvent.click(filterBtn);
    fireEvent.click(screen.getByRole("menuitem", { name: /archived/i }));
    expect(screen.getByText("Archived Old Experiment")).toBeInTheDocument();
    expect(screen.queryByText("Deep Residual Networks")).not.toBeInTheDocument();
  });

  it("navigates to workspace-aware route on session click according to session metadata", () => {
    const sessions: SessionItem[] = [
      {
        id: "sess-writing-99",
        title: "Writing Draft Thread",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-xyz",
        version: 1,
        created_at: "",
        updated_at: "",
      },
      {
        id: "sess-graph-88",
        title: "Graph Research Thread",
        document_ids: [],
        workspace_type: "graph",
        folder_id: "folder-abc",
        version: 1,
        created_at: "",
        updated_at: "",
      },
      {
        id: "sess-graph-all",
        title: "Graph No Folder Thread",
        document_ids: [],
        workspace_type: "graph",
        version: 1,
        created_at: "",
        updated_at: "",
      },
      {
        id: "sess-custom-route",
        title: "Session With Explicit Route",
        document_ids: [],
        target_route: "/custom/deep/path",
        version: 1,
        created_at: "",
        updated_at: "",
      },
      {
        id: "sess-reading-77",
        title: "Standard Reading Session",
        document_ids: [],
        workspace_type: "reading",
        version: 1,
        created_at: "",
        updated_at: "",
      },
    ];

    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={sessions} />
      </MemoryRouter>
    );

    // 1. Writing session click
    fireEvent.click(screen.getByText("Writing Draft Thread"));
    expect(mockNavigate).toHaveBeenCalledWith("/writing/draft-xyz?thread=sess-writing-99");

    // 2. Graph session with folder click
    fireEvent.click(screen.getByText("Graph Research Thread"));
    expect(mockNavigate).toHaveBeenCalledWith("/graph?folder=folder-abc&thread=sess-graph-88");

    // 3. Graph session without folder defaults to folder=all
    fireEvent.click(screen.getByText("Graph No Folder Thread"));
    expect(mockNavigate).toHaveBeenCalledWith("/graph?folder=all&thread=sess-graph-all");

    // 4. Session with explicit target_route
    fireEvent.click(screen.getByText("Session With Explicit Route"));
    expect(mockNavigate).toHaveBeenCalledWith("/custom/deep/path");

    // 5. Reading session defaults to /reading/{id}
    fireEvent.click(screen.getByText("Standard Reading Session"));
    expect(mockNavigate).toHaveBeenCalledWith("/reading/sess-reading-77");
  });

  it("renders pinned 'View all' link pointing to /sessions right above avatar divider", () => {
    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={[]} />
      </MemoryRouter>
    );

    const viewAllLink = screen.getByTestId("recents-view-all-link");
    expect(viewAllLink).toBeInTheDocument();
    expect(viewAllLink).toHaveAttribute("href", "/sessions");
    expect(viewAllLink).toHaveTextContent(/View all/i);
  });

  it("collapses multiple writing sessions for the same draft_id into one taskbar entry, preferring active non-empty thread", () => {
    const writingDupSessions: SessionItem[] = [
      {
        id: "w-empty-2",
        title: "Untitled Research Paper — prompt repeat",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-same-1",
        message_count: 0,
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T09:19:08Z",
        updated_at: "2026-11-14T09:19:08Z",
      },
      {
        id: "w-empty-1",
        title: "Untitled Research Paper — prompt fail",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-same-1",
        message_count: 0,
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T09:19:04Z",
        updated_at: "2026-11-14T09:19:04Z",
      },
      {
        id: "w-active-1",
        title: "Untitled Research Paper — Active Discussion",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-same-1",
        message_count: 4,
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T09:19:39Z",
        updated_at: "2026-11-14T09:19:39Z",
      },
      {
        id: "w-other-draft",
        title: "Another Manuscript",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-other-2",
        message_count: 2,
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T09:00:00Z",
        updated_at: "2026-11-14T09:00:00Z",
      },
    ];

    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={writingDupSessions} />
      </MemoryRouter>
    );

    expect(screen.getByText("Untitled Research Paper — Active Discussion")).toBeInTheDocument();
    expect(screen.queryByText("Untitled Research Paper — prompt repeat")).not.toBeInTheDocument();
    expect(screen.queryByText("Untitled Research Paper — prompt fail")).not.toBeInTheDocument();
    expect(screen.getByText("Another Manuscript")).toBeInTheDocument();
  });

  it("collapses multiple active writing threads for the same draft_id to the most recently updated entry", () => {
    const activeWritingDups: SessionItem[] = [
      {
        id: "w-older-active",
        title: "Older Active Discussion",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-shared",
        message_count: 5,
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T09:00:00Z",
        updated_at: "2026-11-14T09:00:00Z",
      },
      {
        id: "w-newer-active",
        title: "Newer Active Discussion",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-shared",
        message_count: 3,
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T11:00:00Z",
        updated_at: "2026-11-14T11:00:00Z",
      },
    ];

    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={activeWritingDups} />
      </MemoryRouter>
    );

    expect(screen.getByText("Newer Active Discussion")).toBeInTheDocument();
    expect(screen.queryByText("Older Active Discussion")).not.toBeInTheDocument();
  });

  it("does not allow a newer archived writing session to hide an older active writing session in Recents", () => {
    const mixedSessions: SessionItem[] = [
      {
        id: "w-active-older",
        title: "Active Manuscript Thread",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-mixed-1",
        message_count: 2,
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T08:00:00Z",
        updated_at: "2026-11-14T08:00:00Z",
      },
      {
        id: "w-archived-newer",
        title: "Archived Manuscript Thread",
        document_ids: [],
        workspace_type: "writing",
        draft_id: "draft-mixed-1",
        message_count: 5,
        version: 1,
        is_archived: true,
        created_at: "2026-11-14T12:00:00Z",
        updated_at: "2026-11-14T12:00:00Z",
      },
    ];

    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={mixedSessions} />
      </MemoryRouter>
    );

    expect(screen.getByText("Active Manuscript Thread")).toBeInTheDocument();
    expect(screen.queryByText("Archived Manuscript Thread")).not.toBeInTheDocument();
  });

  it("shows Archive button in context menu and calls batchArchiveSessions([id], true)", async () => {
    const batchArchiveSpy = vi.spyOn(sessionsApi, "batchArchiveSessions").mockResolvedValue({
      affected_count: 1,
      ids: ["session-to-archive"],
    });

    const sessions: SessionItem[] = [
      {
        id: "session-to-archive",
        title: "Paper Discussion To Archive",
        document_ids: [],
        workspace_type: "reading",
        version: 1,
        is_archived: false,
        created_at: "2026-11-14T10:00:00Z",
        updated_at: "2026-11-14T10:00:00Z",
      },
    ];

    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={sessions} />
      </MemoryRouter>
    );

    const moreBtn = screen.getByTestId("session-more-btn-session-to-archive");
    fireEvent.click(moreBtn);

    const archiveBtn = screen.getByTestId("session-archive-btn-session-to-archive");
    expect(archiveBtn).toBeInTheDocument();
    expect(archiveBtn).toHaveTextContent(/Archive/i);

    fireEvent.click(archiveBtn);

    expect(batchArchiveSpy).toHaveBeenCalledWith(["session-to-archive"], true);
  });

  it("useDashboardSessions defaults to includeArchived: false and switches to includeArchived: true only when Filter -> Archived is active", () => {
    const useDashboardSessionsSpy = vi.spyOn(dashboardSessionsModule, "useDashboardSessions").mockReturnValue({
      sessions: [],
      activeSession: undefined,
      activeSessionId: undefined,
      isLoading: false,
      error: null,
      createSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
      selectSession: vi.fn(),
    });

    render(
      <MemoryRouter>
        <DashboardTaskbar />
      </MemoryRouter>
    );

    // Initial render: includeArchived should be false
    expect(useDashboardSessionsSpy).toHaveBeenCalledWith({ includeArchived: false });

    // Open filter popover and choose Archived
    const filterBtn = screen.getByTestId("recents-filter-btn");
    fireEvent.click(filterBtn);
    const archivedItem = screen.getByRole("menuitem", { name: /archived/i });
    fireEvent.click(archivedItem);

    // When Filter -> Archived is active: includeArchived should be true
    expect(useDashboardSessionsSpy).toHaveBeenCalledWith({ includeArchived: true });
  });

  it("does not call navigate() when clicking nav links or new session button, letting Link component handle routing", () => {
    render(
      <MemoryRouter>
        <DashboardTaskbar sessions={[]} />
      </MemoryRouter>
    );

    // Clicking Search link
    const searchLink = screen.getByTestId("nav-search-link");
    fireEvent.click(searchLink);
    expect(mockNavigate).not.toHaveBeenCalledWith("/search");

    // Clicking Library link
    const libraryLink = screen.getByTestId("nav-library-link");
    fireEvent.click(libraryLink);
    expect(mockNavigate).not.toHaveBeenCalledWith("/library");

    // Clicking Writing link
    const writingLink = screen.getByTestId("nav-writing-link");
    fireEvent.click(writingLink);
    expect(mockNavigate).not.toHaveBeenCalledWith("/writing");

    // Clicking Graph link
    const graphLink = screen.getByTestId("nav-graph-link");
    fireEvent.click(graphLink);
    expect(mockNavigate).not.toHaveBeenCalledWith("/graph");

    // Clicking New Session button without explicit propOnNewSession does not call navigate("/dashboard")
    const newSessionBtn = screen.getByTestId("new-session-btn");
    fireEvent.click(newSessionBtn);
    expect(mockNavigate).not.toHaveBeenCalledWith("/dashboard");
  });
});
