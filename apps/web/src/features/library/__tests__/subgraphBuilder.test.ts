import { describe, it, expect } from "vitest";
import { buildFilteredSubgraph } from "../utils/subgraphBuilder";
import type { LibraryGraphNode, LibraryGraphEdge } from "../types";

describe("subgraphBuilder - Induced Bridge Edge Synthesizer & Strict Subgraph Filter", () => {
  const sampleNodes: LibraryGraphNode[] = [
    {
      id: "paper-1",
      label: "Attention Is All You Need",
      type: "Paper",
      degree: 4,
      group: "paper",
      community_id: 1,
      metadata: { abstract: "We propose the Transformer architecture...", filename: "attention.pdf" },
    },
    {
      id: "paper-2",
      label: "BERT: Pre-training of Deep Bidirectional Transformers",
      type: "Paper",
      degree: 3,
      group: "paper",
      community_id: 1,
      metadata: { abstract: "We introduce BERT...", filename: "bert.pdf" },
    },
    {
      id: "paper-3",
      label: "Deep Residual Learning for Image Recognition",
      type: "Paper",
      degree: 2,
      group: "paper",
      community_id: 2,
      metadata: { abstract: "Deeper neural networks are more difficult to train...", filename: "resnet.pdf" },
    },
    {
      id: "method-1",
      label: "Self-Attention Mechanism",
      type: "Method",
      degree: 3,
      group: "method",
      community_id: 1,
    },
    {
      id: "concept-1",
      label: "Residual Connection",
      type: "Concept",
      degree: 2,
      group: "concept",
      community_id: 2,
    },
    {
      id: "formula-1",
      label: "Scaled Dot-Product",
      type: "Formula",
      degree: 3,
      group: "formula",
      community_id: 1,
      formulas: [
        {
          name: "Scaled Dot-Product Attention",
          latex: "\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
        },
      ],
    },
    {
      id: "formula-2",
      label: "Multi-Head Attention",
      type: "Formula",
      degree: 2,
      group: "formula",
      community_id: 1,
    },
    {
      id: "dataset-1",
      label: "WMT 2014 English-to-German",
      type: "Dataset",
      degree: 1,
      group: "dataset",
    },
    {
      id: "metric-1",
      label: "28.4 BLEU",
      type: "MetricResult",
      degree: 1,
      group: "metric",
    },
  ];

  const sampleEdges: LibraryGraphEdge[] = [
    { source: "paper-1", target: "method-1", relation: "PROPOSES", label: "Proposes", weight: 1 },
    { source: "paper-1", target: "formula-1", relation: "DEFINED_IN", label: "Defined in", weight: 1 },
    { source: "paper-2", target: "formula-1", relation: "REQUIRES", label: "Requires", weight: 1 },
    { source: "paper-1", target: "dataset-1", relation: "EVALUATED_ON", label: "Evaluated on", weight: 1 },
    { source: "paper-1", target: "metric-1", relation: "ACHIEVES", label: "Achieves", weight: 1 },
    { source: "formula-2", target: "formula-1", relation: "DERIVES_FROM", label: "Derives from", weight: 1 },
  ];

  it("1. Excludes Dataset and MetricResult when entityType === 'all' and showBenchmarks === false, includes when showBenchmarks === true", () => {
    // When showBenchmarks is false (default)
    const withoutBenchmarks = buildFilteredSubgraph(sampleNodes, sampleEdges, {
      entityType: "all",
      showBenchmarks: false,
    });

    const typesWithout = withoutBenchmarks.nodes.map((n) => n.type);
    expect(typesWithout).toContain("Paper");
    expect(typesWithout).toContain("Method");
    expect(typesWithout).toContain("Concept");
    expect(typesWithout).toContain("Formula");
    expect(typesWithout).not.toContain("Dataset");
    expect(typesWithout).not.toContain("MetricResult");
    expect(withoutBenchmarks.nodes.length).toBe(7);
    expect(withoutBenchmarks.counts.all).toBe(7);
    expect(withoutBenchmarks.counts.Paper).toBe(3);
    expect(withoutBenchmarks.counts.Method).toBe(2); // Method (1) + Concept (1)
    expect(withoutBenchmarks.counts.Formula).toBe(2);
    expect(withoutBenchmarks.counts.Benchmark).toBe(2); // Dataset (1) + MetricResult (1)

    // When showBenchmarks is true
    const withBenchmarks = buildFilteredSubgraph(sampleNodes, sampleEdges, {
      entityType: "all",
      showBenchmarks: true,
    });

    const typesWith = withBenchmarks.nodes.map((n) => n.type);
    expect(typesWith).toContain("Dataset");
    expect(typesWith).toContain("MetricResult");
    expect(withBenchmarks.nodes.length).toBe(9);
    expect(withBenchmarks.counts.all).toBe(9);
  });

  it("2. When entityType === 'Paper', returns ONLY Paper nodes (0 Method, 0 Formula, 0 Dataset)", () => {
    const result = buildFilteredSubgraph(sampleNodes, sampleEdges, {
      entityType: "Paper",
    });

    expect(result.nodes.length).toBe(3);
    result.nodes.forEach((n) => {
      expect(n.type).toBe("Paper");
    });
    expect(result.nodes.find((n) => n.type === "Method")).toBeUndefined();
    expect(result.nodes.find((n) => n.type === "Formula")).toBeUndefined();
    expect(result.nodes.find((n) => n.type === "Dataset")).toBeUndefined();
  });

  it("2b. When entityType === 'Method', returns Method and Concept nodes", () => {
    const result = buildFilteredSubgraph(sampleNodes, sampleEdges, {
      entityType: "Method",
    });

    expect(result.nodes.length).toBe(2);
    const types = result.nodes.map((n) => n.type);
    expect(types).toContain("Method");
    expect(types).toContain("Concept");
    expect(types).not.toContain("Paper");
    expect(types).not.toContain("Formula");
  });

  it("3. Synthesizes induced BRIDGE edge between Paper A and Paper B connected via hidden Formula", () => {
    // paper-1 and paper-2 are both connected to formula-1 ("Scaled Dot-Product")
    // There is no direct CITES edge between paper-1 and paper-2
    const result = buildFilteredSubgraph(sampleNodes, sampleEdges, {
      entityType: "Paper",
    });

    const bridgeEdge = result.edges.find(
      (e) =>
        e.isBridge === true &&
        ((e.source === "paper-1" && e.target === "paper-2") ||
          (e.source === "paper-2" && e.target === "paper-1"))
    );

    expect(bridgeEdge).toBeDefined();
    expect(bridgeEdge).toMatchObject({
      relation: "BRIDGE",
      label: "Bridge",
      isBridge: true,
      bridgeReason: "Shared concept: Scaled Dot-Product",
      bridgeCount: 1,
    });
  });

  it("3b. Deduplicates multiple hidden hubs into 1 bridge edge aggregating reasons and incrementing bridgeCount", () => {
    // Add another hidden connection between paper-1 and paper-2 via formula-2
    const edgesWithMultipleHubs: LibraryGraphEdge[] = [
      ...sampleEdges,
      { source: "paper-1", target: "formula-2", relation: "PROPOSES", label: "Proposes", weight: 1 },
      { source: "paper-2", target: "formula-2", relation: "REQUIRES", label: "Requires", weight: 1 },
    ];

    const result = buildFilteredSubgraph(sampleNodes, edgesWithMultipleHubs, {
      entityType: "Paper",
    });

    const bridgesBetween1And2 = result.edges.filter(
      (e) =>
        e.isBridge === true &&
        ((e.source === "paper-1" && e.target === "paper-2") ||
          (e.source === "paper-2" && e.target === "paper-1"))
    );

    // Must be deduplicated into exactly 1 bridge edge
    expect(bridgesBetween1And2.length).toBe(1);
    const bridge = bridgesBetween1And2[0];
    expect(bridge.label).toBe("Bridge");
    expect(bridge.bridgeCount).toBe(2);
    expect(bridge.bridgeReason).toContain("Shared 2 concepts:");
    expect(bridge.bridgeReason).toContain("Scaled Dot-Product");
    expect(bridge.bridgeReason).toContain("Multi-Head Attention");
  });

  it("3c. Does NOT synthesize bridge edge if visible nodes already have a direct edge", () => {
    const edgesWithDirect: LibraryGraphEdge[] = [
      ...sampleEdges,
      { source: "paper-1", target: "paper-2", relation: "CITES", label: "Cites", weight: 1 },
    ];

    const result = buildFilteredSubgraph(sampleNodes, edgesWithDirect, {
      entityType: "Paper",
    });

    // Should preserve the direct CITES edge
    const directEdge = result.edges.find(
      (e) =>
        (e.source === "paper-1" && e.target === "paper-2") ||
        (e.source === "paper-2" && e.target === "paper-1")
    );
    expect(directEdge).toBeDefined();
    expect(directEdge?.relation).toBe("CITES");
    expect(directEdge?.isBridge).toBeUndefined();

    // No bridge edge should be created for this pair
    const bridgeEdge = result.edges.find(
      (e) =>
        e.isBridge === true &&
        ((e.source === "paper-1" && e.target === "paper-2") ||
          (e.source === "paper-2" && e.target === "paper-1"))
    );
    expect(bridgeEdge).toBeUndefined();
  });

  it("4. When entityType === 'Formula', preserves direct DERIVES_FROM edges and synthesizes 2-hop bridge across shared Concept", () => {
    const nodes: LibraryGraphNode[] = [
      { id: "f-1", label: "Cross-Entropy Loss", type: "Formula", degree: 2, group: "formula" },
      { id: "f-2", label: "Focal Loss", type: "Formula", degree: 2, group: "formula" },
      { id: "f-3", label: "Class-Balanced Loss", type: "Formula", degree: 2, group: "formula" },
      { id: "concept-imb", label: "Class Imbalance", type: "Concept", degree: 2, group: "concept" },
    ];

    const edges: LibraryGraphEdge[] = [
      // Direct edge between f-2 and f-1
      { source: "f-2", target: "f-1", relation: "DERIVES_FROM", label: "Derives from", weight: 1 },
      // 2-hop connection between f-2 and f-3 via concept-imb
      { source: "f-2", target: "concept-imb", relation: "SOLVES_BOTTLENECK", label: "Solves bottleneck", weight: 1 },
      { source: "f-3", target: "concept-imb", relation: "SOLVES_BOTTLENECK", label: "Solves bottleneck", weight: 1 },
    ];

    const result = buildFilteredSubgraph(nodes, edges, {
      entityType: "Formula",
    });

    // Only Formula nodes
    expect(result.nodes.map((n) => n.id).sort()).toEqual(["f-1", "f-2", "f-3"]);

    // Direct DERIVES_FROM edge preserved
    const directEdge = result.edges.find((e) => e.relation === "DERIVES_FROM");
    expect(directEdge).toBeDefined();
    expect(directEdge?.source).toBe("f-2");
    expect(directEdge?.target).toBe("f-1");

    // Synthesized bridge edge between f-2 and f-3
    const bridgeEdge = result.edges.find(
      (e) =>
        e.isBridge === true &&
        ((e.source === "f-2" && e.target === "f-3") ||
          (e.source === "f-3" && e.target === "f-2"))
    );
    expect(bridgeEdge).toBeDefined();
    expect(bridgeEdge?.relation).toBe("BRIDGE");
    expect(bridgeEdge?.label).toBe("Bridge");
    expect(bridgeEdge?.bridgeReason).toBe("Shared concept: Class Imbalance");
  });

  it("5. Search filtering narrows strictly without leaving dangling edges or self-loops", () => {
    const nodesWithSelfLoop: LibraryGraphNode[] = [
      ...sampleNodes,
      { id: "paper-isolated", label: "Random Isolated Work", type: "Paper", degree: 0, group: "paper" },
    ];

    const edgesWithSelfLoop: LibraryGraphEdge[] = [
      ...sampleEdges,
      { source: "paper-1", target: "paper-1", relation: "CITES", label: "Self citation", weight: 1 },
    ];

    // Search for "Transformer"
    const result = buildFilteredSubgraph(nodesWithSelfLoop, edgesWithSelfLoop, {
      entityType: "all",
      searchQuery: "Transformer",
    });

    // Both paper-1 (abstract contains Transformer) and paper-2 (title contains Transformers) match
    const returnedIds = result.nodes.map((n) => n.id);
    expect(returnedIds).toContain("paper-1");
    expect(returnedIds).toContain("paper-2");
    expect(returnedIds).not.toContain("paper-3"); // ResNet
    expect(returnedIds).not.toContain("paper-isolated");

    // All returned edges must strictly connect nodes in returnedIds
    result.edges.forEach((e) => {
      expect(returnedIds).toContain(e.source);
      expect(returnedIds).toContain(e.target);
      expect(e.source).not.toBe(e.target); // No self-loops!
    });
  });

  it("6. Filters by community_id when specified", () => {
    const result = buildFilteredSubgraph(sampleNodes, sampleEdges, {
      entityType: "all",
      selectedCommunityId: 2, // ResNet community
    });

    expect(result.nodes.length).toBe(2);
    expect(result.nodes.map((n) => n.id).sort()).toEqual(["concept-1", "paper-3"]);
  });

  it("7. Gracefully handles empty nodes and edges input", () => {
    const result = buildFilteredSubgraph([], [], {
      entityType: "Paper",
    });

    expect(result.nodes).toEqual([]);
    expect(result.edges).toEqual([]);
    expect(result.counts).toEqual({
      all: 0,
      Paper: 0,
      Method: 0,
      Formula: 0,
      Benchmark: 0,
    });
  });
});
