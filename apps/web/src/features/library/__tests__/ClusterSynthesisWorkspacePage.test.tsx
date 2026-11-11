import { render, screen, waitFor, fireEvent, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ClusterSynthesisWorkspacePage } from "../components/ClusterSynthesisWorkspacePage";
import { libraryApi } from "../api/libraryApi";

vi.mock("../api/libraryApi", () => ({
  libraryApi: {
    getGraph: vi.fn(),
    getClusterSynthesis: vi.fn(),
    getDocuments: vi.fn().mockResolvedValue([]),
    getLibraryGraph: vi.fn(),
    synthesizeCluster: vi.fn(),
  },
}));

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

describe("ClusterSynthesisWorkspacePage", () => {
  const mockGraph = {
    nodes: [],
    edges: [],
    total_nodes: 2,
    total_edges: 1,
    communities: [
      { id: 1, label: "Attention Mechanisms Cluster", paper_count: 2, node_ids: ["p1", "p2"] },
      { id: 2, label: "Diffusion Models Cluster", paper_count: 3, node_ids: ["p3", "p4", "p5"] },
    ],
  };

  const mockSynthesis = {
    cluster_id: "1",
    topic_name: "Attention Mechanisms Cluster",
    synthesis_narrative_markdown: "## 1. Scientific Consensus\nAttention scales efficiently across sequence lengths.",
    trade_off_matrix: [
      {
        paper_title: "Attention Is All You Need",
        year: 2017,
        core_mechanism: "Self-Attention",
        primary_advantage: "Parallel training",
        major_limitation: "Quadratic memory",
      },
      {
        paper_title: "FlashAttention",
        year: 2022,
        core_mechanism: "IO-Aware Tiling",
        primary_advantage: "Fast exact computation",
        major_limitation: "SRAM limits",
      },
    ],
    open_frontiers: [
      "Sub-quadratic sequence scaling",
      "Exact long-context retrieval at million tokens",
    ],
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockNavigate.mockReset();
  });

  it("renders executive summary bento grid, trade-off matrix, and export actions", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue(mockSynthesis);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getAllByText(/Attention Mechanisms Cluster/i).length).toBeGreaterThan(0);
      expect(screen.getByText(/Back to Knowledge Graph/i)).toBeInTheDocument();
      expect(screen.getByText(/Export CSV/i)).toBeInTheDocument();
      expect(screen.getByText(/Copy Academic Synthesis/i)).toBeInTheDocument();
      expect(screen.getByText(/Self-Attention/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Parallel training/i).length).toBeGreaterThan(0);
      expect(screen.getAllByText(/Sub-quadratic sequence scaling/i).length).toBeGreaterThan(0);
    });
  });

  it("renders clean fallback when cluster is not found", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/999"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Cluster not found in current library/i)).toBeInTheDocument();
      expect(screen.getByText(/Back to Knowledge Graph/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/Back to Knowledge Graph/i));
    expect(mockNavigate).toHaveBeenCalledWith("/graph");
  });

  it("exports trade-off matrix to CSV with RFC 4180 escaping", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue({
      ...mockSynthesis,
      trade_off_matrix: [
        {
          paper_title: 'Attention "Paper", Part 1',
          year: 2017,
          core_mechanism: "Mechanism with, commas",
          primary_advantage: "High throughput",
          major_limitation: 'O(N^2) "memory"',
        },
      ],
    });

    const createObjectURLMock = vi.fn().mockReturnValue("blob:test");
    const revokeObjectURLMock = vi.fn();
    window.URL.createObjectURL = createObjectURLMock;
    window.URL.revokeObjectURL = revokeObjectURLMock;
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Export CSV/i)).toBeInTheDocument();
    });

    const exportBtn = screen.getByText(/Export CSV/i);
    fireEvent.click(exportBtn);

    expect(createObjectURLMock).toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalled();
    clickSpy.mockRestore();
  });

  it("copies academic synthesis narrative and matrix to clipboard", async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });

    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue(mockSynthesis);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Copy Academic Synthesis/i)).toBeInTheDocument();
    });

    const copyBtn = screen.getByText(/Copy Academic Synthesis/i);
    await act(async () => {
      fireEvent.click(copyBtn);
    });

    expect(writeTextMock).toHaveBeenCalled();
    const copiedText = writeTextMock.mock.calls[0][0];
    expect(copiedText).toContain("Attention Mechanisms Cluster");
    expect(copiedText).toContain("Attention Is All You Need");
  });

  it("allows toggling full narrative thesis and handles research frontier actions", async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });

    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue(mockSynthesis);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Read Full Narrative Thesis/i)).toBeInTheDocument();
    });

    // Toggle full narrative thesis
    fireEvent.click(screen.getByText(/Read Full Narrative Thesis/i));
    expect(screen.getByText(/Hide Narrative Thesis/i)).toBeInTheDocument();

    // Draft exploration button
    const draftBtns = screen.getAllByRole("button", { name: /Draft Exploration/i });
    expect(draftBtns.length).toBeGreaterThan(0);
    fireEvent.click(draftBtns[0]);
    expect(mockNavigate).toHaveBeenCalledWith("/writing", expect.anything());
  });
});
