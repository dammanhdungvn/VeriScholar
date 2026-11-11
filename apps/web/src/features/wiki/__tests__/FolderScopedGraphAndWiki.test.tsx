import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";
import { WikiGraphWorkspaceView } from "../components/WikiGraphWorkspaceView";
import { FolderCard } from "@/features/library/components/FolderCard";
import { libraryApi } from "@/features/library/api/libraryApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";
import type { FolderItem } from "@/features/library/types";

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
      fillRect: vi.fn(),
      measureText: vi.fn().mockReturnValue({ width: 50 }),
      getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
    }) as any;
  }
});

const mockFolders: FolderItem[] = [
  {
    id: "folder-arch",
    name: "System Architecture",
    user_id: "user-1",
    parent_id: null,
    color: "#6366f1",
    description: "Architecture papers",
    document_count: 5,
    subfolder_count: 1,
    created_at: "2026-10-25T10:00:00Z",
    updated_at: "2026-10-25T10:00:00Z",
  },
  {
    id: "folder-ai",
    name: "Generative AI",
    user_id: "user-1",
    parent_id: "folder-arch",
    color: "#cc785c",
    description: "AI papers",
    document_count: 8,
    subfolder_count: 0,
    created_at: "2026-10-25T10:00:00Z",
    updated_at: "2026-10-25T10:00:00Z",
  },
];

function LocationTracker() {
  const location = useLocation();
  return <div data-testid="current-location">{location.pathname + location.search}</div>;
}

