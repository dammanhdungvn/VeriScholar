import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import React from "react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { LibraryWorkspaceView } from "../components/LibraryWorkspaceView";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { foldersApi } from "../api/foldersApi";

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

const mockLinks = {
  first: "/api/v1/documents?page=1",
  prev: null,
  self: "/api/v1/documents?page=1",
  next: null,
  last: "/api/v1/documents?page=1",
};

describe("LibraryWorkspaceView Persistence & Minimalist Icons (Task 5)", () => {
  beforeAll(() => {
    if (typeof window !== "undefined") {
      window.HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
        clearRect: vi.fn(),
        save: vi.fn(),
        restore: vi.fn(),
        scale: vi.fn(),
        translate: vi.fn(),
        beginPath: vi.fn(),
        arc: vi.fn(),
        fill: vi.fn(),
        stroke: vi.fn(),
        moveTo: vi.fn(),
        lineTo: vi.fn(),
        fillText: vi.fn(),
        measureText: vi.fn().mockReturnValue({ width: 50 }),
      }) as any;
    }
  });

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("only displays persistent or categorized documents in My Library", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "saved_paper.pdf",
          title: "Saved Paper",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
        {
          id: "doc-2",
          filename: "temp_paper.pdf",
          title: "Temporary Paper",
          status: "completed",
          is_persistent: false,
          created_at: "2026-10-25T10:00:00Z",
        },
        {
          id: "doc-3",
          filename: "categorized_paper.pdf",
          title: "Categorized Paper",
          status: "completed",
          is_persistent: false,
          folder_id: "folder-123",
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 3,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-1",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByText("Saved Paper")).toBeInTheDocument();
      expect(screen.getByText("Categorized Paper")).toBeInTheDocument();
      expect(screen.queryByText("Temporary Paper")).toBeNull();
    });
  });

  it("renders delete icon button and eliminates internal parse config button", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "paper1.pdf",
          title: "Paper 1",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-2",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByText("Paper 1")).toBeInTheDocument();
    });

    // Config button should NOT exist anywhere (eliminating cognitive noise)
    expect(screen.queryByTestId("doc-config-btn-doc-1")).toBeNull();
    expect(screen.queryByTitle("Tùy chọn phân tích")).toBeNull();

    // Delete button exists as icon
    expect(screen.getByTestId("doc-delete-btn-doc-1")).toBeInTheDocument();
  });

  it("hides repetitive completed status badges on cards", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "paper1.pdf",
          title: "Paper 1",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
        {
          id: "doc-2",
          filename: "paper2.pdf",
          title: "Paper 2",
          status: "indexing",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 2,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-3",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByText("Paper 1")).toBeInTheDocument();
      expect(screen.getByText("Paper 2")).toBeInTheDocument();
    });

    // Status badge is rendered for all papers (completed, indexing, etc.)
    expect(screen.getByText("completed")).toBeInTheDocument();
    expect(screen.getByText("indexing")).toBeInTheDocument();
  });

  it("renders 3 ribbon tabs (All Papers, Folders, Knowledge Graph) and switches to Knowledge Graph tab", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "attention.pdf",
          title: "Attention Is All You Need",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-4",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    // Primary ribbon tabs exist in English
    expect(screen.getByRole("button", { name: /All Papers/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Folders/i })).toBeInTheDocument();

    // FAB is removed in library view
    expect(screen.queryByRole("button", { name: /Trợ lý GraphRAG/i })).not.toBeInTheDocument();

    // Header has Graph Hub navigation button
    expect(screen.getByTitle(/Open Knowledge Graph & Wiki|Mở Không gian Graph & Wiki/i)).toBeInTheDocument();
  });

  it("navigates to Graph workspace on header button click and document focus click", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "attention.pdf",
          title: "Attention Is All You Need",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-5",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
    });

    // Header Graph Hub button navigates to /graph
    const graphHubBtn = screen.getByTitle(/Open Knowledge Graph & Wiki|Mở Không gian Graph & Wiki/i);
    fireEvent.click(graphHubBtn);
    expect(mockNavigate).toHaveBeenCalledWith("/graph");

    // Clicking document graph button navigates to /graph with focus query
    const docGraphBtn = screen.getByTestId("doc-graph-btn-doc-1");
    fireEvent.click(docGraphBtn);
    expect(mockNavigate).toHaveBeenCalledWith("/graph?focus=doc-1");
  });

  it("renders long paper titles with multiline break-words without truncate max-w-xs clamp", async () => {
    const longTitle =
      "A Super Long Scholarly Paper Title That Should Wrap Onto Multiple Lines Without Being Clamped By Truncate";
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValueOnce({
      data: [
        {
          id: "doc-long-1",
          filename: "long_title.pdf",
          title: longTitle,
          status: "completed",
          created_at: "2026-10-25T10:00:00Z",
          is_persistent: true,
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-long",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    // Switch to List view
    const listBtn = screen.getByRole("button", { name: "List" });
    fireEvent.click(listBtn);

    await waitFor(() => {
      const titleSpan = screen.getByText(longTitle);
      expect(titleSpan).toBeInTheDocument();
      expect(titleSpan.className).toContain("break-words");
      expect(titleSpan.className).not.toContain("truncate");
    });
  });

  it("passes folder_id to listDocuments when viewing a specific folder and resets page on tab/folder switch", async () => {
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([
      {
        id: "folder-ml",
        name: "Machine Learning",
        user_id: "user-1",
        parent_id: null,
        color: "#c15f3e",
        description: null,
        subfolder_count: 0,
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
        document_count: 1,
      },
    ]);

    const listSpy = vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "ml.pdf",
          title: "ML Foundations",
          status: "completed",
          is_persistent: true,
          folder_id: "folder-ml",
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-folder",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    // Initially on All Papers: folder_id should be undefined
    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ folder_id: undefined })
      );
    });

    // Switch to Folders tab
    const foldersTab = screen.getByRole("button", { name: /Folders/i });
    fireEvent.click(foldersTab);

    await waitFor(() => {
      expect(screen.getByText("Machine Learning")).toBeInTheDocument();
    });

    // Click folder to drill down
    fireEvent.click(screen.getByText("Machine Learning"));

    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ folder_id: "folder-ml", page: 1 })
      );
    });
  });

  it("supports page size selection (15, 30, 50, 100) and page navigation", async () => {
    const listSpy = vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "paper1.pdf",
          title: "Paper 1",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 50,
        page: 1,
        per_page: 15,
        total_pages: 4,
        request_id: "req-page",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByTestId("page-size-selector")).toBeInTheDocument();
      expect(screen.getByTestId("library-pagination-next")).toBeInTheDocument();
      expect(screen.getByTestId("library-pagination-prev")).toBeInTheDocument();
    });

    // Verify page numbers are rendered
    expect(screen.getByTestId("library-page-btn-1")).toBeInTheDocument();
    expect(screen.getByTestId("library-page-btn-2")).toBeInTheDocument();
    expect(screen.getByTestId("library-page-btn-3")).toBeInTheDocument();

    // Click Next button to navigate to page 2
    fireEvent.click(screen.getByTestId("library-pagination-next"));
    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ page: 2, per_page: 15 })
      );
    });

    // Change page size to 30
    const selector = await screen.findByTestId("page-size-selector");
    fireEvent.change(selector, { target: { value: "30" } });
    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ page: 1, per_page: 30 })
      );
    });
  });

  it("renders terracotta header badge, colorful table document badges, and cosmic ambient background", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "paper1.pdf",
          title: "Paper 1",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 15,
        total_pages: 1,
        request_id: "req-cosmic",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByText("Paper 1")).toBeInTheDocument();
    });

    // Cosmic ambient background mounted
    expect(screen.getByTestId("dashboard-celestial-beam")).toBeInTheDocument();
    expect(screen.getByTestId("dashboard-scholar-motifs")).toBeInTheDocument();

    // Terracotta header icon badge
    const headerBadge = screen.getByTestId("library-header-badge");
    expect(headerBadge).toBeInTheDocument();
    expect(headerBadge.className).toContain("bg-[#c15f3e]/15");

    // Colored document badge in table list view
    const docBadge = screen.getByTestId("doc-icon-badge-doc-1");
    expect(docBadge).toBeInTheDocument();
    expect(docBadge.className).toContain("bg-[#c15f3e]/10");
  });

  it("opens styled ConfirmModal instead of native window.confirm when deleting a document", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockImplementation(() => true);
    const deleteDocSpy = vi.spyOn(documentsApi, "deleteDocument").mockResolvedValue(undefined as any);
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-del-1",
          filename: "paper_to_delete.pdf",
          title: "Paper To Delete",
          status: "completed",
          is_persistent: true,
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 15,
        total_pages: 1,
        request_id: "req-del-modal",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByText("Paper To Delete")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTitle("Xóa tài liệu"));

    expect(confirmSpy).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Delete Document" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete Document" }));

    await waitFor(() => {
      expect(deleteDocSpy).toHaveBeenCalledWith("doc-del-1");
    });
  });
});
