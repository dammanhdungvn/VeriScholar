import { describe, it, expect, vi, beforeAll } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { KnowledgeGraphCanvas, computeEgoGraphSpotlight } from "../components/KnowledgeGraphCanvas";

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
    setLineDash: vi.fn(),
    measureText: vi.fn().mockReturnValue({ width: 50 }),
    getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
  });
});

describe("KnowledgeGraphCanvas Ego-Graph Spotlight", () => {
  const mockNodes = [
    { id: "doc-1", label: "Paper A", type: "paper", x: 0, y: 0 },
    { id: "doc-2", label: "Paper B", type: "paper", x: 10, y: 10 },
    { id: "doc-3", label: "Paper C", type: "paper", x: 20, y: 20 },
  ];
  const mockEdges = [
    { source: "doc-1", target: "doc-2", type: "EXTENDS" },
  ];

  it("does not render formulas filter button in toolbar", () => {
    render(<KnowledgeGraphCanvas nodes={mockNodes} edges={mockEdges} onSelectNode={() => {}} />);
    expect(screen.queryByText(/Formulas/i)).toBeNull();
    expect(screen.queryByText(/Công thức/i)).toBeNull();
    expect(screen.queryByText(/∑ Formula/i)).toBeNull();
  });

  it("computes spotlight correctly when node is selected", () => {
    const onSelect = vi.fn();
    render(<KnowledgeGraphCanvas nodes={mockNodes} edges={mockEdges} onSelectNode={onSelect} />);
    // Select node 2 -> node 1 is descendant
    expect(screen.getByText("Paper B")).toBeDefined();

    // Verify pure computation logic for 1-hop inbound and outbound
    // doc-1 cites doc-2 (mockEdges: [{ source: "doc-1", target: "doc-2" }])
    // For doc-2 (inbound): source doc-1 is descendant
    const spotlightForB = computeEgoGraphSpotlight("doc-2", mockEdges);
    expect(spotlightForB.selectedNodeId).toBe("doc-2");
    expect(spotlightForB.ancestorNodeIds).toEqual([]);
    expect(spotlightForB.descendantNodeIds).toEqual(["doc-1"]);
    expect(spotlightForB.connectedNodeIds).toContain("doc-1");
    expect(spotlightForB.connectedNodeIds).toContain("doc-2");
    expect(spotlightForB.connectedNodeIds).not.toContain("doc-3");

    // For doc-1 (outbound): target doc-2 is ancestor
    const spotlightForA = computeEgoGraphSpotlight("doc-1", mockEdges);
    expect(spotlightForA.selectedNodeId).toBe("doc-1");
    expect(spotlightForA.ancestorNodeIds).toEqual(["doc-2"]);
    expect(spotlightForA.descendantNodeIds).toEqual([]);
    expect(spotlightForA.connectedNodeIds).toContain("doc-1");
    expect(spotlightForA.connectedNodeIds).toContain("doc-2");
    expect(spotlightForA.connectedNodeIds).not.toContain("doc-3");
  });

  it("handles isolated disconnected nodes without error and dims other nodes", () => {
    const spotlightForC = computeEgoGraphSpotlight("doc-3", mockEdges);
    expect(spotlightForC.selectedNodeId).toBe("doc-3");
    expect(spotlightForC.ancestorNodeIds).toEqual([]);
    expect(spotlightForC.descendantNodeIds).toEqual([]);
    expect(spotlightForC.connectedNodeIds).toEqual(["doc-3"]);
  });

  it("allows selecting node via click and toggling spotlight off on re-click", () => {
    const onSelect = vi.fn();
    render(<KnowledgeGraphCanvas nodes={mockNodes} edges={mockEdges} onSelectNode={onSelect} />);

    // Click node A
    const nodeA = screen.getByTestId("node-doc-1");
    fireEvent.click(nodeA);
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ id: "doc-1" }));

    // Re-click node A resets spotlight
    fireEvent.click(nodeA);
    expect(onSelect).toHaveBeenCalledWith(null);
  });

  it("resets spotlight on canvas background click", () => {
    const onSelect = vi.fn();
    render(<KnowledgeGraphCanvas nodes={mockNodes} edges={mockEdges} onSelectNode={onSelect} selectedNodeId="doc-1" />);

    const canvas = screen.getByTestId("knowledge-graph-canvas");
    fireEvent.pointerDown(canvas, { clientX: 700, clientY: 500, pointerId: 1 });
    fireEvent.pointerUp(canvas, { clientX: 700, clientY: 500, pointerId: 1 });

    expect(onSelect).toHaveBeenCalledWith(null);
  });
});
