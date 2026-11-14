import { render, screen, fireEvent, waitFor } from "@testing-library/react";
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

describe("LibraryWorkspaceViewFix (Task 6)", () => {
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
    localStorage.clear();
  });

  it("calculates accurate paper counts per folder from doc.folder_id in Folders tab", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "rag1.pdf",
          title: "GraphRAG Paper 1",
          status: "completed",
          is_persistent: true,
          folder_id: "folder-rag",
          created_at: "2026-11-01T00:00:00Z",
        },
        {
          id: "doc-2",
          filename: "rag2.pdf",
          title: "GraphRAG Paper 2",
          status: "completed",
          is_persistent: true,
          folder_id: "folder-rag",
          created_at: "2026-11-01T00:00:00Z",
        },
        {
          id: "doc-3",
          filename: "agents.pdf",
          title: "Autonomous Agents",
          status: "completed",
          is_persistent: true,
          folder_id: "folder-agents",
          created_at: "2026-11-01T00:00:00Z",
        },
      ],
      meta: {
        total: 3,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-1",
        timestamp: "2026-11-01T00:00:00Z",
      },
      links: mockLinks,
    });

    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([
      {
        id: "folder-rag",
        name: "GraphRAG Systems",
        user_id: "u-1",
        parent_id: null,
        color: "#c15f3e",
        description: null,
        subfolder_count: 0,
        document_count: 2,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
      },
      {
        id: "folder-agents",
        name: "Agent Architectures",
        user_id: "u-1",
        parent_id: null,
        color: "#c15f3e",
        description: null,
        subfolder_count: 0,
        document_count: 1,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
      },
    ]);

    renderWithProviders(<LibraryWorkspaceView />);

    // Switch to Folders tab
    const foldersTab = screen.getByRole("button", { name: /folders/i });
    fireEvent.click(foldersTab);

    await waitFor(() => {
      expect(screen.getByText("GraphRAG Systems")).toBeInTheDocument();
      expect(screen.getByText("Agent Architectures")).toBeInTheDocument();
    });

    // Check paper counts
    expect(screen.getByText(/2 papers/i)).toBeInTheDocument();
    expect(screen.getByText(/1 paper/i)).toBeInTheDocument();
  });

  it("renders active star state for starred_at / is_starred and calls toggleStarDocument on click", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        {
          id: "doc-starred",
          filename: "starred.pdf",
          title: "Starred Research Paper",
          status: "completed",
          is_persistent: true,
          is_starred: true,
          starred_at: "2026-11-01T12:00:00Z",
          created_at: "2026-11-01T00:00:00Z",
        },
        {
          id: "doc-unstarred",
          filename: "unstarred.pdf",
          title: "Unstarred Research Paper",
          status: "completed",
          is_persistent: true,
          is_starred: false,
          starred_at: null,
          created_at: "2026-11-01T00:00:00Z",
        },
      ],
      meta: {
        total: 2,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-1",
        timestamp: "2026-11-01T00:00:00Z",
      },
      links: mockLinks,
    });

    const toggleStarSpy = vi.spyOn(documentsApi, "toggleStarDocument" as any).mockResolvedValue({
      document_id: "doc-starred",
      is_starred: false,
      starred_at: null,
      folder_id: null,
      graph_extraction_status: "pruned",
    });

    renderWithProviders(<LibraryWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByText("Starred Research Paper")).toBeInTheDocument();
    });

    // Star buttons on cards: first should be starred (amber), second should be unstarred (muted)
    const starButtons = screen.getAllByRole("button").filter((btn) => {
      return btn.getAttribute("data-testid")?.startsWith("doc-star-btn-");
    });
    expect(starButtons.length).toBeGreaterThanOrEqual(2);

    // Starred item's SVG has fill-amber-400
    const starredSvg = starButtons[0].querySelector("svg");
    expect(starredSvg).toHaveClass("fill-amber-400");

    // Clicking star button calls documentsApi.toggleStarDocument
    fireEvent.click(starButtons[0]);

    await waitFor(() => {
      expect(toggleStarSpy).toHaveBeenCalledWith("doc-starred");
    });

    // Move to Folder modal should NOT be opened by clicking star
    expect(screen.queryByText(/Di chuyển bài báo vào thư mục/i)).not.toBeInTheDocument();
  });

  describe("Task 1 Refinement: Default List View, LocalStorage Persistence & Remove AI Assistant FAB", () => {
    const mockSingleDocList = {
      data: [
        {
          id: "doc-sample-1",
          filename: "attention_is_all_you_need.pdf",
          title: "Attention Is All You Need",
          authors: ["Ashish Vaswani", "Noam Shazeer"],
          publication_year: 2017,
          status: "completed",
          is_persistent: true,
          created_at: "2026-11-01T00:00:00Z",
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-1",
        timestamp: "2026-11-01T00:00:00Z",
      },
      links: mockLinks,
    };

    it("defaults to 'list' layout on first render when no localStorage value is present and renders table view", async () => {
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockSingleDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      expect(localStorage.getItem("verischolar:library:layout")).toBeNull();

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
      });

      // Active button check
      const listBtn = screen.getByRole("button", { name: "List" });
      expect(listBtn).toHaveClass("text-[#c15f3e]");

      // Table should be rendered in list view
      expect(screen.getByRole("table")).toBeInTheDocument();
      expect(screen.getByText("Document")).toBeInTheDocument();
      expect(screen.getByText("Authors")).toBeInTheDocument();
      expect(screen.getByText("Year")).toBeInTheDocument();

      // Step 1: Verify authors and year rendering in Library table without showing '—'
      expect(screen.getByText("Ashish Vaswani, Noam Shazeer")).toBeInTheDocument();
      expect(screen.getByText("2017")).toBeInTheDocument();
      expect(screen.queryByText("—")).not.toBeInTheDocument();
    });

    it("formats authors cleanly with 'et al.' for >3 authors and renders year badge or dash", async () => {
      const mockVariousDocs = {
        data: [
          {
            id: "doc-team",
            filename: "team_paper.pdf",
            title: "Scaling Laws for Neural Language Models",
            authors: ["Jared Kaplan", "Sam McCandlish", "Tom Henighan", "Tom B. Brown"],
            publication_year: 2020,
            status: "completed",
            is_persistent: true,
            created_at: "2026-11-01T00:00:00Z",
          },
          {
            id: "doc-unknown",
            filename: "untitled.pdf",
            title: "Untitled Manuscript",
            authors: null,
            publication_year: null,
            status: "completed",
            is_persistent: true,
            created_at: "2026-11-01T00:00:00Z",
          },
        ],
        meta: { total: 2, page: 1, per_page: 24, total_pages: 1, request_id: "req-various", timestamp: "2026-11-01T00:00:00Z" },
        links: mockLinks,
      };

      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockVariousDocs as any);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("Scaling Laws for Neural Language Models")).toBeInTheDocument();
      });

      // > 3 authors: first author + et al. with tooltip title containing all authors
      const etAlSpan = screen.getByText("Jared Kaplan et al.");
      expect(etAlSpan).toBeInTheDocument();
      expect(etAlSpan).toHaveAttribute(
        "title",
        "Jared Kaplan, Sam McCandlish, Tom Henighan, Tom B. Brown"
      );

      // Year badge
      expect(screen.getByText("2020")).toBeInTheDocument();

      // Missing authors and year: both show dash "—"
      const dashes = screen.getAllByText("—");
      expect(dashes.length).toBeGreaterThanOrEqual(2);
    });

    it("persists viewLayout to localStorage when toggling to 'grid' and back to 'list'", async () => {
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockSingleDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
      });

      const gridBtn = screen.getByRole("button", { name: "Grid" });
      const listBtn = screen.getByRole("button", { name: "List" });

      // Toggle to grid
      fireEvent.click(gridBtn);
      expect(localStorage.getItem("verischolar:library:layout")).toBe("grid");
      expect(gridBtn).toHaveClass("text-[#c15f3e]");
      expect(screen.queryByRole("table")).not.toBeInTheDocument();

      // Toggle back to list
      fireEvent.click(listBtn);
      expect(localStorage.getItem("verischolar:library:layout")).toBe("list");
      expect(listBtn).toHaveClass("text-[#c15f3e]");
      expect(screen.getByRole("table")).toBeInTheDocument();
    });

    it("restores initial layout from localStorage if already saved as 'grid'", async () => {
      localStorage.setItem("verischolar:library:layout", "grid");
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockSingleDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
      });

      const gridBtn = screen.getByRole("button", { name: "Grid" });
      expect(gridBtn).toHaveClass("text-[#c15f3e]");
      expect(screen.queryByRole("table")).not.toBeInTheDocument();
    });

    it("verifies GraphRagAssistantFab is completely absent from the DOM", async () => {
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockSingleDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
      });

      // Floating button should not exist
      expect(screen.queryByRole("button", { name: /Trợ lý GraphRAG/i })).not.toBeInTheDocument();
      expect(screen.queryByText(/Trợ lý GraphRAG/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/GraphRAG Assistant/i)).not.toBeInTheDocument();
    });
  });

  describe("Library Star & Starred Tab Decoupling", () => {
    const mockMultiDocList = {
      data: [
        {
          id: "doc-starred-1",
          filename: "starred_paper.pdf",
          title: "Starred Important Paper",
          authors: ["Alice"],
          publication_year: 2024,
          status: "completed",
          is_persistent: true,
          is_starred: true,
          starred_at: "2026-11-01T00:00:00Z",
          created_at: "2026-11-01T00:00:00Z",
        },
        {
          id: "doc-unstarred-2",
          filename: "unstarred_paper.pdf",
          title: "Unstarred Regular Library Paper",
          authors: ["Bob"],
          publication_year: 2023,
          status: "completed",
          is_persistent: true,
          is_starred: false,
          created_at: "2026-11-02T00:00:00Z",
        },
      ],
      meta: {
        total: 2,
        page: 1,
        per_page: 24,
        total_pages: 1,
        request_id: "req-multi",
        timestamp: "2026-11-02T00:00:00Z",
      },
      links: mockLinks,
    };

    it("renders 'All Papers' and 'Folders' ribbon tabs with Starred inline filter button", async () => {
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockMultiDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("Starred Important Paper")).toBeInTheDocument();
      });

      expect(screen.getByText("All Papers")).toBeInTheDocument();
      expect(screen.getByText("Folders")).toBeInTheDocument();
      expect(screen.getByTestId("filter-starred-btn")).toBeInTheDocument();

      // In All Papers tab, both documents are rendered
      expect(screen.getByText("Starred Important Paper")).toBeInTheDocument();
      expect(screen.getByText("Unstarred Regular Library Paper")).toBeInTheDocument();
    });

    it("filters to only starred papers when inline 'Starred' button is clicked", async () => {
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockMultiDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("Starred Important Paper")).toBeInTheDocument();
        expect(screen.getByText("Unstarred Regular Library Paper")).toBeInTheDocument();
      });

      // Click inline "Starred" filter button
      const starredFilterBtn = screen.getByTestId("filter-starred-btn");
      fireEvent.click(starredFilterBtn);

      // Only starred paper should remain visible
      expect(screen.getByText("Starred Important Paper")).toBeInTheDocument();
      expect(screen.queryByText("Unstarred Regular Library Paper")).not.toBeInTheDocument();
    });

    it("toggles star without evicting the paper from library and includes proper aria-labels", async () => {
      const toggleStarSpy = vi.spyOn(documentsApi, "toggleStarDocument").mockResolvedValue({
        id: "doc-starred-1",
        is_starred: false,
        starred_at: null,
      } as any);
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockMultiDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByTestId("doc-star-btn-doc-starred-1")).toBeInTheDocument();
      });

      const starBtn = screen.getByTestId("doc-star-btn-doc-starred-1");
      expect(starBtn.getAttribute("title")).toMatch(/Unstar paper|Bỏ yêu thích|Bỏ đánh dấu sao/i);

      fireEvent.click(starBtn);

      await waitFor(() => {
        expect(toggleStarSpy).toHaveBeenCalledWith("doc-starred-1");
      });
    });

    it("displays 'No starred papers yet' and hides pagination bar when 0 starred papers match", async () => {
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
        data: [],
        meta: { total: 0, page: 1, per_page: 15, total_pages: 0 },
      } as any);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      const starredBtn = screen.getByTestId("filter-starred-btn");
      fireEvent.click(starredBtn);

      await waitFor(() => {
        expect(screen.getByText("No starred papers yet")).toBeInTheDocument();
        expect(
          screen.getByText("Click the star icon on any paper to add it to your favorites.")
        ).toBeInTheDocument();
      });

      // Pagination bar should not be rendered
      expect(screen.queryByTestId("library-pagination-bar")).not.toBeInTheDocument();
    });

    it("renders single-line header with inline count badge without subtitle", async () => {
      vi.spyOn(documentsApi, "listDocuments").mockResolvedValue(mockMultiDocList);
      vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);

      renderWithProviders(<LibraryWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByText("My Library")).toBeInTheDocument();
      });

      // No "{count} documents" subtitle paragraph
      expect(screen.queryByText(/documents$/i)).not.toBeInTheDocument();
    });
  });
});
