import { useState, useMemo, useEffect, useRef } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Sparkles,
  Network,
  ChevronDown,
  Check,
} from "lucide-react";
import { KnowledgeGraphCanvas } from "@/features/library/components/KnowledgeGraphCanvas";
import { PaperInspectionDrawer } from "@/features/library/components/PaperInspectionDrawer";
import { PaperDeltaDrawer } from "@/features/library/components/PaperDeltaDrawer";
import { GraphAssistantPane } from "./GraphAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { useFoldersListQuery } from "@/features/library/hooks/useFolderQueries";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";
import type {
  LibraryGraphNode,
  LibraryGraphEdge,
  FolderItem,
} from "@/features/library/types";
import { cn } from "@/lib/utils";

export interface RawSpotlightPayload {
  node_ids: string[];
  edge_ids?: string[];
  path_order?: string[];
}

export interface ResolvedCanvasSpotlight {
  nodeIds: string[];
  edgeIds: string[];
  pathOrder?: string[];
}

function getSpotlightEdgeEndpointId(endpoint: string | { id: string }): string {
  if (typeof endpoint === "object" && endpoint !== null && "id" in endpoint) {
    return String(endpoint.id);
  }
  return String(endpoint);
}

function isPaperGraphNode(node: LibraryGraphNode): boolean {
  return (
    node.type?.toLowerCase() === "paper" ||
    node.group?.toLowerCase() === "paper"
  );
}

/**
 * Normalize & project incoming graph_spotlight payloads onto visible Paper nodes.
 * Non-Paper entities (Method, Concept, Dataset, MetricResult, Formula) are projected
 * via rawEdges and document_id/paper_id onto their connected visible Paper nodes so
 * the canvas highlights relevant papers rather than dimming the entire graph.
 */
