import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { KnowledgeGraphCanvas } from "../components/KnowledgeGraphCanvas";
import { PaperInspectionDrawer } from "../components/PaperInspectionDrawer";
import type { LibraryGraphResponseData, LibraryGraphNode, LibraryGraphEdge } from "../types";

beforeAll(() => {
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
    setLineDash: vi.fn(),
    measureText: vi.fn().mockReturnValue({ width: 50 }),
    getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
  });
});

describe("KnowledgeGraphCanvas Strict Subgraph Filtering & PaperInspectionDrawer Provenance", () => {
  const sampleNodes: LibraryGraphNode[] = [
    {
      id: "doc-attention",
      label: "Attention Is All You Need",
      type: "Paper",
      degree: 3,
      citation_count: 50,
      community_id: 1,
      community_label: "Transformer Architectures",
      group: "paper",
      metadata: {
        filename: "attention.pdf",
        abstract: "We introduce the Transformer, a novel neural network architecture based on self-attention.",
        publication_year: 2017,
        benchmarks: [
          { dataset: "WMT 2014", metric: "BLEU", value: 28.4 },
        ],
        formulas: [
          {
            name: "Scaled Dot-Product",
            latex: "\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
            prerequisites: ["Matrix Multiplication", "Softmax"],
          },
        ],
      },
    },
    {
      id: "doc-bert",
      label: "BERT: Pre-training of Deep Bidirectional Transformers",
      type: "Paper",
      degree: 2,
      citation_count: 35,
      community_id: 1,
      community_label: "Transformer Architectures",
      group: "paper",
      metadata: {
        filename: "bert.pdf",
        abstract: "BERT designs a bidirectional language model.",
        publication_year: 2018,
      },
    },
    {
      id: "method-self-attn",
      label: "Self-Attention Mechanism",
      type: "Method",
      degree: 2,
      citation_count: 0,
      community_id: 1,
      group: "method",
    },
    {
      id: "formula-sdp",
      label: "Scaled Dot-Product Formula",
      type: "Formula",
      degree: 2,
      citation_count: 0,
      community_id: 1,
      group: "formula",
      formulas: [
        {
          name: "Scaled Dot-Product",
          latex: "\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
        },
      ],
    },
    {
      id: "dataset-wmt",
      label: "WMT 2014 English-German",
      type: "Dataset",
      degree: 1,
      citation_count: 0,
      group: "dataset",
    },
    {
      id: "metric-bleu",
      label: "28.4 BLEU",
      type: "MetricResult",
      degree: 1,
      citation_count: 0,
      group: "metric",
    },
  ];

  // Two papers share intermediate formula-sdp (Attention defines it, BERT requires it)
  // No direct edge between doc-attention and doc-bert
  const sampleEdges: LibraryGraphEdge[] = [
    {
      source: "doc-attention",
      target: "formula-sdp",
      relation: "DEFINED_IN",
      label: "Định nghĩa",
      weight: 1.0,
    },
    {
      source: "doc-bert",
      target: "formula-sdp",
      relation: "REQUIRES",
      label: "Yêu cầu",
      weight: 1.0,
    },
    {
      source: "doc-attention",
      target: "method-self-attn",
      relation: "PROPOSES",
      label: "Đề xuất",
      weight: 1.0,
    },
    {
      source: "doc-attention",
      target: "dataset-wmt",
      relation: "EVALUATED_ON",
      label: "Đánh giá trên",
      weight: 1.0,
    },
    {
      source: "doc-attention",
      target: "metric-bleu",
      relation: "ACHIEVES",
      label: "Đạt chỉ số",
      weight: 1.0,
    },
  ];

  const sampleGraphData: LibraryGraphResponseData = {
    total_nodes: sampleNodes.length,
    total_edges: sampleEdges.length,
    nodes: sampleNodes,
    edges: sampleEdges,
    communities: [
      {
        id: 1,
        label: "Transformer Architectures",
        paper_count: 2,
        node_ids: ["doc-attention", "doc-bert"],
      },
    ],
  };

  it("1. Clicking 'Papers' strictly excludes Method & Formula nodes, updating DOM attributes & top counter", () => {
    const { container } = render(
      <KnowledgeGraphCanvas
        graphData={sampleGraphData}
        isLoading={false}
      />
    );

    // Initial state: default 'all' filter excludes benchmarks (Dataset/MetricResult) -> 4 visible nodes
    const graphContainer = container.querySelector("[data-testid='knowledge-graph-container']") as HTMLElement;
    expect(graphContainer).toBeInTheDocument();
    expect(graphContainer.getAttribute("data-visible-node-count")).toBe("4");

    // Click 'Papers' filter tab
    const paperTab = screen.getByRole("button", { name: /^Papers|^Bài báo/i });
    fireEvent.click(paperTab);

    // Strict node exclusion: ONLY the 2 Paper nodes participate in active state
    expect(graphContainer.getAttribute("data-visible-node-count")).toBe("2");
    expect(graphContainer.getAttribute("data-active-filter")).toBe("Paper");
    expect(graphContainer.getAttribute("data-visible-node-types")).toBe("Paper");

    // Top-right counter reflects strictly visible 2 nodes and 1 synthesized bridge edge
    expect(screen.getByText(/2 nodes\s*•\s*1 edges|2 đỉnh\s*•\s*1 liên kết/i)).toBeInTheDocument();
  });

  it("2. Synthesizes dashed bridge edge between papers sharing a hidden formula", () => {
    const { container } = render(
      <KnowledgeGraphCanvas
        graphData={sampleGraphData}
        isLoading={false}
      />
    );

    const paperTab = screen.getByRole("button", { name: /^Papers|^Bài báo/i });
    fireEvent.click(paperTab);

    const graphContainer = container.querySelector("[data-testid='knowledge-graph-container']") as HTMLElement;
    // Exactly 1 edge: the synthesized bridge between doc-attention and doc-bert
    expect(graphContainer.getAttribute("data-visible-edge-count")).toBe("1");
  });

  it("3. 'Formulas' tab filters strictly to Formula nodes and DAG view", () => {
    const { container } = render(
      <KnowledgeGraphCanvas
        graphData={sampleGraphData}
        isLoading={false}
      />
    );

    const formulaTab = screen.getByRole("button", { name: /^Formulas|^Công thức/i });
    fireEvent.click(formulaTab);

    const graphContainer = container.querySelector("[data-testid='knowledge-graph-container']") as HTMLElement;
    expect(graphContainer.getAttribute("data-visible-node-count")).toBe("1");
    expect(graphContainer.getAttribute("data-active-filter")).toBe("Formula");
    expect(graphContainer.getAttribute("data-visible-node-types")).toBe("Formula");
    expect(screen.getByText(/1 nodes\s*•\s*0 edges|1 đỉnh\s*•\s*0 liên kết/i)).toBeInTheDocument();
  });

  it("4. PaperInspectionDrawer renders KaTeX formula block and Benchmark table for selected Paper", () => {
    render(
      <PaperInspectionDrawer
        isOpen={true}
        node={sampleNodes[0]} // Attention Is All You Need
        allNodes={sampleNodes}
        allEdges={sampleEdges}
        onClose={vi.fn()}
      />
    );

    // Header & Paper Title
    expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();

    // 1. Core Formula KaTeX rendering
    expect(screen.getByText(/Công thức cốt lõi/i)).toBeInTheDocument();
    expect(screen.getByText("Scaled Dot-Product")).toBeInTheDocument();
    // KaTeX renders .katex or math-renderer container
    const katexEl = document.querySelector(".katex") || document.querySelector(".math-renderer");
    expect(katexEl).toBeInTheDocument();

    // 2. Experimental Benchmark table
    expect(screen.getByText(/Bảng Kết quả Thực nghiệm/i)).toBeInTheDocument();
    expect(screen.getByText("WMT 2014")).toBeInTheDocument();
    expect(screen.getByText("BLEU")).toBeInTheDocument();
    expect(screen.getByText("28.4")).toBeInTheDocument();

    // 3. Provenance & Genealogy
    expect(screen.getByText(/Phả hệ trích dẫn & Tiền đề/i)).toBeInTheDocument();
  });
});
