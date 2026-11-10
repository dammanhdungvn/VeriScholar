import { useState, useMemo, useRef, useEffect, useCallback } from "react";
import {
  forceSimulation,
  forceLink,
  forceManyBody,
  forceCenter,
  forceCollide,
  type SimulationNodeDatum,
  type SimulationLinkDatum,
} from "d3-force";
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Search,
  Filter,
} from "lucide-react";
import type {
  LibraryGraphResponseData,
  LibraryGraphNode,
  LibraryGraphEdge,
  LibraryCommunity,
  EgoGraphSpotlightState,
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
  onSelectDocument?: (doc: { id: string; title?: string; filename: string }) => void;
  onSelectNode?: (node: LibraryGraphNode | null) => void;
  onSelectCommunity?: (community: LibraryCommunity) => void;
  onSpotlightChange?: (state: EgoGraphSpotlightState) => void;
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

    if (tId === selectedNodeId && sId !== selectedNodeId) {
      ancestorIds.add(sId);
    }
    if (sId === selectedNodeId && tId !== selectedNodeId) {
      descendantIds.add(tId);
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

const COMMUNITY_PALETTE = [
  "#c15f3e", // Coral
  "#4f46e5", // Indigo
  "#059669", // Emerald
  "#d97706", // Amber
  "#e11d48", // Rose
  "#0891b2", // Cyan
  "#7c3aed", // Purple
  "#2563eb", // Blue
];

export const NODE_TYPE_COLORS: Record<string, string> = {
  Paper: "#4f46e5",
  Method: "#059669",
  Concept: "#0d9488",
  Formula: "#0891b2",
  Dataset: "#d97706",
  MetricResult: "#c15f3e",
};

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
  { id: "Method", label: "Methods & Concepts", countKey: "Method" },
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
  onSelectDocument,
  onSelectNode,
  onSelectCommunity,
  onSpotlightChange,
  className,
}: KnowledgeGraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedEntityType, setSelectedEntityType] = useState<string>("all");
  const [selectedCommunityId, setSelectedCommunityId] = useState<number | null>(null);
  const [showBenchmarks, setShowBenchmarks] = useState(false);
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

  const communities = useMemo(() => graphData?.communities || [], [graphData]);

  // Memoized strictly filtered subgraph
  const filteredSubgraph = useMemo(() => {
    return buildFilteredSubgraph(rawNodes, rawEdges, {
      entityType: selectedEntityType,
      showBenchmarks,
      searchQuery,
      selectedCommunityId,
    });
  }, [rawNodes, rawEdges, selectedEntityType, showBenchmarks, searchQuery, selectedCommunityId]);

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
      const color =
        n.community_id !== undefined && n.community_id !== null
          ? COMMUNITY_PALETTE[Math.abs(n.community_id) % COMMUNITY_PALETTE.length]
          : NODE_TYPE_COLORS[n.type] || "#4f46e5";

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
      .force("charge", forceManyBody().strength(-280))
      .force("center", forceCenter(width / 2, height / 2).strength(0.08))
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

  // Camera tweening and auto-pan when spotlightNodeIds is provided
  useEffect(() => {
    if (!spotlightNodeIds || spotlightNodeIds.length === 0 || !containerRef.current) return;
    const targetNodes = simNodesRef.current.filter(
      (n) => spotlightNodeIds.includes(n.id) && n.x !== undefined && n.y !== undefined
    );
    if (targetNodes.length === 0) return;

    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;

    targetNodes.forEach((n) => {
      if (n.x! < minX) minX = n.x!;
      if (n.x! > maxX) maxX = n.x!;
      if (n.y! < minY) minY = n.y!;
      if (n.y! > maxY) maxY = n.y!;
    });

    const rect = containerRef.current.getBoundingClientRect();
    const w = rect.width || 800;
    const h = rect.height || 600;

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

    const startPanX = panRef.current.x;
    const startPanY = panRef.current.y;
    const startZoom = zoomRef.current;
    const startTime = performance.now();
    const duration = 400;

    let animId: number;
    const stepTween = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const ease =
        progress < 0.5
          ? 4 * progress * progress * progress
          : 1 - Math.pow(-2 * progress + 2, 3) / 2;

      const currentPanX = startPanX + (targetPanX - startPanX) * ease;
      const currentPanY = startPanY + (targetPanY - startPanY) * ease;
      const currentZoom = startZoom + (fitZoom - startZoom) * ease;

      setPan({ x: currentPanX, y: currentPanY });
      setZoom(currentZoom);

      if (progress < 1) {
        animId = requestAnimationFrame(stepTween);
      }
    };

    animId = requestAnimationFrame(stepTween);
    return () => {
      cancelAnimationFrame(animId);
    };
  }, [spotlightNodeIds]);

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

      // 1. Render Community Soft Halos
      const nodes = simNodesRef.current;
      nodes.forEach((n) => {
        if (n.x === undefined || n.y === undefined) return;
        const nodeColor =
          selectedCommunityId !== null && n.community_id !== undefined && n.community_id !== null
            ? COMMUNITY_PALETTE[Math.abs(n.community_id) % COMMUNITY_PALETTE.length]
            : NODE_TYPE_COLORS[n.type] || "#4f46e5";

        const isDimmed = hasEgoSpotlight
          ? !egoSpotlight.connectedNodeIds.includes(n.id)
          : hasSpotlight
          ? !spotlightNodeSet.has(n.id)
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
          const isAncestorEdge = t.id === egoSpotlight.selectedNodeId && s.id !== egoSpotlight.selectedNodeId;
          const isDescendantEdge = s.id === egoSpotlight.selectedNodeId && t.id !== egoSpotlight.selectedNodeId;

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

            const midX = (s.x + t.x) / 2;
            const midY = (s.y + t.y) / 2;
            ctx.font = "bold 10px 'Anthropic Mono', ui-monospace, monospace";
            ctx.fillStyle = "#38bdf8";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(link.bridgeReason || link.label || link.relation, midX, midY - 6);
          } else if (isDescendantEdge) {
            ctx.shadowColor = "#2dd4bf";
            ctx.shadowBlur = 10;
            ctx.strokeStyle = "#2dd4bf";
            ctx.lineWidth = 3.0;
            ctx.stroke();

            const midX = (s.x + t.x) / 2;
            const midY = (s.y + t.y) / 2;
            ctx.font = "bold 10px 'Anthropic Mono', ui-monospace, monospace";
            ctx.fillStyle = "#2dd4bf";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(link.bridgeReason || link.label || link.relation, midX, midY - 6);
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
            (spotlightNodeSet.has(s.id) && spotlightNodeSet.has(t.id));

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

            const midX = (s.x + t.x) / 2;
            const midY = (s.y + t.y) / 2;
            ctx.font = "bold 10px 'Anthropic Mono', ui-monospace, monospace";
            ctx.fillStyle = link.isBridge ? "#0891b2" : "#c15f3e";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(link.bridgeReason || link.label || link.relation, midX, midY - 6);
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

        // Edge relation / Bridge label for active or hovered links
        if (isLinkActive || isHoveredLink) {
          const midX = (s.x + t.x) / 2;
          const midY = (s.y + t.y) / 2;
          ctx.font = link.isBridge
            ? "bold 9px 'Anthropic Mono', monospace"
            : "9px 'Anthropic Mono', ui-monospace, monospace";
          ctx.fillStyle = link.isBridge
            ? "#0891b2"
            : isDark
            ? "#9ca3af"
            : "#6b7280";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          const labelText = link.bridgeReason || link.label || link.relation;
          ctx.fillText(labelText, midX, midY - 6);
        }
        ctx.restore();
      });

      // 3. Render Strictly Active Nodes
      const isDark =
        typeof document !== "undefined" &&
        document.documentElement.classList.contains("dark");

      nodes.forEach((n) => {
        if (n.x === undefined || n.y === undefined) return;

        const nodeColor =
          selectedCommunityId !== null && n.community_id !== undefined && n.community_id !== null
            ? COMMUNITY_PALETTE[Math.abs(n.community_id) % COMMUNITY_PALETTE.length]
            : NODE_TYPE_COLORS[n.type] || "#4f46e5";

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
          const isSpotlighted = spotlightNodeSet.has(n.id);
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

          // Step badge if pathOrder includes n.id
          if (effectivePathOrder.includes(n.id)) {
            const stepIdx = effectivePathOrder.indexOf(n.id) + 1;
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

        // Outer stroke ring
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.radius, 0, 2 * Math.PI);
        ctx.fillStyle = isHovered || isFocus ? nodeColor : `${nodeColor}22`;
        ctx.fill();
        ctx.lineWidth = isHovered || isFocus ? 2.5 : 1.5;
        ctx.strokeStyle = nodeColor;
        ctx.stroke();

        // Node Label with Entity Icon Prefix
        const query = searchQuery.trim().toLowerCase();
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
    searchQuery,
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
        if (fullNode.type === "Paper" || fullNode.type === "paper") {
          const filename =
            (fullNode.metadata?.filename as string) || `${fullNode.label}.pdf`;
          const docId =
            (fullNode.metadata?.paper_id as string) ||
            (fullNode.metadata?.document_id as string) ||
            fullNode.id;
          onSelectDocument?.({
            id: docId,
            title: fullNode.label,
            filename,
          });
        }
      }
    },
    [activeSelectedNodeId, onSelectNode, onSelectDocument, rawNodes]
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
  const handleZoomIn = () => setZoom((z) => Math.min(3.5, z * 1.25));
  const handleZoomOut = () => setZoom((z) => Math.max(0.3, z * 0.8));
  const handleReset = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setSelectedCommunityId(null);
    setSearchQuery("");
  };

  return (
    <div
      ref={containerRef}
      data-testid="knowledge-graph-container"
      data-visible-node-count={filteredSubgraph.nodes.length}
      data-visible-edge-count={filteredSubgraph.edges.length}
      data-active-filter={selectedEntityType}
      data-visible-node-types={selectedEntityType === "all" ? "all" : selectedEntityType}
      className={cn(
        "relative flex flex-col h-full w-full bg-[#fbf9f5] dark:bg-[#181715] overflow-hidden select-none",
        className
      )}
    >
      {/* Top Bar: Search, Entity Filter Tabs, Community Dropdown, and Node/Edge Counter */}
      <div className="px-3 py-2 border-b border-[#e8e4dc] dark:border-[#2e2b26] bg-[#fdfcf9] dark:bg-[#1c1b18] flex flex-wrap items-center justify-between gap-2 shrink-0 z-10">
        <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[200px]">
          <div className="relative flex-1 max-w-xs min-w-[140px]">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter nodes by name..."
              className="w-full h-7 pl-8 pr-3 rounded-md bg-white dark:bg-[#22201d] border border-[#e2dcd2] dark:border-[#322f2a] text-xs text-ink dark:text-zinc-100 placeholder:text-muted outline-none focus:border-primary transition-colors font-sans"
            />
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
                      "text-[9px] px-1 py-0.2 rounded-full font-mono",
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

            {/* Opt-in Benchmark Toggle */}
            <div className="w-px h-3.5 bg-border mx-0.5" />
            <button
              type="button"
              onClick={() => setShowBenchmarks((prev) => !prev)}
              aria-label={showBenchmarks ? "Hide Benchmarks (Datasets & Metrics)" : "Show Benchmarks (Datasets & Metrics)"}
              title="Datasets & Metrics"
              className={cn(
                "px-2 py-0.5 rounded-md text-[11px] font-medium transition-colors cursor-pointer flex items-center gap-1 font-sans",
                showBenchmarks
                  ? "bg-amber-600/15 text-amber-700 dark:text-amber-400 font-semibold"
                  : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
              )}
            >
              <span className="text-[10px]">📊</span>
              <span>{showBenchmarks ? "Hide Benchmarks" : "Show Benchmarks"}</span>
              <span
                className={cn(
                  "text-[9px] px-1 py-0.2 rounded-full font-mono",
                  showBenchmarks
                    ? "bg-amber-500/20 text-amber-700 dark:text-amber-300 font-semibold"
                    : "bg-black/5 dark:bg-white/10 text-muted"
                )}
              >
                {filteredSubgraph.counts.Benchmark}
              </span>
            </button>
          </div>

          {/* Compact Community Selector Dropdown */}
          {communities.length > 0 && (
            <div className="flex items-center gap-1 bg-[#ede8df]/60 dark:bg-[#252320] px-2 py-0.5 rounded-lg border border-[#e2dcd2]/70 dark:border-[#322f2a] text-[11px] font-sans">
              <Filter className="w-3 h-3 text-muted shrink-0" />
              <select
                aria-label="Filter by community"
                value={selectedCommunityId === null ? "all" : String(selectedCommunityId)}
                onChange={(e) => {
                  const val = e.target.value;
                  const commId = val === "all" ? null : Number(val);
                  setSelectedCommunityId(commId);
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
                    {c.label} ({c.paper_count} papers)
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Counter */}
        <span className="text-[11px] text-muted font-sans whitespace-nowrap">
          {filteredSubgraph.nodes.length} nodes • {filteredSubgraph.edges.length} edges
        </span>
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
              title="Clear spotlight (click canvas background)"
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
              <div className="flex flex-col gap-0.5">
                <span className="font-semibold text-cyan-400 text-[11px]">
                  🌉 {hoveredEdge.link.label || "Bridge"}
                </span>
                <span className="text-[11px] text-zinc-300 font-sans">
                  {hoveredEdge.link.bridgeReason}
                </span>
              </div>
            ) : (
              <span>{hoveredEdge.link.label || hoveredEdge.link.relation}</span>
            )}
          </div>
        )}

        {/* Floating Entity Color Legend (Bottom-Left) */}
        <div className="absolute bottom-3 left-3 flex items-center gap-2.5 px-3 py-1.5 rounded-lg bg-surface/90 dark:bg-[#1f1d1a]/90 backdrop-blur-xs border border-border/70 text-[11px] shadow-xs pointer-events-none z-10 flex-wrap max-w-md font-sans">
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#4f46e5] inline-block shrink-0" />
            <span className="text-muted">📄 Paper</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#059669] inline-block shrink-0" />
            <span className="text-muted">⚡ Method</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#d97706] inline-block shrink-0" />
            <span className="text-muted">📊 Dataset</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#c15f3e] inline-block shrink-0" />
            <span className="text-muted">🎯 Metric</span>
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
            title="Reset View (Center)"
            aria-label="Reset View"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