export function resolveCanvasSpotlight(
  payload: RawSpotlightPayload,
  rawNodes: LibraryGraphNode[],
  rawEdges: LibraryGraphEdge[]
): ResolvedCanvasSpotlight {
  const inputNodeIds = payload.node_ids || [];
  const inputEdgeIds = payload.edge_ids || [];

  if (rawNodes.length === 0) {
    return {
      nodeIds: [...inputNodeIds],
      edgeIds: [...inputEdgeIds],
      pathOrder: payload.path_order ? [...payload.path_order] : undefined,
    };
  }

  const paperNodes = rawNodes.filter(isPaperGraphNode);
  const paperNodeById = new Map<string, LibraryGraphNode>();
  for (const p of paperNodes) {
    paperNodeById.set(p.id, p);
  }

  const resolveTokenToPaperIds = (rawToken: string): string[] => {
    const token = String(rawToken || "").trim();
    if (!token) return [];
    const tokenLower = token.toLowerCase();
    const resolved: string[] = [];
    const seen = new Set<string>();
    const addPaperId = (pid: string) => {
      if (pid && !seen.has(pid)) {
        seen.add(pid);
        resolved.push(pid);
      }
    };

    // 1. Direct match against visible Paper nodes via id, paper_id, document_id, or label/name
    for (const p of paperNodes) {
      const topDocId = (p as LibraryGraphNode & { document_id?: string }).document_id;
      const metaPaperId = p.metadata?.paper_id;
      const metaDocId = p.metadata?.document_id;
      const labelLower = (p.label || "").trim().toLowerCase();
      const nameLower = (p.name || "").trim().toLowerCase();

      if (
        p.id === token ||
        (typeof topDocId === "string" && topDocId === token) ||
        (typeof metaPaperId === "string" && metaPaperId === token) ||
        (typeof metaDocId === "string" && metaDocId === token) ||
        (labelLower && labelLower === tokenLower) ||
        (nameLower && nameLower === tokenLower)
      ) {
        addPaperId(p.id);
      }
    }

    if (resolved.length > 0) {
      return resolved;
    }

    // 2. Project non-Paper entities (Method, Concept, Dataset, MetricResult, Formula)
    const matchedEntities = rawNodes.filter((n) => {
      if (isPaperGraphNode(n)) return false;
      const labelLower = (n.label || "").trim().toLowerCase();
      const nameLower = (n.name || "").trim().toLowerCase();
      return (
        n.id === token ||
        (labelLower && labelLower === tokenLower) ||
        (nameLower && nameLower === tokenLower)
      );
    });

    for (const entity of matchedEntities) {
      const entityTopDoc = (entity as LibraryGraphNode & { document_id?: string }).document_id;
      const entityDocId =
        (typeof entityTopDoc === "string" && entityTopDoc) ||
        (typeof entity.metadata?.document_id === "string" && entity.metadata.document_id) ||
        (typeof entity.metadata?.paper_id === "string" && entity.metadata.paper_id) ||
        null;

      if (entityDocId) {
        for (const p of paperNodes) {
          const pTopDoc = (p as LibraryGraphNode & { document_id?: string }).document_id;
          if (
            p.id === entityDocId ||
            pTopDoc === entityDocId ||
            p.metadata?.document_id === entityDocId ||
            p.metadata?.paper_id === entityDocId
          ) {
            addPaperId(p.id);
          }
        }
      }

      for (const edge of rawEdges) {
        const sId = getSpotlightEdgeEndpointId(edge.source as string | { id: string });
        const tId = getSpotlightEdgeEndpointId(edge.target as string | { id: string });
        if (sId === entity.id && paperNodeById.has(tId)) {
          addPaperId(tId);
        } else if (tId === entity.id && paperNodeById.has(sId)) {
          addPaperId(sId);
        }
      }
    }

    // 3. Fallback when graph contains no Paper nodes at all
    if (resolved.length === 0 && paperNodes.length === 0) {
      const directNonPaper = rawNodes.find((n) => n.id === token);
      if (directNonPaper) {
        addPaperId(directNonPaper.id);
      }
    }

    return resolved;
  };

  const resolvedNodeIds: string[] = [];
  const nodeSeen = new Set<string>();
  for (const id of inputNodeIds) {
    for (const mapped of resolveTokenToPaperIds(id)) {
      if (!nodeSeen.has(mapped)) {
        nodeSeen.add(mapped);
        resolvedNodeIds.push(mapped);
      }
    }
  }

  let resolvedPathOrder: string[] | undefined = undefined;
  if (payload.path_order && payload.path_order.length > 0) {
    const pathSeen = new Set<string>();
    const mappedPath: string[] = [];
    for (const id of payload.path_order) {
      for (const mapped of resolveTokenToPaperIds(id)) {
        if (!pathSeen.has(mapped)) {
          pathSeen.add(mapped);
          mappedPath.push(mapped);
        }
      }
    }
    resolvedPathOrder = mappedPath;
  }

  const resolvedEdgeIds = [...inputEdgeIds];
  if (resolvedEdgeIds.length === 0 && resolvedNodeIds.length >= 2) {
    const edgeSeen = new Set<string>();
    for (const edge of rawEdges) {
      const sId = getSpotlightEdgeEndpointId(edge.source as string | { id: string });
      const tId = getSpotlightEdgeEndpointId(edge.target as string | { id: string });
      if (nodeSeen.has(sId) && nodeSeen.has(tId) && sId !== tId) {
        const edgeKey = (edge as LibraryGraphEdge & { id?: string }).id || `${sId}-${tId}`;
        if (!edgeSeen.has(edgeKey)) {
          edgeSeen.add(edgeKey);
          resolvedEdgeIds.push(edgeKey);
        }
      }
    }
  }

  return {
    nodeIds: resolvedNodeIds,
    edgeIds: resolvedEdgeIds,
    pathOrder: resolvedPathOrder,
  };
}

export interface KnowledgeGraphWorkspaceViewProps {
  onSelectDocument?: (doc: { id: string; title?: string; filename: string }) => void;
}

export type WikiGraphWorkspaceViewProps = KnowledgeGraphWorkspaceViewProps;

interface FlatFolderNode {
  id: string;
  name: string;
  color: string;
  depth: number;
}

function buildFolderHierarchy(folders: FolderItem[]): FlatFolderNode[] {
  const byParent = new Map<string | null, FolderItem[]>();
  for (const f of folders) {
    const parentKey = f.parent_id || null;
    const list = byParent.get(parentKey) || [];
    list.push(f);
    byParent.set(parentKey, list);
  }

  const result: FlatFolderNode[] = [];
  const walk = (parentId: string | null, depth: number) => {
    const children = byParent.get(parentId) || [];
    for (const c of children) {
      result.push({
        id: c.id,
        name: c.name,
        color: c.color || "#64748b",
        depth,
      });
      walk(c.id, depth + 1);
    }
  };
  walk(null, 0);

  // Fallback for orphaned folders (if any)
  const visited = new Set(result.map((r) => r.id));
  for (const f of folders) {
    if (!visited.has(f.id)) {
      result.push({
        id: f.id,
        name: f.name,
        color: f.color || "#64748b",
        depth: 0,
      });
    }
  }

  return result;
}

