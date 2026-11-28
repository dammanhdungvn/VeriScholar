import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { sessionsApi } from "../api/sessionsApi";
import { SessionsManagerPage } from "../components/SessionsManagerPage";
import type { SessionHistoryItem } from "@/types/session";

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

const mockSessions: SessionHistoryItem[] = [
  {
    id: "s-1",
    title: "Attention Is All You Need Paper",
    document_count: 1,
    active_tab: "chat",
    is_archived: false,
    workspace_type: "reading",
    created_at: "2026-11-01T10:00:00Z",
    updated_at: "2026-11-01T12:00:00Z",
    message_count: 5,
  },
  {
    id: "s-2",
    title: "Draft On Deep Learning Synthesis",
    document_count: 2,
    active_tab: "draft",
    is_archived: false,
    workspace_type: "writing",
    draft_id: "draft-101",
    created_at: "2026-11-02T10:00:00Z",
    updated_at: "2026-11-02T14:00:00Z",
    message_count: 2,
  },
  {
    id: "s-3",
    title: "Graph Neural Networks Ontology",
    document_count: 3,
    active_tab: "graph",
    is_archived: false,
    workspace_type: "graph",
    folder_id: "folder-202",
    created_at: "2026-11-03T09:00:00Z",
    updated_at: "2026-11-03T11:00:00Z",
    message_count: 0,
  },
  {
    id: "s-4",
    title: "Custom Route Reading Session",
    document_count: 1,
    active_tab: "chat",
    is_archived: false,
    workspace_type: "reading",
    target_route: "/reading/custom-s4",
    created_at: "2026-11-04T08:00:00Z",
    updated_at: "2026-11-04T09:00:00Z",
    message_count: 1,
  },
  {
    id: "s-5",
    title: "Archived Transformer Study",
    document_count: 1,
    active_tab: "notes",
    is_archived: true,
    workspace_type: "reading",
    created_at: "2026-10-20T08:00:00Z",
    updated_at: "2026-10-20T09:00:00Z",
    message_count: 0,
  },
];

