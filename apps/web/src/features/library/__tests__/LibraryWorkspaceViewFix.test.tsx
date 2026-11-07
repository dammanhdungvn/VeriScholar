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
      const svg = btn.querySelector("svg");
      return svg && svg.classList.contains("lucide-star");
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
});
