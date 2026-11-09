import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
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

    expect(screen.getByText("Phiên nghiên cứu & Trao đổi")).toBeInTheDocument();

    // Verify filter pills
    expect(screen.getByRole("button", { name: "Tất cả" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reading" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Writing" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Graph" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Đã lưu trữ" })).toBeInTheDocument();

    // Wait for sessions to be rendered
    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need Paper")).toBeInTheDocument();
    });

    expect(screen.getByText("Draft On Deep Learning Synthesis")).toBeInTheDocument();
    expect(screen.getByText("Graph Neural Networks Ontology")).toBeInTheDocument();
    // Non-archived active tab shouldn't show archived session initially
    expect(screen.queryByText("Archived Transformer Study")).not.toBeInTheDocument();

    // Live search input
    const searchInput = screen.getByPlaceholderText(/tìm kiếm/i);
    fireEvent.change(searchInput, { target: { value: "Synthesis" } });

    expect(screen.getByText("Draft On Deep Learning Synthesis")).toBeInTheDocument();
    expect(screen.queryByText("Attention Is All You Need Paper")).not.toBeInTheDocument();

    // Switch to Archived filter pill
    fireEvent.change(searchInput, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Đã lưu trữ" }));

    expect(screen.getByText("Archived Transformer Study")).toBeInTheDocument();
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

    const newSessionBtn = screen.getByRole("button", { name: "Phiên mới" });
    expect(newSessionBtn).toBeInTheDocument();
    expect(newSessionBtn).toHaveAttribute("aria-label", "Phiên mới");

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
});
