import { useState, useMemo, useRef, useEffect, useCallback } from "react";
import {
  forceSimulation,
  forceLink,
  forceManyBody,
  forceCenter,
  forceCollide,
  forceX,
  forceY,
  type SimulationNodeDatum,
  type SimulationLinkDatum,
} from "d3-force";
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Maximize2,
  Search,
  Filter,
} from "lucide-react";
import type {
  LibraryGraphResponseData,
  LibraryGraphNode,
  LibraryGraphEdge,
  LibraryCommunity,
  EgoGraphSpotlightState,
  FolderItem,
} from "../types";
import { buildFilteredSubgraph } from "../utils/subgraphBuilder";
import { cn } from "@/lib/utils";

export interface KnowledgeGraphCanvasProps {
  graphData?: LibraryGraphResponseData | null;
  nodes?: any[];
  edges?: any[];
  isLoading?: boolean;
  focusNodeId?: string | null;
  selectedNodeId?: string | null;
  spotlightNodeIds?: string[] | null;
  spotlightEdgeIds?: string[] | null;
  pathOrder?: string[] | null;
  defaultEntityType?: string;
  onSelectDocument?: (doc: { id: string; title?: string; filename: string }) => void;
  onSelectNode?: (node: LibraryGraphNode | null) => void;
  onSelectCommunity?: (community: LibraryCommunity) => void;
  selectedCommunityId?: number | null;
  onSelectCommunityId?: (communityId: number | null) => void;
  onSpotlightChange?: (state: EgoGraphSpotlightState) => void;
  selectedFolderId?: string | null;
  folders?: FolderItem[];
  onSelectDomainFolder?: (folderId: string | null) => void;
  onSelectFolder?: (folderId: string | null) => void;
  folderScopeSlot?: React.ReactNode;
  isContainerResizing?: boolean;
  autoFitTrigger?: string | number;
  className?: string;
}

export function computeEgoGraphSpotlight(
  selectedNodeId: string | null,
  edges: Array<{ source: string | SimNode | { id: string }; target: string | SimNode | { id: string }; [key: string]: any }> = []
): EgoGraphSpotlightState {
  if (!selectedNodeId) {
    return {
      selectedNodeId: null,
      connectedNodeIds: [],
      ancestorNodeIds: [],
      descendantNodeIds: [],
    };
  }

  const ancestorIds = new Set<string>();
  const descendantIds = new Set<string>();

  edges.forEach((edge) => {
    const sId = typeof edge.source === "object" && edge.source !== null ? (edge.source as any).id : String(edge.source);
    const tId = typeof edge.target === "object" && edge.target !== null ? (edge.target as any).id : String(edge.target);

    if (sId === selectedNodeId && tId !== selectedNodeId) {
      ancestorIds.add(tId);
    }
    if (tId === selectedNodeId && sId !== selectedNodeId) {
      descendantIds.add(sId);
    }
  });

  const connectedIds = new Set<string>([selectedNodeId, ...ancestorIds, ...descendantIds]);

  return {
    selectedNodeId,
    connectedNodeIds: Array.from(connectedIds),
    ancestorNodeIds: Array.from(ancestorIds),
    descendantNodeIds: Array.from(descendantIds),
  };
}

interface SimNode extends SimulationNodeDatum {
  id: string;
  label: string;
  type: string;
  degree: number;
  citation_count: number;
  community_id?: number | null;
  community_label?: string | null;
  metadata?: Record<string, unknown>;
  radius: number;
  color: string;
}

interface SimLink extends SimulationLinkDatum<SimNode> {
  source: string | SimNode;
  target: string | SimNode;
  relation: string;
  label: string;
  weight: number;
  isBridge?: boolean;
  bridgeReason?: string;
  bridgeCount?: number;
}

export const COMMUNITY_PALETTE = [
  "#8b5cf6", // Violet
  "#0ea5e9", // Sky
  "#10b981", // Emerald
  "#f59e0b", // Amber
  "#ec4899", // Pink
  "#3b82f6", // Blue
  "#14b8a6", // Teal
  "#6366f1", // Indigo
] as const;

export const NODE_TYPE_COLORS: Record<string, string> = {
  Paper: "#64748b",
  Method: "#059669",
  Concept: "#0d9488",
  Formula: "#0891b2",
  Dataset: "#d97706",
  MetricResult: "#6366f1",
};

/**
 * Resolve paper/entity node color based on folder scope:
 * - All Papers (selectedFolderId == null): domain folder color or #64748b fallback.
 * - Single Folder (selectedFolderId != null): sub-cluster community color from Coral-free COMMUNITY_PALETTE.
 */
export function resolveGraphNodeColor(
  node: Pick<LibraryGraphNode, "type" | "community_id" | "metadata">,
  selectedFolderId?: string | null
): string {
  const isPaper = !node.type || node.type.toLowerCase() === "paper";
  if (isPaper) {
    if (selectedFolderId == null) {
      const domainColor =
        typeof node.metadata?.domain_color === "string"
          ? node.metadata.domain_color.trim()
          : "";
      return domainColor || "#64748b";
    }
    const commIdx =
      node.community_id !== undefined && node.community_id !== null
        ? Math.abs(node.community_id)
        : 0;
    return COMMUNITY_PALETTE[commIdx % COMMUNITY_PALETTE.length];
  }
  if (
    selectedFolderId != null &&
    node.community_id !== undefined &&
    node.community_id !== null
  ) {
    return COMMUNITY_PALETTE[Math.abs(node.community_id) % COMMUNITY_PALETTE.length];
  }
  return NODE_TYPE_COLORS[node.type] || "#64748b";
}

export const ENTITY_ICONS: Record<string, string> = {
  Paper: "📄",
  Method: "⚡",
  Concept: "💡",
  Formula: "∑",
  Dataset: "📊",
  MetricResult: "🎯",
};

const ENTITY_TYPE_FILTERS = [
  { id: "all", label: "All", countKey: "all" },
  { id: "Paper", label: "Papers", countKey: "Paper" },
] as const;

function distToSegment(px: number, py: number, x1: number, y1: number, x2: number, y2: number) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) return Math.hypot(px - x1, py - y1);
  const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
  const projX = x1 + t * dx;
  const projY = y1 + t * dy;
  return Math.hypot(px - projX, py - projY);
}

function matchesSpotlightNode(
  node: { id: string; metadata?: Record<string, unknown> },
  spotlightSet: Set<string>
): boolean {
  if (spotlightSet.has(node.id)) return true;
  const paperId = node.metadata?.paper_id;
  if (typeof paperId === "string" && paperId && spotlightSet.has(paperId)) return true;
  const docId = node.metadata?.document_id;
  if (typeof docId === "string" && docId && spotlightSet.has(docId)) return true;
  return false;
}

