import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { PaperInspectionDrawer } from "../components/PaperInspectionDrawer";
import type { LibraryGraphNode, LibraryGraphEdge } from "../types";

describe("PaperInspectionDrawer Component (Wiki Peek Sheet)", () => {
  const dummyNode: LibraryGraphNode = {
    id: "doc-attention",
    label: "Attention Is All You Need",
    type: "Paper",
    group: "paper",
    degree: 15,
    citation_count: 15,
    community_id: 0,
    community_label: "Transformer Architectures",
    metadata: {
      publication_year: 2017,
      abstract: "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks.",
      filename: "attention.pdf",
    },
  };

  const dummyNeighbor: LibraryGraphNode = {
    id: "doc-bert",
    label: "BERT: Pre-training of Deep Bidirectional Transformers",
    type: "Paper",
    group: "paper",
    degree: 10,
    citation_count: 10,
    community_id: 0,
    community_label: "Transformer Architectures",
    metadata: {
      publication_year: 2018,
    },
  };

  const dummyEdges: LibraryGraphEdge[] = [
    {
      source: "doc-bert",
      target: "doc-attention",
      relation: "cites",
      label: "cites",
      weight: 1.0,
    },
  ];

  it("renders paper details, year, abstract, and action buttons in Vietnamese", () => {
    const handleClose = vi.fn();
    const handleOpenReader = vi.fn();
    const handleAskAI = vi.fn();
    const handleViewWiki = vi.fn();

    render(
      <PaperInspectionDrawer
        isOpen={true}
        node={dummyNode}
        allNodes={[dummyNode, dummyNeighbor]}
        allEdges={dummyEdges}
        onClose={handleClose}
        onOpenReader={handleOpenReader}
        onAskAI={handleAskAI}
        onViewWiki={handleViewWiki}
      />
    );

    // Header label
    expect(screen.getByText("Chi tiết Thực thể / Khái niệm")).toBeInTheDocument();

    expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(screen.getByText("2017")).toBeInTheDocument();
    expect(screen.getByText("Transformer Architectures")).toBeInTheDocument();
    expect(screen.getByText(/sequence transduction models/i)).toBeInTheDocument();

    // Connected derivatives (BERT cites Attention)
    expect(screen.getByText(/BERT: Pre-training/i)).toBeInTheDocument();

    // Action buttons in standard English
    const readerBtn = screen.getByRole("button", { name: /Open in Reader/i });
    const aiBtn = screen.getByRole("button", { name: /Ask AI About Paper/i });
    const wikiBtn = screen.getByRole("button", { name: /Wiki ↗/i });

    expect(readerBtn).toBeInTheDocument();
    expect(aiBtn).toBeInTheDocument();
    expect(wikiBtn).toBeInTheDocument();

    fireEvent.click(readerBtn);
    expect(handleOpenReader).toHaveBeenCalledWith("doc-attention");

    fireEvent.click(aiBtn);
    expect(handleAskAI).toHaveBeenCalled();

    fireEvent.click(wikiBtn);
    expect(handleViewWiki).toHaveBeenCalledWith(dummyNode);
  });

  it("returns null when not open", () => {
    const { container } = render(
      <PaperInspectionDrawer
        isOpen={false}
        node={dummyNode}
        allNodes={[dummyNode]}
        allEdges={[]}
        onClose={vi.fn()}
      />
    );
    expect(container.firstChild).toBeNull();
  });

  it("renders connected concepts as 'Liên kết liên quan'", () => {
    const methodNode: LibraryGraphNode = {
      id: "method-1",
      label: "Multi-Head Attention",
      type: "Method",
      group: "method",
      degree: 1,
    };
    const edgesWithConcept: LibraryGraphEdge[] = [
      {
        source: dummyNode.id,
        target: "method-1",
        relation: "USES",
        label: "uses",
        weight: 1.0,
      },
    ];

    render(
      <PaperInspectionDrawer
        isOpen={true}
        node={dummyNode}
        allNodes={[dummyNode, methodNode]}
        allEdges={edgesWithConcept}
        onClose={vi.fn()}
      />
    );

    expect(screen.getByText(/Liên kết liên quan/i)).toBeInTheDocument();
    expect(screen.getByText("Multi-Head Attention")).toBeInTheDocument();
  });

  it("does not render 'Mở bài báo' button for non-Paper entity nodes", () => {
    const conceptNode: LibraryGraphNode = {
      id: "concept-attention",
      label: "Self-Attention Mechanism",
      type: "Method",
      group: "method",
      degree: 8,
      citation_count: 0,
      community_id: 1,
      metadata: {},
    };

    render(
      <PaperInspectionDrawer
        isOpen={true}
        node={conceptNode}
        allNodes={[conceptNode]}
        allEdges={[]}
        onClose={vi.fn()}
      />
    );

    expect(screen.queryByRole("button", { name: /Open in Reader/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Ask AI About Paper/i })).toBeInTheDocument();
  });
});