export function KnowledgeGraphWorkspaceView({
  onSelectDocument,
}: KnowledgeGraphWorkspaceViewProps) {
  const [searchParams, setSearchParams] = useSearchParams();
  const focusParam = searchParams.get("focus");
  const urlThreadId = searchParams.get("thread");

  const activeThreadId = useKnowledgeGraphStore((s) => s.activeThreadId);
  const setActiveThreadId = useKnowledgeGraphStore((s) => s.setActiveThreadId);
  const prevUrlThreadIdRef = useRef<string | null | undefined>(undefined);
  const effectiveThreadId =
    urlThreadId !== prevUrlThreadIdRef.current
      ? urlThreadId
      : (urlThreadId ?? activeThreadId);
  const setSelectedFolderId = useKnowledgeGraphStore((s) => s.setSelectedFolderId);
  const includeSubfolders = useKnowledgeGraphStore((s) => s.includeSubfolders);

  const rawFolder = searchParams.get("folder");
  const folderParam = rawFolder && rawFolder.trim().toLowerCase() !== "all" ? rawFolder.trim() : null;
  const selectedFolderId = folderParam;

  useEffect(() => {
    if (useKnowledgeGraphStore.getState().selectedFolderId !== folderParam) {
      setSelectedFolderId(folderParam);
    }
  }, [folderParam, setSelectedFolderId]);

  useEffect(() => {
    if (urlThreadId !== prevUrlThreadIdRef.current) {
      prevUrlThreadIdRef.current = urlThreadId;
      setActiveThreadId(urlThreadId ?? null);
    }
  }, [urlThreadId, setActiveThreadId]);

  const handleSelectThread = (threadId: string | null) => {
    prevUrlThreadIdRef.current = threadId;
    setActiveThreadId(threadId);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (threadId) {
        next.set("thread", threadId);
      } else {
        next.delete("thread");
      }
      return next;
    });
  };

  const navigate = useNavigate();
  const [selectedNode, setSelectedNode] = useState<LibraryGraphNode | null>(null);
  const [selectedCommunityId, setSelectedCommunityId] = useState<number | null>(null);
  const [isAssistantOpen, setIsAssistantOpen] = useState(Boolean(urlThreadId));

  useEffect(() => {
    if (urlThreadId) {
      setIsAssistantOpen(true);
    }
  }, [urlThreadId]);
  const [assistantWidth, setAssistantWidth] = useState<number>(380);
  const [isDraggingAssistant, setIsDraggingAssistant] = useState<boolean>(false);
  const assistantContainerRef = useRef<HTMLDivElement | null>(null);
  const liveAssistantWidthRef = useRef<number>(assistantWidth);
  const rafAssistantIdRef = useRef<number | null>(null);
  const [isFolderDropdownOpen, setIsFolderDropdownOpen] = useState(false);
  const folderDropdownRef = useRef<HTMLDivElement | null>(null);
  const [rawSpotlightPayload, setRawSpotlightPayload] = useState<RawSpotlightPayload | null>(null);

  const handleSelectNode = (node: LibraryGraphNode | null) => {
    setSelectedNode(node);
    if (node) {
      const isPaper = Boolean(
        node.type?.toLowerCase() === "paper" ||
          node.group?.toLowerCase() === "paper" ||
          node.metadata?.paper_id ||
          node.metadata?.document_id
      );
      if (isPaper && typeof window !== "undefined" && window.innerWidth < 1600) {
        setIsAssistantOpen(false);
      }
    }
  };

  const pendingAssistantPrompt = useKnowledgeGraphStore((s) => s.pendingAssistantPrompt);
  useEffect(() => {
    if (pendingAssistantPrompt && !isAssistantOpen) {
      setIsAssistantOpen(true);
    }
  }, [pendingAssistantPrompt, isAssistantOpen]);

  // Drag handler for Assistant Drawer Width (60fps DOM update via rAF)
  useEffect(() => {
    if (!isDraggingAssistant) return;
    liveAssistantWidthRef.current = assistantWidth;
    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    if (assistantContainerRef.current) {
      assistantContainerRef.current.style.pointerEvents = "none";
    }

    const handlePointerMove = (e: PointerEvent) => {
      const currentX = window.innerWidth - e.clientX;
      const maxWidth = Math.min(850, Math.floor(window.innerWidth * 0.7));
      const newWidth = Math.max(320, Math.min(maxWidth, currentX));
      liveAssistantWidthRef.current = newWidth;
      if (rafAssistantIdRef.current !== null) cancelAnimationFrame(rafAssistantIdRef.current);
      rafAssistantIdRef.current = requestAnimationFrame(() => {
        if (assistantContainerRef.current) {
          assistantContainerRef.current.style.width = `${liveAssistantWidthRef.current}px`;
        }
        rafAssistantIdRef.current = null;
      });
    };
    const handlePointerUp = () => {
      if (rafAssistantIdRef.current !== null) {
        cancelAnimationFrame(rafAssistantIdRef.current);
        rafAssistantIdRef.current = null;
      }
      setAssistantWidth(liveAssistantWidthRef.current);
      setIsDraggingAssistant(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerUp);
    window.addEventListener("pointercancel", handlePointerUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      if (assistantContainerRef.current) {
        assistantContainerRef.current.style.pointerEvents = "";
      }
      if (rafAssistantIdRef.current !== null) {
        cancelAnimationFrame(rafAssistantIdRef.current);
        rafAssistantIdRef.current = null;
      }
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerUp);
      window.removeEventListener("pointercancel", handlePointerUp);
    };
  }, [isDraggingAssistant]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (
        folderDropdownRef.current &&
        !folderDropdownRef.current.contains(e.target as Node)
      ) {
        setIsFolderDropdownOpen(false);
      }
    }
    if (isFolderDropdownOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isFolderDropdownOpen]);

  // Folders list
  const { data: folders = [] } = useFoldersListQuery();

  const flatFolderHierarchy = useMemo(
    () => buildFolderHierarchy(folders),
    [folders]
  );
  const selectedFolder = useMemo(
    () => folders.find((f) => f.id === selectedFolderId) || null,
    [folders, selectedFolderId]
  );
  const displayFolderName = selectedFolder ? selectedFolder.name : "All Papers";
  const dotColor = selectedFolder?.color || "#c15f3e";

  const handleSelectFolder = (newFolderId: string | null) => {
    setSelectedFolderId(newFolderId);
    setSelectedNode(null);
    setSelectedCommunityId(null);
    setRawSpotlightPayload(null);
    setIsFolderDropdownOpen(false);
    prevUrlThreadIdRef.current = null;
    setActiveThreadId(null);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (newFolderId) {
        next.set("folder", newFolderId);
      } else {
        next.delete("folder");
      }
      next.delete("thread");
      return next;
    });
  };

  // Knowledge Graph Data
  const {
    data: graphData,
    isLoading: isLoadingGraph,
  } = useQuery({
    queryKey: ["library", "graph", selectedFolderId, includeSubfolders],
    queryFn: () => libraryApi.getLibraryGraph(selectedFolderId, includeSubfolders, false),
    staleTime: 60_000,
    placeholderData: (prev) => prev,
  });

  const rawNodes = useMemo(() => graphData?.nodes || [], [graphData?.nodes]);
  const rawEdges = useMemo(() => graphData?.edges || [], [graphData?.edges]);

  const spotlightState = useMemo(
    () =>
      rawSpotlightPayload
        ? resolveCanvasSpotlight(rawSpotlightPayload, rawNodes, rawEdges)
        : null,
    [rawSpotlightPayload, rawNodes, rawEdges]
  );

  const isPaperNode = Boolean(
    selectedNode &&
      (selectedNode.type?.toLowerCase() === "paper" ||
        selectedNode.group?.toLowerCase() === "paper" ||
        selectedNode.metadata?.paper_id ||
        selectedNode.metadata?.document_id)
  );

  // Auto-focus on node if focus parameter is present (apply once per distinct focusParam)
  const appliedFocusRef = useRef<string | null>(null);
  useEffect(() => {
    if (!focusParam) {
      appliedFocusRef.current = null;
      return;
    }
    if (appliedFocusRef.current === focusParam || rawNodes.length === 0) {
      return;
    }
    const match = rawNodes.find(
      (n) =>
        n.id === focusParam ||
        (n.metadata?.paper_id && String(n.metadata.paper_id) === focusParam) ||
        (n.metadata?.document_id && String(n.metadata.document_id) === focusParam)
    );
    if (match) {
      appliedFocusRef.current = focusParam;
      handleSelectNode(match);
    }
  }, [focusParam, rawNodes]);

  // Auto-collapse AI Assistant if paper drawer is open on standard screens (< 1600px)
  useEffect(() => {
    if (selectedNode && isPaperNode && typeof window !== "undefined" && window.innerWidth < 1600) {
      setIsAssistantOpen(false);
    }
  }, [selectedNode, isPaperNode]);

  const folderScopeSlot = (
    <div className="relative" ref={folderDropdownRef}>
      <button
        type="button"
        data-testid="folder-scope-pill"
        onClick={() => setIsFolderDropdownOpen((prev) => !prev)}
        className="h-7 px-2.5 rounded-lg border border-[#e2dcd2]/80 dark:border-[#322f2a] bg-[#ede8df]/60 dark:bg-[#252320] text-xs font-medium text-ink dark:text-zinc-200 hover:bg-[#e4ded4] dark:hover:bg-[#2c2925] flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs font-sans"
        aria-haspopup="listbox"
        aria-expanded={isFolderDropdownOpen}
        title="Folder Scope"
      >
        <span
          className="w-2 h-2 rounded-full shrink-0"
          style={{ backgroundColor: dotColor }}
        />
        <span className="truncate max-w-[130px] text-[11px] font-medium font-sans">{displayFolderName}</span>
        <ChevronDown
          className={cn(
            "w-3 h-3 text-muted transition-transform",
            isFolderDropdownOpen && "rotate-180"
          )}
        />
      </button>

      {isFolderDropdownOpen && (
        <div
          data-testid="folder-scope-dropdown"
          className="absolute left-0 top-full mt-1.5 w-64 max-h-80 overflow-y-auto scrollbar-thin z-50 p-1.5 rounded-2xl bg-white dark:bg-[#212120] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-xl animate-in fade-in zoom-in-95 duration-150"
        >
          <div className="px-2.5 py-1 text-xs font-medium text-muted dark:text-zinc-400 font-sans">
            Folder Scope
          </div>

          {/* Option: All Library Papers */}
          <button
            type="button"
            data-testid="folder-scope-option-all"
            onClick={() => handleSelectFolder(null)}
            className={cn(
              "w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl text-xs font-medium cursor-pointer transition-colors text-left font-sans",
              selectedFolderId === null
                ? "bg-[#c15f3e]/10 text-[#c15f3e] font-semibold"
                : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-200"
            )}
          >
            <span className="w-2.5 h-2.5 rounded-full bg-[#c15f3e]/40 shrink-0" />
            <span className="flex-1 truncate">All Papers</span>
            {selectedFolderId === null && <Check className="w-3.5 h-3.5 text-[#c15f3e]" />}
          </button>

          {/* Flat Folders */}
          {flatFolderHierarchy.map((folderNode) => {
            const isSelected = selectedFolderId === folderNode.id;
            return (
              <button
                key={folderNode.id}
                type="button"
                data-testid={`folder-scope-option-${folderNode.id}`}
                onClick={() => handleSelectFolder(folderNode.id)}
                className={cn(
                  "w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl text-xs font-medium cursor-pointer transition-colors text-left font-sans",
                  isSelected
                    ? "bg-[#c15f3e]/10 text-[#c15f3e] font-semibold"
                    : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-200"
                )}
              >
                <span
                  className="w-2.5 h-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: folderNode.color }}
                />
                <span className="flex-1 truncate">{folderNode.name}</span>
                {isSelected && <Check className="w-3.5 h-3.5 text-[#c15f3e]" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );

  return (
    <div
      data-testid="wiki-graph-workspace"
      className="flex-1 flex flex-col h-full w-full bg-[#faf9f5] dark:bg-[#181715] text-ink dark:text-[#f3f2ef] overflow-hidden"
    >
      {/* 1. Header Toolbar */}
      <header className="h-14 px-6 border-b border-[#e6e4dc] dark:border-[#2e2b26]/80 bg-[#faf9f5]/95 dark:bg-[#1c1b18]/90 backdrop-blur-md flex items-center justify-between shrink-0 gap-4 z-20">
        <div className="flex items-center gap-3">
          <div
            data-testid="graph-header-badge"
            className="w-8 h-8 rounded-lg bg-[#c15f3e]/10 dark:bg-[#c15f3e]/25 text-[#b85535] dark:text-[#dc8d73] border border-[#c15f3e]/20 dark:border-[#c15f3e]/30 shadow-2xs flex items-center justify-center"
          >
            <Network className="w-4 h-4 stroke-[2]" />
          </div>
          <div className="flex items-center gap-2">
            <h1 className="text-sm font-semibold font-anthropic-serif text-[#1f1e1d] dark:text-zinc-100">
              Knowledge Graph
            </h1>
            <span className="text-[11px] font-sans tabular-nums px-2 py-0.5 rounded-full bg-[#f4f3ee] dark:bg-[#282622] text-[#5e5d59] dark:text-zinc-400 border border-[#e6e4dc] dark:border-[#33302b]">
              {rawNodes.length}
            </span>
          </div>
        </div>

        {/* Right Section: AI Assistant */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            data-testid="assistant-toggle-btn"
            onClick={() => setIsAssistantOpen((prev) => !prev)}
            className={cn(
              "px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer",
              isAssistantOpen
                ? "bg-[#c15f3e]/10 border-[#c15f3e]/30 text-[#c15f3e]"
                : "bg-white dark:bg-[#201e1a] border-[#e2dcd2] dark:border-[#322f2a] text-muted hover:text-ink"
            )}
            title="Toggle Assistant"
            aria-label="Assistant"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#c15f3e]" />
            <span className="hidden sm:inline">Assistant</span>
          </button>
        </div>
      </header>

      {/* 2. Workspace Body */}
      <div
        data-testid="graph-panes-canvas"
        className="flex-1 flex min-h-0 overflow-hidden bg-[#f4f3ee] dark:bg-[#0c0b0a] md:p-1.5"
      >
        <div
          data-testid="graph-canvas-card"
          className="flex-1 min-w-0 relative flex flex-col overflow-hidden md:rounded-xl md:border md:border-[#e6e4dc] md:dark:border-[#2a2824] bg-[#faf9f5] dark:bg-[#141311]"
        >
          <div className="h-full w-full relative">
            <KnowledgeGraphCanvas
              graphData={graphData || null}
              isLoading={isLoadingGraph}
              focusNodeId={selectedNode?.id || null}
              spotlightNodeIds={spotlightState?.nodeIds || null}
              spotlightEdgeIds={spotlightState?.edgeIds || null}
              pathOrder={spotlightState?.pathOrder || null}
              selectedCommunityId={selectedCommunityId}
              onSelectCommunityId={setSelectedCommunityId}
              onSelectNode={(node) => handleSelectNode(node)}
              onSelectDocument={onSelectDocument}
              selectedFolderId={selectedFolderId}
              folders={folders}
              onSelectDomainFolder={handleSelectFolder}
              folderScopeSlot={folderScopeSlot}
              isContainerResizing={isDraggingAssistant}
              autoFitTrigger={`${isAssistantOpen}-${assistantWidth}`}
            />

            {/* Paper 3-Second Technical Delta Drawer */}
            <div
              className={cn(
                "absolute top-0 right-0 bottom-0 transition-transform duration-300 ease-[cubic-bezier(0.2,0,0,1)] z-30 shadow-2xl",
                selectedNode && isPaperNode
                  ? "translate-x-0"
                  : "translate-x-full pointer-events-none"
              )}
            >
              {selectedNode && isPaperNode && (
                <PaperDeltaDrawer
                  key={
                    (selectedNode.metadata?.paper_id as string) ||
                    (selectedNode.metadata?.document_id as string) ||
                    selectedNode.id
                  }
                  isOpen={!!selectedNode && isPaperNode}
                  documentId={
                    (selectedNode.metadata?.paper_id as string) ||
                    (selectedNode.metadata?.document_id as string) ||
                    selectedNode.id
                  }
                  citationsCount={
                    selectedNode.citation_count ||
                    (selectedNode.metadata?.citation_count as number) ||
                    0
                  }
                  onClose={() => setSelectedNode(null)}
                  onOpenReader={(docId) => {
                    if (onSelectDocument && selectedNode) {
                      onSelectDocument({
                        id: docId,
                        title: selectedNode.label,
                        filename:
                          (selectedNode.metadata?.filename as string) || "document.pdf",
                      });
                    }
                  }}
                  onOpenStudio={() => navigate("/writing")}
                  onSelectPaper={(paperId) => {
                    const match = rawNodes.find(
                      (n) =>
                        n.id === paperId ||
                        n.metadata?.paper_id === paperId ||
                        n.metadata?.document_id === paperId
                    );
                    if (match) handleSelectNode(match);
                  }}
                />
              )}
            </div>

            {/* Entity / Concept Inspection Drawer (Non-Paper Nodes) */}
            <div
              className={cn(
                "absolute top-0 right-0 bottom-0 w-80 md:w-96 transition-transform duration-300 ease-[cubic-bezier(0.2,0,0,1)] z-30 shadow-2xl",
                selectedNode && !isPaperNode
                  ? "translate-x-0"
                  : "translate-x-full pointer-events-none"
              )}
            >
              {selectedNode && !isPaperNode && (
                <PaperInspectionDrawer
                  isOpen={!!selectedNode && !isPaperNode}
                  node={selectedNode}
                  allNodes={rawNodes}
                  allEdges={rawEdges}
                  onClose={() => setSelectedNode(null)}
                  onSelectNode={(id) => {
                    const target = rawNodes.find((n) => n.id === id);
                    if (target) handleSelectNode(target);
                  }}
                  onOpenReader={(docId) => {
                    if (onSelectDocument && selectedNode) {
                      const resolvedDocId =
                        (selectedNode.metadata?.paper_id as string) ||
                        (selectedNode.metadata?.document_id as string) ||
                        docId;
                      onSelectDocument({
                        id: resolvedDocId,
                        title: selectedNode.label,
                        filename:
                          (selectedNode.metadata?.filename as string) || "document.pdf",
                      });
                    }
                  }}
                />
              )}
            </div>
          </div>
        </div>

        {/* Right AI Assistant Sidebar with Draggable Resize Gutter */}
        {isAssistantOpen && (
          <>
            <div
              data-testid="assistant-resize-handle"
              onPointerDown={(e) => {
                e.preventDefault();
                setIsDraggingAssistant(true);
              }}
              className={cn(
                "flex w-2 shrink-0 bg-transparent hover:bg-coral-500/15 cursor-col-resize relative items-center justify-center select-none touch-none group transition-colors z-10",
                isDraggingAssistant && "bg-coral-500/15"
              )}
              title="Drag to resize Assistant (320px - 850px)"
            >
              <div
                className={cn(
                  "w-[3px] h-8 group-hover:h-12 rounded-full bg-[#d3cbc0] dark:bg-[#383530] group-hover:bg-coral-500 transition-all",
                  isDraggingAssistant && "h-12 bg-coral-500"
                )}
              />
            </div>

            <div
              ref={assistantContainerRef}
              data-testid="graph-assistant-container"
              style={{ width: `${assistantWidth}px` }}
              className="relative h-full min-h-0 shrink-0 flex flex-col md:rounded-xl md:border md:border-[#dfd9ce] md:dark:border-[#2a2824] bg-[#fbf9f5] dark:bg-[#161513] overflow-hidden"
            >
              <GraphAssistantPane
                key={selectedFolderId ?? "all"}
                isOpen={true}
                onToggleOpen={() => setIsAssistantOpen(false)}
                folderId={selectedFolderId}
                threadId={effectiveThreadId}
                onSelectThread={handleSelectThread}
                onSpotlight={(payload) => {
                  setSelectedNode(null);
                  setRawSpotlightPayload(payload);
                }}
                className="w-full flex-1"
              />
            </div>
          </>
        )}

        {/* Assistant sidebar ends */}
      </div>
    </div>
  );
}

export const WikiGraphWorkspaceView = KnowledgeGraphWorkspaceView;