export function KnowledgeGraphCanvas({
  graphData,
  nodes,
  edges,
  isLoading = false,
  focusNodeId = null,
  selectedNodeId = null,
  spotlightNodeIds = null,
  spotlightEdgeIds = null,
  pathOrder = null,
  onSelectDocument: _onSelectDocument,
  onSelectNode,
  onSelectCommunity,
  selectedCommunityId: propSelectedCommunityId,
  onSelectCommunityId,
  onSpotlightChange,
  selectedFolderId = null,
  folders = [],
  onSelectDomainFolder,
  onSelectFolder,
  folderScopeSlot,
  isContainerResizing = false,
  autoFitTrigger,
  defaultEntityType = "Paper",
  className,
}: KnowledgeGraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const quickSearchRef = useRef<HTMLDivElement | null>(null);
  const legendRef = useRef<HTMLDivElement | null>(null);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [quickSearchQuery, setQuickSearchQuery] = useState("");
  const [isQuickSearchOpen, setIsQuickSearchOpen] = useState(false);
  const [isDomainsPopoverOpen, setIsDomainsPopoverOpen] = useState(false);
  const [isClustersPopoverOpen, setIsClustersPopoverOpen] = useState(false);
  const [domainSearchQuery, setDomainSearchQuery] = useState("");
  const [selectedEntityType, setSelectedEntityType] = useState<string>(defaultEntityType);
  const [internalCommunityId, setInternalCommunityId] = useState<number | null>(null);
  const selectedCommunityId =
    propSelectedCommunityId !== undefined ? propSelectedCommunityId : internalCommunityId;
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [hoveredEdge, setHoveredEdge] = useState<{ link: SimLink; clientX: number; clientY: number } | null>(null);
  const [internalSelectedNodeId, setInternalSelectedNodeId] = useState<string | null>(null);

  const activeSelectedNodeId =
    selectedNodeId !== undefined && selectedNodeId !== null
      ? selectedNodeId
      : internalSelectedNodeId;

  const effectiveFocusNodeId = activeSelectedNodeId || focusNodeId || null;

  // References for mutable simulation state
  const simNodesRef = useRef<SimNode[]>([]);
  const simLinksRef = useRef<SimLink[]>([]);
  const simulationRef = useRef<ReturnType<typeof forceSimulation<SimNode>> | null>(null);
  const isDraggingNodeRef = useRef<SimNode | null>(null);
  const isPanningRef = useRef(false);
  const dragStartPosRef = useRef({ x: 0, y: 0, panX: 0, panY: 0 });
  const hasMovedSignificantlyRef = useRef(false);
  const zoomRef = useRef(zoom);
  const panRef = useRef(pan);
  zoomRef.current = zoom;
  panRef.current = pan;
  const cameraTweenRafRef = useRef<number | null>(null);
  const resizePanRafRef = useRef<number | null>(null);
  const pendingPanDeltaRef = useRef<{ dx: number; dy: number }>({ dx: 0, dy: 0 });
  const lastSizeRef = useRef<{ w: number; h: number }>({ w: 0, h: 0 });
  const isContainerResizingRef = useRef<boolean>(isContainerResizing);
  const prevIsContainerResizingRef = useRef<boolean>(isContainerResizing);
  const prevAutoFitTriggerRef = useRef<string | number | undefined>(autoFitTrigger);
  const effectiveFocusNodeIdRef = useRef<string | null>(effectiveFocusNodeId);
  effectiveFocusNodeIdRef.current = effectiveFocusNodeId;
  const selectedFolderIdRef = useRef<string | null | undefined>(selectedFolderId);
  isContainerResizingRef.current = isContainerResizing;

  useEffect(() => {
    selectedFolderIdRef.current = selectedFolderId;
    simNodesRef.current.forEach((n) => {
      n.color = resolveGraphNodeColor(n, selectedFolderId);
    });
  }, [selectedFolderId]);

  const rawNodes = useMemo(() => {
    const inputNodes = nodes && nodes.length > 0 ? nodes : graphData?.nodes || [];
    return inputNodes.map((n) => {
      let normType = n.type || "Paper";
      const lower = String(normType).toLowerCase();
      if (lower === "paper") normType = "Paper";
      else if (lower === "method") normType = "Method";
      else if (lower === "concept") normType = "Concept";
      else if (lower === "formula") normType = "Formula";
      else if (lower === "dataset") normType = "Dataset";
      else if (lower === "metricresult") normType = "MetricResult";

      return {
        ...n,
        type: normType,
        group: n.group || lower,
        degree: n.degree ?? 0,
        citation_count: n.citation_count ?? 0,
      } as LibraryGraphNode;
    });
  }, [nodes, graphData]);

  const rawEdges = useMemo(() => {
    const inputEdges = edges && edges.length > 0 ? edges : graphData?.edges || [];
    return inputEdges.map((e) => ({
      ...e,
      relation: e.relation || e.type || "RELATED",
      label: e.label || e.relation || e.type || "",
      weight: e.weight ?? 1.0,
    })) as LibraryGraphEdge[];
  }, [edges, graphData]);

  const communities = useMemo(() => {
    const raw = graphData?.communities || [];
    return [...raw]
      .filter((c) => (c.paper_count ?? 0) > 0)
      .sort((a, b) => (b.paper_count ?? 0) - (a.paper_count ?? 0));
  }, [graphData]);

  // Memoized strictly filtered subgraph (Quick Search highlights/jumps without hiding nodes)
  const filteredSubgraph = useMemo(() => {
    return buildFilteredSubgraph(rawNodes, rawEdges, {
      entityType: selectedEntityType,
      showBenchmarks: false,
      selectedCommunityId,
    });
  }, [rawNodes, rawEdges, selectedEntityType, selectedCommunityId]);

  const quickSearchResults = useMemo(() => {
    const q = quickSearchQuery.trim().toLowerCase();
    if (!q) return [];
    return filteredSubgraph.nodes
      .filter((n) => {
        if (n.type !== "Paper") return false;
        const label = (n.label || "").toLowerCase();
        const folderName =
          typeof n.metadata?.folder_name === "string"
            ? n.metadata.folder_name.toLowerCase()
            : "";
        const pubYear =
          n.metadata?.publication_year != null ? String(n.metadata.publication_year) : "";
        const filename =
          typeof n.metadata?.filename === "string"
            ? n.metadata.filename.toLowerCase()
            : "";
        return (
          label.includes(q) ||
          folderName.includes(q) ||
          pubYear.includes(q) ||
          filename.includes(q)
        );
      })
      .slice(0, 8);
  }, [filteredSubgraph.nodes, quickSearchQuery]);

  const handleSelectDomainFolder = useCallback(
    (folderId: string | null) => {
      onSelectDomainFolder?.(folderId);
      onSelectFolder?.(folderId);
    },
    [onSelectDomainFolder, onSelectFolder]
  );

  const { domainLegendItems, uncategorizedPaperCount } = useMemo(() => {
    const folderById = new Map<string, FolderItem>();
    const folderOrderIndex = new Map<string, number>();
    const counts = new Map<
      string,
      { folderId: string; name: string; color: string; count: number }
    >();

    folders.forEach((f, idx) => {
      folderById.set(f.id, f);
      folderOrderIndex.set(f.id, idx);
      counts.set(f.id, {
        folderId: f.id,
        name: f.name,
        color:
          (typeof f.color === "string" && f.color.trim()) ||
          COMMUNITY_PALETTE[idx % COMMUNITY_PALETTE.length] ||
          "#64748b",
        count: 0,
      });
    });

    let uncategorized = 0;
    let totalPaperNodes = 0;

    for (const n of rawNodes) {
      if (n.type !== "Paper") continue;
      totalPaperNodes += 1;
      const fId =
        typeof n.metadata?.folder_id === "string" && n.metadata.folder_id.trim()
          ? n.metadata.folder_id.trim()
          : null;
      if (!fId) {
        uncategorized += 1;
        continue;
      }
      const existing = counts.get(fId);
      if (existing) {
        existing.count += 1;
        if (
          typeof n.metadata?.domain_color === "string" &&
          n.metadata.domain_color.trim() &&
          !folderById.get(fId)?.color
        ) {
          existing.color = n.metadata.domain_color.trim();
        }
      } else {
        const folderMeta = folderById.get(fId);
        const name =
          (typeof n.metadata?.folder_name === "string" && n.metadata.folder_name.trim()) ||
          folderMeta?.name ||
          "Folder";
        const color =
          (typeof n.metadata?.domain_color === "string" && n.metadata.domain_color.trim()) ||
          folderMeta?.color ||
          "#64748b";
        counts.set(fId, { folderId: fId, name, color, count: 1 });
      }
    }

    // When viewing a single folder (or when rawNodes has no papers loaded), fallback to folder.document_count for folders not in rawNodes
    folders.forEach((f) => {
      const entry = counts.get(f.id);
      if (!entry) return;
      if (
        entry.count === 0 &&
        (totalPaperNodes === 0 || (selectedFolderId != null && f.id !== selectedFolderId))
      ) {
        entry.count = f.document_count ?? 0;
      }
    });

    const items = Array.from(counts.values()).sort((a, b) => {
      const idxA = folderOrderIndex.get(a.folderId);
      const idxB = folderOrderIndex.get(b.folderId);
      if (idxA !== undefined && idxB !== undefined) return idxA - idxB;
      if (idxA !== undefined) return -1;
      if (idxB !== undefined) return 1;
      return a.name.localeCompare(b.name);
    });

    return { domainLegendItems: items, uncategorizedPaperCount: uncategorized };
  }, [rawNodes, folders, selectedFolderId]);

  const activeDomainItem = useMemo(() => {
    if (selectedFolderId == null) return null;
    return domainLegendItems.find((d) => d.folderId === selectedFolderId) || null;
  }, [domainLegendItems, selectedFolderId]);

  const filteredDomainLegendItems = useMemo(() => {
    const q = domainSearchQuery.trim().toLowerCase();
    if (!q) return domainLegendItems;
    return domainLegendItems.filter((d) => d.name.toLowerCase().includes(q));
  }, [domainLegendItems, domainSearchQuery]);

  useEffect(() => {
    if (!isDomainsPopoverOpen && !isClustersPopoverOpen) return;
    const handlePointerDownOutside = (e: MouseEvent) => {
      if (legendRef.current && !legendRef.current.contains(e.target as Node)) {
        setIsDomainsPopoverOpen(false);
        setIsClustersPopoverOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setIsDomainsPopoverOpen(false);
        setIsClustersPopoverOpen(false);
      }
    };
    document.addEventListener("mousedown", handlePointerDownOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDownOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isDomainsPopoverOpen, isClustersPopoverOpen]);

  useEffect(() => {
    if (!isQuickSearchOpen) return;
    const handleClickOutside = (e: MouseEvent) => {
      if (quickSearchRef.current && !quickSearchRef.current.contains(e.target as Node)) {
        setIsQuickSearchOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [isQuickSearchOpen]);

  const egoSpotlight = useMemo(() => {
    return computeEgoGraphSpotlight(effectiveFocusNodeId, filteredSubgraph.edges);
  }, [effectiveFocusNodeId, filteredSubgraph.edges]);

  useEffect(() => {
    onSpotlightChange?.(egoSpotlight);
  }, [egoSpotlight, onSpotlightChange]);

  const focusNode = useMemo(() => {
    if (!effectiveFocusNodeId) return null;
    return filteredSubgraph.nodes.find((n) => n.id === effectiveFocusNodeId) || null;
  }, [effectiveFocusNodeId, filteredSubgraph.nodes]);

  // Compute 1-hop adjacency for spotlight highlighting within filtered subgraph
  const adjacencyMap = useMemo(() => {
    const map = new Map<string, Set<string>>();
    filteredSubgraph.nodes.forEach((n) => map.set(n.id, new Set()));
    filteredSubgraph.edges.forEach((e) => {
      map.get(e.source)?.add(e.target);
      map.get(e.target)?.add(e.source);
    });
    return map;
  }, [filteredSubgraph.nodes, filteredSubgraph.edges]);

  // Initialize or re-create simulation when filteredSubgraph changes
  useEffect(() => {
    if (!containerRef.current || filteredSubgraph.nodes.length === 0) {
      simNodesRef.current = [];
      simLinksRef.current = [];
      if (simulationRef.current) simulationRef.current.stop();
      return;
    }

    const rect = containerRef.current.getBoundingClientRect();
    const width = rect.width || 600;
    const height = rect.height || 500;

    // Preserve existing node positions to prevent visual popping
    const prevPositions = new Map<string, { x?: number; y?: number; vx?: number; vy?: number }>();
    simNodesRef.current.forEach((n) => {
      if (n.x !== undefined && n.y !== undefined) {
        prevPositions.set(n.id, { x: n.x, y: n.y, vx: n.vx, vy: n.vy });
      }
    });

    // Build SimNodes strictly from visible nodes
    const nodesMap = new Map<string, SimNode>();
    const simNodes: SimNode[] = filteredSubgraph.nodes.map((n) => {
      const existing = prevPositions.get(n.id);
      const citationCount = n.citation_count || 0;
      const radius = Math.max(12, Math.min(28, 12 + citationCount * 1.2));
      const color = resolveGraphNodeColor(n, selectedFolderIdRef.current);

      const node: SimNode = {
        id: n.id,
        label: n.label,
        type: n.type,
        degree: n.degree,
        citation_count: citationCount,
        community_id: n.community_id,
        community_label: n.community_label,
        metadata: n.metadata,
        radius,
        color,
        x: existing?.x ?? width / 2 + (Math.random() - 0.5) * 150,
        y: existing?.y ?? height / 2 + (Math.random() - 0.5) * 150,
        vx: existing?.vx,
        vy: existing?.vy,
      };
      nodesMap.set(n.id, node);
      return node;
    });

    // Build SimLinks strictly from visible edges
    const simLinks: SimLink[] = filteredSubgraph.edges
      .filter((e) => nodesMap.has(e.source) && nodesMap.has(e.target))
      .map((e) => ({
        source: e.source,
        target: e.target,
        relation: e.relation,
        label: e.label,
        weight: e.weight || 1.0,
        isBridge: e.isBridge,
        bridgeReason: e.bridgeReason,
        bridgeCount: e.bridgeCount,
      }));

    simNodesRef.current = simNodes;
    simLinksRef.current = simLinks;

    if (simulationRef.current) {
      simulationRef.current.stop();
    }

    const sim = forceSimulation<SimNode>(simNodes)
      .force(
        "link",
        forceLink<SimNode, SimLink>(simLinks)
          .id((d) => d.id)
          .distance(90)
          .strength(0.35)
      )
      .force("charge", forceManyBody().strength(-200).distanceMax(600))
      .force("center", forceCenter(width / 2, height / 2).strength(0.08))
      .force("x", forceX(width / 2).strength(0.04))
      .force("y", forceY(height / 2).strength(0.04))
      .force(
        "collision",
        forceCollide<SimNode>()
          .radius((d) => d.radius + 14)
          .iterations(3)
      )
      .alphaDecay(0.024);

    simulationRef.current = sim;

    return () => {
      sim.stop();
    };
  }, [filteredSubgraph]);

  // Center on effectiveFocusNodeId when changed
  useEffect(() => {
    if (!effectiveFocusNodeId || simNodesRef.current.length === 0 || !containerRef.current) return;
    const target = simNodesRef.current.find((n) => n.id === effectiveFocusNodeId);
    if (target && target.x !== undefined && target.y !== undefined) {
      const rect = containerRef.current.getBoundingClientRect();
      const targetPanX = rect.width / 2 - target.x * zoomRef.current;
      const targetPanY = rect.height / 2 - target.y * zoomRef.current;
      setPan({ x: targetPanX, y: targetPanY });
    }
  }, [effectiveFocusNodeId]);

  const cancelCameraTween = useCallback(() => {
    if (cameraTweenRafRef.current !== null) {
      cancelAnimationFrame(cameraTweenRafRef.current);
      cameraTweenRafRef.current = null;
    }
  }, []);

  const getViewportSize = useCallback((overrideSize?: { w: number; h: number }) => {
    const canvasRect = canvasRef.current?.getBoundingClientRect();
    if (overrideSize) {
      if (overrideSize.w <= 0 || overrideSize.h <= 0) {
        return { w: 0, h: 0 };
      }
      if (
        canvasRect &&
        canvasRect.width > 0 &&
        canvasRect.height > 0 &&
        Math.abs(canvasRect.width - overrideSize.w) < 2
      ) {
        return { w: canvasRect.width, h: canvasRect.height };
      }
      return overrideSize;
    }

    if (canvasRect && canvasRect.width > 0 && canvasRect.height > 0) {
      return { w: canvasRect.width, h: canvasRect.height };
    }

    const containerRect = containerRef.current?.getBoundingClientRect();
    if (containerRect && containerRect.width > 0 && containerRect.height > 0) {
      return { w: containerRect.width, h: containerRect.height };
    }

    return lastSizeRef.current;
  }, []);

  const tweenCameraToNodes = useCallback(
    (
      targetNodes: SimNode[],
      durationMs: number,
      overrideSize?: { w: number; h: number }
    ) => {
      if (!targetNodes || targetNodes.length === 0) return;

      const validNodes = targetNodes.filter(
        (n) =>
          n.x !== undefined &&
          n.y !== undefined &&
          Number.isFinite(n.x) &&
          Number.isFinite(n.y)
      );
      if (validNodes.length === 0) return;

      const { w, h } = getViewportSize(overrideSize);
      if (!Number.isFinite(w) || !Number.isFinite(h) || w <= 0 || h <= 0) return;

      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;

      validNodes.forEach((n) => {
        if (n.x! < minX) minX = n.x!;
        if (n.x! > maxX) maxX = n.x!;
        if (n.y! < minY) minY = n.y!;
        if (n.y! > maxY) maxY = n.y!;
      });

      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      const spanX = Math.max(maxX - minX + 160, 200);
      const spanY = Math.max(maxY - minY + 160, 200);

      const fitZoom = Math.min(
        Math.max(Math.min((w * 0.75) / spanX, (h * 0.75) / spanY), 0.4),
        2.0
      );
      const targetPanX = w / 2 - cx * fitZoom;
      const targetPanY = h / 2 - cy * fitZoom;

      if (
        !Number.isFinite(fitZoom) ||
        !Number.isFinite(targetPanX) ||
        !Number.isFinite(targetPanY)
      ) {
        return;
      }

      cancelCameraTween();

      const startPanX = panRef.current.x;
      const startPanY = panRef.current.y;
      const startZoom = zoomRef.current;

      if (durationMs <= 0) {
        panRef.current = { x: targetPanX, y: targetPanY };
        zoomRef.current = fitZoom;
        setPan({ x: targetPanX, y: targetPanY });
        setZoom(fitZoom);
        return;
      }

      const startTime = performance.now();

      const stepTween = (now: number) => {
        const elapsed = Math.max(0, now - startTime);
        const progress = Math.min(elapsed / durationMs, 1);
        const ease =
          progress < 0.5
            ? 4 * progress * progress * progress
            : 1 - Math.pow(-2 * progress + 2, 3) / 2;

        const currentPanX = startPanX + (targetPanX - startPanX) * ease;
        const currentPanY = startPanY + (targetPanY - startPanY) * ease;
        const currentZoom = startZoom + (fitZoom - startZoom) * ease;

        panRef.current = { x: currentPanX, y: currentPanY };
        zoomRef.current = currentZoom;
        setPan({ x: currentPanX, y: currentPanY });
        setZoom(currentZoom);

        if (progress < 1) {
          cameraTweenRafRef.current = requestAnimationFrame(stepTween);
        } else {
          cameraTweenRafRef.current = null;
        }
      };

      cameraTweenRafRef.current = requestAnimationFrame(stepTween);
    },
    [cancelCameraTween, getViewportSize]
  );

  // Camera tweening and auto-pan when spotlightNodeIds is provided
  useEffect(() => {
    if (!spotlightNodeIds || spotlightNodeIds.length === 0 || !containerRef.current) return;
    setInternalSelectedNodeId(null);
    const spotlightSet = new Set(spotlightNodeIds);
    const targetNodes = simNodesRef.current.filter(
      (n) => matchesSpotlightNode(n, spotlightSet) && n.x !== undefined && n.y !== undefined
    );
    if (targetNodes.length === 0) return;

    tweenCameraToNodes(targetNodes, 400);
    return () => {
      cancelCameraTween();
    };
  }, [spotlightNodeIds, tweenCameraToNodes, cancelCameraTween]);

  const getAutoFitTargetNodes = useCallback(() => {
    const activeFocusId = effectiveFocusNodeIdRef.current;
    if (!activeFocusId) {
      return simNodesRef.current;
    }
    const focusSimNode = simNodesRef.current.find((n) => n.id === activeFocusId);
    return focusSimNode ? [focusSimNode] : [];
  }, []);

  // ResizeObserver for smooth pan-shift during drag and animated camera auto-fit on container resize
  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;

    const initialRect = el.getBoundingClientRect();
    if (initialRect.width > 0 && initialRect.height > 0) {
      lastSizeRef.current = { w: initialRect.width, h: initialRect.height };
    }

    const observer = new ResizeObserver((entries) => {
      const entry = entries[entries.length - 1];
      if (!entry) return;
      const nextW = entry.contentRect.width;
      const nextH = entry.contentRect.height;

      if (!Number.isFinite(nextW) || !Number.isFinite(nextH) || nextW <= 0 || nextH <= 0) {
        return;
      }

      const prev = lastSizeRef.current;
      if (prev.w <= 0 || prev.h <= 0) {
        lastSizeRef.current = { w: nextW, h: nextH };
        return;
      }

      const dw = nextW - prev.w;
      const dh = nextH - prev.h;
      lastSizeRef.current = { w: nextW, h: nextH };

      if (dw === 0 && dh === 0) return;

      if (isContainerResizingRef.current) {
        cancelCameraTween();
        pendingPanDeltaRef.current.dx += dw / 2;
        pendingPanDeltaRef.current.dy += dh / 2;

        if (resizePanRafRef.current === null) {
          resizePanRafRef.current = requestAnimationFrame(() => {
            resizePanRafRef.current = null;
            const { dx, dy } = pendingPanDeltaRef.current;
            pendingPanDeltaRef.current = { dx: 0, dy: 0 };
            if (dx !== 0 || dy !== 0) {
              const nextPan = {
                x: panRef.current.x + dx,
                y: panRef.current.y + dy,
              };
              panRef.current = nextPan;
              setPan(nextPan);
            }
          });
        }
        return;
      }

      if (Math.abs(dw) > 24) {
        const targetNodes = getAutoFitTargetNodes();
        if (targetNodes.length > 0) {
          tweenCameraToNodes(targetNodes, 320, { w: nextW, h: nextH });
        }
      }
    });

    observer.observe(el);

    return () => {
      observer.disconnect();
      if (resizePanRafRef.current !== null) {
        cancelAnimationFrame(resizePanRafRef.current);
        resizePanRafRef.current = null;
      }
      pendingPanDeltaRef.current = { dx: 0, dy: 0 };
      cancelCameraTween();
    };
  }, [cancelCameraTween, getAutoFitTargetNodes, tweenCameraToNodes]);

  // Smooth auto-fit when active container drag ends (true -> false)
  useEffect(() => {
    const wasResizing = prevIsContainerResizingRef.current;
    prevIsContainerResizingRef.current = isContainerResizing;

    if (wasResizing && !isContainerResizing) {
      if (resizePanRafRef.current !== null) {
        cancelAnimationFrame(resizePanRafRef.current);
        resizePanRafRef.current = null;
      }
      const { dx, dy } = pendingPanDeltaRef.current;
      pendingPanDeltaRef.current = { dx: 0, dy: 0 };
      if (dx !== 0 || dy !== 0) {
        panRef.current = {
          x: panRef.current.x + dx,
          y: panRef.current.y + dy,
        };
      }
      const targetNodes = getAutoFitTargetNodes();
      if (targetNodes.length > 0) {
        tweenCameraToNodes(targetNodes, 320);
      }
    }
  }, [isContainerResizing, getAutoFitTargetNodes, tweenCameraToNodes]);

  // Trigger camera auto-fit when autoFitTrigger changes outside active drag
  useEffect(() => {
    if (prevAutoFitTriggerRef.current === autoFitTrigger) return;
    prevAutoFitTriggerRef.current = autoFitTrigger;
    if (isContainerResizingRef.current) return;
    const targetNodes = getAutoFitTargetNodes();
    if (targetNodes.length > 0) {
      tweenCameraToNodes(targetNodes, 320);
    }
  }, [autoFitTrigger, getAutoFitTargetNodes, tweenCameraToNodes]);

  // 60fps HTML5 Canvas Render Loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext("2d");
    } catch {
      ctx = null;
    }
    if (!ctx) return;

    let animationFrameId: number;

    const renderFrame = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const displayWidth = rect.width;
      const displayHeight = rect.height;

      if (canvas.width !== displayWidth * dpr || canvas.height !== displayHeight * dpr) {
        canvas.width = displayWidth * dpr;
        canvas.height = displayHeight * dpr;
      }

      ctx.save();
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.scale(dpr, dpr);

      // Apply zoom & pan transform
      ctx.translate(panRef.current.x, panRef.current.y);
      ctx.scale(zoomRef.current, zoomRef.current);

      const hasEgoSpotlight = Boolean(egoSpotlight.selectedNodeId);
      const activeHoverId = hoveredNodeId || effectiveFocusNodeId;
      const spotlightNeighbors = activeHoverId ? adjacencyMap.get(activeHoverId) : null;
      const hasSpotlight = Boolean(spotlightNodeIds && spotlightNodeIds.length > 0);
      const spotlightNodeSet = new Set(spotlightNodeIds || []);
      const spotlightEdgeSet = new Set(spotlightEdgeIds || []);
      const effectivePathOrder = pathOrder || [];
      const now = performance.now() * 0.001;

      // 1. Render Community / Domain Soft Halos
      const nodes = simNodesRef.current;
      nodes.forEach((n) => {
        if (n.x === undefined || n.y === undefined) return;
        const nodeColor = resolveGraphNodeColor(n, selectedFolderId);

        const isDimmed = hasEgoSpotlight
          ? !egoSpotlight.connectedNodeIds.includes(n.id)
          : hasSpotlight
          ? !matchesSpotlightNode(n, spotlightNodeSet)
          : (selectedCommunityId !== null && n.community_id !== selectedCommunityId) ||
            (activeHoverId && activeHoverId !== n.id && !spotlightNeighbors?.has(n.id));

        if (!isDimmed) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.radius * 1.8, 0, 2 * Math.PI);
          ctx.fillStyle = `${nodeColor}15`; // Translucent halo
          ctx.fill();
        }
      });

      // 2. Render Edges with Bridge Dashed Style & Hover Highlighting
      const links = simLinksRef.current;
      links.forEach((link) => {
        const s = link.source as SimNode;
        const t = link.target as SimNode;
        if (s.x === undefined || s.y === undefined || t.x === undefined || t.y === undefined)
          return;

        const isDark =
          typeof document !== "undefined" &&
          document.documentElement.classList.contains("dark");

        const isLinkActive =
          activeHoverId && (s.id === activeHoverId || t.id === activeHoverId);
        const isHoveredLink =
          hoveredEdge &&
          ((hoveredEdge.link.source as SimNode).id === s.id &&
            (hoveredEdge.link.target as SimNode).id === t.id);

        if (hasEgoSpotlight) {
          const isAncestorEdge = s.id === egoSpotlight.selectedNodeId && t.id !== egoSpotlight.selectedNodeId;
          const isDescendantEdge = t.id === egoSpotlight.selectedNodeId && s.id !== egoSpotlight.selectedNodeId;

          ctx.save();
          ctx.beginPath();
          ctx.moveTo(s.x, s.y);
          ctx.lineTo(t.x, t.y);

          if (link.isBridge) {
            ctx.setLineDash([5, 4]);
          } else {
            ctx.setLineDash([]);
          }

          if (isAncestorEdge) {
            ctx.shadowColor = "#38bdf8";
            ctx.shadowBlur = 10;
            ctx.strokeStyle = "#38bdf8";
            ctx.lineWidth = 3.0;
            ctx.stroke();
          } else if (isDescendantEdge) {
            ctx.shadowColor = "#2dd4bf";
            ctx.shadowBlur = 10;
            ctx.strokeStyle = "#2dd4bf";
            ctx.lineWidth = 3.0;
            ctx.stroke();
          } else {
            ctx.strokeStyle = isDark ? "#37415115" : "#e5e7eb15";
            ctx.lineWidth = 1.0;
            ctx.stroke();
          }
          ctx.restore();
          return;
        }

        if (hasSpotlight) {
          const linkId = (link as any).id || `${s.id}-${t.id}`;
          const isEdgeSpotlighted =
            spotlightEdgeSet.has(linkId) ||
            spotlightEdgeSet.has(`${t.id}-${s.id}`) ||
            spotlightEdgeSet.has(link.label) ||
            spotlightEdgeSet.has(link.relation) ||
            (matchesSpotlightNode(s, spotlightNodeSet) &&
              matchesSpotlightNode(t, spotlightNodeSet));

          ctx.save();
          ctx.beginPath();
          ctx.moveTo(s.x, s.y);
          ctx.lineTo(t.x, t.y);

          if (link.isBridge) {
            ctx.setLineDash([5, 4]);
          } else {
            ctx.setLineDash([]);
          }

          if (isEdgeSpotlighted) {
            ctx.strokeStyle = link.isBridge ? "#0891b2" : "#c15f3e";
            ctx.lineWidth = 3.0;
            ctx.stroke();
          } else {
            ctx.strokeStyle = isDark ? "#37415115" : "#e5e7eb15";
            ctx.lineWidth = 1.0;
            ctx.stroke();
          }
          ctx.restore();
          return;
        }

        const isDimmed = activeHoverId && !isLinkActive;

        ctx.save();
        ctx.beginPath();
        ctx.moveTo(s.x, s.y);
        ctx.lineTo(t.x, t.y);

        if (link.isBridge) {
          ctx.setLineDash([5, 4]);
          ctx.strokeStyle = isDimmed
            ? "#0891b230"
            : isHoveredLink || isLinkActive
            ? "#0e7490"
            : "#0891b2";
          ctx.lineWidth = isHoveredLink || isLinkActive ? 2.5 : 1.8;
        } else {
          ctx.setLineDash([]);
          ctx.strokeStyle = isLinkActive || isHoveredLink
            ? "#4f46e5"
            : isDimmed
            ? isDark
              ? "#37415125"
              : "#e5e7eb25"
            : isDark
            ? "#4b556360"
            : "#d1d5db70";
          ctx.lineWidth = isLinkActive || isHoveredLink ? 2.0 : 1.2;
        }
        ctx.stroke();
        ctx.restore();
      });

      // 3. Render Strictly Active Nodes
      const isDark =
        typeof document !== "undefined" &&
        document.documentElement.classList.contains("dark");

      nodes.forEach((n) => {
        if (n.x === undefined || n.y === undefined) return;

        const pulse = Math.sin(now * 1.8 + n.x * 0.04 + n.y * 0.04) * 0.5 + 0.5;

        const nodeColor = resolveGraphNodeColor(n, selectedFolderId);

        const isFocus = n.id === effectiveFocusNodeId;
        const isHovered = n.id === hoveredNodeId;
        const isNeighbor = activeHoverId ? spotlightNeighbors?.has(n.id) : false;

        if (hasEgoSpotlight) {
          const isSelected = n.id === egoSpotlight.selectedNodeId;
          const isAncestor = egoSpotlight.ancestorNodeIds.includes(n.id);
          const isDescendant = egoSpotlight.descendantNodeIds.includes(n.id);
          const isConnected = isSelected || isAncestor || isDescendant;

          ctx.save();
          if (!isConnected) {
            // Dim unconnected nodes with opacity: 0.15 and grayscale/desaturate
            ctx.globalAlpha = 0.15;
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius, 0, 2 * Math.PI);
            ctx.fillStyle = isDark ? "#4b5563" : "#9ca3af";
            ctx.fill();
            ctx.lineWidth = 1.0;
            ctx.strokeStyle = isDark ? "#374151" : "#d1d5db";
            ctx.stroke();

            const truncatedText = n.label.length > 22 ? `${n.label.slice(0, 20)}…` : n.label;
            ctx.font = "10px 'Anthropic Sans', system-ui, sans-serif";
            ctx.fillStyle = isDark ? "#6b7280" : "#9ca3af";
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            ctx.fillText(truncatedText, n.x, n.y + n.radius + 4);

            ctx.restore();
            return;
          }

          // Connected nodes remain at opacity: 1.0 with clear border highlight
          ctx.globalAlpha = 1.0;

          if (isSelected) {
            // Glowing pulse aura for selected ego node
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius * 2.2, 0, 2 * Math.PI);
            ctx.fillStyle = "rgba(217, 119, 6, 0.22)"; // Amber pulse aura
            ctx.fill();

            // Outer border ring in accent amber (#d97706)
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius + 3, 0, 2 * Math.PI);
            ctx.strokeStyle = "#d97706";
            ctx.lineWidth = 2.5;
            ctx.stroke();
          } else if (isAncestor) {
            // Soft celestial twinkle halo for unselected connected node
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius + 1.2 + pulse * 2.2, 0, 2 * Math.PI);
            ctx.fillStyle = `${nodeColor}${Math.floor((0.15 + pulse * 0.12) * 255).toString(16).padStart(2, "0")}`;
            ctx.fill();

            // 1-hop inbound Ancestor highlight (#38bdf8)
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius * 1.8, 0, 2 * Math.PI);
            ctx.fillStyle = "rgba(56, 189, 248, 0.18)"; // Blue halo
            ctx.fill();

            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius + 2, 0, 2 * Math.PI);
            ctx.strokeStyle = "#38bdf8";
            ctx.lineWidth = 2.5;
            ctx.stroke();
          } else if (isDescendant) {
            // Soft celestial twinkle halo for unselected connected node
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius + 1.2 + pulse * 2.2, 0, 2 * Math.PI);
            ctx.fillStyle = `${nodeColor}${Math.floor((0.15 + pulse * 0.12) * 255).toString(16).padStart(2, "0")}`;
            ctx.fill();

            // 1-hop outbound Descendant highlight (#2dd4bf)
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius * 1.8, 0, 2 * Math.PI);
            ctx.fillStyle = "rgba(45, 212, 191, 0.18)"; // Teal halo
            ctx.fill();

            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius + 2, 0, 2 * Math.PI);
            ctx.strokeStyle = "#2dd4bf";
            ctx.lineWidth = 2.5;
            ctx.stroke();
          }

          // Node circle body
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.radius, 0, 2 * Math.PI);
          ctx.fillStyle = nodeColor;
          ctx.fill();
          ctx.lineWidth = isSelected ? 3.0 : 2.0;
          ctx.strokeStyle = isSelected
            ? "#d97706"
            : isAncestor
            ? "#38bdf8"
            : isDescendant
            ? "#2dd4bf"
            : nodeColor;
          ctx.stroke();

          // Node Label
          const icon = ENTITY_ICONS[n.type] || "•";
          const truncatedText = n.label.length > 22 ? `${n.label.slice(0, 20)}…` : n.label;
          const displayLabel = `${icon} ${truncatedText}`;
          ctx.font = isSelected ? "bold 11px 'Anthropic Sans', system-ui, sans-serif" : "10px 'Anthropic Sans', system-ui, sans-serif";
          const textMetrics = ctx.measureText(displayLabel);
          const textWidth = textMetrics.width;

          ctx.fillStyle = isDark ? "rgba(24, 23, 21, 0.90)" : "rgba(253, 252, 249, 0.92)";
          ctx.fillRect(n.x - textWidth / 2 - 4, n.y + n.radius + 3, textWidth + 8, 14);

          ctx.fillStyle = isSelected
            ? "#d97706"
            : isAncestor
            ? "#38bdf8"
            : isDescendant
            ? "#2dd4bf"
            : isDark
            ? "#ffffff"
            : "#111827";
          ctx.textAlign = "center";
          ctx.textBaseline = "top";
          ctx.fillText(displayLabel, n.x, n.y + n.radius + 4);

          ctx.restore();
          return;
        }

        if (hasSpotlight) {
          const isSpotlighted = matchesSpotlightNode(n, spotlightNodeSet);
          const alpha = isSpotlighted ? 1.0 : 0.15;

          ctx.save();
          ctx.globalAlpha = alpha;

          if (isSpotlighted) {
            // Glowing circular aura
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius * 2.2, 0, 2 * Math.PI);
            ctx.fillStyle = "rgba(193, 95, 62, 0.22)";
            ctx.fill();

            // Outer border ring in accent color
            ctx.beginPath();
            ctx.arc(n.x, n.y, n.radius + 3, 0, 2 * Math.PI);
            ctx.strokeStyle = "#c15f3e";
            ctx.lineWidth = 2.5;
            ctx.stroke();
          }

          // Node circle body
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.radius, 0, 2 * Math.PI);
          ctx.fillStyle = isSpotlighted || isHovered ? nodeColor : `${nodeColor}44`;
          ctx.fill();
          ctx.lineWidth = isSpotlighted ? 2.5 : 1.5;
          ctx.strokeStyle = isSpotlighted ? "#c15f3e" : nodeColor;
          ctx.stroke();

          // Step badge if pathOrder includes n.id, paper_id, or document_id
          const pathStepIdx = effectivePathOrder.findIndex(
            (pid) =>
              pid === n.id ||
              (typeof n.metadata?.paper_id === "string" && pid === n.metadata.paper_id) ||
              (typeof n.metadata?.document_id === "string" && pid === n.metadata.document_id)
          );
          if (pathStepIdx !== -1) {
            const stepIdx = pathStepIdx + 1;
            const badgeRadius = 9;
            const badgeX = n.x + n.radius + 2;
            const badgeY = n.y - n.radius - 2;

            ctx.beginPath();
            ctx.arc(badgeX, badgeY, badgeRadius, 0, 2 * Math.PI);
            ctx.fillStyle = "#c15f3e";
            ctx.fill();
            ctx.strokeStyle = "#ffffff";
            ctx.lineWidth = 1.5;
            ctx.stroke();

            ctx.font = "bold 9px 'Anthropic Sans', system-ui, sans-serif";
            ctx.fillStyle = "#ffffff";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(String(stepIdx), badgeX, badgeY);
          }

          // Label
          const icon = ENTITY_ICONS[n.type] || "•";
          const truncatedText =
            n.label.length > 22 ? `${n.label.slice(0, 20)}…` : n.label;
          const displayLabel = `${icon} ${truncatedText}`;
          ctx.font = `${
            isSpotlighted ? "bold 11px" : "10px"
          } 'Anthropic Sans', system-ui, sans-serif`;
          const textMetrics = ctx.measureText(displayLabel);
          const textWidth = textMetrics.width;

          ctx.fillStyle = isDark
            ? "rgba(24, 23, 21, 0.88)"
            : "rgba(253, 252, 249, 0.92)";
          ctx.fillRect(
            n.x - textWidth / 2 - 4,
            n.y + n.radius + 3,
            textWidth + 8,
            14
          );

          ctx.fillStyle = isSpotlighted
            ? "#c15f3e"
            : isDark
            ? "#d1d5db"
            : "#374151";
          ctx.textAlign = "center";
          ctx.textBaseline = "top";
          ctx.fillText(displayLabel, n.x, n.y + n.radius + 4);

          ctx.restore();
          return;
        }

        const matchesCommunity =
          selectedCommunityId === null || n.community_id === selectedCommunityId;
        const matchesSpotlight =
          !activeHoverId || isHovered || isFocus || isNeighbor;

        // Visual prominence: no ghost/dimmed disconnected nodes outside current filter
        let alpha = 1.0;
        if (!matchesCommunity) {
          alpha = 0.15;
        } else if (!matchesSpotlight) {
          alpha = 0.2;
        }

        ctx.save();
        ctx.globalAlpha = alpha;

        // Celestial galaxy twinkle pulse halo for idle unselected nodes
        if (alpha > 0.5 && !isHovered && !isFocus) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.radius + 1.2 + pulse * 2.2, 0, 2 * Math.PI);
          ctx.fillStyle = `${nodeColor}${Math.floor((0.15 + pulse * 0.12) * 255).toString(16).padStart(2, "0")}`;
          ctx.fill();
        }

        // Outer stroke ring
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.radius, 0, 2 * Math.PI);
        ctx.fillStyle = isHovered || isFocus ? nodeColor : `${nodeColor}22`;
        ctx.fill();
        ctx.lineWidth = isHovered || isFocus ? 2.5 : 1.5;
        ctx.strokeStyle = nodeColor;
        ctx.stroke();

        // Node Label with Entity Icon Prefix
        const query = quickSearchQuery.trim().toLowerCase();
        const matchesSearch = query && n.label.toLowerCase().includes(query);

        ctx.font = `${
          isHovered || isFocus ? "bold 11px" : "10px"
        } 'Anthropic Sans', system-ui, sans-serif`;

        const icon = ENTITY_ICONS[n.type] || "•";
        const truncatedText =
          n.label.length > 22 ? `${n.label.slice(0, 20)}…` : n.label;
        const displayLabel = `${icon} ${truncatedText}`;
        const textMetrics = ctx.measureText(displayLabel);
        const textWidth = textMetrics.width;

        // Adaptive background pill for crystal clear text readability over edges
        ctx.fillStyle = isDark
          ? "rgba(24, 23, 21, 0.88)"
          : "rgba(253, 252, 249, 0.92)";
        ctx.fillRect(
          n.x - textWidth / 2 - 4,
          n.y + n.radius + 3,
          textWidth + 8,
          14
        );

        ctx.fillStyle = matchesSearch
          ? "#c15f3e"
          : isHovered || isFocus
          ? isDark
            ? "#ffffff"
            : "#111827"
          : isDark
          ? "#d1d5db"
          : "#374151";
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillText(displayLabel, n.x, n.y + n.radius + 4);

        ctx.restore();
      });

      ctx.restore();

      animationFrameId = requestAnimationFrame(renderFrame);
    };

    animationFrameId = requestAnimationFrame(renderFrame);

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, [
    hoveredNodeId,
    focusNodeId,
    effectiveFocusNodeId,
    egoSpotlight,
    selectedCommunityId,
    selectedFolderId,
    quickSearchQuery,
    adjacencyMap,
    spotlightNodeIds,
    spotlightEdgeIds,
    pathOrder,
    hoveredEdge,
  ]);

  // Coordinate conversion helper: client pos -> simulation graph pos
  const clientToGraphPos = useCallback(
    (clientX: number, clientY: number) => {
      const canvas = canvasRef.current;
      if (!canvas) return { x: 0, y: 0 };
      const rect = canvas.getBoundingClientRect();
      const xOnCanvas = clientX - rect.left;
      const yOnCanvas = clientY - rect.top;
      const graphX = (xOnCanvas - panRef.current.x) / zoomRef.current;
      const graphY = (yOnCanvas - panRef.current.y) / zoomRef.current;
      return { x: graphX, y: graphY };
    },
    []
  );

  // Find node under pointer strictly among active simNodes
  const findNodeAtPos = useCallback(
    (graphX: number, graphY: number): SimNode | null => {
      for (const node of simNodesRef.current) {
        if (node.x === undefined || node.y === undefined) continue;
        const dx = graphX - node.x;
        const dy = graphY - node.y;
        if (Math.hypot(dx, dy) <= node.radius + 4) {
          return node;
        }
      }
      return null;
    },
    []
  );

  const handleNodeSelect = useCallback(
    (node: LibraryGraphNode | SimNode) => {
      if (activeSelectedNodeId === node.id) {
        setInternalSelectedNodeId(null);
        onSelectNode?.(null);
      } else {
        setInternalSelectedNodeId(node.id);
        const fullNode = rawNodes.find((n) => n.id === node.id) || (node as LibraryGraphNode);
        onSelectNode?.(fullNode);
      }
    },
    [activeSelectedNodeId, onSelectNode, rawNodes]
  );

  const handleQuickSearchSelect = useCallback(
    (match: LibraryGraphNode) => {
      if (activeSelectedNodeId !== match.id) {
        handleNodeSelect(match);
      } else {
        const fullNode = rawNodes.find((n) => n.id === match.id) || match;
        onSelectNode?.(fullNode);
      }
      const simMatch = simNodesRef.current.find((n) => n.id === match.id);
      if (simMatch) {
        tweenCameraToNodes([simMatch], 350);
      }
      setQuickSearchQuery("");
      setIsQuickSearchOpen(false);
    },
    [activeSelectedNodeId, handleNodeSelect, onSelectNode, rawNodes, tweenCameraToNodes]
  );

  // Pointer event handlers
  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { x, y } = clientToGraphPos(e.clientX, e.clientY);
    const hitNode = findNodeAtPos(x, y);

    hasMovedSignificantlyRef.current = false;
    dragStartPosRef.current = {
      x: e.clientX,
      y: e.clientY,
      panX: pan.x,
      panY: pan.y,
    };

    if (hitNode) {
      isDraggingNodeRef.current = hitNode;
      hitNode.fx = hitNode.x;
      hitNode.fy = hitNode.y;
      if (simulationRef.current) {
        simulationRef.current.alphaTarget(0.3).restart();
      }
    } else {
      cancelCameraTween();
      isPanningRef.current = true;
    }

    try {
      (e.target as any).setPointerCapture?.(e.pointerId);
    } catch {
      // benign
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const dist = Math.hypot(
      e.clientX - dragStartPosRef.current.x,
      e.clientY - dragStartPosRef.current.y
    );
    if (dist > 5) {
      hasMovedSignificantlyRef.current = true;
    }

    if (isDraggingNodeRef.current) {
      const { x, y } = clientToGraphPos(e.clientX, e.clientY);
      isDraggingNodeRef.current.fx = x;
      isDraggingNodeRef.current.fy = y;
    } else if (isPanningRef.current) {
      const dx = e.clientX - dragStartPosRef.current.x;
      const dy = e.clientY - dragStartPosRef.current.y;
      setPan({
        x: dragStartPosRef.current.panX + dx,
        y: dragStartPosRef.current.panY + dy,
      });
    } else {
      // Hover detection strictly for visible nodes and edges
      const { x, y } = clientToGraphPos(e.clientX, e.clientY);
      const hit = findNodeAtPos(x, y);
      setHoveredNodeId(hit ? hit.id : null);

      if (hit) {
        setHoveredEdge(null);
      } else {
        // Edge hit detection
        let hitEdge: SimLink | null = null;
        for (const link of simLinksRef.current) {
          const s = link.source as SimNode;
          const t = link.target as SimNode;
          if (s.x !== undefined && s.y !== undefined && t.x !== undefined && t.y !== undefined) {
            const d = distToSegment(x, y, s.x, s.y, t.x, t.y);
            if (d < 8) {
              hitEdge = link;
              break;
            }
          }
        }
        if (hitEdge) {
          setHoveredEdge({ link: hitEdge, clientX: e.clientX, clientY: e.clientY });
        } else {
          setHoveredEdge(null);
        }
      }
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (isDraggingNodeRef.current) {
      const dragged = isDraggingNodeRef.current;
      dragged.fx = null;
      dragged.fy = null;
      isDraggingNodeRef.current = null;
      if (simulationRef.current) {
        simulationRef.current.alphaTarget(0);
      }

      // If user simply clicked the node without significant drag
      if (!hasMovedSignificantlyRef.current) {
        handleNodeSelect(dragged);
      }
    } else if (isPanningRef.current && !hasMovedSignificantlyRef.current) {
      // Empty background click without drag: clear focus / spotlight selection
      setInternalSelectedNodeId(null);
      onSelectNode?.(null);
    }

    isPanningRef.current = false;
    try {
      (e.target as any).releasePointerCapture?.(e.pointerId);
    } catch {
      // benign
    }
  };

  // Smooth touchpad pan and zoom
  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    cancelCameraTween();
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!rect) return;

    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    // 1. Pinch-to-zoom on touchpad OR Ctrl + Mouse Wheel
    if (e.ctrlKey) {
      const zoomDelta = -e.deltaY * 0.006;
      const zoomFactor = Math.min(Math.max(Math.exp(zoomDelta), 0.94), 1.06);

      setZoom((prevZoom) => {
        const nextZoom = Math.max(0.3, Math.min(3.5, prevZoom * zoomFactor));
        setPan((prevPan) => {
          const graphX = (mouseX - prevPan.x) / prevZoom;
          const graphY = (mouseY - prevPan.y) / prevZoom;
          return {
            x: mouseX - graphX * nextZoom,
            y: mouseY - graphY * nextZoom,
          };
        });
        return nextZoom;
      });
      return;
    }

    // 2. Touchpad two-finger scroll vs physical mouse wheel
    const isTrackpadScroll =
      Math.abs(e.deltaX) > 0 ||
      !Number.isInteger(e.deltaY) ||
      Math.abs(e.deltaY) < 35;

    if (isTrackpadScroll) {
      // Gentle, dampened touchpad panning (0.65x factor)
      setPan((prev) => ({
        x: prev.x - e.deltaX * 0.65,
        y: prev.y - e.deltaY * 0.65,
      }));
    } else {
      // Physical mouse wheel notch: smooth zoom centered at pointer
      const zoomDelta = -e.deltaY * 0.0012;
      const zoomFactor = Math.min(Math.max(Math.exp(zoomDelta), 0.88), 1.14);

      setZoom((prevZoom) => {
        const nextZoom = Math.max(0.3, Math.min(3.5, prevZoom * zoomFactor));
        setPan((prevPan) => {
          const graphX = (mouseX - prevPan.x) / prevZoom;
          const graphY = (mouseY - prevPan.y) / prevZoom;
          return {
            x: mouseX - graphX * nextZoom,
            y: mouseY - graphY * nextZoom,
          };
        });
        return nextZoom;
      });
    }
  };

  // Toolbar Actions
  const handleZoomIn = () => {
    cancelCameraTween();
    setZoom((z) => Math.min(3.5, z * 1.25));
  };
  const handleZoomOut = () => {
    cancelCameraTween();
    setZoom((z) => Math.max(0.3, z * 0.8));
  };
  const handleReset = () => {
    cancelCameraTween();
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setInternalCommunityId(null);
    onSelectCommunityId?.(null);
    setQuickSearchQuery("");
    setIsQuickSearchOpen(false);
  };

  return (
    <div
      ref={containerRef}
      data-testid="knowledge-graph-container"
      data-visible-node-count={filteredSubgraph.nodes.length}
      data-visible-edge-count={filteredSubgraph.edges.length}
      data-active-filter={selectedEntityType}
      data-visible-node-types={selectedEntityType === "all" ? "all" : selectedEntityType}
      data-auto-fit-trigger={autoFitTrigger !== undefined ? String(autoFitTrigger) : undefined}
      className={cn(
        "relative flex flex-col h-full w-full bg-[#fbf9f5] dark:bg-[#181715] overflow-hidden select-none",
        className
      )}
    >
      {/* Top Bar: Quick Search, Entity Filter Tabs, Folder Scope, Community Dropdown, Counter & Fit View */}
      <div className="px-3 py-2 border-b border-[#e8e4dc] dark:border-[#2e2b26] bg-[#fdfcf9] dark:bg-[#1c1b18] flex flex-wrap items-center justify-between gap-2 shrink-0 z-10">
        <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[200px]">
          <div ref={quickSearchRef} className="relative flex-1 max-w-xs min-w-[140px]">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted pointer-events-none" />
            <input
              type="text"
              value={quickSearchQuery}
              onChange={(e) => {
                const val = e.target.value;
                setQuickSearchQuery(val);
                setIsQuickSearchOpen(val.trim().length > 0);
              }}
              onFocus={() => {
                if (quickSearchQuery.trim().length > 0) {
                  setIsQuickSearchOpen(true);
                }
              }}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  setIsQuickSearchOpen(false);
                } else if (e.key === "Enter" && isQuickSearchOpen && quickSearchResults.length > 0) {
                  e.preventDefault();
                  handleQuickSearchSelect(quickSearchResults[0]);
                }
              }}
              placeholder="Search papers..."
              aria-label="Search papers"
              className="w-full h-7 pl-8 pr-3 rounded-md bg-white dark:bg-[#22201d] border border-[#e2dcd2] dark:border-[#322f2a] text-xs text-ink dark:text-zinc-100 placeholder:text-muted outline-none focus:border-primary transition-colors font-sans"
            />

            {isQuickSearchOpen && quickSearchQuery.trim().length > 0 && (
              <div
                data-testid="quick-search-dropdown"
                className="absolute left-0 top-full mt-1.5 w-80 max-h-72 overflow-y-auto scrollbar-thin z-50 p-1.5 rounded-xl bg-white dark:bg-[#212120] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-xl font-sans"
              >
                {quickSearchResults.length === 0 ? (
                  <div className="px-2.5 py-2 text-xs text-muted dark:text-zinc-400">
                    No matching papers
                  </div>
                ) : (
                  quickSearchResults.map((match) => {
                    const dotColor = resolveGraphNodeColor(match, selectedFolderId);
                    const folderName =
                      typeof match.metadata?.folder_name === "string"
                        ? match.metadata.folder_name
                        : null;
                    const pubYear =
                      match.metadata?.publication_year != null
                        ? String(match.metadata.publication_year)
                        : null;

                    return (
                      <button
                        key={match.id}
                        type="button"
                        onClick={() => handleQuickSearchSelect(match)}
                        className="w-full flex items-start gap-2 px-2.5 py-1.5 rounded-lg text-left hover:bg-[#f2ece1] dark:hover:bg-[#2c2925] transition-colors cursor-pointer font-sans"
                      >
                        <span
                          className="w-2 h-2 rounded-full shrink-0 mt-1.5"
                          style={{ backgroundColor: dotColor }}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-medium text-ink dark:text-zinc-100 truncate">
                            {match.label}
                          </div>
                          {(folderName || pubYear) && (
                            <div className="text-2xs text-muted dark:text-zinc-400 flex items-center gap-1.5 tabular-nums truncate">
                              {folderName && <span className="truncate">{folderName}</span>}
                              {folderName && pubYear && <span>•</span>}
                              {pubYear && <span>{pubYear}</span>}
                            </div>
                          )}
                        </div>
                      </button>
                    );
                  })
                )}
              </div>
            )}
          </div>

          {/* Entity Type Filter Tabs */}
          <div className="flex items-center gap-0.5 bg-[#ede8df]/60 dark:bg-[#252320] p-0.5 rounded-lg border border-[#e2dcd2]/70 dark:border-[#322f2a]">
            {ENTITY_TYPE_FILTERS.map((f) => {
              const count = filteredSubgraph.counts[f.countKey] ?? 0;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setSelectedEntityType(f.id)}
                  className={cn(
                    "px-2.5 py-0.5 rounded-md text-[11px] font-medium transition-colors cursor-pointer flex items-center gap-1 font-sans",
                    selectedEntityType === f.id
                      ? "bg-[#c15f3e] text-white shadow-2xs font-semibold"
                      : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
                  )}
                >
                  <span>{f.label}</span>
                  <span
                    className={cn(
                      "text-[9px] px-1 py-0.2 rounded-full font-sans tabular-nums",
                      selectedEntityType === f.id
                        ? "bg-white/20 text-white"
                        : "bg-black/5 dark:bg-white/10 text-muted"
                    )}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Folder Scope Filter Slot (Positioned directly between Papers and Communities) */}
          {folderScopeSlot}

          {/* Compact Community Selector Dropdown */}
          {communities.length > 0 && (
            <div className="flex items-center gap-1.5">
              <div className="flex items-center gap-1 bg-[#ede8df]/60 dark:bg-[#252320] px-2 py-0.5 rounded-lg border border-[#e2dcd2]/70 dark:border-[#322f2a] text-[11px] font-sans">
                <Filter className="w-3 h-3 text-muted shrink-0" />
                <select
                  aria-label="Filter by community"
                  value={selectedCommunityId === null ? "all" : String(selectedCommunityId)}
                  onChange={(e) => {
                    const val = e.target.value;
                    const commId = val === "all" ? null : Number(val);
                    setInternalCommunityId(commId);
                    onSelectCommunityId?.(commId);
                    if (commId !== null) {
                      const match = communities.find((c) => c.id === commId);
                      if (match) onSelectCommunity?.(match);
                    }
                  }}
                  className="bg-transparent text-ink dark:text-zinc-200 outline-none cursor-pointer text-[11px] font-medium font-sans"
                >
                  <option value="all" className="bg-white dark:bg-[#201e1b] text-ink dark:text-zinc-200">
                    All Communities ({communities.length})
                  </option>
                  {communities.map((c) => (
                    <option
                      key={c.id}
                      value={c.id}
                      className="bg-white dark:bg-[#201e1b] text-ink dark:text-zinc-200"
                    >
                      {c.label} ({c.paper_count} {c.paper_count === 1 ? "paper" : "papers"})
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}
        </div>

        {/* Counter Badge & Fit View */}
        <div className="flex items-center gap-1.5 shrink-0">
          <span className="px-2.5 py-1 rounded-lg bg-white/80 dark:bg-[#201e1a]/80 backdrop-blur-md border border-[#e2dcd2] dark:border-[#33302b] text-xs font-medium text-ink dark:text-zinc-200 shadow-2xs font-sans tabular-nums whitespace-nowrap">
            {filteredSubgraph.nodes.length} nodes • {filteredSubgraph.edges.length} edges
          </span>
          <button
            type="button"
            data-testid="fit-view-btn"
            onClick={() => tweenCameraToNodes(simNodesRef.current, 320)}
            className="h-7 px-2 rounded-lg bg-white/80 dark:bg-[#201e1a]/80 backdrop-blur-md border border-[#e2dcd2] dark:border-[#33302b] text-xs font-medium text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-[#f2ece1]/70 dark:hover:bg-[#2a2723] shadow-2xs flex items-center gap-1 transition-colors cursor-pointer font-sans"
            title="Fit View"
            aria-label="Fit View"
          >
            <Maximize2 className="w-3.5 h-3.5" />
            <span className="hidden xl:inline">Fit View</span>
          </button>
        </div>
      </div>

      {/* Simulation HTML5 Canvas */}
      <div className="relative flex-1 w-full h-full min-h-[300px]">
        {isLoading && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/60 dark:bg-black/60 z-20 backdrop-blur-xs font-sans">
            <span className="text-xs text-muted animate-pulse">
              Loading knowledge graph...
            </span>
          </div>
        )}

        {/* Focus Spotlight Active Banner */}
        {focusNode && (
          <div className="absolute top-3 left-1/2 -translate-x-1/2 flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/95 dark:bg-[#201e1b]/95 backdrop-blur-md border border-[#d97706]/40 shadow-sm text-xs z-20 text-ink dark:text-zinc-200 animate-in fade-in font-sans">
            <span className="w-2 h-2 rounded-full bg-[#d97706] animate-ping shrink-0" />
            <span className="truncate max-w-[280px]">
              Spotlight: <strong>{focusNode.label}</strong>
            </span>
            <button
              type="button"
              onClick={() => {
                setInternalSelectedNodeId(null);
                onSelectNode?.(null);
              }}
              className="text-[11px] text-[#d97706] hover:underline cursor-pointer font-medium ml-1 shrink-0 font-sans"
              title="Clear focus (or click graph background)"
            >
              Reset focus
            </button>
          </div>
        )}

        {/* Screen Reader & Test-Accessible Graph Node Roster */}
        <div data-testid="graph-nodes-list" className="sr-only">
          {filteredSubgraph.nodes.map((node) => {
            const isSelected = egoSpotlight.selectedNodeId === node.id;
            const isAncestor = egoSpotlight.ancestorNodeIds.includes(node.id);
            const isDescendant = egoSpotlight.descendantNodeIds.includes(node.id);
            const isConnected = isSelected || isAncestor || isDescendant;
            const isDimmed = Boolean(egoSpotlight.selectedNodeId && !isConnected);

            return (
              <button
                key={node.id}
                type="button"
                data-testid={`node-${node.id}`}
                data-selected={isSelected}
                data-is-ancestor={isAncestor}
                data-is-descendant={isDescendant}
                data-is-connected={isConnected}
                data-dimmed={isDimmed}
                onClick={() => handleNodeSelect(node)}
              >
                <span>{node.label}</span>
              </button>
            );
          })}
        </div>

        <canvas
          ref={canvasRef}
          data-testid="knowledge-graph-canvas"
          data-spotlight-nodes={spotlightNodeIds && spotlightNodeIds.length > 0 ? spotlightNodeIds.join(",") : undefined}
          data-ego-spotlight={egoSpotlight.selectedNodeId ? "active" : "inactive"}
          data-selected-node={egoSpotlight.selectedNodeId || undefined}
          data-ancestor-nodes={egoSpotlight.ancestorNodeIds.join(",")}
          data-descendant-nodes={egoSpotlight.descendantNodeIds.join(",")}
          data-camera-zoom={Number.isFinite(zoom) ? zoom.toFixed(3) : "1.000"}
          data-camera-pan-x={Number.isFinite(pan.x) ? pan.x.toFixed(1) : "0.0"}
          data-camera-pan-y={Number.isFinite(pan.y) ? pan.y.toFixed(1) : "0.0"}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerLeave={() => setHoveredEdge(null)}
          onWheel={handleWheel}
          className="w-full h-full cursor-grab active:cursor-grabbing block"
        />

        {/* Floating Edge Tooltip on Hover */}
        {hoveredEdge && (
          <div
            role="tooltip"
            data-testid="edge-tooltip"
            className="fixed z-40 px-2.5 py-1.5 text-xs rounded-md shadow-lg pointer-events-none -translate-x-1/2 -translate-y-full mb-2 bg-slate-900/90 text-white dark:bg-zinc-800/95 dark:text-zinc-100 border border-border backdrop-blur-xs max-w-xs text-center font-sans"
            style={{ left: hoveredEdge.clientX, top: hoveredEdge.clientY - 8 }}
          >
            {hoveredEdge.link.isBridge ? (
              <span className="font-semibold text-cyan-400 text-[11px] uppercase tracking-wide">
                🌉 {hoveredEdge.link.label || hoveredEdge.link.relation || "Bridge"}
              </span>
            ) : (
              <span className="font-medium uppercase tracking-wide text-[11px]">
                {hoveredEdge.link.label || hoveredEdge.link.relation}
              </span>
            )}
          </div>
        )}

        {/* Floating Collapsible Color Legend (Bottom-Left) */}
        <div
          ref={legendRef}
          data-testid="graph-legend"
          className="absolute bottom-3 left-3 flex flex-col items-start gap-2 pointer-events-auto z-10 max-w-[calc(100%-8.5rem)] font-sans"
        >
          {/* Anchored Domains Popover */}
          {isDomainsPopoverOpen && domainLegendItems.length > 0 && (
            <div
              data-testid="graph-domains-popover"
              className="w-[260px] max-h-[320px] flex flex-col rounded-xl bg-surface/95 dark:bg-[#1f1d1a]/95 backdrop-blur-md border border-[#e2dcd2] dark:border-[#322f2a] shadow-xl overflow-hidden font-sans"
            >
              <div className="px-3 py-2 border-b border-[#e2dcd2]/70 dark:border-[#322f2a] flex items-center justify-between">
                <span className="text-xs font-semibold text-ink dark:text-zinc-100">
                  Domains
                </span>
                <button
                  type="button"
                  data-testid="graph-domains-close"
                  aria-label="Close domains legend"
                  onClick={() => setIsDomainsPopoverOpen(false)}
                  className="w-5 h-5 rounded flex items-center justify-center text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer font-sans text-xs leading-none"
                >
                  ✕
                </button>
              </div>

              {domainLegendItems.length > 6 && (
                <div className="px-2.5 pt-2 pb-1">
                  <input
                    type="text"
                    value={domainSearchQuery}
                    onChange={(e) => setDomainSearchQuery(e.target.value)}
                    placeholder="Search folders..."
                    data-testid="graph-domains-search"
                    className="w-full px-2.5 py-1 rounded-md bg-white/80 dark:bg-[#141311] border border-[#e2dcd2] dark:border-[#2e2a25] text-xs text-ink dark:text-zinc-200 placeholder:text-muted outline-none focus:border-[#c15f3e] font-sans"
                  />
                </div>
              )}

              <div className="p-1.5 overflow-y-auto space-y-0.5">
                <button
                  type="button"
                  data-testid="legend-domain-all"
                  onClick={() => {
                    handleSelectDomainFolder(null);
                    setIsDomainsPopoverOpen(false);
                  }}
                  className={cn(
                    "w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-left text-xs transition-colors cursor-pointer font-sans",
                    selectedFolderId == null
                      ? "bg-[#c15f3e]/10 text-[#c15f3e] font-semibold"
                      : "hover:bg-[#f2ece1]/70 dark:hover:bg-[#2a2723] text-ink dark:text-zinc-200"
                  )}
                >
                  <span className="truncate">All Papers</span>
                </button>

                {filteredDomainLegendItems.map((domain) => {
                  const isActive = selectedFolderId === domain.folderId;
                  return (
                    <button
                      key={domain.folderId}
                      type="button"
                      data-testid={`legend-domain-${domain.folderId}`}
                      onClick={() => {
                        handleSelectDomainFolder(domain.folderId);
                        setIsDomainsPopoverOpen(false);
                      }}
                      className={cn(
                        "w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-left text-xs transition-colors cursor-pointer font-sans",
                        isActive
                          ? "bg-[#c15f3e]/10 text-[#c15f3e] font-semibold"
                          : "hover:bg-[#f2ece1]/70 dark:hover:bg-[#2a2723] text-ink dark:text-zinc-200"
                      )}
                      title={`Focus ${domain.name}`}
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: domain.color }}
                        />
                        <span className="font-medium truncate">{domain.name}</span>
                      </span>
                      <span className="text-[11px] text-muted dark:text-zinc-400 font-sans tabular-nums shrink-0">
                        {domain.count}
                      </span>
                    </button>
                  );
                })}

                {uncategorizedPaperCount > 0 && (
                  <div
                    data-testid="legend-domain-uncategorized"
                    className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-xs text-muted dark:text-zinc-400 font-sans"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#64748b] shrink-0" />
                      <span className="truncate">Uncategorized</span>
                    </span>
                    <span className="text-[11px] font-sans tabular-nums shrink-0">
                      {uncategorizedPaperCount}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Anchored Clusters Popover (Single Folder Mode) */}
          {isClustersPopoverOpen && selectedFolderId != null && communities.length > 0 && (
            <div
              data-testid="graph-clusters-popover"
              className="w-[260px] max-h-[320px] flex flex-col rounded-xl bg-surface/95 dark:bg-[#1f1d1a]/95 backdrop-blur-md border border-[#e2dcd2] dark:border-[#322f2a] shadow-xl overflow-hidden font-sans"
            >
              <div className="px-3 py-2 border-b border-[#e2dcd2]/70 dark:border-[#322f2a] flex items-center justify-between">
                <span className="text-xs font-semibold text-ink dark:text-zinc-100">
                  Clusters
                </span>
                <button
                  type="button"
                  data-testid="graph-clusters-close"
                  aria-label="Close clusters legend"
                  onClick={() => setIsClustersPopoverOpen(false)}
                  className="w-5 h-5 rounded flex items-center justify-center text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer font-sans text-xs leading-none"
                >
                  ✕
                </button>
              </div>

              <div className="p-1.5 overflow-y-auto space-y-0.5">
                {communities.map((c) => {
                  const isActive = selectedCommunityId === c.id;
                  const clusterColor =
                    COMMUNITY_PALETTE[Math.abs(c.id) % COMMUNITY_PALETTE.length];
                  return (
                    <button
                      key={c.id}
                      type="button"
                      data-testid={`legend-community-${c.id}`}
                      onClick={() => {
                        const nextCommId = isActive ? null : c.id;
                        setInternalCommunityId(nextCommId);
                        onSelectCommunityId?.(nextCommId);
                        if (nextCommId !== null) {
                          onSelectCommunity?.(c);
                        }
                      }}
                      className={cn(
                        "w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-left text-xs transition-colors cursor-pointer font-sans",
                        isActive
                          ? "bg-[#c15f3e]/10 text-[#c15f3e] font-semibold"
                          : "hover:bg-[#f2ece1]/70 dark:hover:bg-[#2a2723] text-ink dark:text-zinc-200"
                      )}
                      title={isActive ? "Show all clusters" : `Filter to ${c.label}`}
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: clusterColor }}
                        />
                        <span className="font-medium truncate">{c.label}</span>
                      </span>
                      <span className="text-[11px] text-muted dark:text-zinc-400 font-sans tabular-nums shrink-0">
                        {c.paper_count}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Compact Bottom-Left Trigger Bar */}
          <div className="flex items-center gap-1.5 flex-wrap">
            {domainLegendItems.length > 0 && (
              <button
                type="button"
                data-testid="graph-domains-trigger"
                onClick={() => {
                  setIsDomainsPopoverOpen((prev) => !prev);
                  setIsClustersPopoverOpen(false);
                }}
                className={cn(
                  "inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-surface/90 dark:bg-[#1f1d1a]/90 backdrop-blur-xs border text-[11px] shadow-xs transition-colors cursor-pointer font-sans",
                  isDomainsPopoverOpen
                    ? "border-[#c15f3e]/50 text-[#c15f3e] font-semibold"
                    : "border-border/70 text-ink dark:text-zinc-200 hover:bg-[#f2ece1]/70 dark:hover:bg-[#2a2723]"
                )}
              >
                <span className="inline-flex items-center -space-x-0.5" aria-hidden="true">
                  {domainLegendItems.slice(0, 4).map((domain) => (
                    <span
                      key={domain.folderId}
                      className="w-2 h-2 rounded-full ring-1 ring-white dark:ring-[#1f1d1a] shrink-0"
                      style={{ backgroundColor: domain.color }}
                    />
                  ))}
                </span>
                <span className="font-medium font-sans tabular-nums">
                  Domains ({domainLegendItems.length})
                </span>
                {activeDomainItem && (
                  <span className="text-muted dark:text-zinc-400 truncate max-w-[120px]">
                    · {activeDomainItem.name}
                  </span>
                )}
              </button>
            )}

            {selectedFolderId != null && communities.length > 0 && (
              <button
                type="button"
                data-testid="graph-clusters-trigger"
                onClick={() => {
                  setIsClustersPopoverOpen((prev) => !prev);
                  setIsDomainsPopoverOpen(false);
                }}
                className={cn(
                  "inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-surface/90 dark:bg-[#1f1d1a]/90 backdrop-blur-xs border text-[11px] shadow-xs transition-colors cursor-pointer font-sans",
                  isClustersPopoverOpen
                    ? "border-[#c15f3e]/50 text-[#c15f3e] font-semibold"
                    : "border-border/70 text-ink dark:text-zinc-200 hover:bg-[#f2ece1]/70 dark:hover:bg-[#2a2723]"
                )}
              >
                <span className="inline-flex items-center -space-x-0.5" aria-hidden="true">
                  {communities.slice(0, 4).map((c) => (
                    <span
                      key={c.id}
                      className="w-2 h-2 rounded-full ring-1 ring-white dark:ring-[#1f1d1a] shrink-0"
                      style={{
                        backgroundColor:
                          COMMUNITY_PALETTE[Math.abs(c.id) % COMMUNITY_PALETTE.length],
                      }}
                    />
                  ))}
                </span>
                <span className="font-medium font-sans tabular-nums">
                  Clusters ({communities.length})
                </span>
              </button>
            )}

            {egoSpotlight.selectedNodeId ? (
              <div
                data-testid="graph-spotlight-legend"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-surface/90 dark:bg-[#1f1d1a]/90 backdrop-blur-xs border border-border/70 text-[11px] shadow-xs font-sans"
              >
                <div className="flex items-center gap-1.5 px-1">
                  <span className="w-2 h-2 rounded-full bg-[#d97706] inline-block shrink-0" />
                  <span className="text-muted">Selected paper</span>
                </div>
                <div className="flex items-center gap-1.5 px-1">
                  <span className="w-2 h-2 rounded-full bg-[#38bdf8] inline-block shrink-0" />
                  <span className="text-muted">References</span>
                </div>
                <div className="flex items-center gap-1.5 px-1">
                  <span className="w-2 h-2 rounded-full bg-[#2dd4bf] inline-block shrink-0" />
                  <span className="text-muted">Cited by</span>
                </div>
              </div>
            ) : (
              domainLegendItems.length === 0 &&
              !(selectedFolderId != null && communities.length > 0) && (
                <div className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-surface/90 dark:bg-[#1f1d1a]/90 backdrop-blur-xs border border-border/70 text-[11px] shadow-xs font-sans">
                  <div className="flex items-center gap-1.5 px-1">
                    <span
                      className="w-2 h-2 rounded-full inline-block shrink-0"
                      style={{
                        backgroundColor:
                          selectedFolderId != null ? COMMUNITY_PALETTE[0] : "#64748b",
                      }}
                    />
                    <span className="text-muted">Papers</span>
                  </div>
                  <div className="flex items-center gap-1.5 px-1">
                    <span className="w-2.5 h-0.5 bg-muted/60 inline-block shrink-0" />
                    <span className="text-muted">Citation link</span>
                  </div>
                </div>
              )
            )}
          </div>
        </div>

        {/* Floating Viewport Navigation Dock (Bottom-Right) */}
        <div className="absolute bottom-3 right-3 flex items-center gap-0.5 bg-surface/90 dark:bg-[#1f1d1a]/90 backdrop-blur-md rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] shadow-xs p-1 z-10 font-sans">
          <button
            type="button"
            onClick={handleZoomIn}
            className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink dark:hover:text-zinc-100 cursor-pointer"
            title="Zoom In"
            aria-label="Zoom In"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={handleZoomOut}
            className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink dark:hover:text-zinc-100 cursor-pointer"
            title="Zoom Out"
            aria-label="Zoom Out"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <div className="w-px h-3.5 bg-border mx-0.5" />
          <button
            type="button"
            onClick={handleReset}
            className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink dark:hover:text-zinc-100 cursor-pointer"
            title="Reset View"
            aria-label="Reset View"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