function renderWithClient(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("SessionsManagerPage (/sessions)", () => {
  beforeAll(() => {
    if (typeof window !== "undefined") {
      window.HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null) as any;
    }
  });

  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: mockSessions,
      meta: {
        total: mockSessions.length,
        page: 1,
        per_page: 50,
        total_pages: 1,
        request_id: "req-test",
        timestamp: "2026-11-09T00:00:00Z",
      },
      links: {
        first: "",
        prev: null,
        self: "",
        next: null,
        last: "",
      },
    });
    vi.spyOn(sessionsApi, "batchDeleteSessions").mockResolvedValue({
      affected_count: 2,
      ids: ["s-1", "s-2"],
    });
    vi.spyOn(sessionsApi, "batchArchiveSessions").mockResolvedValue({
      affected_count: 1,
      ids: ["s-1"],
    });
  });

  it("1. renders workspace filter pills and live search input filtering rows by title", async () => {
    renderWithClient(<SessionsManagerPage />);

    expect(screen.getByText("Chats & Tasks")).toBeInTheDocument();

    // Verify filter pills
    expect(screen.getByRole("button", { name: "All" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reading" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Writing" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Graph" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Archived" })).toBeInTheDocument();

    // Wait for sessions to be rendered
    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    expect(screen.getByText("Draft On Deep Learning Synthesis")).toBeInTheDocument();
    expect(screen.getByText("Graph Neural Networks Ontology")).toBeInTheDocument();
    // Non-archived active tab shouldn't show archived session initially
    expect(screen.queryByText("Archived Transformer Study")).not.toBeInTheDocument();

    // Live search input
    const searchInput = screen.getByPlaceholderText(/search|tìm kiếm/i);
    fireEvent.change(searchInput, { target: { value: "Synthesis" } });

    expect(screen.getByText("Draft On Deep Learning Synthesis")).toBeInTheDocument();
    expect(screen.queryByText("Attention Is All You Need Paper")).not.toBeInTheDocument();

    // Switch to Archived filter pill
    fireEvent.change(searchInput, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Archived" }));

    await waitFor(() => {
      expect(screen.getByText("Archived Transformer Study")).toBeInTheDocument();
    });
    expect(screen.queryByText("Attention Is All You Need Paper")).not.toBeInTheDocument();
  });

  it("2. clicking Select button enters selection mode and displays checkboxes per row", async () => {
    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    // Checkboxes should not exist initially
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);

    // Click Select button
    const selectBtn = screen.getByTestId("sessions-select-mode-btn");
    fireEvent.click(selectBtn);

    // Checkboxes should now be visible per row
    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes.length).toBeGreaterThan(0);
    expect(checkboxes[0]).toHaveAttribute("aria-checked", "false");
  });

  it("3. clicking Select all selects all visible rows, displays '{N} selected' & toggles button label to Deselect all", async () => {
    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    // Enter selection mode
    fireEvent.click(screen.getByTestId("sessions-select-mode-btn"));

    // Click "Select all"
    const selectAllBtn = screen.getByRole("button", { name: /select all/i });
    fireEvent.click(selectAllBtn);

    // Displays {N} selected (e.g. "4 selected" for 4 visible active sessions)
    expect(screen.getByText(/selected/i)).toBeInTheDocument();
    expect(screen.getByText(/4 selected/i)).toBeInTheDocument();

    // Button label toggles to "Deselect all"
    const deselectBtn = screen.getByRole("button", { name: /deselect all/i });
    expect(deselectBtn).toBeInTheDocument();

    // Clicking Deselect all clears selection
    fireEvent.click(deselectBtn);
    expect(screen.getByText(/0 selected/i)).toBeInTheDocument();
  });

  it("4. clicking bulk Delete opens confirmation modal and confirms by calling sessionsApi.batchDeleteSessions(selectedIds) + clearing selection", async () => {
    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    // Enter selection mode
    fireEvent.click(screen.getByTestId("sessions-select-mode-btn"));

    // Select first two rows
    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[0]);
    fireEvent.click(checkboxes[1]);

    expect(screen.getByText(/2 selected/i)).toBeInTheDocument();

    // Click Bulk Delete button
    const batchDeleteBtn = screen.getByTestId("batch-delete-btn");
    fireEvent.click(batchDeleteBtn);

    // Confirmation dialog appears
    const confirmDialog = screen.getByRole("dialog");
    expect(confirmDialog).toBeInTheDocument();
    expect(confirmDialog).toHaveTextContent(/2/);
    expect(confirmDialog).toHaveTextContent(/không thể hoàn tác|cannot be undone/i);

    // Confirm deletion
    const confirmBtn = screen.getByTestId("confirm-batch-delete-btn");
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(sessionsApi.batchDeleteSessions).toHaveBeenCalledWith(
        expect.arrayContaining(["s-1", "s-2"])
      );
    });

    // Confirmation dialog closes and selection is cleared
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("5. clicking a session row in normal mode navigates to its workspace target_route", async () => {
    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    // Click reading session with explicit target_route
    fireEvent.click(screen.getByText("Custom Route Reading Session"));
    expect(mockNavigate).toHaveBeenCalledWith("/reading/custom-s4");

    // Click writing session -> /writing/draft-101?thread=s-2
    fireEvent.click(screen.getByText("Draft On Deep Learning Synthesis"));
    expect(mockNavigate).toHaveBeenCalledWith("/writing/draft-101?thread=s-2");

    // Click graph session -> /graph?folder=folder-202&thread=s-3
    fireEvent.click(screen.getByText("Graph Neural Networks Ontology"));
    expect(mockNavigate).toHaveBeenCalledWith("/graph?folder=folder-202&thread=s-3");

    // Click standard reading session -> /reading/s-1
    fireEvent.click(screen.getByText("Attention Is All You Need Paper"));
    expect(mockNavigate).toHaveBeenCalledWith("/reading/s-1");
  });

  it("6. writing session without draft_id navigates to /writing?thread={id}", async () => {
    vi.spyOn(sessionsApi, "listSessions").mockResolvedValueOnce({
      data: [
        {
          id: "s-writing-nodraft",
          title: "Standalone Writing Thread",
          document_count: 0,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "writing",
          created_at: "2026-11-05T08:00:00Z",
          updated_at: "2026-11-05T09:00:00Z",
          message_count: 0,
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 50,
        total_pages: 1,
        request_id: "req-test",
        timestamp: "2026-11-09T00:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Standalone Writing Thread")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Standalone Writing Thread"));
    expect(mockNavigate).toHaveBeenCalledWith("/writing?thread=s-writing-nodraft");
  });

  it("7. conforms to WCAG 2.5.3 (Label in Name) on New Session button", async () => {
    renderWithClient(<SessionsManagerPage />);

    const newSessionBtn = screen.getByRole("button", { name: "New Session" });
    expect(newSessionBtn).toBeInTheDocument();
    expect(newSessionBtn).toHaveAttribute("aria-label", "New Session");

    fireEvent.click(newSessionBtn);
    expect(mockNavigate).toHaveBeenCalledWith("/reading");
  });

  it("8. dismisses batch delete dialog when Escape key is pressed or backdrop is clicked", async () => {
    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    // Enter selection mode and select a row
    fireEvent.click(screen.getByTestId("sessions-select-mode-btn"));
    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[0]);

    // Open delete dialog
    fireEvent.click(screen.getByTestId("batch-delete-btn"));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();

    // Press Escape
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    // Open delete dialog again
    fireEvent.click(screen.getByTestId("batch-delete-btn"));
    const dialog2 = screen.getByRole("dialog");
    expect(dialog2).toBeInTheDocument();

    // Click backdrop (dialog itself)
    fireEvent.click(dialog2);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("9. renders table matching /library columns and sessions-pagination-bar with page size selector", async () => {
    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    const table = screen.getByRole("table");
    expect(table).toHaveClass("w-full", "text-left", "text-xs");

    // Headers
    expect(screen.getByRole("columnheader", { name: /Workspace/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Session/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Messages/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Updated/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Actions/i })).toBeInTheDocument();

    // Pagination bar
    const paginationBar = screen.getByTestId("sessions-pagination-bar");
    expect(paginationBar).toBeInTheDocument();

    // Page size selector with [15, 30, 50, 100]
    const pageSizeSelect = screen.getByTestId("page-size-selector");
    expect(pageSizeSelect).toBeInTheDocument();
    const options = Array.from((pageSizeSelect as HTMLSelectElement).options).map((o) => Number(o.value));
    expect(options).toEqual([15, 30, 50, 100]);

    // Session title as Link
    const link = screen.getByRole("link", { name: /Attention Is All You Need Paper/i });
    expect(link).toBeInTheDocument();
  });

  it("10. clicking Archived tab queries archived_only: true and shows Restore", async () => {
    const listSessionsSpy = vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [
        {
          id: "s-archived-99",
          title: "Archived Deep Learning Study",
          document_count: 1,
          active_tab: "chat",
          is_archived: true,
          workspace_type: "reading",
          created_at: "2026-10-01T10:00:00Z",
          updated_at: "2026-10-01T12:00:00Z",
          message_count: 3,
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 15,
        total_pages: 1,
        request_id: "req-test-archived",
        timestamp: "2026-11-09T00:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    renderWithClient(<SessionsManagerPage />);

    const archivedTab = screen.getByRole("button", { name: "Archived" });
    fireEvent.click(archivedTab);

    await waitFor(() => {
      expect(listSessionsSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          archived_only: true,
        })
      );
    });

    await waitFor(() => {
      expect(screen.getByText("Archived Deep Learning Study")).toBeInTheDocument();
    });

    // Row action shows icon-only Restore with sr-only label
    const restoreBtn = screen.getByTestId("session-restore-btn-s-archived-99");
    expect(restoreBtn).toBeInTheDocument();
    expect(restoreBtn).toHaveClass("p-1.5", "rounded-lg");
    expect(restoreBtn).toHaveAttribute("title", "Restore");
    expect(restoreBtn).toHaveAttribute("aria-label", "Restore");
    expect(restoreBtn.querySelector(".sr-only")).toHaveTextContent("Restore");
  });

  it("13. renders stable full-height shell and keeps table container with headers on 0 rows preventing layout shift", async () => {
    vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [],
      meta: {
        total: 0,
        page: 1,
        per_page: 15,
        total_pages: 0,
        request_id: "req-empty",
        timestamp: "2026-11-09T00:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    const { container } = renderWithClient(<SessionsManagerPage />);

    // Shell architecture matching LibraryWorkspaceView
    const shell = container.firstChild as HTMLElement;
    expect(shell.className).toContain("h-full");
    expect(shell.className).toContain("flex-1");
    expect(shell.className).toContain("flex-col");
    expect(shell.className).toContain("overflow-hidden");

    // Scrollable body has stable scrollbar gutter
    const scrollBody = container.querySelector(".overflow-y-auto");
    expect(scrollBody?.className).toContain("[scrollbar-gutter:stable]");

    // Stable card container & table header remain present on 0 rows
    const table = screen.getByRole("table");
    expect(table).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Workspace/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Session/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Actions/i })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("No sessions yet")).toBeInTheDocument();
    });
  });

  it("14. renders icon-only Archive button aligned with ExternalLink, Pencil, and Trash2", async () => {
    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    const archiveBtn = screen.getByTestId("session-archive-btn-s-1");
    expect(archiveBtn).toBeInTheDocument();
    expect(archiveBtn).toHaveClass("p-1.5", "rounded-lg");
    expect(archiveBtn).toHaveAttribute("title", "Archive");
    expect(archiveBtn).toHaveAttribute("aria-label", "Archive");
    expect(archiveBtn.querySelector(".sr-only")).toHaveTextContent("Archive");

    const openLink = screen.getByTestId("session-open-link-s-1");
    const renameBtn = screen.getByTestId("session-rename-btn-s-1");
    const deleteBtn = screen.getByTestId("session-delete-btn-s-1");

    expect(openLink).toHaveClass("p-1.5", "rounded-lg");
    expect(renameBtn).toHaveClass("p-1.5", "rounded-lg");
    expect(deleteBtn).toHaveClass("p-1.5", "rounded-lg");
  });

  it("11. clicking Archive on the sole item of page=2 calls batchArchiveSessions and decrements page to 1", async () => {
    const batchArchiveSpy = vi.spyOn(sessionsApi, "batchArchiveSessions").mockResolvedValue({
      affected_count: 1,
      ids: ["s-sole-p2"],
    });

    let activePage = 2;
    vi.spyOn(sessionsApi, "listSessions").mockImplementation(async (params) => {
      const p = params?.page ?? activePage;
      if (p === 2) {
        return {
          data: [
            {
              id: "s-sole-p2",
              title: "Last Item on Page Two",
              document_count: 1,
              active_tab: "chat",
              is_archived: false,
              workspace_type: "reading",
              created_at: "2026-11-01T10:00:00Z",
              updated_at: "2026-11-01T12:00:00Z",
              message_count: 1,
            },
          ],
          meta: {
            total: 16,
            page: 2,
            per_page: 15,
            total_pages: 2,
            request_id: "req-p2",
            timestamp: "2026-11-09T00:00:00Z",
          },
          links: { first: "", prev: null, self: "", next: null, last: "" },
        };
      }
      return {
        data: [
          {
            id: "s-p1",
            title: "Item on Page One",
            document_count: 1,
            active_tab: "chat",
            is_archived: false,
            workspace_type: "reading",
            created_at: "2026-11-01T10:00:00Z",
            updated_at: "2026-11-01T12:00:00Z",
            message_count: 1,
          },
        ],
        meta: {
          total: 15,
          page: 1,
          per_page: 15,
          total_pages: 1,
          request_id: "req-p1",
          timestamp: "2026-11-09T00:00:00Z",
        },
        links: { first: "", prev: null, self: "", next: null, last: "" },
      };
    });

    renderWithClient(<SessionsManagerPage initialPage={2} />);

    await waitFor(() => {
      expect(screen.getByText("Last Item on Page Two")).toBeInTheDocument();
    });

    // Archive the sole item on page 2
    const archiveBtn = screen.getByTestId("session-archive-btn-s-sole-p2");
    fireEvent.click(archiveBtn);

    await waitFor(() => {
      expect(batchArchiveSpy).toHaveBeenCalledWith(["s-sole-p2"], true);
    });

    // Page decrements to 1 and loads page 1 item
    await waitFor(() => {
      expect(screen.getByText("Item on Page One")).toBeInTheDocument();
    });
  });

  it("12. failed query renders error retry UI instead of 0 sessions", async () => {
    vi.spyOn(sessionsApi, "listSessions").mockRejectedValue(new Error("Network connection lost"));

    renderWithClient(<SessionsManagerPage />);

    await waitFor(() => {
      expect(screen.getByTestId("sessions-error-panel")).toBeInTheDocument();
    });

    expect(screen.getByText("Failed to load sessions")).toBeInTheDocument();
    expect(screen.getByText("Network connection lost")).toBeInTheDocument();
    expect(screen.queryByText(/0 sessions/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/No sessions yet/i)).not.toBeInTheDocument();

    const retryBtn = screen.getByTestId("sessions-retry-btn");
    expect(retryBtn).toBeInTheDocument();
  });

  it("13. omits draft_title and folder_name tag pills in Session column and mounts DashboardAmbientBackground", async () => {
    vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [
        {
          id: "s-writing-pill",
          title: "Writing Session Without Pill",
          document_count: 1,
          active_tab: "draft",
          is_archived: false,
          workspace_type: "writing",
          draft_id: "d-1",
          draft_title: "Hidden Draft Pill",
          created_at: "2026-11-10T10:00:00Z",
          updated_at: "2026-11-10T10:00:00Z",
          message_count: 2,
        },
        {
          id: "s-graph-pill",
          title: "Graph Session Without Pill",
          document_count: 2,
          active_tab: "graph",
          is_archived: false,
          workspace_type: "graph",
          folder_id: "f-1",
          folder_name: "Hidden Folder Pill",
          created_at: "2026-11-10T11:00:00Z",
          updated_at: "2026-11-10T11:00:00Z",
          message_count: 1,
        },
      ],
      meta: {
        total: 2,
        page: 1,
        per_page: 15,
        total_pages: 1,
        request_id: "req-pills",
        timestamp: "2026-11-10T11:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    renderWithClient(<SessionsManagerPage />);

    expect(await screen.findByText("Writing Session Without Pill")).toBeInTheDocument();
    expect(screen.getByText("Graph Session Without Pill")).toBeInTheDocument();
    expect(screen.queryByText("Hidden Draft Pill")).not.toBeInTheDocument();
    expect(screen.queryByText("Hidden Folder Pill")).not.toBeInTheDocument();
    expect(screen.getByTestId("dashboard-ambient-bg")).toBeInTheDocument();
    expect(screen.getByTestId("dashboard-celestial-beam")).toBeInTheDocument();
  });
});