function renderWithProviders(ui: React.ReactElement, initialRoute: string = "/graph") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        gcTime: 0,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <Routes>
          <Route
            path="*"
            element={
              <>
                <LocationTracker />
                {ui}
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Folder-Scoped Knowledge Graph & Wiki Workspace", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useWikiGraphStore.getState().reset();

    vi.spyOn(foldersApi, "listFolders").mockResolvedValue(mockFolders);

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-1",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 3,
          group: "paper",
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue([
      {
        id: "w-1",
        slug: "attention-mechanism",
        title: "Self-Attention Mechanism",
        page_type: "concept",
        markdown_content: "Scaled Dot-Product Attention equation",
        yaml_metadata: {},
        wikilinks: [],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
    ]);

    vi.spyOn(libraryApi, "getResearchGaps").mockResolvedValue({
      total_papers_analyzed: 5,
      identified_limitations: [],
      unsolved_frontiers: [],
      recommended_directions: [],
      synthesized_matrix_markdown: "### Research Gaps Summary",
    });

    vi.spyOn(libraryApi, "compileWikiPages").mockResolvedValue([]);
  });

  it("Mounting inside /graph?folder=folder-arch initializes selectedFolderId === 'folder-arch' and calls graph, wiki, and gaps scoped to folder-arch", async () => {
    renderWithProviders(<WikiGraphWorkspaceView />, "/graph?folder=folder-arch");

    // Scope Pill should exist
    const scopePill = await screen.findByTestId("folder-scope-pill");
    expect(scopePill).toBeInTheDocument();
    await waitFor(() => {
      expect(scopePill).toHaveTextContent("System Architecture");
    });

    // Store holds selectedFolderId
    expect(useWikiGraphStore.getState().selectedFolderId).toBe("folder-arch");

    // APIs called with folderId === 'folder-arch' and includeSubfolders === true
    await waitFor(() => {
      expect(libraryApi.getLibraryGraph).toHaveBeenCalledWith(
        "folder-arch",
        true,
        expect.anything()
      );
      expect(libraryApi.listWikiPages).toHaveBeenCalledWith("folder-arch", true);
      expect(libraryApi.getResearchGaps).toHaveBeenCalledWith("folder-arch");
    });
  });

  it("Clicking folder-scope-pill dropdown and picking another folder updates ?folder=folder-ai, resets activeWikiSlug, and refetches for folder-ai", async () => {
    useWikiGraphStore.getState().setActiveWikiSlug("attention-mechanism");
    expect(useWikiGraphStore.getState().activeWikiSlug).toBe("attention-mechanism");

    renderWithProviders(<WikiGraphWorkspaceView />, "/graph?folder=folder-arch");

    const scopePill = await screen.findByTestId("folder-scope-pill");
    fireEvent.click(scopePill);

    // Dropdown should be visible with option for Generative AI
    const folderAiOption = await screen.findByTestId("folder-scope-option-folder-ai");
    expect(folderAiOption).toBeInTheDocument();
    fireEvent.click(folderAiOption);

    // URL should update to ?folder=folder-ai
    await waitFor(() => {
      expect(screen.getByTestId("current-location")).toHaveTextContent("/graph?folder=folder-ai");
    });

    // Store resets activeWikiSlug and sets selectedFolderId
    expect(useWikiGraphStore.getState().selectedFolderId).toBe("folder-ai");
    expect(useWikiGraphStore.getState().activeWikiSlug).toBeNull();

    // Refetched for folder-ai
    await waitFor(() => {
      expect(libraryApi.getLibraryGraph).toHaveBeenCalledWith(
        "folder-ai",
        true,
        expect.anything()
      );
      expect(libraryApi.listWikiPages).toHaveBeenCalledWith("folder-ai", true);
      expect(libraryApi.getResearchGaps).toHaveBeenCalledWith("folder-ai");
    });
  });

  it("Clicking 'Toàn bộ thư viện' in scope dropdown removes ?folder param and resets folder scope", async () => {
    renderWithProviders(<WikiGraphWorkspaceView />, "/graph?folder=folder-arch");

    const scopePill = await screen.findByTestId("folder-scope-pill");
    fireEvent.click(scopePill);

    const allOption = await screen.findByTestId("folder-scope-option-all");
    fireEvent.click(allOption);

    await waitFor(() => {
      expect(screen.getByTestId("current-location").textContent).toBe("/graph");
    });

    expect(useWikiGraphStore.getState().selectedFolderId).toBeNull();
    await waitFor(() => {
      expect(libraryApi.getLibraryGraph).toHaveBeenCalledWith(null, true, expect.anything());
      expect(libraryApi.listWikiPages).toHaveBeenCalledWith(null, true);
      expect(libraryApi.getResearchGaps).toHaveBeenCalledWith(null);
    });
  });

  it("Toggling 'Bao gồm thư mục con' checkbox updates includeSubfolders and refetches scoped queries with false", async () => {
    renderWithProviders(<WikiGraphWorkspaceView />, "/graph?folder=folder-arch");

    const scopePill = await screen.findByTestId("folder-scope-pill");
    fireEvent.click(scopePill);

    const subfoldersCheckbox = await screen.findByTestId("folder-scope-include-subfolders");
    expect(subfoldersCheckbox).toBeChecked();

    fireEvent.click(subfoldersCheckbox);
    expect(subfoldersCheckbox).not.toBeChecked();

    expect(useWikiGraphStore.getState().includeSubfolders).toBe(false);

    await waitFor(() => {
      expect(libraryApi.getLibraryGraph).toHaveBeenCalledWith(
        "folder-arch",
        false,
        expect.anything()
      );
      expect(libraryApi.listWikiPages).toHaveBeenCalledWith("folder-arch", false);
    });
  });

  it("Clicking 'Xem Graph ↗' on FolderCard stops propagation and navigates to /graph?folder={folder.id}", async () => {
    const handleCardClick = vi.fn();
    const handleRename = vi.fn();
    const handleDelete = vi.fn();

    renderWithProviders(
      <FolderCard
        folder={mockFolders[0]}
        paperCount={5}
        onClick={handleCardClick}
        onRename={handleRename}
        onDelete={handleDelete}
      />,
      "/library"
    );

    const openGraphBtn = screen.getByTestId("folder-open-graph-folder-arch");
    expect(openGraphBtn).toBeInTheDocument();
    expect(openGraphBtn).toHaveTextContent(/View Graph ↗|Xem Graph ↗/i);

    fireEvent.click(openGraphBtn);

    // Card onClick should NOT be called due to stopPropagation
    expect(handleCardClick).not.toHaveBeenCalled();

    // Navigated to /graph?folder=folder-arch
    await waitFor(() => {
      expect(screen.getByTestId("current-location")).toHaveTextContent(
        "/graph?folder=folder-arch"
      );
    });
  });
});
