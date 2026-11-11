import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SynthesisDossierPane } from "../components/SynthesisDossierPane";
import { KnowledgeGraphCanvas } from "../components/KnowledgeGraphCanvas";
import { WikiGraphWorkspaceView } from "@/features/wiki/components/WikiGraphWorkspaceView";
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
    synthesizeCluster: vi.fn().mockResolvedValue({
      cluster_id: "1",
      topic_name: "Attention Cluster",
      synthesis_narrative_markdown: "Summary",
      trade_off_matrix: [],
      open_frontiers: [],
    }),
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

  describe("SynthesisDossierPane Navigation", () => {
    const mockDossier1 = {
      cluster_id: "1",
      topic_name: "Attention Cluster",
      synthesis_narrative_markdown: "Summary",
      trade_off_matrix: [],
      open_frontiers: [],
    };

    const mockDossier2 = {
      cluster_id: "cluster-2",
      topic_name: "Diffusion Models",
      synthesis_narrative_markdown: "Summary",
      trade_off_matrix: [],
      open_frontiers: [],
    };

    it("renders 'Full Screen Workspace ↗' button with valid cluster link", () => {
      const onOpenFullScreen = vi.fn();
      render(
        <MemoryRouter>
          <SynthesisDossierPane
            clusterId="1"
            topicName="Attention Cluster"
            isOpen={true}
            onClose={() => {}}
            onOpenFullScreen={onOpenFullScreen}
            data={mockDossier1}
          />
        </MemoryRouter>
      );

      const fullScreenBtn = screen.getByRole("button", { name: /Full Screen Workspace/i });
      expect(fullScreenBtn).toBeInTheDocument();
      fireEvent.click(fullScreenBtn);
      expect(onOpenFullScreen).toHaveBeenCalledWith("1");
    });

    it("navigates to /graph/clusters/:clusterId when onOpenFullScreen is omitted", () => {
      render(
        <MemoryRouter>
          <SynthesisDossierPane
            clusterId="cluster-2"
            topicName="Diffusion Models"
            isOpen={true}
            onClose={() => {}}
            data={mockDossier2}
          />
        </MemoryRouter>
      );

      const fullScreenBtn = screen.getByRole("button", { name: /Full Screen Workspace/i });
      expect(fullScreenBtn).toBeInTheDocument();
      fireEvent.click(fullScreenBtn);
      expect(mockNavigate).toHaveBeenCalledWith("/graph/clusters/2");
    });
  });

  describe("KnowledgeGraphCanvas Community Dropdown Navigation", () => {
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

    it("renders 'Open Cluster Synthesis ↗' button when a community is selected in the dropdown", () => {
      const onOpenClusterSynthesis = vi.fn();
      render(
        <MemoryRouter>
          <KnowledgeGraphCanvas
            graphData={mockGraphData}
            onOpenClusterSynthesis={onOpenClusterSynthesis}
          />
        </MemoryRouter>
      );

      // Initially no specific community selected ("all") -> button not rendered
      expect(screen.queryByRole("button", { name: /Open Cluster Synthesis|Mở Cụm Tổng hợp/i })).not.toBeInTheDocument();

      // Select community 1
      const select = screen.getByLabelText(/Filter by community|Lọc theo cộng đồng/i);
      fireEvent.change(select, { target: { value: "1" } });

      const openClusterBtn = screen.getByRole("button", { name: /Open Cluster Synthesis|Mở Cụm Tổng hợp/i });
      expect(openClusterBtn).toBeInTheDocument();

      fireEvent.click(openClusterBtn);
      expect(onOpenClusterSynthesis).toHaveBeenCalledWith("1");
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

    it("renders 'Mở Cụm Tổng hợp ↗' button in top toolbar when a community node or dropdown is active and opens in a new tab", async () => {
      const windowOpenSpy = vi.spyOn(window, "open").mockImplementation(() => null);
      vi.mocked(libraryApi.getLibraryGraph).mockResolvedValue(mockGraphData as any);

      renderWithProviders(<WikiGraphWorkspaceView />);

      await waitFor(() => {
        expect(screen.getByLabelText(/Filter by community|Lọc theo cộng đồng/i)).toBeInTheDocument();
      });

      // Filter by community 1 in dropdown
      const select = screen.getByLabelText(/Filter by community|Lọc theo cộng đồng/i);
      fireEvent.change(select, { target: { value: "1" } });

      // Prominent toolbar button appears
      const toolbarOpenBtn = screen.getByTestId("open-cluster-synthesis-btn");
      expect(toolbarOpenBtn).toBeInTheDocument();
      expect(toolbarOpenBtn).toHaveTextContent("Mở Cụm Tổng hợp ↗");

      fireEvent.click(toolbarOpenBtn);
      expect(windowOpenSpy).toHaveBeenCalledWith("/graph/clusters/1", "_blank");
    });
  });
});
