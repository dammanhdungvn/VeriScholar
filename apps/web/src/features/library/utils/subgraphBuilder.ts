import type {
  LibraryGraphNode,
  LibraryGraphEdge,
  SubgraphFilterOptions,
  FilteredSubgraphResult,
  SubgraphCounts,
} from "../types";

/**
 * Safely extract string ID from an endpoint that might be a string or a D3 SimNode object.
 */
function getEndpointId(endpoint: string | { id: string }): string {
  if (typeof endpoint === "object" && endpoint !== null && "id" in endpoint) {
    return String(endpoint.id);
  }
  return String(endpoint);
}

/**
 * Deterministic O(V + E) Subgraph Builder:
 * - Strictly isolates active nodes according to entityType, benchmarks toggle, search query, and community
 * - Preserves valid direct edges between active nodes while stripping self-loops and dangling edges
 * - Synthesizes deduplicated induced BRIDGE edges across intermediate hidden hubs (Formulas, Concepts, Methods)
 *   aggregating multiple shared entities into a concise bridgeReason and bridgeCount
 * - Computes clean counts for all primary navigation tabs
 */
export function buildFilteredSubgraph(
  rawNodes: LibraryGraphNode[],
  rawEdges: LibraryGraphEdge[],
  options: SubgraphFilterOptions = {}
): FilteredSubgraphResult {
  if (!rawNodes || rawNodes.length === 0) {
    return {
      nodes: [],
      edges: [],
      counts: {
        all: 0,
        Paper: 0,
        Method: 0,
        Formula: 0,
        Benchmark: 0,
      },
    };
  }

  const entityType = options.entityType || "all";
  const showBenchmarks = options.showBenchmarks ?? false;
  const searchQuery = options.searchQuery?.trim().toLowerCase() || "";
  const selectedCommunityId = options.selectedCommunityId ?? null;

  // 1. Primary entity counts across rawNodes (Primary: 'all' and 'Paper'; 'Benchmark' deprecated)
  const paperCount = rawNodes.filter((n) => n.type === "Paper").length;
  const methodCount = rawNodes.filter((n) => n.type === "Method" || n.type === "Concept").length;
  const formulaCount = rawNodes.filter((n) => n.type === "Formula").length;
  const benchmarkCount = rawNodes.filter((n) => n.type === "Dataset" || n.type === "MetricResult").length;
  const nonBenchmarkCount = rawNodes.filter((n) => n.type !== "Dataset" && n.type !== "MetricResult").length;

  const counts: SubgraphCounts = {
    all: showBenchmarks ? rawNodes.length : nonBenchmarkCount,
    Paper: paperCount,
    Method: methodCount,
    Formula: formulaCount,
    /** @deprecated Benchmark toggle is removed in pure paper epistemic canvas */
    Benchmark: benchmarkCount,
  };

  // 2. Strict Node Filtering
  const isBenchmarkType = (type: string) => type === "Dataset" || type === "MetricResult";

  const passesEntityType = (n: LibraryGraphNode): boolean => {
    switch (entityType) {
      case "Paper":
        return n.type === "Paper";
      case "Formula":
        return n.type === "Formula";
      case "Method":
        return n.type === "Method" || n.type === "Concept";
      case "Benchmark":
        return isBenchmarkType(n.type);
      case "all":
        return showBenchmarks ? true : !isBenchmarkType(n.type);
      default:
        return n.type === entityType;
    }
  };

  const passesCommunity = (n: LibraryGraphNode): boolean => {
    if (selectedCommunityId === null || selectedCommunityId === undefined) return true;
    return n.community_id === selectedCommunityId;
  };

  const passesSearch = (n: LibraryGraphNode): boolean => {
    if (!searchQuery) return true;
    const label = (n.label || "").toLowerCase();
    const id = (n.id || "").toLowerCase();
    const abstract = typeof n.metadata?.abstract === "string" ? n.metadata.abstract.toLowerCase() : "";
    const filename = typeof n.metadata?.filename === "string" ? n.metadata.filename.toLowerCase() : "";
    return (
      label.includes(searchQuery) ||
      id.includes(searchQuery) ||
      abstract.includes(searchQuery) ||
      filename.includes(searchQuery)
    );
  };

  const visibleNodes = rawNodes.filter(
    (n) => passesEntityType(n) && passesCommunity(n) && passesSearch(n)
  );
  const visibleNodeIds = new Set(visibleNodes.map((n) => n.id));

  // 3. Direct Edges: preserve edges where both endpoints are in visibleNodes (no self-loops)
  const directEdges: LibraryGraphEdge[] = [];
  const directPairs = new Set<string>();

  for (const edge of rawEdges) {
    const sId = getEndpointId(edge.source);
    const tId = getEndpointId(edge.target);

    // Eliminate self-loops and dangling edges
    if (sId === tId) continue;
    if (!visibleNodeIds.has(sId) || !visibleNodeIds.has(tId)) continue;

    directEdges.push({
      ...edge,
      source: sId,
      target: tId,
    });

    const pairKey = sId < tId ? `${sId}---${tId}` : `${tId}---${sId}`;
    directPairs.add(pairKey);
  }

  // 4. Induced Bridge Edge Synthesis
  // Intermediate hidden hubs are nodes excluded from visibleNodes.
  // Note: Benchmark nodes (Dataset/MetricResult) do NOT act as conceptual/methodological bridge hubs.
  const hiddenNodesMap = new Map<string, LibraryGraphNode>();
  for (const n of rawNodes) {
    if (!visibleNodeIds.has(n.id) && !isBenchmarkType(n.type)) {
      hiddenNodesMap.set(n.id, n);
    }
  }

  // Scan incident edges to discover visible neighbors of each hidden hub
  const hubNeighbors = new Map<string, Set<string>>();
  for (const edge of rawEdges) {
    const sId = getEndpointId(edge.source);
    const tId = getEndpointId(edge.target);
    if (sId === tId) continue;

    if (hiddenNodesMap.has(sId) && visibleNodeIds.has(tId)) {
      if (!hubNeighbors.has(sId)) hubNeighbors.set(sId, new Set());
      hubNeighbors.get(sId)!.add(tId);
    } else if (hiddenNodesMap.has(tId) && visibleNodeIds.has(sId)) {
      if (!hubNeighbors.has(tId)) hubNeighbors.set(tId, new Set());
      hubNeighbors.get(tId)!.add(sId);
    }
  }

  // Group shared hubs for every pair of visible nodes
  interface BridgeEntry {
    u: string;
    v: string;
    hubs: LibraryGraphNode[];
  }
  const bridgesMap = new Map<string, BridgeEntry>();

  for (const [hubId, neighborsSet] of hubNeighbors.entries()) {
    const hubNode = hiddenNodesMap.get(hubId);
    if (!hubNode) continue;

    const neighbors = Array.from(neighborsSet);
    const len = neighbors.length;
    for (let i = 0; i < len; i++) {
      for (let j = i + 1; j < len; j++) {
        const u = neighbors[i] < neighbors[j] ? neighbors[i] : neighbors[j];
        const v = neighbors[i] < neighbors[j] ? neighbors[j] : neighbors[i];
        const pairKey = `${u}---${v}`;

        // Do not synthesize bridge if visible nodes already possess a direct edge
        if (directPairs.has(pairKey)) continue;

        let entry = bridgesMap.get(pairKey);
        if (!entry) {
          entry = { u, v, hubs: [] };
          bridgesMap.set(pairKey, entry);
        }

        if (!entry.hubs.some((existing) => existing.id === hubNode.id)) {
          entry.hubs.push(hubNode);
        }
      }
    }
  }

  // Synthesize deduplicated bridge edges
  const bridgeEdges: LibraryGraphEdge[] = [];
  for (const [, entry] of bridgesMap.entries()) {
    const count = entry.hubs.length;
    const hubNames = entry.hubs.map((h) => h.label || h.name || h.id);
    const bridgeReason =
      count === 1
        ? `Shared concept: ${hubNames[0]}`
        : `Shared ${count} concepts: ${hubNames.join(", ")}`;

    bridgeEdges.push({
      source: entry.u,
      target: entry.v,
      relation: "BRIDGE",
      label: "Bridge",
      weight: count,
      isBridge: true,
      bridgeReason,
      bridgeCount: count,
    });
  }

  // Sort bridge edges deterministically by source then target
  bridgeEdges.sort((a, b) => {
    const cmp = a.source.localeCompare(b.source);
    if (cmp !== 0) return cmp;
    return a.target.localeCompare(b.target);
  });

  return {
    nodes: visibleNodes,
    edges: [...directEdges, ...bridgeEdges],
    counts,
  };
}
