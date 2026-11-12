import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { KnowledgeGraphCanvas } from "../components/KnowledgeGraphCanvas";
import type { LibraryGraphResponseData } from "../types";

beforeAll(() => {
  // Mock HTMLCanvasElement.prototype.getContext for jsdom
  HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
    clearRect: vi.fn(),
    save: vi.fn(),
    restore: vi.fn(),
    beginPath: vi.fn(),
    arc: vi.fn(),
    fill: vi.fn(),
    stroke: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    scale: vi.fn(),
    translate: vi.fn(),
    fillText: vi.fn(),
    getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
  });
});

describe("KnowledgeGraphCanvas HTML5 Force Simulation", () => {
  const mockGraphData: LibraryGraphResponseData = {
    total_nodes: 3,
    total_edges: 2,
    nodes: [
      {
        id: "doc-1",
        label: "Attention Is All You Need",
        type: "Paper",
        degree: 2,
        citation_count: 12,
        community_id: 0,
        community_label: "Transformer Architectures",
        group: "paper",
        metadata: {
          filename: "attention.pdf",
          abstract: "The dominant sequence transduction models are based on complex recurrent networks.",
          publication_year: 2017,
        },
      },
      {
        id: "doc-2",
        label: "BERT: Pre-training of Deep Bidirectional Transformers",
        type: "Paper",
        degree: 1,
        citation_count: 8,
        community_id: 0,
        community_label: "Transformer Architectures",
        group: "paper",
        metadata: { filename: "bert.pdf", publication_year: 2018 },
      },
      {
        id: "method-1",
        label: "Self-Attention Mechanism",
        type: "Method",
        degree: 1,
        citation_count: 0,
        community_id: 1,
        community_label: "Attention Mechanisms",
        group: "method",
      },
    ],
    edges: [
      {
        source: "doc-1",
        target: "doc-2",
        relation: "CITES",
        label: "cites",
        weight: 1.0,
      },
      {
        source: "doc-1",
        target: "method-1",
        relation: "USES_METHOD",
        label: "uses_method",
        weight: 1.0,
      },
    ],
    communities: [
      {
        id: 0,
        label: "Transformer Architectures",
        paper_count: 2,
        node_ids: ["doc-1", "doc-2"],
      },
      {
        id: 1,
        label: "Attention Mechanisms",
        paper_count: 1,
        node_ids: ["method-1"],
      },
    ],
  };

  it("renders HTML5 canvas element with data-testid='knowledge-graph-canvas'", () => {
    const handleSelect = vi.fn();
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
        onSelectDocument={handleSelect}
      />
    );

    const canvas = screen.getByTestId("knowledge-graph-canvas");
    expect(canvas).toBeInTheDocument();
  });

  it("renders community clusters and search filter in English controls", () => {
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
      />
    );

    expect(screen.getByPlaceholderText("Filter nodes by name...")).toBeInTheDocument();
    expect(screen.getByText(/Transformer Architectures/i)).toBeInTheDocument();
    expect(screen.getByText(/Attention Mechanisms/i)).toBeInTheDocument();
    expect(screen.getByText(/All Communities/i)).toBeInTheDocument();
  });

  it("allows selecting a community filter option in English controls", () => {
    const handleSelectCommunity = vi.fn();
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
        onSelectCommunity={handleSelectCommunity}
      />
    );

    const select = screen.getByRole("combobox", { name: /Filter by community/i });
    fireEvent.change(select, { target: { value: "0" } });
    expect(handleSelectCommunity).toHaveBeenCalledWith(
      expect.objectContaining({ label: "Transformer Architectures" })
    );
  });

  it("renders entity filter tabs with count badges and floating legend in standard English", () => {
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
      />
    );

    // Entity filter buttons in standard English
    expect(screen.getByRole("button", { name: /^All\s*3/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Papers\s*2/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Tất cả/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Bài báo/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Methods & Concepts|^Phương pháp & Khái niệm/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Formulas|^Công thức/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /Show Benchmarks|Hiện Benchmark/i })).toBeNull();

    // Floating legend displays Paper and Epistemic Lineage relations
    expect(screen.getByText("Paper (Community Clustered)")).toBeInTheDocument();
    expect(screen.getByText("Citation Connection")).toBeInTheDocument();
    expect(screen.queryByText(/⚡ Method/i)).toBeNull();
    expect(screen.queryByText(/∑ Formula/i)).toBeNull();
    expect(screen.queryByText(/📊 Dataset/i)).toBeNull();
    expect(screen.queryByText(/🎯 Metric/i)).toBeNull();
  });

  it("renders accurate context-aware bottom-left legend reflecting default and spotlight states", () => {
    const { rerender } = render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
      />
    );

    // Default state: no node selected
    expect(screen.getByText("Paper (Community Clustered)")).toBeInTheDocument();
    expect(screen.getByText("Citation Connection")).toBeInTheDocument();
    expect(screen.queryByText("Focus Paper")).toBeNull();
    expect(screen.queryByText("Prior Works (Cites)")).toBeNull();
    expect(screen.queryByText("Successors (Cited by)")).toBeNull();

    // Active spotlight state (node focused)
    rerender(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
        focusNodeId="doc-1"
      />
    );

    expect(screen.getByText("Focus Paper")).toBeInTheDocument();
    expect(screen.getByText("Prior Works (Cites)")).toBeInTheDocument();
    expect(screen.getByText("Successors (Cited by)")).toBeInTheDocument();
    expect(screen.queryByText("Paper (Community Clustered)")).toBeNull();
  });

  it("renders spotlight banner with 'Spotlight:' and 'Reset focus' when a node is focused", () => {
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
        focusNodeId="doc-1"
      />
    );

    const banner = screen.getByText(/Spotlight:/i);
    expect(banner).toBeInTheDocument();
    expect(banner).toHaveTextContent("Attention Is All You Need");
    expect(screen.getByRole("button", { name: "Reset focus" })).toBeInTheDocument();
  });

  it("does not render cluster synthesis button when a community is selected", () => {
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
      />
    );

    // Select community 0
    const select = screen.getByRole("combobox", { name: /Filter by community/i });
    fireEvent.change(select, { target: { value: "0" } });

    expect(
      screen.queryByRole("button", { name: /Open Cluster Synthesis|Cluster Dossier|Cụm Tổng hợp/i })
    ).not.toBeInTheDocument();
  });

  it("handles trackpad wheel pan event gracefully without zoom explosion", () => {
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
      />
    );

    const canvas = screen.getByTestId("knowledge-graph-canvas");
    // Fire a trackpad two-finger scroll event (deltaX > 0 or small deltaY)
    fireEvent.wheel(canvas, {
      deltaX: 12,
      deltaY: 8,
      ctrlKey: false,
    });
    // Canvas should remain intact and responsive
    expect(canvas).toBeInTheDocument();
  });

  it("renders node/edge count badge with prominent floating backdrop badge styling", () => {
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
        defaultEntityType="all"
      />
    );

    const badge = screen.getByText(/3 nodes • 2 edges/i);
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveClass("backdrop-blur-md", "rounded-lg");
  });
});
