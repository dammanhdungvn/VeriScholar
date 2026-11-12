import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { KnowledgeGraphCanvas } from "../components/KnowledgeGraphCanvas";
import { KnowledgeGraphWorkspaceView } from "@/features/graph/components/KnowledgeGraphWorkspaceView";
import { libraryApi } from "../api/libraryApi";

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

vi.mock("../api/libraryApi", () => ({
  libraryApi: {
    getGraph: vi.fn(),
    getLibraryGraph: vi.fn(),
    getWikiPages: vi.fn().mockResolvedValue([]),
    getResearchGaps: vi.fn().mockResolvedValue({}),
    compileWikiPages: vi.fn().mockResolvedValue({}),
  },
}));

vi.mock("@/features/library/hooks/useFolderQueries", () => ({
  useFoldersListQuery: () => ({ data: [], isLoading: false }),
}));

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

describe("KnowledgeGraphClusterNavigation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockNavigate.mockReset();
  });

  describe("KnowledgeGraphCanvas Community Dropdown Filtering", () => {
    const mockGraphData = {
      nodes: [
        { id: "node-1", label: "Paper 1", type: "Paper", community_id: 1, degree: 1, group: "paper" },
        { id: "node-2", label: "Paper 2", type: "Paper", community_id: 2, degree: 1, group: "paper" },
      ],
      edges: [],
      communities: [
        { id: 1, label: "Attention Mechanisms", paper_count: 5, node_ids: ["node-1"] },
        { id: 2, label: "Diffusion Models", paper_count: 3, node_ids: ["node-2"] },
      ],
      total_nodes: 2,
      total_edges: 0,
    };

    it("does not render cluster synthesis button when a community is selected in dropdown", () => {
      render(
        <MemoryRouter>
          <KnowledgeGraphCanvas
            graphData={mockGraphData}
          />
        </MemoryRouter>
      );

      // Select community 1
      const select = screen.getByLabelText(/Filter by community|Lọc theo cộng đồng/i);
      fireEvent.change(select, { target: { value: "1" } });

      // Assert cluster synthesis buttons are completely purged
      expect(
        screen.queryByRole("button", { name: /Open Cluster Synthesis|Cluster Dossier|Cụm Tổng hợp/i })
      ).not.toBeInTheDocument();
    });
  });

  describe("WikiGraphWorkspaceView Toolbar Navigation", () => {
    const mockGraphData = {
      nodes: [
        { id: "node-1", label: "Paper 1", type: "Paper", community_id: 1, community_label: "Attention Cluster", degree: 1, group: "paper" },
      ],
      edges: [],
      communities: [
        { id: 1, label: "Attention Cluster", paper_count: 1, node_ids: ["node-1"] },
      ],
      total_nodes: 1,
      total_edges: 0,
    };

    it("does not render cluster synthesis or cluster dossier buttons in toolbar when a community is active", async () => {
      vi.mocked(libraryApi.getLibraryGraph).mockResolvedValue(mockGraphData as any);

      renderWithProviders(<KnowledgeGraphWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByLabelText(/Filter by community/i)).toBeInTheDocument();
      });

      // Filter by community 1 in dropdown
      const select = screen.getByLabelText(/Filter by community/i);
      fireEvent.change(select, { target: { value: "1" } });

      // Verify neither open-cluster-synthesis-btn nor cluster-dossier-toggle-btn exist
      expect(screen.queryByTestId("open-cluster-synthesis-btn")).not.toBeInTheDocument();
      expect(screen.queryByTestId("cluster-dossier-toggle-btn")).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: /Open Cluster Synthesis|Cluster Dossier/i })
      ).not.toBeInTheDocument();
    });
  });
});
