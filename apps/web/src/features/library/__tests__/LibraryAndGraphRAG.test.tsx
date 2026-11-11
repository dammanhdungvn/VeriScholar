import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { KnowledgeSubgraphViewer } from "../components/KnowledgeSubgraphViewer";
import { GraphRagAssistantFab } from "../components/GraphRagAssistantFab";
import { LibraryWorkspaceView } from "../components/LibraryWorkspaceView";
import { libraryApi } from "../api/libraryApi";
import { foldersApi } from "../api/foldersApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import type { GraphSubgraph } from "../types";

const mockSubgraph: GraphSubgraph = {
  nodes: [
    {
      id: "uuid-1",
      type: "Method",
      name: "Transformer",
      degree_centrality: 8,
      role: "method_hub",
    },
    {
      id: "uuid-2",
      type: "Paper",
      name: "Attention Is All You Need (2017)",
      year: 2017,
      degree_centrality: 14,
      role: "prior_work",
    },
    {
      id: "uuid-3",
      type: "Paper",
      name: "An Image is Worth 16x16 Words (2020)",
      year: 2020,
      degree_centrality: 6,
      role: "derivative_work",
    },
    {
      id: "uuid-4",
      type: "MetricResult",
      name: "BLEU: 28.4",
      degree_centrality: 2,
      role: "metric",
    },
    {
      id: "uuid-5",
      type: "MetricResult",
      name: "Top-1 Accuracy: 88.55%",
      degree_centrality: 2,
      role: "metric",
    },
    {
      id: "uuid-6",
      type: "Dataset",
      name: "WMT-2014 En-De",
      degree_centrality: 4,
    },
  ],
  edges: [
    {
      document_id: "uuid-doc-1",
      source: "uuid-2",
      target: "uuid-1",
      type: "PROPOSES",
      evidence_chunk_id: "chunk-101",
      page_number: 3,
    },
    {
      document_id: "uuid-doc-2",
      source: "uuid-3",
      target: "uuid-1",
      type: "PROPOSES",
      evidence_chunk_id: "chunk-202",
      page_number: 2,
    },
    {
      document_id: "uuid-doc-1",
      source: "uuid-1",
      target: "uuid-4",
      type: "ACHIEVES",
      evidence_chunk_id: "chunk-108",
      page_number: 8,
    },
    {
      document_id: "uuid-doc-2",
      source: "uuid-1",
      target: "uuid-5",
      type: "ACHIEVES",
      evidence_chunk_id: "chunk-205",
      page_number: 5,
    },
    {
      document_id: "uuid-doc-1",
      source: "uuid-1",
      target: "uuid-6",
      type: "EVALUATED_ON",
      page_number: 7,
    },
  ],
  evidence: [
    {
      chunk_id: "chunk-108",
      document_id: "uuid-doc-1",
      page_number: 8,
      chunk_text: "The model achieves 28.4 BLEU on the WMT 2014 English-to-German task.",
      bbox: [{ page_number: 8, x: 100, y: 200, width: 300, height: 50 }],
    },
  ],
};

const mockLinks = {
  first: "/api/v1/documents?page=1",
  prev: null,
  self: "/api/v1/documents?page=1",
  next: null,
  last: "/api/v1/documents?page=1",
};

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

describe("KnowledgeSubgraphViewer", () => {
  it("renders all 4 entity node types with sizes proportional to degree_centrality", () => {
    const { container } = render(<KnowledgeSubgraphViewer subgraph={mockSubgraph} />);

    // 1. Verify all 4 node types are rendered
    expect(screen.getByText("Transformer")).toBeInTheDocument();
    expect(screen.getByText("Attention Is All You Need (2017)")).toBeInTheDocument();
    expect(screen.getByText("WMT-2014 En-De")).toBeInTheDocument();
    expect(screen.getByText("BLEU: 28.4")).toBeInTheDocument();

    // 2. Node with higher degree_centrality (uuid-2, degree: 14) has larger radius than uuid-4 (degree: 2)
    const highDegreeCircle = container.querySelector('[data-node-id="uuid-2"] circle');
    const lowDegreeCircle = container.querySelector('[data-node-id="uuid-4"] circle');

    expect(highDegreeCircle).not.toBeNull();
    expect(lowDegreeCircle).not.toBeNull();

    const highRadius = Number(highDegreeCircle?.getAttribute("r") || 0);
    const lowRadius = Number(lowDegreeCircle?.getAttribute("r") || 0);
    expect(highRadius).toBeGreaterThan(lowRadius);
  });

  it("renders edges connecting nodes in SVG", () => {
    const { container } = render(<KnowledgeSubgraphViewer subgraph={mockSubgraph} />);

    const edges = container.querySelectorAll('[data-testid="graph-edge"]');
    expect(edges.length).toBe(mockSubgraph.edges.length);
  });

  it("calls onEdgeSelect with page and evidence information when an edge is clicked or double clicked", () => {
    const onEdgeSelect = vi.fn();
    const { container } = render(
      <KnowledgeSubgraphViewer subgraph={mockSubgraph} onEdgeSelect={onEdgeSelect} />
    );

    // Target the edge connecting uuid-1 to uuid-4 (ACHIEVES, page 8, chunk-108)
    const targetEdge = container.querySelector(
      '[data-edge-key="uuid-1->uuid-4"]'
    ) || container.querySelector('[data-testid="graph-edge"]');

    expect(targetEdge).not.toBeNull();
    fireEvent.doubleClick(targetEdge!);

    expect(onEdgeSelect).toHaveBeenCalled();
    const [selectedEdge, evidence] = onEdgeSelect.mock.calls[0];
    expect(selectedEdge.page_number).toBe(8);
    expect(selectedEdge.document_id).toBe("uuid-doc-1");
    expect(evidence).toBeDefined();
    expect(evidence?.chunk_id).toBe("chunk-108");
  });
});

describe("LibraryWorkspaceView Bibliometrics Purge", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("does not render View Bibliometrics button when drilling into a folder", async () => {
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([
      {
        id: "folder-1",
        name: "Deep Learning",
        color: "#3B82F6",
        description: null,
        parent_id: null,
        user_id: "user-1",
        document_count: 0,
        subfolder_count: 0,
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
    ]);
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [],
      meta: {
        total: 0,
        page: 1,
        per_page: 15,
        total_pages: 1,
        request_id: "req-1",
        timestamp: "2026-10-25T10:00:00Z",
      },
      links: mockLinks,
    });

    renderWithProviders(<LibraryWorkspaceView />);

    // Click on Folders tab
    const foldersTab = await screen.findByRole("button", { name: /folders/i });
    fireEvent.click(foldersTab);

    // Click on folder to drill down
    const folderCard = await screen.findByText("Deep Learning");
    fireEvent.click(folderCard);

    // Verify "Back to Folders" is displayed, but NO "View Bibliometrics" button exists
    await waitFor(() => {
      expect(screen.getByText("Back to Folders")).toBeInTheDocument();
    });
    expect(screen.queryByText(/View Bibliometrics|Hide Bibliometrics/i)).not.toBeInTheDocument();
  });
});

describe("LibraryWorkspaceView GraphRAG Search", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("executes smart auto-routed queryGraph API displaying synthesized answer and subgraph", async () => {
    const querySpy = vi.spyOn(libraryApi, "queryGraph").mockResolvedValue({
      mode_used: "hybrid",
      answer: "Transformer models achieve SOTA on BLEU and Top-1 Accuracy across WMT and ImageNet.",
      subgraph: mockSubgraph,
      meta: { matched_entities: 6 },
    });

    renderWithProviders(<GraphRagAssistantFab folderId={null} />);

    // Open floating GraphRAG assistant
    const fab = screen.getByRole("button", { name: /Trợ lý GraphRAG/i });
    expect(fab).toBeInTheDocument();
    fireEvent.click(fab);

    // Type query in smart search box inside drawer
    const searchInput = screen.getByPlaceholderText(/Ask a question|Đặt câu hỏi đối chiếu, tổng hợp tri thức/i);
    fireEvent.change(searchInput, { target: { value: "Transformer BLEU accuracy" } });

    // Submit search
    const submitBtn = screen.getByTestId("graphrag-submit-btn");
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(querySpy).toHaveBeenCalledWith(
        expect.objectContaining({
          query: "Transformer BLEU accuracy",
          mode: "auto",
          folder_id: null,
          top_k: 5,
          model: "gpt-6-luna",
        })
      );
    });

    // Check synthesized answer is displayed
    await waitFor(() => {
      expect(
        screen.getByText(/Transformer models achieve SOTA on BLEU and Top-1 Accuracy across WMT and ImageNet./i)
      ).toBeInTheDocument();
    });
  });
});
